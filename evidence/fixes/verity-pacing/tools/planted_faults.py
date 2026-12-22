"""Planted faults for E-269 (write-back pacing of the fs-verity walk): each must make the tests fail.
Run from the repository's root: PYTHONDONTWRITEBYTECODE=1 python3 evidence/fixes/verity-pacing/tools/planted_faults.py ."""
import signal
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
P = "image/files/usr/libexec/tgos/tgos-verity-migrate"
FAULTS = [
    ("the walk never paces", "                    pace.tick()\n", ""),
    ("its own bytes ignored", "        if mine is not None and self.base is not None and mine - self.base >= PACE_BYTES:", "        if False:"),
    ("the system's Dirty ignored", "        if dirty is not None and dirty >= PACE_DIRTY and", "        if False and"),
    ("no gap between syncs", "(self.last is None or now - self.last >= self.gap)", "True"),
    ("the gap does not grow after a slow sync", "        self.gap = max(PACE_GAP, 4 * (self.last - now))", "        self.gap = PACE_GAP"),
    ("the count not restarted after a sync", "        self.base = self.written()\n", ""),
    ("a failed sync keeps the pacing on", "            self.off = os.strerror(err)\n            return", "            return"),
    ("a look at every object", "        if self.off or self.objects % PACE_EVERY:", "        if self.off:"),
    ("syncs not counted", "        self.syncs[why] += 1\n", ""),
    ("syncs not told apart", "        self.syncs[why] += 1\n", "        self.syncs['own'] += 1\n"),
    ("the time not counted", "        self.waited += self.last - now\n", ""),
    ("no sync at the walk's end", "        pace.finish()\n", ""),
    ("a sync at the end after a failed one", "        if not self.off and self.objects:", "        if self.objects:"),
    ("a sync at the end of an empty walk", "        if not self.off and self.objects:", "        if not self.off:"),
    ("the walk's line not printed", '        print(f"tgos-verity-migrate: the walk synced its filesystem', '        0 and print(f"tgos-verity-migrate: the walk synced its filesystem'),
    ("the failed pacing not reported", '              + (f"; pacing turned off: syncfs failed', '              + (f"" and f"; pacing turned off: syncfs failed'),
    ("the pacing's end not reported", "        counts.update(syncs=dict(pace.syncs), sync_s=round(pace.waited, 1), pacing_off=pace.off)\n", ""),
    ("read_bytes taken for write_bytes", 'if line.startswith(b"write_bytes:"):', 'if line.startswith(b"read_bytes:"):'),
    ("Dirty taken as bytes", "return int(line.split()[1]) * 1024", "return int(line.split()[1])"),
    ("syncfs never fails", "    return 0 if libc.syncfs(fd) == 0 else (ctypes.get_errno() or errno.EIO)", "    libc.syncfs(fd)\n    return 0"),
    ("syncfs's error number lost", "(ctypes.get_errno() or errno.EIO)", "errno.EIO"),
    ("main's pacer not used", "        counts = enable_objects(root / REPO.lstrip(\"/\"), enable, pacer)",
     "        counts = enable_objects(root / REPO.lstrip(\"/\"), enable)"),
    ("no pacing by default", "        return _walk(repo, enable, counts, pacer or Pacer)",
     "        return _walk(repo, enable, counts, pacer or (lambda fd: type('N', (), {'tick': lambda s: None, 'finish': lambda s: None, 'syncs': {'own': 0, 'dirty': 0, 'end': 0}, 'waited': 0.0, 'off': None})()))"),
    ("a limit ten times higher", "PACE_BYTES = 64 << 20", "PACE_BYTES = 640 << 20"),
]
TESTS = ["tests/test_verity_migrate.py"]
signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))   # put the file back when stopped
caught = 0
for name, old, new in FAULTS:
    path = ROOT / P
    orig = path.read_text()
    assert orig.count(old) == 1, (name, orig.count(old))
    path.write_text(orig.replace(old, new))
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *TESTS], cwd=ROOT,
                           capture_output=True, text=True, timeout=180,
                           env={"PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin:/usr/local/bin"})
        failed = [ln for ln in r.stdout.splitlines() if ln.startswith("FAILED")]
    except subprocess.TimeoutExpired:
        r, failed = subprocess.CompletedProcess([], 1), ["FAILED (the tests did not end within 180 s)"]
    finally:
        path.write_text(orig)
    ok = r.returncode != 0 and failed
    caught += bool(ok)
    print(("CAUGHT: " if ok else "MISSED: ") + name + ("  " + failed[0][:150] if failed else ""))
print(f"{caught}/{len(FAULTS)} planted faults caught")
sys.exit(0 if caught == len(FAULTS) else 1)
