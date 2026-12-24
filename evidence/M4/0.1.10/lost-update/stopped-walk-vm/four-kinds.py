#!/usr/bin/python3 -I
"""The only program of a small VM: the walk of tgos-verity-migrate over a btrfs whose metadata has little room, stopped with SIGTERM as systemd does it (KI-284)."""
import ctypes, errno, importlib.machinery, importlib.util, os, random, signal, sys, time
from pathlib import Path
libc = ctypes.CDLL(None, use_errno=True)
for kind, where in (("proc", "/proc"), ("sysfs", "/sys"), ("devtmpfs", "/dev"), ("tmpfs", "/tmp")):
    os.makedirs(where, exist_ok=True); libc.mount(b"none", where.encode(), kind.encode(), 0, None)
words = dict(w.split("=", 1) for w in open("/proc/cmdline").read().split() if "=" in w)
random.seed(int(words["seed"])); end = time.monotonic() + int(words["stress"])
loader = importlib.machinery.SourceFileLoader("migrate", "/tgos-kernel-guards"); sys.dont_write_bytecode = True
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("migrate", loader)); loader.exec_module(m)
os.makedirs("/m")
def mount():
    if libc.mount(b"/dev/vda", b"/m", b"btrfs", 0x400, b"compress=zstd:1,ssd,discard=async"): print("mount", os.strerror(ctypes.get_errno()), flush=True)
