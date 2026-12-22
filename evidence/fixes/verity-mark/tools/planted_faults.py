"""Planted faults for D-214 (tgos-verity-migrate's mark, tgos-pin-config's rule): each one is put into a copy of the checkout, and the tests
have to notice it. Run: python3 evidence/fixes/verity-mark/tools/planted_faults.py (needs pytest; about a minute)."""
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

R = Path(__file__).resolve().parents[4]
P = 'image/files/usr/libexec/tgos/tgos-verity-migrate'
C = 'image/files/usr/lib/dracut/modules.d/99tgos-pin/tgos-pin-config.sh'
FAULTS = [
    (P, 'marks what is there after the walk', '            mark(root, there, state)', '            mark(root, images(root), state)'),
    (P, 'marks after a stopped walk', '        if whole:\n            mark', '        if True:\n            mark'),
    (P, 'a left file is no matter', 'whole = counts["stop"] is None and counts["left"] == 0', 'whole = counts["stop"] is None'),
    (P, 'a stop is no matter', 'whole = counts["stop"] is None and counts["left"] == 0', 'whole = counts["left"] == 0'),
    (P, 'marks an image without fs-verity', ' and state(cfs) == "enabled":\n                    os.fchmod', ':\n                    os.fchmod'),
    (P, 'one round only', 'ROUNDS = 5', 'ROUNDS = 1'),
    (P, 'short cut without the mark', ' and not unmarked(root, state):\n        print("tgos-verity-migrate: the files of every', ':\n        print("tgos-verity-migrate: the files of every'),
    (P, 'no sync before the mark', '        if err := syncfs(top):', '        if err := 0:'),
    (P, 'no sync after the mark', '                os.close(fd)\n        syncfs(top)', '                os.close(fd)'),
    (P, 'follows a linked image', 'os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK)\n            except OSError:                    # the', 'os.O_RDONLY | os.O_CLOEXEC | os.O_NONBLOCK)\n            except OSError:                    # the'),
    (P, 'any directory name', 'if DEPLOYMENT.fullmatch(cfs.parent.name):', 'if True:'),
    (P, 'inode not compared', '_this_file(st) == which and ', ''),
    (P, 'only the number of the inode', '    return st.st_ino, st.st_mtime_ns', '    return st.st_ino, 0'),
    (P, 'post-copy not for a missing image', ' or any(state(p) == "missing" for p in images(root))', ''),
    (P, 'ETXTBSY is skipped', 'LEFT = (errno.ETXTBSY, errno.EFBIG)', 'LEFT = ()'),
    (C, 'old rule', 'if ! [ -k "$cfs" ]; then', 'if false; then'),
    (C, 'wrong bit', '[ -k "$cfs" ]', '[ -g "$cfs" ]'),
]

TESTS = ["tests/test_verity_migrate.py", "tests/test_pin_initrd_scripts.py"]


def one(top: str, k: int | None) -> str:
    d = Path(top) / str(k)
    for x in ("image", "tests", "src", "data", "lab", "packaging", "tools"):
        shutil.copytree(R / x, d / x, symlinks=True)
    name = "no fault"
    if k is not None:
        file, name, old, new = FAULTS[k]
        text = (d / file).read_text()
        assert text.count(old) == 1, (name, text.count(old))
        (d / file).write_text(text.replace(old, new))
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *TESTS], cwd=d, env=dict(os.environ, PYTHONPATH="src"),
                       capture_output=True, text=True)
    shutil.rmtree(d)
    return f"{'noticed' if r.returncode else 'passed '}  {name}: {r.stdout.strip().splitlines()[-1].rpartition(' in ')[0]}"


with tempfile.TemporaryDirectory() as top, ThreadPoolExecutor(3) as pool:
    print(one(top, None), flush=True)
    for line in pool.map(lambda k: one(top, k), range(len(FAULTS))):
        print(line, flush=True)
