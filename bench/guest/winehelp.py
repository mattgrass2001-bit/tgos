"""Wine helpers shared by dx.py and latency.py: build the Direct3D test programs, create a prefix, run a test exe,
identify which Direct3D implementation actually executed (DXVK / WineD3D / Wine vkd3d / VKD3D-Proton)."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from gutil import log, sh, tail

HERE = Path(__file__).resolve().parent
DX_SRC = HERE.parent / "dx"
TESTS = ("d3d9_tri", "d3d10_tri", "d3d11_tri", "d3d12_tri", "xproc_mem")


def build(out: Path) -> dict:
    """Compile the tests with mingw-w64 unless up to date. Returns {test: path-or-None, 'log': ...}."""
    out.mkdir(parents=True, exist_ok=True)
    srcs = list(DX_SRC.glob("*.c")) + list(DX_SRC.glob("*.h"))
    newest = max(p.stat().st_mtime for p in srcs) if srcs else 0
    exes = {t: out / f"{t}.exe" for t in TESTS}
    stale = any(not e.exists() or e.stat().st_mtime < newest for e in exes.values())
    r = {"rc": 0, "out": "up to date", "err": ""}
    if stale:
        r = sh(["bash", str(HERE / "dx_build.sh"), str(DX_SRC), str(out)], timeout=900)
    res = {t: str(e) if e.exists() else None for t, e in exes.items()}
    res["log"] = tail(r["out"] + "\n" + r["err"], 30)
    res["rc"] = r["rc"]
    res["compiler"] = sh("x86_64-w64-mingw32-gcc --version", timeout=20)["out"].splitlines()[:1]
    return res


def wine_env(prefix: Path, display: str, extra: dict | None = None) -> dict:
    """Environment for a test run. winedbg is disabled so a crashing test exits instead of hanging in the debugger."""
    e = {"WINEPREFIX": str(prefix), "DISPLAY": display, "WINEDEBUG": "-all", "DXVK_LOG_LEVEL": "info",
         "DXVK_LOG_PATH": "none", "VKD3D_DEBUG": "none", "VKD3D_SHADER_DEBUG": "none",
         "DXVK_STATE_CACHE": "0", "WINE_LARGE_ADDRESS_AWARE": "1"}
    over = "winedbg.exe=d"
    if extra:
        extra = dict(extra)
        if extra.get("WINEDLLOVERRIDES"):
            over = extra.pop("WINEDLLOVERRIDES") + ";" + over
        e.update(extra)
    e["WINEDLLOVERRIDES"] = over
    return e


def wine_pe_dir() -> Path | None:
    """The distribution's 64-bit PE DLL directory (Fedora >= 43 uses the new WoW64 layout under wine-wow64)."""
    for pat in ("/usr/lib64/wine-wow64/wine/x86_64-windows", "/usr/lib64/wine/x86_64-windows",
                "/usr/lib/x86_64-linux-gnu/wine/x86_64-windows", "/usr/lib/wine/x86_64-windows"):
        if Path(pat).is_dir():
            return Path(pat)
    return None


def wine_builtin_dxgi() -> Path | None:
    """Wine's own dxgi.dll when a distribution package (Fedora wine-dxvk-dxgi) replaced the default via alternatives."""
    d = wine_pe_dir()
    if d and (d / "wine-dxgi.dll").exists():
        return d / "wine-dxgi.dll"
    return None


def make_prefix(prefix: Path, display: str) -> dict:
    t0 = time.monotonic()
    if prefix.exists():
        shutil.rmtree(prefix)
    r = sh(["wineboot", "-i"], timeout=600, env=wine_env(prefix, display, {"WINEDLLOVERRIDES": "mscoree,mshtml="}))
    # Headless X servers (Xvfb) expose a 0 Hz RandR mode; DXVK 2.7.1's dxgi then divides by zero when a swapchain
    # presents (lab finding M7). With XRandR/XVidMode off, winex11 reports a fixed mode with a real refresh rate.
    # Only relevant for headless runs; on a real display keep the defaults (do not pass a virtual display).
    if os.environ.get("TGOS_BENCH_HEADLESS", "1") == "1":
        for v in ("UseXRandR", "UseXVidMode"):
            sh(["wine", "reg", "add", r"HKCU\Software\Wine\X11 Driver", "/v", v, "/t", "REG_SZ", "/d", "N", "/f"],
               timeout=120, env=wine_env(prefix, display))
    sh(["wineserver", "-w"], timeout=120, env=wine_env(prefix, display))
    ok = (prefix / "drive_c" / "windows" / "system32").exists()
    return {"ok": ok, "seconds": round(time.monotonic() - t0, 1), "rc": r["rc"],
            "error": None if ok else tail(r["out"] + r["err"], 10)}


