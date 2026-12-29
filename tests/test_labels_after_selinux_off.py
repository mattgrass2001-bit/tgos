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
    """A PC: `run(half, on=…, label=…)` gives the calls of find, in order, and what the program said. `find` names a file for each folder that it is given, and `restorecon` takes them."""
    note, home, tools, calls = tmp_path / "state/selinux-was-off", tmp_path / "home", tmp_path / "tools", tmp_path / "calls"
    (home / "kid/.ssh").mkdir(parents=True)
    tools.mkdir()
    text = PROGRAM.read_text()
    text, n = re.subn(r"/var/lib/tgos/", f"{note.parent}/", text)
    text, k = re.subn(r"/etc/tgos/", f"{tmp_path}/etc/", text)
    text, m = re.subn(r"^HOMES=.*$", f"HOMES=({home} {tmp_path}/roothome)", text, flags=re.M)
    assert (n, m, k) == (2, 1, 1)
    (program := tmp_path / "program").write_text(text)

    def run(half, on=True, label=GOOD, restorecon="exit 0", find=""):
        for name, body in {"selinuxenabled": f"exit {0 if on else 1}", "stat": f"echo {label}", "plymouth": f'echo "plymouth $*" >> {calls}',
                           "find": f'{find}\necho "$*" >> {calls}; printf "x\\0"', "restorecon": f'names=$(tr "\\0" "+")\necho "$names" >>{calls}.names\n[[ "$*" == "-0 -f -" && $names == *x+ ]] || exit 9\n{restorecon}'}.items():
            (tools / name).write_text(f"#!/bin/bash\n{body}\n")
            (tools / name).chmod(0o755)
        calls.write_text("")
        r = subprocess.run(["bash", program, half], capture_output=True, text=True, env={**os.environ, "PATH": f"{tools}:{os.environ['PATH']}"})
        assert not r.stderr or "Terminated" in r.stderr or "/nowhere" in str(note.with_name("home-without-labels").readlink()), r.stderr
        return [c for c in calls.read_text().splitlines() if not c.startswith("plymouth")], r

    run.here = tmp_path / "etc/selinux-was-off"
    run.note, run.rest, run.home, run.calls = note, note.with_name("home-without-labels"), home, calls
    run.halves = [["/etc -xdev", f"{home} {tmp_path}/roothome -xdev -maxdepth 2", f"{home}/kid/.ssh {tmp_path}/roothome/.ssh -xdev -maxdepth 1",
                   f"/var -xdev -path {home} -prune -o -path {tmp_path}/roothome -prune -o -path /var/lib/flatpak -prune -o"], [f"{home} {tmp_path}/roothome /var/lib/flatpak -xdev"]]
    run.halves = [[f"{x} -context *:unlabeled_t:* -print0" for x in half] for half in run.halves]
    return run


def test_an_ordinary_start_does_nothing(pc):
    done, r = pc("start")
    assert (done, r.stdout, r.returncode, pc.note.exists(), pc.calls.read_text()) == ([], "", 0, False, "")


def test_a_start_without_selinux_is_noted_and_sets_nothing(pc):
    for _ in range(2):
        done, r = pc("start", on=False, label="?")
        assert (done, r.returncode, pc.note.exists()) == ([], 0, True)


def test_the_first_start_with_selinux_sets_the_labels_accounts_first(pc):
    """And the outer folders of people: the login looks into them, and for a person who was added meanwhile it ended in the login screen again."""
    pc("start", on=False)
    done, r = pc("start")
    assert done == pc.halves[0]
    assert "plymouth display-message --text=SELinux is on again" in pc.calls.read_text()        # nobody sees a start that hangs without a word
    assert not pc.note.exists() and pc.rest.exists()                                              # people's files are left
    assert pc("start")[0] == [] and pc.rest.exists()
    assert pc("rest")[0] == pc.halves[1] and not pc.rest.exists()


def test_each_version_gives_its_own_etc_the_labels(pc):
    """SELinux was off in the newer version, and on again when the older one started first. That start took the note away, and a Wi-Fi network that was saved in the newer one had no label for good."""
    pc("start", on=False)
    mine = pc.here.read_bytes()
    pc.here.unlink()                                        # the older version has another /etc
    assert pc("start")[0] == pc.halves[0] and pc("rest")[0] == pc.halves[1] and not pc.here.exists() and pc("start")[0] == []
    pc.here.write_bytes(mine)
    _, r = pc("start", restorecon="kill -15 $$")
    assert r.returncode == 1 and pc.here.exists()
    done, r = pc("start")
    assert done == pc.halves[0][:1] and r.returncode == 0 and not pc.here.exists() and not pc.note.exists() and not pc.rest.exists()


