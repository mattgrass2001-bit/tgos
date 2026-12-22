#!/usr/bin/env python3
"""With the date floor unset, lab/image-build.sh asks podman and skopeo exactly what it asked before (E-176). Both scripts run with stand-ins for
podman and skopeo, the old one from a git commit (default origin/dev), the new one from the working tree; every call they make is written down
and compared, with the names of temporary folders taken out. Usage, from the repository's root:
python3 evidence/fixes/take-back-date/same-command.py [COMMIT] > evidence/fixes/take-back-date/same-command.txt"""
import io
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
PARTS = ("lab", "image", "src/tgos", "data", "packaging")
STAND_IN = r"""#!/usr/bin/env bash
echo "${0##*/} $*" >>"$ASKED"
case "${0##*/} $*" in
  skopeo*) exit 0 ;;
  *"{{len .RepoTags}}"*) echo 0 ;;
  *image.version*) echo 45.20261207 ;;
  *image.created*) echo 2026-12-07T04:43:55Z ;;
  *image.revision*) echo 0123 ;;
  "podman build"*) exit 3 ;;
esac
"""


def run(tree: Path, tmp: Path) -> str:
    (tmp / "bin").mkdir(parents=True)
    for name in ("podman", "skopeo"):
        (tmp / "bin" / name).write_text(STAND_IN)
        (tmp / "bin" / name).chmod(0o755)
    env = os.environ | {"PATH": f"{tmp}/bin:{os.environ['PATH']}", "ASKED": str(tmp / "log"), "LAB_ROOT": str(tmp / "root")}
    subprocess.run(["bash", str(tree / "lab/image-build.sh"), "--evidence", str(tmp / "ev"), "--build-id", "release"], env=env, capture_output=True, text=True)
    text = re.sub(re.escape(str(tmp)) + r"|" + re.escape(str(tree)), "<tmp>", (tmp / "log").read_text())
    return re.sub(r"/tmp/tmp\.\w+", "<mktemp -d>", text)                # checked_base's own folder for the rule


def main() -> int:
    commit = sys.argv[1] if len(sys.argv) > 1 else "origin/dev"
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        old, new = t / "old", t / "new"
        data = subprocess.run(["git", "-C", str(REPO), "archive", commit, *PARTS], capture_output=True, check=True).stdout
        tarfile.open(fileobj=io.BytesIO(data)).extractall(old, filter="data")
        for part in PARTS:
            if (REPO / part).is_dir():
                shutil.copytree(REPO / part, new / part, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        floor = re.search(r'^IMAGE_DATE_FLOOR="(.*)"$', (new / "lab/bases.sh").read_text(), re.M)
        print(f"old: lab/image-build.sh of {commit} ({subprocess.run(['git', '-C', str(REPO), 'rev-parse', '--short', commit], capture_output=True, text=True).stdout.strip()})")
        print(f"new: the working tree; IMAGE_DATE_FLOOR in lab/bases.sh: {floor[1]!r}" if floor else "new: the working tree; lab/bases.sh has no IMAGE_DATE_FLOOR")
        a, b = run(old, t / "a"), run(new, t / "b")
        print("\n## the calls of the old script\n" + a)
        if a == b:
            print("## the new script made the same calls, word for word")
            return 0
        print("## the new script made OTHER calls\n" + b)
        return 1


if __name__ == "__main__":
    sys.exit(main())
