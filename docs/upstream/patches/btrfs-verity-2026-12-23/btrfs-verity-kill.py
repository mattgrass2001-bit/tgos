#!/usr/bin/python3 -I
"""btrfs-verity-kill.py FOLDER [SECONDS]: kill a program again and again while the kernel switches fs-verity on for a file, on a btrfs whose metadata has little room.

FOLDER is where a btrfs of about 1 GB is mounted that holds nothing else: the script fills it. For example, as root:

    truncate -s 1G img; mkfs.btrfs -m single -d single img; mount -o loop img /mnt; ./btrfs-verity-kill.py /mnt

It ends with 1 as soon as the file system is read-only, and with 0 after SECONDS (600)."""
import errno, fcntl, os, random, signal, struct, sys, time
FS_IOC_ENABLE_VERITY = 0x40806685                                               # struct fsverity_enable_arg: version 1, SHA-256, blocks of 4096 bytes, no salt, no signature
ENABLE = struct.pack("=IIIIQII96x", 1, 1, 4096, 0, 0, 0, 0)
top, seconds = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 600


def fill():
    """Give out all block groups, so that metadata cannot get another one, and then free most of the data again."""
    names, block = [], os.urandom(1 << 20)
    try:
        while True:
            names.append(f"{top}/fill-{len(names)}")
            with open(names[-1], "wb", 0) as f:
                for _ in range(32):
                    f.write(block)
            os.sync()
    except OSError as e:
        if e.errno != errno.ENOSPC:
            raise
    for name in names[::3] + names[1::3]:
        os.unlink(name)
        os.sync()


def enable():
    """What a program does that protects its files: write one, switch fs-verity on, give it its name."""
    names = [f"{top}/{x}" for x in os.listdir(top) if x.startswith("done-")]
    for name in names if len(names) > 60 else []:
        os.unlink(name)
    for n in range(10 ** 6):
        if os.path.exists(f"{top}/new"):                                        # from the one that was killed; with fs-verity it cannot be written again
            os.unlink(f"{top}/new")
        with open(f"{top}/new", "wb") as f:
            f.write(os.urandom(4096) * random.choice((1, 1, 1, 10, 50, 300)))
        fd = os.open(f"{top}/new", os.O_RDONLY)
        fcntl.ioctl(fd, FS_IOC_ENABLE_VERITY, ENABLE)
        os.close(fd)
        os.rename(f"{top}/new", f"{top}/done-{os.getpid()}-{n}")


def write():
    """Another program that makes and removes many small files, which is work for the metadata."""
    while True:
        folder = f"{top}/small-{os.getpid()}"
        os.makedirs(folder, exist_ok=True)
        for work in (lambda name: open(name, "wb").write(os.urandom(1500)), os.unlink):
            for i in range(200):
                try:
                    work(f"{folder}/{i}")
                except OSError as e:
                    if e.errno not in (errno.ENOSPC, errno.ENOENT):
                        raise


def start(work):
    pid = os.fork()
    if pid == 0:
        try:
            work()
        except OSError as e:
            if e.errno not in (errno.ENOSPC, errno.EROFS):
                print(work.__name__, e, flush=True)
        os._exit(0)
    return pid


fill()
end, kills = time.monotonic() + seconds, 0
while time.monotonic() < end:
    programs = [start(enable), start(write), start(write), start(write)]
    time.sleep(random.uniform(.3, 2))
    for pid in programs:
        os.kill(pid, signal.SIGKILL)
    for pid in programs:
        os.waitpid(pid, 0)
    kills += 1
    if kills % 50 == 0:
        print(kills, "kills", flush=True)
    try:
        open(f"{top}/test", "w").close()
    except OSError as e:
        if e.errno == errno.EROFS:
            print(f"read-only after {kills} kills", flush=True)
            sys.exit(1)
print(f"still writable after {kills} kills", flush=True)
