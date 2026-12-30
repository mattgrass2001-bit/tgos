"""lab/compare-bases/bazzite_sim.py: the comparison of two bases does to a base what the build does, before it says that the build would stop (E-1179).

UNIT level: build.sh, update-source.py and rollback-check.py are the repository's own, and the base is a stand-in of a few files. The tool's run in a container of a real base is the lab's."""
import importlib.util
import json
import shlex
import shutil
import sys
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
# What the tool's own run reads of a base besides that: the updater's configuration and the policy in the form that update-source.py expects, and one recipe of the base
REST = {"etc/bazzite-updater/config.ini": "[Rebase]\nenabled=true\n\n[Update]\nsystemRollbackCommand=x\n",
        "etc/containers/policy.json": json.dumps({"default": [{"type": "reject"}], "transports": {"docker": {}}}),
        "usr/share/ublue-os/just/80-bazzite.just": "fix:\n    echo fixed\n"}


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


def repository(tree: Path, line: str, ran: Path) -> Path:
    """A stand-in for the repository: its build.sh has a step 6f with LINE where the build names the file. The step only leaves the file RAN, so that it shows when
    it was run, and it does nothing to the file that LINE names."""
    (tree / "image/build").mkdir(parents=True)
    (tree / "image/build/build.sh").write_text(f"# --- 6e. the step before ------\ntrue\n\n# --- 6f. Bazzite's fix for the keyboard of Framework laptops ------\n{line}touch {shlex.quote(str(ran))}\n\n"
                                               "# --- 6g. the step after ------\ntrue\n")
    return tree


def test_the_step_is_read_from_the_build_itself(tmp_path, monkeypatch):
    """A build.sh whose step has another name, or names the file in another way or not at all, must not pass silently. Such a step is not run either: its commands
    would be for this machine's own file and not for the copy."""
    root, ran = base(tmp_path / "base"), tmp_path / "the-step-ran"
    no_step = f"image/build/build.sh has no step 6f that names /{sim.SETUP} anymore: change lab/compare-bases/bazzite_sim.py with it"
    assert "has no step 6z" in sim.build_step("6z", root)
    text = (ROOT / "image/build/build.sh").read_text()
    assert text.count("\n# --- 6f. ") == 1 and f"\nsetup=/{sim.SETUP}\n" in text
    for n, line in enumerate((f'setup="/{sim.SETUP}"\n', "")):                  # quoted, and with no such line
        monkeypatch.setattr(sim, "REPO", repository(tmp_path / f"repository-{n}", line, ran))
        assert sim.build_step("6f", root) == no_step and not ran.exists(), line
    monkeypatch.setattr(sim, "REPO", repository(tmp_path / "repository", f"setup=/{sim.SETUP}\n", ran))
    assert sim.build_step("6f", root) == "" and ran.exists()                    # with the build's own line the stand-in's step does run: it is what build_step read above
    assert (root / sim.SETUP).read_text() == SETUP


def test_the_build_makes_the_step_where_the_comparison_makes_it():
    """The tool copies the build's order by hand: update-source.py's changes, step 6f, then rollback-check.py. A build.sh with the step behind its check would stop on
    every base, and the comparison would still find nothing."""
    text = (ROOT / "image/build/build.sh").read_text()
    assert text.index('python3 "$CTX/image/build/update-source.py"') < text.index("\n# --- 6f. ") < text.index('python3 "$CTX/image/build/rollback-check.py"\n')


# --- the tool's own run
def compared(tmp_path: Path, monkeypatch, capsys, text: str = SETUP) -> tuple[Path, bool, str]:
    """main() as lab/compare-bases/compare.sh starts it (WORK NAME=ROOT), on a stand-in for a base and not in a container: the base, whether the build would stop, and what was said."""
    root = base(tmp_path / "base", text)
    for name, content in REST.items():
        (root / name).parent.mkdir(parents=True)
        (root / name).write_text(content)
    monkeypatch.setattr(sys, "argv", ["bazzite_sim.py", str(tmp_path / "work"), f"base={root}"])
    stops = sim.main()
    assert (root / sim.SETUP).read_text() == text and list((tmp_path / "work").iterdir()) == []            # the base is only read, and the copy is gone
    return root, stops, capsys.readouterr().out


def test_the_run_makes_the_step_before_it_judges(tmp_path, monkeypatch, capsys):
    """The tests above hold build_step, and this one its use: a run that leaves the step out, or makes it after the check, says for every base that the build would stop (E-1179)."""
    root, stops, said = compared(tmp_path, monkeypatch, capsys)
    assert len(about_the_parameter(root)) == 1
    bare, copy = said.split("   on the copy with TGOS's files")
    assert f"   build.sh step 6f on the copy of /{sim.SETUP}: ok\n" in bare and "may take a protected kernel parameter away" in bare.split("d) rollback-check.py:\n")[1]
    assert copy.endswith("(what the build checks): 0 finding(s)\n") and not stops


def test_a_step_that_fails_in_the_run_stops_the_comparison(tmp_path, monkeypatch, capsys):
    """Step 6f changes the file first and then counts what it finds. So rollback-check.py can be content with a file that the build refused, and the step's own answer has to count."""
    _, stops, said = compared(tmp_path, monkeypatch, capsys, SETUP + "# Bazzite named module_blacklist= here once more\n")       # a third line with the word, where the step expects two
    assert f"   build.sh step 6f on the copy of /{sim.SETUP}: FAILS: " in said and "in another way than the one that was read for D-243\n" in said
    assert "(what the build checks): 0 finding(s)\n\nSTOPS THE BUILD: 1 of these results\n" in said and stops


def test_a_finding_on_the_copy_stops_the_comparison(tmp_path, monkeypatch, capsys):
    """What the build's check finds on the changed copy counts as a stop. A review took `stops += len(sim)` out of main(), and no test noticed."""
    monkeypatch.setitem(REST, "usr/share/ublue-os/just/80-bazzite.just", "fix:\n    rpm-ostree rollback\n")
    _, stops, said = compared(tmp_path, monkeypatch, capsys)
    assert "(what the build checks): 1 finding(s)\n" in said and said.endswith("\nSTOPS THE BUILD: 1 of these results\n") and stops
