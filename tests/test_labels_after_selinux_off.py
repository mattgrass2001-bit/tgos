"""KI-605, D-497: files that were saved while SELinux was off get their labels at the first start with it, before anybody logs in. The program runs here as it is in the image, with
stand-ins for the commands that need SELinux; that the labels then let people log in is a case of the lab (lab/edge-cases.py, MX-06)."""
import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FILES = ROOT / "image/files/usr"
PROGRAM = FILES / "libexec/tgos/tgos-labels"
UNITS = FILES / "lib/systemd/system"
GOOD = "system_u:object_r:shadow_t:s0"
NONE = "system_u:object_r:unlabeled_t:s0"


@pytest.fixture
def pc(tmp_path):
    """A PC: `run(half, on=…, label=…)` gives the restorecon calls, in order, and what the program said."""
    note, home, tools, calls = tmp_path / "state/selinux-was-off", tmp_path / "home", tmp_path / "tools", tmp_path / "calls"
    home.mkdir()
    tools.mkdir()
    text = PROGRAM.read_text()
    text, n = re.subn(r"^NOTE=.*$", f"NOTE={note}", text, flags=re.M)
    text, m = re.subn(r"^LATER=.*$", f"LATER=({home} {tmp_path}/not-there)", text, flags=re.M)
    assert (n, m) == (1, 1)
    (program := tmp_path / "program").write_text(text)

    def run(half, on=True, label=GOOD, restorecon=0):
        for name, body in {"selinuxenabled": f"exit {0 if on else 1}", "stat": f"echo {label}", "plymouth": f'echo "plymouth $*" >> {calls}',
                           "restorecon": f'echo "$*" >> {calls}; exit {restorecon}'}.items():
            (tools / name).write_text(f"#!/bin/bash\n{body}\n")
            (tools / name).chmod(0o755)
        calls.write_text("")
        r = subprocess.run(["bash", program, half], capture_output=True, text=True, env={**os.environ, "PATH": f"{tools}:{os.environ['PATH']}"})
        assert not r.stderr, r.stderr
        return [c for c in calls.read_text().splitlines() if not c.startswith("plymouth")], r

    run.note, run.home, run.calls = note, home, calls
    return run


def test_an_ordinary_start_does_nothing(pc):
    done, r = pc("start")
    assert (done, r.stdout, r.returncode, pc.note.exists(), pc.calls.read_text()) == ([], "", 0, False, "")


def test_a_start_without_selinux_is_noted_and_sets_nothing(pc):
    for _ in range(2):
        done, r = pc("start", on=False, label="?")
        assert (done, r.returncode, pc.note.exists()) == ([], 0, True)


def test_the_first_start_with_selinux_sets_the_labels_accounts_first(pc):
    pc("start", on=False)
    done, r = pc("start")
    assert done == ["-Rx -T0 /etc", f"-Rx -T0 -e{pc.home} -e{pc.home.parent}/not-there /var"]
    assert "plymouth display-message --text=SELinux is on again" in pc.calls.read_text()        # nobody sees a start that hangs without a word
    assert pc.note.exists()                                                                       # people's folders are left
    assert pc("rest")[0] == [f"-Rx -T0 {pc.home}"] and not pc.note.exists()
    assert pc("start")[0] == []


def test_it_was_off_in_a_version_that_did_not_note_it(pc):
    done, _ = pc("start", label=NONE)
    assert done[0] == "-Rx -T0 /etc" and pc.note.exists()


def test_a_shutdown_between_the_halves_repeats_both(pc):
    pc("start", on=False)
    first = pc("start")[0]
    assert pc("start")[0] == first                                                                # no `rest` ran: the note is there


def test_a_file_that_keeps_its_label_stops_nothing(pc):
    pc("start", on=False)
    done, r = pc("start", restorecon=255)
    assert len(done) == 2 and r.returncode == 0 and "some files kept their label" in r.stdout
    _, r = pc("rest", restorecon=255)
    assert r.returncode == 0 and not pc.note.exists()                                             # else every start would take minutes


def test_units_and_build():
    start, rest = ((UNITS / f"tgos-labels{x}.service").read_text() for x in ("", "-home"))
    # Before everything that reads the accounts: those programs start after sysinit.target. systemd-tmpfiles-setup makes files that belong to people and services.
    assert re.search(r"^Before=sysinit\.target systemd-tmpfiles-setup\.service", start, re.M) and "DefaultDependencies=no" in start
    assert re.search(r"^TimeoutStartSec=15min$", start, re.M)
    assert re.search(r"^ConditionSecurity=selinux$", rest, re.M)
    program = PROGRAM.read_text()
    assert f"ConditionPathExists={re.search('^NOTE=(.*)$', program, re.M)[1]}\n" in rest
    build = (ROOT / "image/build/build.sh").read_text()
    assert "ln -sfn ../tgos-labels.service /usr/lib/systemd/system/sysinit.target.wants/tgos-labels.service" in build
    assert re.search(r"for u in [^;]*tgos-labels-home\.service", build)
    assert os.access(PROGRAM, os.X_OK)


def test_the_guide_has_the_way_out_that_the_lab_tries():
    """For a PC with 0.1.10, on which nobody can log in any more."""
    root = Path(__file__).resolve().parents[1]
    guide, lab = (root / "docs/install-and-recovery.md").read_text(), (root / "lab/edge-cases.py").read_text()
    for words in ("enforcing=0", "sudo restorecon -R /etc /var"):
        assert words in guide and words in lab
