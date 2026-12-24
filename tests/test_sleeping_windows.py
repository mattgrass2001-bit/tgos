"""The made-up NTFS volumes of a Windows that is asleep (lab/sleeping_windows.py): ntfs-3g has to take them for what they are, or the tests that use them show nothing (KI-505)."""
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

LAB = Path(__file__).resolve().parents[1] / "lab/sleeping_windows.py"
pytestmark = pytest.mark.skipif(not all(shutil.which(p) for p in ("mkntfs", "ntfscp", "ntfsinfo", "ntfs-3g.probe")), reason="ntfs-3g is not installed")


@pytest.mark.parametrize("state, code, says", [("", 0, "^$"), ("system", 14, "Windows is hibernated"), ("data", 14, "Metadata kept in Windows cache"), ("old", 15, "unclean file system")])
def test_ntfs_3g_takes_each_volume_for_what_it_should_be(tmp_path, state, code, says):
    subprocess.run([sys.executable, "-I", LAB, tmp_path / "x", "A name", *([state] if state else [])], check=True)
    p = subprocess.run(["ntfs-3g.probe", "--readwrite", tmp_path / "x"], capture_output=True, text=True)
    assert p.returncode == code and re.search(says, p.stderr)


def test_a_state_that_it_does_not_know_is_refused(tmp_path):
    assert subprocess.run([sys.executable, "-I", LAB, tmp_path / "x", "NAME", "tired"], capture_output=True).returncode != 0 and not (tmp_path / "x").exists()
