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
def walk():
    if hasattr(m, "listen"): m.listen()
    m.PACE_REST = 0
    counts = m.enable_objects(repo)
    os._exit(1 if counts["stop"] else 0)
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
make(400); fill(); rounds = stopped = broken = 0; longest = 0.0
while time.monotonic() < end:
    if rounds % 4 == 0 and rounds: empty(); libc.sync(); make(400); libc.sync()
    w = fork(walk); others = [fork(writer) for _ in range(3)]
    time.sleep(random.uniform(.5, 6)); began = time.monotonic(); os.kill(w, signal.SIGTERM)
    code = os.waitpid(w, 0)[1]; longest = max(longest, time.monotonic() - began); stopped += code != 0
    for k in others: os.kill(k, signal.SIGKILL)
    for k in others: os.waitpid(k, 0)
    rounds += 1
    if readonly():
        broken += 1; print(f"round {rounds}: THE FILE SYSTEM IS READ-ONLY", flush=True)
        libc.umount(b"/m"); mount()
    if rounds % 5 == 0: print(f"round {rounds} at {time.monotonic():.0f} s: {stopped} walks stopped, read-only after {broken}, longest wait for a walk {longest:.1f} s", flush=True)
print(f"THE END {rounds} rounds, {stopped} walks stopped before their end; the file system was read-only after {broken}; the longest wait for a walk {longest:.1f} s", flush=True)
libc.sync(); libc.reboot(0x4321FEDC)
