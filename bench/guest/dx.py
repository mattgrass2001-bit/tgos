#!/usr/bin/env python3
"""Direct3D -> Vulkan functional tests under Wine (DXVK for D3D9/10/11, vkd3d / VKD3D-Proton for D3D12).

usage: dx.py [--work DIR] [--display :N] [--vkd3d-proton DIR] [--dxvk DIR]

Each test program (bench/dx/*.c, built with mingw-w64) creates a device, renders a known scene (blue clear + red
triangle) into a 64x64 target, reads the pixels back and checks one pixel inside and one outside the triangle. A
test passes only when the pixel values prove the draw executed. "The .exe started" or "device created" is a failure.

Configurations (each in the same prefix; DLL swaps are undone after each configuration):
  system          the distribution's Wine exactly as installed (Fedora: wine-dxvk* alternatives route d3d9/10/11/dxgi
                  to DXVK; d3d12 is Wine's builtin on top of vkd3d)
  wine_dxgi       --switch-alternatives (lab VMs): D3D12 with Wine's builtin d3d12 (vkd3d) AND Wine's own dxgi,
                  selected via Fedora's `alternatives` for the duration of the test (Fedora's wine-dxvk-dxgi replaces
                  dxgi system-wide, and Wine's d3d12 cannot use DXVK's dxgi)
  dxvk_upstream   --dxvk DIR: DLLs from an upstream DXVK release (DIR = .../x64), native override
  vkd3d_proton    --vkd3d-proton DIR: d3d12.dll + d3d12core.dll from an upstream VKD3D-Proton release (DIR = .../x64)
                  with DXVK's dxgi - the combination Proton uses
The implementation that really executed is taken from the libraries' own log output or the adapter identity they
report, never assumed. Also runs xproc_mem.exe (cross-process memory under Wine), whose result depends on the boot
mode's ptrace policy (Yama ptrace_scope).
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gutil import boot_mode, emit, hardware_class, log, sh  # noqa: E402
from winehelp import (build, install_pe_dlls, kill_wine, make_prefix, restore_pe_dlls, run_exe,  # noqa: E402
                      versions, wine_builtin_dxgi)
from xdisplay import ensure_display  # noqa: E402

API_TESTS = ("d3d9_tri", "d3d10_tri", "d3d11_tri", "d3d12_tri")


def classify(test: str, r: dict) -> dict:
    """Name the implementation that executed, from evidence in the run."""
    impl = dict(r.get("impl") or {})
    adapter = (r.get("result") or {}).get("adapter") or ""
    if test == "d3d12_tri":
        impl["d3d12"] = ("vkd3d-proton " + impl["vkd3d_proton"]) if impl.get("vkd3d_proton") else "wine builtin (vkd3d)"
    elif impl.get("dxvk"):
        impl["d3d"] = f"DXVK {impl['dxvk']}"
    elif adapter:
        impl["d3d"] = "WineD3D (OpenGL)"
    return impl


def run_config(name: str, prefix: Path, disp: str, exes: dict, overrides: str = "", only=API_TESTS,
               env: dict | None = None) -> dict:
    out = {}
    for t in only:
        if not exes.get(t):
            out[t] = {"status": "not_built"}
            continue
        extra = dict(env or {})
        if overrides:
            extra["WINEDLLOVERRIDES"] = overrides
        r = run_exe(prefix, disp, exes[t], timeout=150, extra_env=extra or None)
        res = r["result"] or {}
        r["status"] = "pass" if res.get("result") == "pass" else "fail"
        r["impl"] = classify(t, r)
        out[t] = r
        log(f"[{name}] {t}: {r['status']} impl={r['impl']} stage={res.get('stage')} hr={res.get('hr')}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default=os.path.expanduser("~/.cache/tgos-bench/dx"))
    ap.add_argument("--display", default="")
    ap.add_argument("--vkd3d-proton", default="", help="dir with VKD3D-Proton x64 DLLs (d3d12.dll, d3d12core.dll)")
    ap.add_argument("--dxvk", default="", help="dir with upstream DXVK x64 DLLs")
    ap.add_argument("--switch-alternatives", action="store_true",
                    help="(lab VMs) temporarily select Wine's own dxgi via `alternatives` to test Wine's builtin D3D12")
    a = ap.parse_args()
    work = Path(a.work)
    exes = build(work / "bin")
    doc = {"boot": boot_mode(), "hardware_class": hardware_class(), "versions": versions(), "build": exes,
           "configs": {}}
    with ensure_display(a.display) as disp:
        prefix = work / "prefix"
        doc["prefix"] = make_prefix(prefix, disp)
        if doc["prefix"]["ok"]:
            doc["configs"]["system"] = run_config("system", prefix, disp, exes)
            xp = run_exe(prefix, disp, exes["xproc_mem"], timeout=120) if exes.get("xproc_mem") else None
            if xp:
                xp["status"] = "pass" if (xp["result"] or {}).get("result") == "pass" else "fail"
                log(f"xproc_mem: {xp['status']} {(xp['result'] or {}).get('stage')}")
            doc["xproc_mem"] = xp
            wdxgi = wine_builtin_dxgi()
            if wdxgi and a.switch_alternatives:
                # Wine refuses to load its own builtin PE DLLs as "native" from a prefix, so the only way to give
                # Wine's d3d12 its own dxgi on Fedora is the distribution's alternatives switch (system-wide, root).
                alt = "wine-dxgi(x86-64)"
                sw = sh(["sudo", "-n", "alternatives", "--set", alt, str(wdxgi)], timeout=60)
                try:
                    if sw["rc"] == 0:
                        doc["configs"]["wine_dxgi"] = run_config("wine-dxgi", prefix, disp, exes, "", ("d3d12_tri",))
                        doc["configs"]["wine_dxgi"]["how"] = f"alternatives --set '{alt}' {wdxgi} (restored to auto)"
                    else:
                        doc["configs"]["wine_dxgi"] = {"error": "could not switch alternatives: " + sw["err"][-300:]}
                finally:
                    sh(["sudo", "-n", "alternatives", "--auto", alt], timeout=60)
            if a.dxvk and Path(a.dxvk).is_dir():
                d = Path(a.dxvk)
                bk = install_pe_dlls(prefix, {n: d / f"{n}.dll" for n in ("d3d9", "d3d10core", "d3d11", "dxgi")})
                doc["configs"]["dxvk_upstream"] = run_config("dxvk-upstream", prefix, disp, exes,
                                                             "d3d9,d3d10core,d3d11,dxgi=n",
                                                             ("d3d9_tri", "d3d10_tri", "d3d11_tri"))
                doc["configs"]["dxvk_upstream"]["dll_source"] = str(d)
                restore_pe_dlls(prefix, bk)
            if a.vkd3d_proton and Path(a.vkd3d_proton).is_dir():
                d = Path(a.vkd3d_proton)
                bk = install_pe_dlls(prefix, {n: d / f"{n}.dll" for n in ("d3d12", "d3d12core")})
                doc["configs"]["vkd3d_proton"] = run_config("vkd3d-proton", prefix, disp, exes, "d3d12,d3d12core=n",
                                                            ("d3d12_tri",), env={"VKD3D_DEBUG": "info"})
                doc["configs"]["vkd3d_proton"]["dll_source"] = str(d)
                restore_pe_dlls(prefix, bk)
            kill_wine(prefix)
    summary = {}
    for cname, tests in doc["configs"].items():
        for t, r in tests.items():
            if isinstance(r, dict) and "status" in r:
                summary[f"{cname}/{t}"] = {"status": r["status"], "impl": r.get("impl") or {},
                                           "adapter": (r.get("result") or {}).get("adapter"),
                                           "stage": (r.get("result") or {}).get("stage"),
                                           "hr": (r.get("result") or {}).get("hr")}
    doc["summary"] = summary
    emit(doc)


if __name__ == "__main__":
    main()
