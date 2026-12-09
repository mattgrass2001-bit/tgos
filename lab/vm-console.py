#!/usr/bin/env python3
"""Drive a lab VM's serial console (QEMU UNIX socket) like a tiny expect: log in and run commands.

usage: vm-console.py VM [--user tgos] [--password-file FILE] [--timeout SECS] -- COMMAND [COMMAND ...]

Logs in on the serial console (sends Enter until a "login:" prompt appears), types the user and the LAB console
password (read from --password-file, default /srv/tgos-lab/images/tgos/lab-console-password; it is never printed),
runs each COMMAND in the shell, prints everything the console returns, and logs out. Lab VMs only: the console
password is a generated lab credential for disposable test VMs.
"""
import argparse
import re
import socket
import sys
import time

ANSI = re.compile(rb"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07")


class Console:
    def __init__(self, path: str, timeout: float):
        self.s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.s.connect(path)
        self.s.settimeout(0.5)
        self.buf = b""
        self.timeout = timeout

    def read(self) -> bytes:
        try:
            data = self.s.recv(65536)
        except socket.timeout:
            return b""
        self.buf += data
        return data

    def expect(self, patterns: list[bytes], timeout: float | None = None, poke: bytes | None = None) -> int:
        end = time.time() + (timeout or self.timeout)
        last_poke = 0.0
        while time.time() < end:
            clean = ANSI.sub(b"", self.buf)
            for i, p in enumerate(patterns):
                if re.search(p, clean):
                    self.last, self.buf = clean, b""
                    return i
            if poke is not None and time.time() - last_poke > 3:
                self.s.sendall(poke)
                last_poke = time.time()
            self.read()
        raise TimeoutError(f"none of {patterns!r} within {timeout or self.timeout}s; tail: {ANSI.sub(b'', self.buf)[-300:]!r}")

    def send(self, text: str) -> None:
        self.s.sendall(text.encode())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("vm")
    ap.add_argument("--user", default="tgos")
    ap.add_argument("--password-file", default="/srv/tgos-lab/images/tgos/lab-console-password")
    ap.add_argument("--timeout", type=float, default=120)
    ap.add_argument("commands", nargs="+")
    a = ap.parse_args()
    password = open(a.password_file).read().strip()
    c = Console(f"/srv/tgos-lab/vms/{a.vm}/run/serial.sock", a.timeout)
    c.expect([rb"login: *$", rb"\$ *$"], poke=b"\r")
    c.send(a.user + "\r")
    c.expect([rb"[Pp]assword: *$"], timeout=30)
    c.send(password + "\r")
    c.expect([rb"\$ *$"], timeout=60)
    c.send("export PS1='__TGOS_PROMPT__ '; stty -echo\r")
    c.expect([rb"__TGOS_PROMPT__ *$"], timeout=30)
    for cmd in a.commands:
        c.send(cmd + "; echo __RC__=$?\r")
        c.expect([rb"__RC__=\d+"], timeout=a.timeout)
        out = c.last.decode(errors="replace")
        c.expect([rb"__TGOS_PROMPT__ *$"], timeout=30)
        print(f"$ {cmd}\n{out.strip()}")
    c.send("exit\r")
    return 0


if __name__ == "__main__":
    sys.exit(main())
