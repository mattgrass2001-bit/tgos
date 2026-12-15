#!/usr/bin/python3
"""A folder with the parts of a Bazzite image that the tests use (tests/test_base_checks.py: words_root), TGOS's files (image/files), its Python package and what the packaging
hooks install, as build.sh puts them in place before step 7b. usage: tgos-root.py REPO DEST"""
import shutil
import subprocess
import sys
from pathlib import Path

repo, dest = Path(sys.argv[1]), Path(sys.argv[2])
sys.path[:0] = [str(repo / "tests"), str(repo / "src")]
import test_base_checks as t  # noqa: E402

root = t.words_root(dest)
shutil.copytree(repo / "image/files", root, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
shutil.copytree(repo / "src/tgos", root / "usr/lib/tgos/src/tgos", ignore=shutil.ignore_patterns("__pycache__"))
for hook in sorted((repo / "packaging").glob("*/install.sh")):
    subprocess.run(["bash", str(hook), str(root)], check=True, env={"PATH": "/usr/bin:/bin", "DESTDIR": str(root), "TGOS_PYTHONPATH": "/usr/lib/tgos/src", "TGOS_BIN": "/usr/bin/tgos"})
print(root)
