#!/usr/bin/env python3
"""Look at and operate the screen of a running lab VM like a person would: pictures, mouse and keyboard, through QEMU's control socket (QMP).

usage: vm-display.py VM COMMAND ... [COMMAND ...]
  shot FILE.png        picture of the screen
  click X,Y            left click at these picture coordinates (dclick: double click, move: only move the pointer). Needs an absolute pointer:
                       start the VM with --extra "-device qemu-xhci -device usb-tablet"
  type TEXT            type a text. The guest's keyboard layout is US, or German with KEYS=de in the environment
  typefile FILE        type the first line of a file (for a generated password, so that it is on no command line)
  key NAMES            press keys together, QEMU names joined by '-': ret, tab, esc, down, f10, ctrl-alt-f2, meta_l
  wait SECONDS
  until X,Y,W,H SECS   wait until this part of the picture changes, at most SECS seconds
  color X,Y RRGGBB SECS  wait until this point has this color, at most SECS seconds (MokManager's blue is 000098)
Several commands can follow each other in one call, for example:  vm-display.py tgos-try click 640,400 wait 1 type hello key ret wait 2 shot /tmp/a.png
For lab VMs only; used to try the interactive installer and the desktop."""
import json
import os
import re
import socket
import struct
import sys
import time

LAB = os.environ.get("LAB_ROOT", "/srv/tgos-lab")
KEY_PAUSE = float(os.environ.get("KEY_PAUSE") or 0.25)      # a guest without GPU that checks a password on every key loses or repeats faster ones
PLAIN = {" ": "spc", "\n": "ret", "\t": "tab", "-": "minus", "=": "equal", "[": "bracket_left", "]": "bracket_right", ";": "semicolon", "'": "apostrophe",
         "`": "grave_accent", "\\": "backslash", ",": "comma", ".": "dot", "/": "slash"}
SHIFT = dict(zip('!@#$%^&*()_+{}:"~|<>?', ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "minus", "equal", "bracket_left", "bracket_right", "semicolon",
                                          "apostrophe", "grave_accent", "backslash", "comma", "dot", "slash"]))


# Where the characters are on a German keyboard, as US key names ("less" is the extra key next to the left shift key)
GERMAN = {"y": "z", "z": "y", "-": "slash", "+": "bracket_right", "#": "backslash", "<": "less", ",": "comma", ".": "dot", " ": "spc"}
GERMAN_SHIFT = {"Y": "z", "Z": "y", "_": "slash", "*": "bracket_right", "'": "backslash", ">": "less", ";": "comma", ":": "dot",
                **dict(zip('!"$%&/()=', "124567890")), "?": "minus"}
GERMAN_ALTGR = {"|": "less", "@": "q", "{": "7", "[": "8", "]": "9", "}": "0", "\\": "minus", "~": "bracket_right"}


def key_names(ch: str) -> list[str]:
    if os.environ.get("KEYS") == "de":
        if ch in GERMAN_ALTGR:
            return ["alt_r", GERMAN_ALTGR[ch]]
        if ch in GERMAN_SHIFT or ch.isupper():
            return ["shift", GERMAN_SHIFT.get(ch, ch.lower())]
        if ch in GERMAN or re.fullmatch("[a-z0-9]", ch):
            return [GERMAN.get(ch, ch)]
    elif ch in SHIFT or ch.isupper():
        return ["shift", SHIFT.get(ch, ch.lower())]
    elif ch in PLAIN or re.fullmatch("[a-z0-9]", ch):
        return [PLAIN.get(ch, ch)]
    sys.exit(f"cannot type {ch!r}")


