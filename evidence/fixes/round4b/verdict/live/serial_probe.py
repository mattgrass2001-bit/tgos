#!/usr/bin/env python3
"""Round 4b verdict: on MY throwaway VM fix4b-vd, booted with container=x on the protected entry, answer the initrd's 'Press Enter
for system maintenance' prompt on the serial console (QEMU UNIX socket) with Enter - no password - and run read-only
commands that show whose shell it is and what PID 1 sees (adapted from evidence/fixes/round4/review/diff-verdict/live/
serial_probe.py). usage: serial_probe.py SOCK"""
import re
import socket
import sys
import time

ANSI = re.compile(rb"\x1b\[[0-9;?]*[A-Za-z]")
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
s.connect(sys.argv[1])
s.settimeout(0.5)
buf = b""


def pump(sec):
    global buf
    end = time.time() + sec
    while time.time() < end:
        try:
            d = s.recv(65536)
            if d:
                buf += d
        except socket.timeout:
            pass


s.sendall(b"\r")
pump(4)
for cmd in (b"echo MARK-BEGIN; id -u",
            b"grep -oE 'tgos.mode=[a-z]+|container=[a-z]+' /proc/cmdline",
            b"tr '\0' '\n' </proc/1/environ | grep container",
            b"cat /run/systemd/container",
            b"test -e /etc/initrd-release && echo initrd=yes",
            b"grep CapBnd /proc/self/status; echo MARK-END"):
    s.sendall(cmd + b"\r")
    pump(2)
text = ANSI.sub(b"", buf).decode("utf-8", "replace").replace("\r", "")
print(text[-2500:])
