"""A stand-in for the fs-verity walk on a btrfs loop filesystem, with and without the pacing (E-269). For a kernel without
fs-verity (the cloud container's): each object is read whole, as the kernel reads it to build the Merkle tree, and then gets a
3000-byte extended attribute, which btrfs keeps as a metadata item, as it keeps a Merkle tree block.

Two kinds of runs, each paced and not paced, in alternating order:
- quiet: nothing else runs. Peak and median of the system's Dirty (sampled every 0.2 s), the walk's time, and what the loop
  device wrote (/sys/block/loopN/stat), with the walk's last sync and an unmount;
- probe: three remounts, when a quarter, a half and three quarters of the objects are done (btrfs_reconfigure syncs the
  filesystem first, as bootc's remount of /sysroot did in E-231 step 11), each timed. Only three, because each remount is a
  sync of its own and would pace the walk that is meant to run unpaced (review M1).
Root only; makes and removes its own loop filesystem under WORKDIR.
Usage: python3 -I pace_standin.py PROGRAM WORKDIR OUT.json [OBJECTS] [ROUNDS]"""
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
ROUNDS = int(sys.argv[5]) if len(sys.argv) > 5 else 3
loader = importlib.machinery.SourceFileLoader("tgos_verity_migrate", str(prog))
spec = importlib.util.spec_from_loader("tgos_verity_migrate", loader)
m = importlib.util.module_from_spec(spec)
loader.exec_module(m)
ATTR = os.urandom(3000)


def sh(*argv) -> str:
    return subprocess.run(argv, check=True, capture_output=True, text=True).stdout


class NoPace:
    def __init__(self, fd):
        self.syncs, self.waited, self.off = {"own": 0, "dirty": 0, "end": 0}, 0.0, None

    def tick(self):
        pass

    def finish(self):
        pass


def written_bytes(dev: str) -> int:
    return int(Path(f"/sys/block/{dev}/stat").read_text().split()[6]) * 512


def one(paced: bool, probe: bool) -> dict:
    img, mnt = work / "standin.img", work / "mnt"
    img.unlink(missing_ok=True)
    sh("truncate", "-s", "8G", str(img))
    sh("mkfs.btrfs", "-q", "-f", str(img))
    mnt.mkdir(exist_ok=True)
    sh("mount", "-o", "loop", str(img), str(mnt))
    dev = Path(sh("findmnt", "-no", "SOURCE", str(mnt)).strip()).name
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
        except OSError:
            pass
        stop, remounts, dirty, done = threading.Event(), [], [], [0]
        marks = {N // 4, N // 2, 3 * N // 4} if probe else set()

        def remount():
            t = time.monotonic()
            subprocess.run(["mount", "-o", "remount,rw", str(mnt)], capture_output=True)
            remounts.append(round(time.monotonic() - t, 3))

        def stand_in(dir_fd, name):
            fd = os.open(name, os.O_RDONLY, dir_fd=dir_fd)
            try:
                while os.read(fd, 1 << 20):
                    pass
                os.setxattr(fd, "user.tgos-merkle-stand-in", ATTR)
            finally:
                os.close(fd)
            done[0] += 1
            if done[0] in marks:
                threading.Thread(target=remount).start()
            return "enabled"

        def sampler():
            while not stop.wait(0.2):
                dirty.append(m.system_dirty() or 0)
        s = threading.Thread(target=sampler)
        s.start()
        w0, t0 = written_bytes(dev), time.monotonic()
        counts = m.enable_objects(mnt / "repo", stand_in, m.Pacer if paced else NoPace)
        walk = time.monotonic() - t0
        while len(remounts) < len(marks):
            time.sleep(0.05)
        stop.set()
        s.join()
    finally:
        sh("umount", str(mnt))
    wrote = written_bytes(dev) - w0 if not probe else None
    img.unlink()
    return {"paced": paced, "probe": probe, "objects": N, "bytes": total, "walk_s": round(walk, 1),
            "enabled": counts["enabled"], "syncs": counts["syncs"], "sync_s": counts["sync_s"],
            "dirty_max_mib": max(dirty, default=0) >> 20, "dirty_median_mib": int(statistics.median(dirty)) >> 20 if dirty else 0,
            "device_wrote_mib_with_unmount": None if wrote is None else wrote >> 20, "remounts_s": remounts}


results = []
for r in range(ROUNDS):
    for probe in (False, True):
        for paced in ((False, True) if r % 2 == 0 else (True, False)):
            res = one(paced, probe)
            print(json.dumps(res), flush=True)
            results.append(res)
out.write_text(json.dumps({"kernel": os.uname().release, "pace_bytes": m.PACE_BYTES, "pace_dirty": m.PACE_DIRTY,
                           "pace_every": m.PACE_EVERY, "runs": results}, indent=1) + "\n")
