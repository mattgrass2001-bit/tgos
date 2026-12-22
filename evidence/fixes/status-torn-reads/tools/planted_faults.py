"""E-370: plant each fault in a copy of the repository and check that tests/test_pin_initrd_scripts.py fails.
Usage: PYTHONDONTWRITEBYTECODE=1 python3 -I planted_faults.py REPO"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(sys.argv[1]).resolve()
PIN = "image/files/usr/lib/dracut/modules.d/99tgos-pin/"
FAULTS = [
    ("the measurement reads status files line by line again", PIN + "tgos-measure-deployment.sh",
     '    { status=$(< "$1"); } 2> /dev/null || return 0\n    while read -r key value; do',
     '    [ -r "$1" ] || return 0\n    while read -r key value; do'),
    ("(with the above) its loop reads the file", PIN + "tgos-measure-deployment.sh",
     '    done <<< "$status"\n    [ "$seen" = 5 ]', '    done 2> /dev/null < "$1"\n    [ "$seen" = 5 ]'),
    ("the lock reads PID 1's status line by line again", PIN + "tgos-rawio-lock.sh",
     '    done <<< "$status"\n    return 1', '    done < "$1"\n    return 1'),
    ("the mount table is read line by line again", PIN + "tgos-measure-deployment.sh",
     'done <<< "$mountinfo"\n', "done < /proc/self/mountinfo\n"),
]
# The first two lines are one fault: planted together.
GROUPS = [("the measurement reads status files line by line again", FAULTS[0:2]), (FAULTS[2][0], FAULTS[2:3]),
          (FAULTS[3][0], FAULTS[3:4])]
caught = 0
for name, faults in GROUPS:
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "repo"
        shutil.copytree(REPO, copy, ignore=shutil.ignore_patterns(".git", "evidence"))
        for _, rel, old, new in faults:
            f = copy / rel
            text = f.read_text()
            assert text.count(old) == 1, (name, old)
            f.write_text(text.replace(old, new))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x",
                            "tests/test_pin_initrd_scripts.py"], cwd=copy, capture_output=True, text=True,
                           env={"PYTHONPATH": str(copy / "src"), "PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"},
                           timeout=600)
        failed = [ln for ln in r.stdout.splitlines() if ln.startswith("FAILED")]
        ok = r.returncode != 0
        caught += ok
        print(f"{'caught' if ok else 'MISSED'}: {name}: {failed[0] if failed else r.stdout.splitlines()[-1:]}")
print(f"{caught}/{len(GROUPS)} planted faults caught")
