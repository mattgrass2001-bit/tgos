"""Provide an X display for the graphics/Wine tests: use the one given (or $DISPLAY) if it answers, else start Xvfb.

Xvfb is a virtual framebuffer X server: presentation works (X11 WSI, GLX via llvmpipe), but there is no scanout,
no vsync and no compositor - frame-time numbers from it describe the render + present path only.
"""
from __future__ import annotations

import contextlib
import os
import subprocess
import time

from gutil import have, log, sh


def _alive(display: str) -> bool:
    if not display:
        return False
    if have("xdpyinfo"):
        return sh(["xdpyinfo"], timeout=10, env={"DISPLAY": display})["rc"] == 0
    num = display.split(":")[-1].split(".")[0]
    return os.path.exists(f"/tmp/.X11-unix/X{num}")


@contextlib.contextmanager
def ensure_display(display: str = "", size: str = "1920x1080x24"):
    want = display or os.environ.get("DISPLAY", "")
    if _alive(want):
        yield want
        return
    if not have("Xvfb"):
        raise RuntimeError("no X display and Xvfb is not installed")
    num = 99
    while os.path.exists(f"/tmp/.X11-unix/X{num}") or os.path.exists(f"/tmp/.X{num}-lock"):
        num += 1
    disp = f":{num}"
    p = subprocess.Popen(["Xvfb", disp, "-screen", "0", size, "-nolisten", "tcp", "+extension", "GLX"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(100):
        if os.path.exists(f"/tmp/.X11-unix/X{num}"):
            break
        time.sleep(0.1)
    log(f"started Xvfb {disp} (pid {p.pid})")
    try:
        yield disp
    finally:
        p.terminate()
        try:
            p.wait(5)
        except subprocess.TimeoutExpired:
            p.kill()
