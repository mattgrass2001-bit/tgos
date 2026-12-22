"""A stand-in for the fs-verity walk on a btrfs loop filesystem, with and without the pacing (E-269). For a kernel without
fs-verity (the cloud container's): each object is read whole, as the kernel reads it to build the Merkle tree, and then gets a
3000-byte extended attribute, which btrfs keeps as a metadata item like a Merkle tree block. A second thread remounts the
filesystem once a second (btrfs_reconfigure syncs the filesystem first, as bootc's remount of /sysroot did in E-231 step 11)
and times it; a third samples the system's Dirty. Root only; makes and removes its own loop filesystem under WORKDIR.
Usage: python3 -I pace_standin.py PROGRAM WORKDIR OUT.json [OBJECTS] [ROUNDS]"""
import ctypes
import importlib.machinery
import importlib.util
import json
import os
import random
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

prog, work, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
N = int(sys.argv[4]) if len(sys.argv) > 4 else 100_000
ROUNDS = int(sys.argv[5]) if len(sys.argv) > 5 else 2
loader = importlib.machinery.SourceFileLoader("tgos_verity_migrate", str(prog))
spec = importlib.util.spec_from_loader("tgos_verity_migrate", loader)
m = importlib.util.module_from_spec(spec)
loader.exec_module(m)
ATTR = os.urandom(3000)


def sh(*argv):
    subprocess.run(argv, check=True, capture_output=True)


class NoPace:
    def __init__(self, fd):
        self.syncs, self.waited, self.off = 0, 0.0, None

    def tick(self):
        pass


def stand_in(dir_fd, name):
    fd = os.open(name, os.O_RDONLY, dir_fd=dir_fd)
    try:
        while os.read(fd, 1 << 20):
            pass
        os.setxattr(fd, "user.tgos-merkle-stand-in", ATTR)
    finally:
        os.close(fd)
    return "enabled"


def one(paced: bool) -> dict:
    img, mnt = work / "standin.img", work / "mnt"
    img.unlink(missing_ok=True)
    sh("truncate", "-s", "8G", str(img))
    sh("mkfs.btrfs", "-q", "-f", str(img))
    mnt.mkdir(exist_ok=True)
    sh("mount", "-o", "loop", str(img), str(mnt))
    try:
        rnd = random.Random(268)
        objs = mnt / "repo" / "objects"
        total = 0
        for i in range(N):
            d = objs / f"{i % 256:02x}"
            if i < 256:
                d.mkdir(parents=True)
            size = min(int(rnd.lognormvariate(8.5, 1.3)), 4 << 20)
            (d / (f"{i:062x}" + ".file")).write_bytes(rnd.randbytes(size))
            total += size
        os.sync()
        try:
            Path("/proc/sys/vm/drop_caches").write_text("3\n")
            dropped = True
        except OSError:
            dropped = False
        stop, remounts, dirty = threading.Event(), [], []

        def prober():
            while not stop.wait(1.0):
                t = time.monotonic()
                subprocess.run(["mount", "-o", "remount,rw", str(mnt)], capture_output=True)
                remounts.append(time.monotonic() - t)

        def sampler():
            while not stop.wait(0.2):
                dirty.append(m.system_dirty() or 0)
        threads = [threading.Thread(target=prober), threading.Thread(target=sampler)]
        for t in threads:
            t.start()
        t0 = time.monotonic()
        counts = m.enable_objects(mnt / "repo", stand_in, m.Pacer if paced else NoPace)
        walk = time.monotonic() - t0
        stop.set()
        for t in threads:
            t.join()
        return {"paced": paced, "objects": N, "bytes": total, "caches_dropped": dropped, "walk_s": round(walk, 1),
                "enabled": counts["enabled"], "stop": counts["stop"], "syncs": counts["syncs"], "sync_s": counts["sync_s"],
                "dirty_max_mib": max(dirty, default=0) >> 20,
                "dirty_median_mib": int(statistics.median(dirty)) >> 20 if dirty else 0,
                "remounts": len(remounts), "remount_max_s": round(max(remounts, default=0), 2),
                "remount_median_s": round(statistics.median(remounts), 3) if remounts else 0,
                "remounts_over_1s": sum(r > 1 for r in remounts)}
    finally:
        sh("umount", str(mnt))
        img.unlink()


results = []
for r in range(ROUNDS):
    for paced in ((False, True) if r % 2 == 0 else (True, False)):
        res = one(paced)
        print(json.dumps(res), flush=True)
        results.append(res)
out.write_text(json.dumps({"kernel": os.uname().release, "pace_bytes": m.PACE_BYTES, "pace_dirty": m.PACE_DIRTY,
                           "pace_every": m.PACE_EVERY, "runs": results}, indent=1) + "\n")