def test_it_was_off_in_a_version_that_did_not_note_it(pc):
    done, _ = pc("start", label=NONE)
    assert done == pc.halves[0] and pc.rest.exists()


def test_a_name_with_brackets_names_only_itself(pc):
    """restorecon takes a name for a pattern: `a[1].txt` stayed without a label, and `a1.txt` beside it lost the one that a person had set."""
    pc("start", on=False)
    pc("start", find=r"printf '%s\0' 'a[1].txt' '{x,y}' 'who?*' 'back\slash' 'one two'")
    assert (pc.calls.parent / "calls.names").read_text().splitlines()[0] == r"a\[1\].txt+\{x,y\}+who\?\*+back\\slash+one two+x+"


def test_without_room_for_the_second_note_the_first_one_stays(pc):
    """On a full disk both notes were gone, and people's files stayed without labels for good."""
    pc("start", on=False)
    pc.rest.symlink_to("/nowhere/at/all")                   # it can't be written
    _, r = pc("start")
    assert r.returncode == 0 and pc.note.exists() and "could not be written" in r.stdout
    pc.rest.unlink()
    assert pc("start")[0] == pc.halves[0] and not pc.note.exists() and pc.rest.exists()


@pytest.mark.parametrize("ended", [{"restorecon": "kill -15 $$"}, {"find": "kill -15 $$"}], ids=["restorecon", "find"])
def test_a_half_that_is_ended_goes_on_at_the_next_start(pc, ended):
    """After 15 minutes, or for want of memory. The other half took the note away, and the rest of /var never got its labels."""
    pc("start", on=False)
    _, r = pc("start", **ended)
    assert r.returncode == 1 and pc.note.exists() and not pc.rest.exists()
    assert pc("start")[0] == pc.halves[0]
    _, r = pc("rest", **ended)
    assert r.returncode == 1 and pc.rest.exists()


def test_a_file_that_keeps_its_label_stops_nothing(pc):
    pc("start", on=False)
    done, r = pc("start", restorecon="exit 255")
    assert done == pc.halves[0] and r.returncode == 0
    _, r = pc("rest", restorecon="exit 255")
    assert r.returncode == 0 and not pc.rest.exists()                                             # else every start would take minutes


def test_units_and_build():
    start, rest = ((UNITS / f"tgos-labels{x}.service").read_text() for x in ("", "-home"))
    # Before everything that reads the accounts: those programs start after sysinit.target. systemd-tmpfiles-setup makes files that belong to people and services.
    assert re.search(r"^Before=sysinit\.target systemd-tmpfiles-setup\.service", start, re.M) and "DefaultDependencies=no" in start
    assert re.search(r"^TimeoutStartSec=15min$", start, re.M)
    assert re.search(r"^Type=oneshot$", start, re.M) and re.search(r"^ExecStart=/usr/libexec/tgos/tgos-labels start$", start, re.M)                  # or the logins don't wait for it
    assert re.search(r"^ExecStart=/usr/libexec/tgos/tgos-labels rest$", rest, re.M)
    assert re.search(r"^ConditionSecurity=selinux$", rest, re.M)
    program = PROGRAM.read_text()
    assert f"ConditionPathExists={re.search('^REST=(.*)$', program, re.M)[1]}\n" in rest
    assert "\nPrivateNetwork=" not in start                 # plymouth's socket is out of reach with it, and the message never came
    build = (ROOT / "image/build/build.sh").read_text()
    assert "ln -sfn ../tgos-labels.service /usr/lib/systemd/system/sysinit.target.wants/tgos-labels.service" in build
    assert re.search(r"for u in [^;]*tgos-labels-home\.service", build)
    assert os.access(PROGRAM, os.X_OK)


def test_the_guide_has_the_way_out_that_the_lab_tries():
    """For a PC with 0.1.10, on which nobody can log in anymore."""
    root = Path(__file__).resolve().parents[1]
    guide, lab = (root / "docs/install-and-recovery.md").read_text(), (root / "lab/edge-cases.py").read_text()
    for words in ("enforcing=0", "sudo restorecon -R /etc /var"):
        assert words in guide and words in lab
