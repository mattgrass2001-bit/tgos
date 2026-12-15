#!/usr/bin/env python3
"""serial-cmd.py SOCKET TIMEOUT CMD... : wait until a shell prompt appears on a lab VM's serial console, run each command, print what came back
(ANSI stripped). Used when a boot stops in a shell before SSH (init=/bin/sh, rd.break). Exit 1 when no prompt came."""
import re, socket, sys, time
ANSI = re.compile(rb"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07")
s = socket.socket(socket.AF_UNIX); s.connect(sys.argv[1]); s.settimeout(0.3)
def pump(sec):
    buf, end = b"", time.time() + sec
    while time.time() < end:
        try:
            d = s.recv(65536)
            if not d: break
            buf += d
        except socket.timeout:
            pass
    return ANSI.sub(b"", buf).replace(b"\r", b"").decode(errors="replace")
t0, seen = time.time(), ""
while time.time() - t0 < float(sys.argv[2]):
    s.sendall(b"\r"); seen += pump(3)
    if re.search(r"(#|\$) ?$", seen.rstrip("\n").splitlines()[-1] if seen.strip() else ""):
        break
else:
    print(seen[-3000:]); print("NO PROMPT"); sys.exit(1)
print(seen[-1500:])
for c in sys.argv[3:]:
    s.sendall(c.encode() + b"\r"); print(f">>> {c}"); print(pump(4))
