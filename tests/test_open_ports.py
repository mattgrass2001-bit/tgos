"""What waits for other computers on the network (KI-269, D-242): the build's step for Passim, run on a made-up base. The VM case is what-another-computer-reaches."""
import re
import subprocess
from pathlib import Path

import pytest

BUILD = (Path(__file__).resolve().parent.parent / "image/build/build.sh").read_text()
BASE = "[fwupd]\n# use `man 5 fwupd.conf` for documentation\n"


def step(root: Path, conf: str = BASE, passim: bool = True, theirs: str = "") -> subprocess.CompletedProcess:
    """The step of build.sh with every path below another root."""
    text = re.search(r"^# --- 6e\. .*?(?=^# --- 7\.)", BUILD, re.M | re.S)[0]
    for folder in ("etc/fwupd", "etc/systemd/system", "usr/lib/systemd/system"):
        (root / folder).mkdir(parents=True)
    (root / "etc/fwupd/fwupd.conf").write_text(conf)
    if passim:
        (root / "usr/lib/systemd/system/passim.service").write_text("[Service]\n")
    if theirs:
        (root / "etc/systemd/system/passim.service").write_text(theirs)
    return subprocess.run(["bash", "-euo", "pipefail", "-c", re.sub(r"(?<=[ >])/(?=etc/|usr/)", f"{root}/", text)], capture_output=True, text=True, timeout=20)


def test_fwupd_shares_nothing_and_passim_does_not_start(tmp_path):
    assert step(tmp_path).returncode == 0
    link = tmp_path / "etc/systemd/system/passim.service"
    assert (tmp_path / "etc/fwupd/fwupd.conf").read_text() == BASE + "P2pPolicy=nothing\n" and link.is_symlink() and str(link.readlink()) == "/dev/null"


def test_a_base_without_passim_is_left_alone(tmp_path):
    assert step(tmp_path, passim=False).returncode == 0
    assert (tmp_path / "etc/fwupd/fwupd.conf").read_text() == BASE and not (tmp_path / "etc/systemd/system/passim.service").is_symlink()


@pytest.mark.parametrize("how", [{"conf": BASE + "P2pPolicy=firmware\n"}, {"conf": BASE + "[redfish]\n"}, {"theirs": "[Service]\nExecStart=/usr/bin/true\n"}], ids=["its own word", "another section", "its own unit"])
def test_a_base_that_sets_something_itself_stops_the_build(tmp_path, how):
    done = step(tmp_path, **how)
    assert done.returncode == 1 and "D-242" in done.stderr