def install_pe_dlls(prefix: Path, files: dict[str, Path]) -> dict[str, Path]:
    """Copy PE DLLs into the prefix's system32 (name -> source file), keeping backups of what was there (Wine's
    placeholder DLLs). Use with a native override for exactly those names; undo with restore_pe_dlls()."""
    dst = prefix / "drive_c" / "windows" / "system32"
    backups = {}
    for name, src in files.items():
        if not src.exists():
            continue
        target = dst / f"{name}.dll"
        bak = dst / f"{name}.dll.tgos-bak"
        if target.exists() and not bak.exists():
            shutil.copy2(target, bak)
        shutil.copy2(src, target)
        backups[name] = bak
    return backups


def restore_pe_dlls(prefix: Path, backups: dict[str, Path]) -> None:
    dst = prefix / "drive_c" / "windows" / "system32"
    for name, bak in backups.items():
        if bak.exists():
            shutil.move(str(bak), str(dst / f"{name}.dll"))


def identify(stderr: str) -> dict:
    """Which implementation ran, from the libraries' own log lines (never inferred from what *should* load)."""
    d: dict = {}
    m = re.search(r"DXVK:\s*v?([\w.\-+]+)", stderr)
    if m:
        d["dxvk"] = m.group(1)
    # VKD3D_DEBUG=info banner: "...:info:vkd3d-proton:vkd3d_get_vk_version: vkd3d-proton - applicationVersion: 3.1.0."
    m = re.search(r"vkd3d-proton - applicationVersion:[ \t]*([0-9][\w.\-+]*?)\.?$", stderr, re.M)
    b = re.search(r"vkd3d-proton - build:[ \t]*([0-9a-f]+)", stderr)
    if m:
        d["vkd3d_proton"] = m.group(1) + (f" (build {b.group(1)})" if b else "")
    elif re.search(r"info:vkd3d-proton:", stderr):
        d["vkd3d_proton"] = "unknown-version"
    m = re.search(r"Vulkan device:?\s*([^\n(]+)", stderr)
    if m:
        d["vulkan_device"] = m.group(1).strip()
    return d


def run_exe(prefix: Path, display: str, exe: str, args: list[str] | None = None, timeout: float = 180,
            extra_env: dict | None = None) -> dict:
    r = sh(["wine", exe] + (args or []), timeout=timeout, env=wine_env(prefix, display, extra_env))
    line = next((ln for ln in r["out"].splitlines() if ln.startswith("TGOS-DX ")), None)
    res = None
    if line:
        try:
            res = json.loads(line[len("TGOS-DX "):])
        except ValueError:
            res = None
    return {"rc": r["rc"], "seconds": r["seconds"], "result": res, "impl": identify(r["err"]),
            "stderr_tail": tail(r["err"], 12), "stdout_tail": tail(r["out"], 5)}


def versions() -> dict:
    v = {"wine": (sh(["wine", "--version"], timeout=60)["out"] or "").strip()}
    q = sh("rpm -qa 'wine-core*' 'wine-dxvk*' '*vkd3d*' 'mesa-vulkan-drivers*' 'vulkan-loader*' 'mingw64-gcc*' "
           "--qf '%{NAME} %{VERSION}-%{RELEASE}\\n'", timeout=60)
    v["rpms"] = sorted(set(q["out"].split("\n")) - {""})
    d = wine_pe_dir()
    for dll in ("d3d9", "d3d10core", "d3d11", "dxgi", "d3d12"):
        p = d / f"{dll}.dll" if d else None
        v[f"{dll}.dll"] = os.path.realpath(p) if p and p.exists() else None
    return v


def kill_wine(prefix: Path) -> None:
    subprocess.run(["wineserver", "-k"], env={**os.environ, "WINEPREFIX": str(prefix)}, timeout=60,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    log("wineserver killed")