class Qmp:
    def __init__(self, vm: str):
        paths = [f"{LAB}/vms/{vm}/run/qmp.sock", f"{LAB}/run/{vm}/qmp.sock"]
        path = next((p for p in paths if os.path.exists(p)), None)
        if not path:
            sys.exit(f"no QMP socket of VM {vm} (is it running?): {paths}")
        self.s = socket.socket(socket.AF_UNIX)
        self.s.connect(path)
        self.f = self.s.makefile("rw")
        json.loads(self.f.readline())
        self.cmd("qmp_capabilities")

    def cmd(self, name: str, **a):
        self.f.write(json.dumps({"execute": name, "arguments": a}) + "\n")
        self.f.flush()
        while True:
            r = json.loads(self.f.readline())
            if "error" in r:
                sys.exit(f"{name}: {r['error']['desc']}")
            if "return" in r:
                return r["return"]

    def shot(self, path: str):
        tmp = f"{LAB}/.shot-{os.getpid()}.png"
        self.cmd("screendump", filename=tmp, format="png")
        data = open(tmp, "rb").read()
        os.unlink(tmp)
        with open(path, "wb") as out:
            out.write(data)
        return struct.unpack(">II", data[16:24])

    def region(self, box: str) -> list[bytes]:
        """The raw pixels of a rectangle (binary PPM: magic, width, height, 255, one white space, then three bytes per pixel)."""
        x, y, w, h = map(int, box.split(","))
        tmp = f"{LAB}/.shot-{os.getpid()}.ppm"
        self.cmd("screendump", filename=tmp)
        data = open(tmp, "rb").read()
        os.unlink(tmp)
        m = re.match(rb"P6\s+(\d+)\s+(\d+)\s+255\s", data)
        line = int(m[1]) * 3
        return [data[m.end() + r * line + x * 3:m.end() + r * line + (x + w) * 3] for r in range(y, y + h)]

    def keys(self, names: list[str]):
        self.cmd("send-key", keys=[{"type": "qcode", "data": n} for n in names], **{"hold-time": 30})
        time.sleep(KEY_PAUSE)

    def pointer(self, xy: str, clicks: int):
        x, y = map(int, xy.split(","))
        w, h = self.shot("/dev/null") if not hasattr(self, "size") else self.size
        self.size = (w, h)
        # From a few points beside it: the kernel passes on only what changes, and a screen that started since the last click at this place would not learn where the pointer is.
        for dx, dy in ((4 if x < 4 else -4, 4 if y < 4 else -4), (0, 0)):
            self.cmd("input-send-event", events=[{"type": "abs", "data": {"axis": axis, "value": at * 32767 // max(size - 1, 1)}} for axis, at, size in (("x", x + dx, w), ("y", y + dy, h))])
            time.sleep(0.15)
        for _ in range(clicks):
            for down in (True, False):
                self.cmd("input-send-event", events=[{"type": "btn", "data": {"down": down, "button": "left"}}])
                time.sleep(0.07)


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    q, a = Qmp(sys.argv[1]), sys.argv[2:]
    while a:
        c = a.pop(0)
        if c == "shot":
            path = a.pop(0)
            print(path, "x".join(map(str, q.shot(path))))
        elif c in ("click", "dclick", "move"):
            q.pointer(a.pop(0), {"click": 1, "dclick": 2, "move": 0}[c])
        elif c in ("type", "typefile"):
            text = a.pop(0)
            for ch in open(text).readline().strip() if c == "typefile" else text:
                q.keys(key_names(ch))
        elif c == "key":
            q.keys(a.pop(0).split("-"))
        elif c == "wait":
            time.sleep(float(a.pop(0)))
        elif c == "until":
            box, limit, t0 = a.pop(0), float(a.pop(0)), time.monotonic()
            first = q.region(box)
            while (same := q.region(box) == first) and time.monotonic() - t0 < limit:
                time.sleep(2)
            print(f"{box}: {'no change' if same else 'changed'} after {time.monotonic() - t0:.0f} s")
        elif c in ("color", "colour"):
            box, want, limit, t0 = a.pop(0) + ",1,1", a.pop(0).lower(), float(a.pop(0)), time.monotonic()
            while (got := q.region(box)[0].hex()) != want and time.monotonic() - t0 < limit:
                time.sleep(0.3)
            print(f"{box}: {got} after {time.monotonic() - t0:.0f} s" + ("" if got == want else f", wanted {want}"))
        else:
            sys.exit(f"unknown command {c!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
