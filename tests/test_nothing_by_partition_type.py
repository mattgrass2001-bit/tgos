"""Nothing on TGOS's disk is taken into use because of its type in the partition table (KI-512, D-444): the build's step that switches systemd's generator for that off."""
import os
import re
import subprocess
from pathlib import Path

BUILD = (Path(__file__).resolve().parents[1] / "image/build/build.sh").read_text()
STEP = re.search(r"^GPT_AUTO=(\S+)\n(?:.+\n)+", BUILD, re.M)


def build(root):
    """The step of build.sh, with ROOT in the place of /."""
    assert STEP[1] == "/usr/lib/systemd/system-generators/systemd-gpt-auto-generator"
    return subprocess.run(["bash", "-euc", STEP[0].replace(f"GPT_AUTO={STEP[1]}", f"GPT_AUTO={root}{STEP[1]}")], capture_output=True, text=True)


def test_the_generator_is_switched_off(tmp_path):
    there = tmp_path / STEP[1][1:]
    there.parent.mkdir(parents=True)
    there.write_text("a program")
    there.chmod(0o755)
    done = build(tmp_path)
    assert done.returncode == 0 and os.readlink(there) == "/dev/null", done.stderr
    assert build(tmp_path).returncode == 0 and os.readlink(there) == "/dev/null"      # and once more on its own result, as lab/github/this-checkout.sh does


def test_a_base_without_it_stops_the_build(tmp_path):
    (tmp_path / STEP[1][1:]).parent.mkdir(parents=True)
    done = build(tmp_path)
    assert done.returncode == 1 and "is not there: find out" in done.stderr


def test_it_stays_in_the_initramfs():
    """TGOS's initramfs is built from the image's own files (section 7c) and is a published file: what it holds does not change with this."""
    assert BUILD.index("build-initramfs.sh") < STEP.start() < BUILD.index("# --- 8b.")
