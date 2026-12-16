#!/usr/bin/env python3
"""sx.py SOCK OP [OP ...]: a tiny expect for a lab VM's serial console (QEMU's UNIX socket). Ops, in order:
  wait:REGEX:SECS   read until REGEX (Python, bytes, on the text with escape sequences removed) appears in what came since the last
                    mark; exit 3 with the tail if it does not within SECS
  send:TEXT         send TEXT (\\r, \\n and \\x.. escapes are read)
  sleep:SECS        read for SECS seconds
  mark              forget what came so far (the next wait looks only at new text)
Everything read is printed at the end (escape sequences removed). Lab VMs only."""
import re, socket, sys, time
ANSI = re.compile(rb"\x1b\][^\x1b\x07]*(?:\x07|\x1b\\)|\x1bP[^\x1b]*\x1b\\|\x1b[\[\(][0-9;?=]*[A-Za-z]")
s = socket.socket(socket.AF_UNIX); s.connect(sys.argv[1]); s.settimeout(0.3)
seen, buf, code = b"", b"", 0
def pump():
    global seen, buf
    try:
        d = s.recv(65536)
    except socket.timeout:
        return
    seen += d; buf += d
try:
    for op in sys.argv[2:]:
        kind, _, arg = op.partition(":")
        if kind == "wait":
            pat, _, secs = arg.rpartition(":")
            end = time.time() + float(secs)
            while not re.search(pat.encode(), ANSI.sub(b"", buf)):
                if time.time() > end:
                    print(f"\n!! sx.py: no {pat!r} within {secs} s", flush=True); code = 3; raise StopIteration
                pump()
            print(f"\n## sx.py: seen {pat!r}", flush=True)
        elif kind == "send":
            s.sendall(arg.encode().decode("unicode_escape").encode("latin-1"))
        elif kind == "sleep":
            end = time.time() + float(arg)
            while time.time() < end: pump()
        elif kind == "mark":
            buf = b""
except StopIteration:
    pass
for _ in range(5): pump()
sys.stdout.write(ANSI.sub(b"", seen).decode(errors="replace").replace("\r", ""))
sys.exit(code)
