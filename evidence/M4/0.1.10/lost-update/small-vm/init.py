#!/usr/bin/python3 -I
import ctypes, errno, fcntl, os, random, signal, struct, sys, time
libc = ctypes.CDLL(None, use_errno=True)
for kind, where in (("proc", "/proc"), ("sysfs", "/sys"), ("devtmpfs", "/dev"), ("tmpfs", "/tmp"), ("cgroup2", "/sys/fs/cgroup")):
    os.makedirs(where, exist_ok=True); libc.mount(b"none", where.encode(), kind.encode(), 0, None)
words = dict(w.split("=", 1) for w in open("/proc/cmdline").read().split() if "=" in w)
random.seed(int(words["seed"])); end = time.monotonic() + int(words["stress"])
os.makedirs("/m")
opts = b"compress=zstd:1,ssd,discard=async"
if libc.mount(b"/dev/vda", b"/m", b"btrfs", 0x400, opts): print("mount", os.strerror(ctypes.get_errno()), flush=True)
print("kernel", os.uname().release, flush=True)
ENABLE = (1 << 30) | (128 << 16) | (ord("f") << 8) | 133
ARG = struct.pack("<IIIIQIIQ11Q", 1, 1, 4096, 0, 0, 0, 0, 0, *([0] * 11))
def make(n):
    for i in range(n):
        d = f"/m/objects/{random.randrange(64):02x}"; os.makedirs(d, exist_ok=True)
        size = random.choice((0, 100, 3000, 4096, 9000, 40000, 200000, 1500000)) if random.random() < .3 else random.randrange(20000)
        with open(f"{d}/{random.getrandbits(128):032x}.file", "wb") as f: f.write(os.urandom(min(size, 5000)) * (size // 5000 + 1) if size else b"")
def files(): return [os.path.join(d, f) for d, _, fs in os.walk("/m/objects") for f in fs]
def walk(order):
    signal.signal(signal.SIGTERM, signal.SIG_DFL); done = 0; top = os.open("/m", os.O_RDONLY)
    for p in order:
        fd = os.open(p, os.O_RDONLY)
        try: fcntl.ioctl(fd, ENABLE, ARG); done += 1
        except OSError as e:
            if e.errno not in (errno.EEXIST,): print("enable", p, e, flush=True)
        os.close(fd)
        if done % 40 == 39: libc.syncfs(top)
def writer():
    signal.signal(signal.SIGTERM, signal.SIG_DFL); fs = files()
    while True:
        d = f"/m/deploy/{random.getrandbits(32):08x}"; os.makedirs(d)
        for p in random.sample(fs, min(60, len(fs))):
            try: os.link(p, d + "/" + os.path.basename(p))
            except OSError: pass
        with open(d + "/new", "wb") as f: f.write(os.urandom(60000)); f.flush(); os.fsync(f.fileno())
def fork(fn, *a):
    pid = os.fork()
    if pid == 0:
        try: fn(*a)
        except Exception as e: print("child", fn.__name__, repr(e), flush=True)
        os._exit(0)
    return pid
rounds = kills = 0
while time.monotonic() < end:
    if rounds % 12 == 0:
        for base in ("/m/objects", "/m/deploy"):
            for d, ds, fs in os.walk(base, topdown=False):
                for f in fs: os.unlink(d + "/" + f)
                os.rmdir(d)
        make(1500); libc.sync()
    order = files(); random.shuffle(order)
    kids = [fork(walk, order), fork(writer)]
    time.sleep(random.uniform(.3, 6)); cg = random.random() < .5
    for k in kids: os.kill(k, signal.SIGTERM if cg else signal.SIGKILL)
    codes = [os.waitpid(k, 0)[1] for k in kids]; kills += codes[0] != 0
    libc.sync()
    how = "remount"
    if rounds % 3 == 0:
        if libc.umount(b"/m"): how = "umount failed " + os.strerror(ctypes.get_errno())
        elif libc.mount(b"/dev/vda", b"/m", b"btrfs", 0x400, opts): how = "mount failed " + os.strerror(ctypes.get_errno())
        else: how = "umount and mount"
    else:
        a = libc.mount(b"none", b"/m", None, 0x20 | 1 | 0x400, None); b = libc.mount(b"none", b"/m", None, 0x20 | 0x400, None); how = f"remount ro {a} rw {b}"
    rounds += 1
    print(f"round {rounds} at {time.monotonic():.0f} s, {kills} walks killed; {how}", flush=True)
print("THE END", rounds, flush=True); libc.sync(); libc.reboot(0x4321FEDC)
