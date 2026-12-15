"""Show the uid that /proc/net/tcp prints for the server end of a loopback connection, by state.

A listener of uid 65534 (nobody) accepts a connection and closes first. Run as root. Linux only.
"""
import os
import socket
import sys
import time

STATES = {"01": "ESTABLISHED", "03": "SYN_RECV", "05": "FIN_WAIT2", "06": "TIME_WAIT", "0A": "LISTEN"}
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 55555


def rows(port):
    out = []
    with open("/proc/net/tcp") as f:
        next(f)
        for line in f:
            p = line.split()
            lport = int(p[1].split(":")[1], 16)
            if lport == port:
                out.append((STATES.get(p[3], p[3]), p[3], int(p[2].split(":")[1], 16), int(p[7])))
    return sorted(out)


def show(label):
    for name, code, rport, uid in rows(PORT):
        print(f"{label}: local port {PORT}, remote port {rport}, state {code} ({name}), uid {uid}")


r, w = os.pipe()
pid = os.fork()
if pid == 0:
    os.close(r)
    os.setgid(65534)
    os.setuid(65534)
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", PORT))
    srv.listen(1)
    os.write(w, b"x")
    conn, _ = srv.accept()
    time.sleep(0.5)
    conn.close()  # the server end closes first
    time.sleep(3)
    os._exit(0)
os.close(w)
os.read(r, 1)
c = socket.create_connection(("127.0.0.1", PORT))
time.sleep(0.2)
print(f"running as uid {os.geteuid()}; the listener runs as uid 65534")
show("connected")
time.sleep(0.6)
show("server closed, client open")
c.close()
time.sleep(0.2)
show("both closed")
os.waitpid(pid, 0)
