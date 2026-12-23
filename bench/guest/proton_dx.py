#!/usr/bin/env python3
"""Direct3D tests through the REAL Proton stack, on a TGOS image as installed (nothing layered).

umu-launcher (in the Bazzite base) runs Proton outside Steam exactly as Steam does: in Valve's Steam Linux Runtime container (pressure-vessel,
unprivileged user namespaces), with Proton's own Wine, DXVK and VKD3D-Proton. No Steam account is needed. The test programs are those of dx.py
(bench/dx/*.c, built with mingw-w64 in the lab): each renders a known triangle, reads the pixels back and passes only if they prove the draw ran;
xproc_mem.exe reads and writes another Wine process's memory, which depends on the boot mode's ptrace policy.

usage, in the guest, as the desktop user (downloads Proton and the runtime on the first run, about 1 GB):
  WLR_BACKENDS=headless WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1 dbus-run-session cage -- \\
      python3 proton_dx.py --exes DIR --out FILE.json [--proton GE-Proton]
A VM renders on the CPU (llvmpipe/lavapipe): this shows that the stack works in this boot mode, not how fast it is."""
import argparse
import glob
import json
import os
import re
import subprocess
import time
from pathlib import Path

TESTS = ("d3d9_tri", "d3d10_tri", "d3d11_tri", "d3d12_tri", "xproc_mem")
PROTONS = (".local/share/Steam/compatibilitytools.d/*/version", ".local/share/umu/compatibilitytools/*/version")
RUNTIMES = (".local/share/umu/*/VERSIONS.txt",)
DOWNLOADS = 3


def text(p) -> str:
    try:
        return Path(p).read_text(errors="replace")
    except OSError:
        return ""


def installed(patterns) -> list[str]:
    return sorted(p for x in patterns for p in glob.glob(str(Path.home() / x)))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exes", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--proton", default="GE-Proton", help="PROTONPATH for umu-run (GE-Proton = newest release)")
    ap.add_argument("--prefix", type=Path, default=Path.home() / "tgos-proton-prefix")
    a = ap.parse_args()
    logs = a.out.parent / (a.out.stem + "-logs")
    logs.mkdir(parents=True, exist_ok=True)
    cmdline = text("/proc/cmdline")
    env = {**os.environ, "WINEPREFIX": str(a.prefix), "GAMEID": "umu-default", "PROTONPATH": a.proton, "DXVK_LOG_LEVEL": "info", "DXVK_LOG_PATH": str(logs),
           "VKD3D_DEBUG": "info", "UMU_LOG": "info", "PROTON_LOG": "1", "PROTON_LOG_DIR": str(logs)}
    doc = {"mode": (re.search(r"tgos\.mode=(\w+)", cmdline) or [None, "none"])[1], "kernel": os.uname().release,
           "image": re.search(r'IMAGE_VERSION="?([^"\n]*)', text("/etc/os-release") + "\nIMAGE_VERSION=?")[1],
           "lockdown": text("/sys/kernel/security/lockdown").strip(), "ptrace_scope": text("/proc/sys/kernel/yama/ptrace_scope").strip(),
           "virtualization": subprocess.run(["systemd-detect-virt"], capture_output=True, text=True).stdout.strip(),
           "umu": subprocess.run(["rpm", "-q", "umu-launcher"], capture_output=True, text=True).stdout.strip(), "downloads_tried_again": 0, "tests": {}}
    for t in TESTS:
        exe = a.exes / f"{t}.exe"
        for old in glob.glob(str(logs / f"{t}*")):
            os.unlink(old)
        env["VKD3D_LOG_FILE"] = str(logs / f"{t}_vkd3d.log")
        result = logs / f"{t}_result.txt"                         # Proton does not pass a program's stdout on; Z: is the Linux root
        env["TGOS_DX_OUT"] = "Z:" + str(result).replace("/", "\\")
        while True:
            t0 = time.monotonic()
            try:
                r = subprocess.run(["umu-run", str(exe)], env=env, capture_output=True, text=True, errors="replace", timeout=1500)
                rc, out, err = r.returncode, r.stdout, r.stderr
            except subprocess.TimeoutExpired as e:
                rc, out, err = "timeout", (e.stdout or b"").decode(errors="replace"), (e.stderr or b"").decode(errors="replace")
            ran = "TGOS-DX " in text(result) + out or bool(installed(PROTONS) and installed(RUNTIMES))      # a program that ran is never tried again, whatever it said
            again = doc["downloads_tried_again"]                                # over all tests: what is refused three times is refused
            if ran or again == DOWNLOADS - 1:
                break
            doc["downloads_tried_again"] = again = again + 1
            (logs / f"download-{again}.stderr.txt").write_text(err)
            print("Proton or its runtime is not there after try", again, "of", DOWNLOADS, "of the download:", err[-300:], flush=True)
            time.sleep(60 * again)
        (logs / f"{t}.stderr.txt").write_text(err)
        line = next((ln for ln in text(result).splitlines() + out.splitlines() if ln.startswith("TGOS-DX ")), None)
        dxvk = " ".join(text(p) for p in glob.glob(str(logs / f"{t}_d3d*.log")) + glob.glob(str(logs / f"{t}_dxgi.log")))
        vkd3d = text(env["VKD3D_LOG_FILE"]) + err
        m = re.search(r"DXVK: (v[\w.+-]+)", dxvk)
        v = re.search(r"vkd3d-proton - (?:applicationName|build)[^\n]*", vkd3d)
        doc["tests"][t] = {"rc": rc, "seconds": round(time.monotonic() - t0, 1), "result": json.loads(line[8:]) if line else None,
                           "dxvk": m and m[1], "vkd3d_proton": v and v[0][:160], "stdout_tail": out[-400:] if not line else ""}
        print(t, rc, line or "(no result line)", "DXVK", m and m[1], flush=True)
    doc["proton_installed"] = {Path(p).parent.name: text(p).strip() for p in installed(PROTONS)}
    doc["runtime"] = {p: text(p).strip().splitlines()[-1:] for p in installed(RUNTIMES)}
    doc["ok"] = all((x["result"] or {}).get("result") == "pass" for x in doc["tests"].values())
    a.out.write_text(json.dumps(doc, indent=1))
    print("all passed" if doc["ok"] else "NOT all passed", "->", a.out)
    return 0 if doc["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