mount(); print("kernel", os.uname().release, "the program", "listens" if hasattr(m, "listen") else "dies at a signal", flush=True)
repo = Path("/m/ostree/repo")
def make(n):
    for _ in range(n):
        d = repo / f"objects/{random.randrange(256):02x}"; d.mkdir(parents=True, exist_ok=True)
        size = random.choice((3000, 40000, 200000, 1500000, 6000000)) if random.random() < .3 else random.randrange(20000)
        (d / f"{random.getrandbits(248):062x}.file").write_bytes(os.urandom(4096) * (size // 4096 + 1))
def fill():
    """Every block group is given out, so that metadata cannot get more room, and most of the data is free again."""
    names, block = [], os.urandom(1 << 20)
    try:
        while True:
            names.append(f"/m/fill-{len(names)}")
            with open(names[-1], "wb", 0) as f:
                for _ in range(32): f.write(block)
            os.sync()
    except OSError as e: print("full:", e.strerror, "after", len(names), "files", flush=True)
    for n in names[::3] + names[1::3]:
        try: os.unlink(n)
        except OSError as e: print("unlink", e.strerror, flush=True)
        libc.sync()
    s = os.statvfs("/m"); print("free", s.f_bavail * s.f_bsize >> 20, "MiB", flush=True)

import mmap, threading
flag = mmap.mmap(-1, 4096)
real = m.fcntl.ioctl
class F:
    def __getattr__(self, n): return getattr(__import__("fcntl"), n)
    def ioctl(self, *a):
        flag[0] = 1
        try: return real(*a)
        finally: flag[0] = 0
m.fcntl = F()
def walk():
    m.listen(); m.PACE_REST = 0
    counts = m.enable_objects(repo)
    os._exit(1 if counts["stop"] else 0)
def pull():
    """As ostree does while it loads an update: write a file, fs-verity on, give it its name; in one thread of a program that hears no signal."""
    def work():
        d = Path("/m/pull"); d.mkdir(exist_ok=True); fd = os.open(d, os.O_RDONLY); n = 0
        while True:
            size = random.choice((3000, 40000, 200000, 1500000, 6000000)) if random.random() < .3 else random.randrange(20000)
            try:
                (d / "tmp").write_bytes(os.urandom(4096) * (size // 4096 + 1))
                said = m.enable_verity(fd, "tmp"); n += 1
                if said != "enabled": print("pull:", said, flush=True); os._exit(3)
                os.rename(d / "tmp", d / f"{n}")
                if n > 250: os._exit(0)
            except OSError as e: print("pull", e.strerror, flush=True); os._exit(3)
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    threading.Thread(target=work).start()
    while True: time.sleep(1)
def writer():
    """Another program that makes and removes many small files, which is work for the metadata."""
    n = 0
    while True:
        d = f"/m/w/{os.getpid()}-{n}"; os.makedirs(d); n += 1
        for i in range(200):
            try:
                with open(f"{d}/{i}", "wb") as f: f.write(os.urandom(1500))
            except OSError as e:
                if e.errno != errno.ENOSPC: raise
        for i in range(200):
            try: os.unlink(f"{d}/{i}")
            except OSError: pass
def fork(fn):
    pid = os.fork()
    if pid == 0:
        try: fn()
        except Exception as e: print("child", fn.__name__, repr(e), flush=True)
        os._exit(0)
    return pid
def readonly():
    try:
        with open("/m/test", "w") as f: f.write("x")
        return False
    except OSError as e: return e.errno == errno.EROFS
def empty():
    for base in ("/m/ostree", "/m/w"):
        for d, ds, fs in os.walk(base, topdown=False):
            for f in fs: os.unlink(d + "/" + f)
            os.rmdir(d)

def states(pid):
    try: return [open(f"/proc/{pid}/task/{x}/stat").read().rsplit(")", 1)[1].split()[0] for x in os.listdir(f"/proc/{pid}/task")]
    except OSError: return []
KINDS = ("walk SIGTERM", "walk SIGKILL", "pull SIGTERM", "pull SIGSTOP first")
seen = {k: [0, 0, 0, 0, 0.0] for k in KINDS}                # rounds, alive at the signal, inside the ioctl, read-only after, longest wait
def report(head):
    print(head, "; ".join(f"{k}: {r} rounds, {a} running, {i} inside the ioctl, READ-ONLY {b}, longest wait {w:.1f} s" for k, (r, a, i, b, w) in seen.items()), flush=True)
make(400); fill(); rounds = walks = 0
while time.monotonic() < end:
    kind = KINDS[rounds % 4]; s = seen[kind]
    if kind.startswith("walk"):
        if walks % 2 == 0 and walks: empty(); libc.sync(); make(400); libc.sync()
        walks += 1
    p = fork(walk if kind.startswith("walk") else pull); others = [fork(writer) for _ in range(3)]
    time.sleep(random.uniform(.5, 3)); s[0] += 1
    alive = os.waitpid(p, os.WNOHANG)[0] == 0; inside = flag[0] if alive else 0; began = time.monotonic()
    if alive:
        s[1] += 1; s[2] += inside
        if kind == "walk SIGKILL": os.kill(p, signal.SIGKILL)
        elif kind == "pull SIGSTOP first":
            os.kill(p, signal.SIGSTOP)
            while time.monotonic() < began + 30 and any(x not in "TZ" for x in states(p)): time.sleep(0.01)
            os.kill(p, signal.SIGTERM); os.kill(p, signal.SIGCONT)
        else: os.kill(p, signal.SIGTERM)
        os.waitpid(p, 0)
    s[4] = max(s[4], time.monotonic() - began); flag[0] = 0
    for k in others: os.kill(k, signal.SIGKILL)
    for k in others: os.waitpid(k, 0)
    rounds += 1
    if readonly():
        s[3] += 1; print(f"round {rounds} ({kind}): THE FILE SYSTEM IS READ-ONLY", flush=True)
        libc.umount(b"/m"); mount()
    if kind.startswith("pull"):
        for d, ds, fs in os.walk("/m/pull", topdown=False):
            for f in fs: os.unlink(d + "/" + f)
        libc.sync()
    if rounds % 8 == 0: report(f"round {rounds} at {time.monotonic():.0f} s:")
report(f"THE END {rounds} rounds:")
libc.sync(); libc.reboot(0x4321FEDC)
