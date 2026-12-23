"""The PC does not ask every computer of a network for a name (KI-315, D-267). The VM case is what-another-computer-reaches."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(shutil.which("systemd-analyze") is None, reason="systemd-analyze is not installed")
FILES = Path(__file__).resolve().parent.parent / "image/files"
CONF = "usr/lib/systemd/resolved.conf.d/90-tgos-no-llmnr.conf"


def settings(root: Path) -> list[str]:
    """What systemd reads of resolved.conf below `root`, in its order; the last word of a name counts."""
    done = subprocess.run(["systemd-analyze", "cat-config", f"--root={root}", "systemd/resolved.conf"], capture_output=True, text=True, timeout=20)
    return re.findall(r"^\w+=.*$", done.stdout, re.M)


def test_systemd_reads_the_file_and_it_says_no():
    assert settings(FILES) == ["LLMNR=no"]


def test_the_file_comes_after_a_word_of_the_base(tmp_path):
    for name, text in ((CONF, (FILES / CONF).read_text()), ("usr/lib/systemd/resolved.conf", "[Resolve]\nLLMNR=yes\n"), ("usr/lib/systemd/resolved.conf.d/50-base.conf", "[Resolve]\nLLMNR=resolve\n")):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text)
    assert settings(tmp_path)[-1] == "LLMNR=no"


def test_an_empty_file_of_the_same_name_brings_it_back_as_the_file_says(tmp_path):
    for name, text in ((CONF, (FILES / CONF).read_text()), (CONF.replace("usr/lib", "etc"), "")):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text)
    assert settings(tmp_path) == []
