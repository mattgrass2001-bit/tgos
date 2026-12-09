#!/usr/bin/env python3
"""diff-verdict: answer the initrd's 'Press Enter for system maintenance' prompt on fix4-dv2's serial console (QEMU UNIX
socket) WITHOUT any password, and run harmless read-only commands to show whose shell it is. usage: serial_probe.py SOCK"""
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
cmd = (b"echo MARK-BEGIN; id; echo \"pid1=$(tr '\0' ' ' </proc/1/cmdline)\"; grep -o -- '--unit x' /proc/cmdline; "
       b"echo \"initrd=$(test -e /etc/initrd-release && echo yes)\"; "
       b"grep CapBnd /proc/self/status; cat /sys/kernel/security/lockdown; echo MARK-END\r")
s.sendall(cmd)
pump(6)
text = ANSI.sub(b"", buf).decode("utf-8", "replace").replace("\r", "")
print(text[-2500:])
