#!/usr/bin/env python3
"""Confirm a queued MOK enrollment in shim's MokManager over a lab VM's serial console - the same keystrokes a
person makes at the machine (any key -> "Enroll MOK" -> "Continue" -> "Yes" -> password -> "Reboot").

usage: mokmanager-enroll.py VM [--password universalblue] [--timeout SECS] [--transcript FILE]

The password is the documented, public Bazzite/TGOS enrollment password ("universalblue"), not a secret.
Exit 0 when MokManager accepted the password and the VM was told to reboot; 1 otherwise. The screen text seen at
each step is printed (ANSI stripped) so the run is auditable.
"""
import argparse
import os
import re
import socket
import sys
import time

ANSI = re.compile(rb"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07|\x1b[()][0-9A-Za-z]")
DOWN, ENTER = b"\x1b[B", b"\r"


class Serial:
    def __init__(self, path, transcript):
        self.s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.s.connect(path)
        self.s.settimeout(0.3)
        self.screen = b""
        self.log = open(transcript, "ab") if transcript else None

    def pump(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            try:
                data = self.s.recv(65536)
            except socket.timeout:
                continue
            if not data:
                break
            self.screen += data
            if self.log:
                self.log.write(data)

    def wait_for(self, pattern, timeout):
        end = time.time() + timeout
        while time.time() < end:
            self.pump(0.5)
            text = ANSI.sub(b"", self.screen)
            if re.search(pattern, text):
                return text
        raise TimeoutError(f"{pattern!r} not seen within {timeout}s; last screen text: {ANSI.sub(b'', self.screen)[-400:]!r}")

    def key(self, k, settle=1.5, label=""):
        self.screen = b""
        self.s.sendall(k)
        self.pump(settle)
        text = ANSI.sub(b"", self.screen).decode(errors="replace")
        words = " ".join(text.split())
        print(f"[{label or repr(k)}] screen: {words[-300:]}", flush=True)
        return text


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("vm")
    ap.add_argument("--password", default="universalblue")
    ap.add_argument("--timeout", type=float, default=900)
    ap.add_argument("--transcript")
    a = ap.parse_args()
    s = Serial(f"{os.environ.get('LAB_ROOT', '/srv/tgos-lab')}/vms/{a.vm}/run/serial.sock", a.transcript)
    text = s.wait_for(rb"Press any key to perform MOK management|Shim UEFI key management|Perform MOK management", a.timeout)
    print("MokManager detected:", " ".join(text.decode(errors="replace").split())[-200:], flush=True)
    s.key(b" ", 3, "any key")
    # Main menu: Continue boot / Enroll MOK / Enroll key from disk / Enroll hash from disk
    s.key(DOWN, 1, "down")
    t = s.key(ENTER, 3, "select Enroll MOK")
    # [Enroll MOK]: View key 0 / Continue
    s.key(DOWN, 1, "down")
    t = s.key(ENTER, 3, "select Continue")
    # [Enroll the key(s)?]: No / Yes
    s.key(DOWN, 1, "down")
    t = s.key(ENTER, 3, "select Yes")
    if "assword" not in t:
        s.pump(3)
        t = ANSI.sub(b"", s.screen).decode(errors="replace")
    if "assword" not in t:
        print("no password prompt seen; aborting", flush=True)
        return 1
    for ch in a.password:
        s.s.sendall(ch.encode())
        time.sleep(0.15)
    t = s.key(ENTER, 4, "password entered")
    if re.search(r"[Ii]nvalid|[Ff]ailed|[Ee]rror", t):
        print("MokManager reported an error after the password", flush=True)
        return 1
    # [Perform MOK management]: Reboot (first entry)
    t = s.key(ENTER, 3, "select Reboot")
    print("enrollment confirmed; VM rebooting", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
