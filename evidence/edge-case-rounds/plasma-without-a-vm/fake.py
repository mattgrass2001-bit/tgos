# a small Wayland client that presses the left button at X Y, or keys, through org_kde_kwin_fake_input
import os, socket, struct, sys, time
def conn():
    s = socket.socket(socket.AF_UNIX); s.connect(os.environ["XDG_RUNTIME_DIR"] + "/" + os.environ.get("WAYLAND_DISPLAY", "wl-lab")); return s
def msg(obj, op, body=b""): return struct.pack("<IHH", obj, op, 8 + len(body)) + body
def st(x): b = x.encode() + b"\0"; return struct.pack("<I", len(b)) + b + b"\0" * (-len(b) % 4)
class Fake:
    def __init__(s):
        s.s = conn(); s.s.sendall(msg(1, 1, struct.pack("<I", 2)) + msg(1, 0, struct.pack("<I", 3)))
        buf = b""; s.glob = {}
        while True:
            buf += s.s.recv(65536); done = False
            while len(buf) >= 8:
                o, op, n = struct.unpack("<IHH", buf[:8])
                if len(buf) < n: break
                b = buf[8:n]; buf = buf[n:]
                if o == 2 and op == 0:
                    name, l = struct.unpack("<II", b[:8]); i = b[8:8 + l - 1].decode(); v = struct.unpack("<I", b[-4:])[0]; s.glob[i] = (name, v)
                if o == 3: done = True
                if o == 1 and op == 0: print("wayland error", b)
            if done: break
        if "org_kde_kwin_fake_input" not in s.glob: print("no fake input"); sys.exit(1)
        n, v = s.glob["org_kde_kwin_fake_input"]
        s.s.sendall(msg(2, 0, struct.pack("<I", n) + st("org_kde_kwin_fake_input") + struct.pack("<II", min(v, 4), 4)))
        s.s.sendall(msg(4, 0, st("t") + st("t")))
    def move(s, x, y): s.s.sendall(msg(4, 9, struct.pack("<ii", int(x * 256), int(y * 256))))   # pointer_motion_absolute
    def button(s, down): s.s.sendall(msg(4, 2, struct.pack("<II", 0x110, down)))
    def key(s, k, down): s.s.sendall(msg(4, 10, struct.pack("<II", k, down)))
    def click(s, x, y): s.move(x, y); time.sleep(.2); s.button(1); time.sleep(.03); s.button(0)       # sooner, the first press of a session is lost: there was no pointer before
if __name__ == "__main__":
    f = Fake(); a = sys.argv[1:]
    while a:
        if a[0] == "sleep": time.sleep(float(a[1])); a = a[2:]
        elif a[0] == "wait":
            while not os.path.exists(a[1]): time.sleep(.02)
            a = a[2:]
        elif a[0] == "move": f.move(float(a[1]), float(a[2])); a = a[3:]
        elif a[0] == "key": f.key(int(a[1]), 1); time.sleep(.02); f.key(int(a[1]), 0); a = a[2:]
        else: f.click(float(a[0]), float(a[1])); a = a[2:]
    time.sleep(.2)
