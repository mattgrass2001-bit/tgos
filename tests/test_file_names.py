"""The project's files can be unpacked on Windows (IN-27).

The guide asks a player to download the project's ZIP from GitHub and unpack it for tools/check-windows-pc.py. Windows' Explorer refuses a path longer than 259 characters,
and a folder such as C:\\Users\\name\\Downloads\\tgos-main takes up to about 75 of them."""
from __future__ import annotations

import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
LONGEST = 180


def files() -> list[str]:
    listed = subprocess.run(["git", "-C", str(REPO), "ls-files", "-z"], capture_output=True, text=True)
    if listed.returncode:                                                  # not a git checkout: a release archive
        return [str(p.relative_to(REPO)) for p in REPO.rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    return [name for name in listed.stdout.split("\0") if name]


def test_no_path_is_too_long_for_windows():
    names = files()
    assert len(names) > 1000, len(names)
    assert [f"{len(n)} {n}" for n in names if len(n) > LONGEST] == []
