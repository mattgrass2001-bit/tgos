"""lab/compare-bases/bazzite_sim.py: the comparison of two bases does to a base what the build does, before it says that the build would stop (E-1179)."""
import importlib.util
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("bazzite_sim", ROOT / "lab/compare-bases/bazzite_sim.py")
sim = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sim)

pytestmark = pytest.mark.skipif(not shutil.which("bash"), reason="needs bash, as the build does")

# The lines of Bazzite's hardware setup that step 6f of the build is about, in the form of the bases of 0.1.10 and of testing-45.20261229
SETUP = """#!/usr/bin/bash
HWS_VER=95
HWS_VER_RAN=$(cat $HWS_VER_FILE)
KARGS=$(rpm-ostree kargs)
NEEDED_KARGS=()
if [[ $VEN_ID == "Framework" ]]; then
    if [[ ! $KARGS =~ "hid_sensor_hub" ]]; then
      NEEDED_KARGS+=("--append-if-missing=module_blacklist=hid_sensor_hub");
    fi
fi
"""


def base(tmp_path: Path, text: str = SETUP) -> Path:
    setup = tmp_path / sim.SETUP
    setup.parent.mkdir(parents=True)
    setup.write_text(text)
    return tmp_path


def about_the_parameter(root: Path) -> list[str]:
    return [found for found in sim.rc.check(root) if "protected kernel parameter" in found]


def test_the_comparison_makes_the_builds_change_before_it_judges(tmp_path):
    root = base(tmp_path)
    assert len(about_the_parameter(root)) == 1                                   # the base as Bazzite ships it: the build's check would stop
    assert sim.build_step("6f", root) == ""
    assert about_the_parameter(root) == []                                       # and after the build's own change it does not
    text = (root / sim.SETUP).read_text()
    assert '"--append-if-missing=modprobe.blacklist=hid_sensor_hub" "--delete-if-present=module_blacklist=hid_sensor_hub"' in text


def test_a_setup_that_the_build_would_refuse_is_a_stop_here_too(tmp_path):
    root = base(tmp_path, SETUP.replace('! $KARGS =~ "hid_sensor_hub"', '! $KARGS =~ "module_blacklist=hid_sensor_hub"'))
    assert "in another way than the one that was read for D-243" in sim.build_step("6f", root)


def test_the_step_is_read_from_the_build_itself(tmp_path, monkeypatch):
    """A build.sh whose step has another name or no such file anymore must not pass silently."""
    assert "has no step 6z" in sim.build_step("6z", base(tmp_path))
    text = (ROOT / "image/build/build.sh").read_text()
    assert text.count("\n# --- 6f. ") == 1 and f"\nsetup=/{sim.SETUP}\n" in text
