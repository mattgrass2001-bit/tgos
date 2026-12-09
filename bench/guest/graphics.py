#!/usr/bin/env python3
"""Graphics driver functionality: Vulkan / OpenGL / EGL driver summaries plus short vkmark and glmark2 runs.

usage: graphics.py [--display :99] [--seconds 3]

On a lab VM there is no GPU: Mesa lavapipe (Vulkan) and llvmpipe (OpenGL) render on the CPU, so this is a
FUNCTIONAL check of the driver stack, the window-system paths and the benchmark harness - the scores are software
rendering numbers and must never be read as GPU performance. On physical hardware the same script reports the real
driver (radv/anv/nvk/nvidia) and the scores are meaningful (compare like with like: same resolution and scenes).
Needs a display for GLX/vkmark (an Xvfb is started when none is given and no X server is reachable).
"""
from __future__ import annotations

import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gutil import boot_mode, emit, have, hardware_class, sh, tail  # noqa: E402
from xdisplay import ensure_display  # noqa: E402

SOFTWARE = re.compile(r"llvmpipe|lavapipe|softpipe|swrast|SwiftShader", re.I)


def vulkan() -> dict:
    if not have("vulkaninfo"):
        return {"ok": False, "error": "vulkaninfo missing"}
    r = sh(["vulkaninfo", "--summary"], timeout=60)
    devs, cur = [], None
    for line in r["out"].splitlines():
        m = re.match(r"\s*GPU(\d+):", line)
        if m:
            cur = {"index": int(m.group(1))}
            devs.append(cur)
            continue
        m = re.match(r"\s+(apiVersion|driverVersion|deviceType|deviceName|driverID|driverName|driverInfo|conformanceVersion)"
                     r"\s*=\s*(.*)", line)
        if m and cur is not None:
            cur[m.group(1)] = m.group(2).strip()
    inst = re.search(r"Vulkan Instance Version:\s*(\S+)", r["out"])
    for d in devs:
        d["software"] = bool(SOFTWARE.search(d.get("deviceName", "") + d.get("driverName", "")))
    return {"ok": r["rc"] == 0 and bool(devs), "instance_version": inst.group(1) if inst else None, "devices": devs,
            "error": None if r["rc"] == 0 else tail(r["err"], 5)}


def glx(display: str) -> dict:
    if not have("glxinfo"):
        return {"ok": False, "error": "glxinfo missing"}
    r = sh(["glxinfo", "-B"], timeout=60, env={"DISPLAY": display})
    get = lambda k: (re.search(rf"{k}:\s*(.*)", r["out"]) or [None, None])[1]  # noqa: E731
    ren = get("OpenGL renderer string")
    return {"ok": r["rc"] == 0 and bool(ren), "renderer": ren, "core_version": get("OpenGL core profile version string"),
            "version": get("OpenGL version string"), "direct_rendering": get("direct rendering"),
            "software": bool(ren and SOFTWARE.search(ren)), "error": None if r["rc"] == 0 else tail(r["err"], 5)}


def egl() -> dict:
    if not have("eglinfo"):
        return {"ok": False, "error": "eglinfo missing"}
    r = sh(["eglinfo", "-B"], timeout=60)
    plats = {}
    cur = None
    for line in r["out"].splitlines():
        m = re.match(r"(\w[\w ]*) platform:", line)
        if m:
            cur = m.group(1)
            plats[cur] = {}
            continue
        m = re.match(r"\s*OpenGL core profile renderer:\s*(.*)", line)
        if m and cur:
            plats[cur]["core_renderer"] = m.group(1)
        m = re.match(r"\s*OpenGL core profile version:\s*(.*)", line)
        if m and cur:
            plats[cur]["core_version"] = m.group(1)
        if cur and "eglInitialize failed" in line:
            plats[cur]["error"] = "eglInitialize failed"
    ok = any("core_renderer" in v for v in plats.values())
    return {"ok": ok, "platforms": plats, "error": None if ok else tail(r["out"] + r["err"], 5)}


def vkmark(display: str, secs: int) -> dict:
    if not have("vkmark"):
        return {"ok": False, "error": "vkmark missing"}
    cmd = ["vkmark", "--winsys", "xcb", "--size", "800x600", "-b", f"vertex:duration={secs}",
           "-b", f"texture:duration={secs}", "-b", f"shading:shading=phong:duration={secs}",
           "-b", f"cube:duration={secs}"]
    r = sh(cmd, timeout=secs * 4 + 120, env={"DISPLAY": display})
    scenes = [{"scene": m.group(1).strip(), "fps": int(m.group(2)), "frame_ms": float(m.group(3))}
              for m in re.finditer(r"^\[(.+?)\].*?FPS:\s*(\d+)\s+FrameTime:\s*([\d.]+)\s*ms", r["out"], re.M)]
    score = re.search(r"vkmark Score:\s*(\d+)", r["out"])
    dev = re.search(r"Vendor ID:.*\n.*\n?\s*Device Name:\s*(.*)", r["out"])
    return {"ok": r["rc"] == 0 and bool(score), "score": int(score.group(1)) if score else None, "scenes": scenes,
            "device": dev.group(1).strip() if dev else None, "cmd": " ".join(cmd),
            "error": None if r["rc"] == 0 else tail(r["out"] + r["err"], 8)}


def glmark2(display: str, secs: int) -> dict:
    if not have("glmark2"):
        return {"ok": False, "error": "glmark2 missing"}
    cmd = ["glmark2", "--off-screen", "-s", "800x600", "-b", f"build:duration={secs}",
           "-b", f"texture:duration={secs}", "-b", f"shading:shading=phong:duration={secs}"]
    r = sh(cmd, timeout=secs * 4 + 120, env={"DISPLAY": display})
    scenes = [{"scene": m.group(1).strip(), "fps": int(m.group(2)), "frame_ms": float(m.group(3))}
              for m in re.finditer(r"^\[(.+?)\].*?FPS:\s*(\d+)\s+FrameTime:\s*([\d.]+)\s*ms", r["out"], re.M)]
    score = re.search(r"glmark2 Score:\s*(\d+)", r["out"])
    ren = re.search(r"GL_RENDERER:\s*(.*)", r["out"])
    return {"ok": r["rc"] == 0 and bool(score), "score": int(score.group(1)) if score else None, "scenes": scenes,
            "renderer": ren.group(1).strip() if ren else None, "cmd": " ".join(cmd),
            "error": None if r["rc"] == 0 else tail(r["out"] + r["err"], 8)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--display", default="")
    ap.add_argument("--seconds", type=int, default=3)
    a = ap.parse_args()
    with ensure_display(a.display) as disp:
        vk = vulkan()
        res = {"boot": boot_mode(), "hardware_class": hardware_class(), "display": disp, "vulkan": vk,
               "glx": glx(disp), "egl": egl(), "vkmark": vkmark(disp, a.seconds), "glmark2": glmark2(disp, a.seconds)}
    sw = any(d.get("software") for d in vk.get("devices", [])) or bool(res["glx"].get("software"))
    res["software_rendering"] = sw
    res["label"] = ("SOFTWARE RENDERING (lavapipe/llvmpipe): functional check only, scores are not GPU performance"
                    if sw else "hardware driver")
    emit(res)


if __name__ == "__main__":
    main()
