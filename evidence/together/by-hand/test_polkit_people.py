"""Whose yes is it? The questions of polkit for what TGOS lets root do, when the screen passes to another person or an administrator is none any more, with the real polkitd (polkit_pc.py).

polkit remembers for whom a question was answered: a program (its process number and start time), and only with `auth_admin_keep`, for five minutes. It does not look again at the person's session or groups meanwhile.
It needs root with CAP_SYS_ADMIN and polkitd, which the container of the unit tests has not: it is run by hand, see ../README.md."""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(REPO / "tests"), str(Path(__file__).parent)]

import polkit_pc  # noqa: E402
from test_bootentries import system  # noqa: E402,F401  (fixture: a made-up /boot, /sysroot and root folder)

pytestmark = pytest.mark.skipif(bool(why := polkit_pc.missing()), reason=f"the real polkitd with people of its own {why}")
MODE, BACK, TRIGGER = "/usr/libexec/tgos/tgos-mode", "/usr/libexec/tgos/tgos-failed-updates", "org.tgos.dashboard.trigger"
USUAL, GENERAL = "the usual entry", "tgos-general-0"
YES = '<action id="{}"><description>x</description><message>x</message><defaults><allow_any>yes</allow_any><allow_inactive>yes</allow_inactive><allow_active>yes</allow_active></defaults></action>'


@pytest.fixture
def pc(system):  # noqa: F811
    boot, sysroot, root = system
    (boot / "grub2/grubenv").write_bytes(b"# GRUB Environment Block\nsaved_entry=x\n".ljust(1024, b"#"))
    one = polkit_pc.PC(REPO, {boot: "/boot", sysroot: "/sysroot", root: "/"})
    yield one
    one.end()


def test_a_question_stays_with_the_person_at_whose_desktop_it_opened(pc):
    """An administrator leaves the password window open and locks. Two others log in, one of them an administrator too: neither sees the question, and no answer of theirs is one to it."""
    pc.screen("anna")
    pc.desktop("anna")
    pc.program("dashboard", "anna")
    assert pc.pkexec("dashboard", MODE, "general", window="anna")["people"] == ["anna", "carl"]
    pc.screen("anna", locked=["anna"])

    pc.screen("ben", "anna", locked=["anna"])
    pc.desktop("ben")
    pc.program("bens", "ben")
    assert pc.question("ben", wait=1) is None
    pc.pkexec("bens", MODE, "general", window="ben")                        # the same request of his own opens a window of his own
    assert not pc.types("ben", "ben")                                       # who is no administrator does not become one with his own password
    assert pc.answer("bens")[0] == 127 and pc.waits("dashboard") and pc.next_start() == USUAL

    pc.screen("carl", "anna", "ben", locked=["anna", "ben"])
    pc.desktop("carl")
    pc.program("carls", "carl")
    pc.pkexec("carls", MODE, "protected", window="carl")
    assert pc.types("carl", "carl") and pc.answer("carls")[0] == 0          # an administrator's yes is for his own program
    assert pc.waits("dashboard") and pc.next_start() == USUAL

    pc.screen("anna", "ben", "carl")
    assert pc.question("anna", wait=1) is None and pc.waits("dashboard")    # still the one question
    assert pc.types("anna", "anna") and pc.answer("dashboard")[0] == 0 and pc.next_start() == GENERAL

    pc.program("another", "anna")
    pc.pkexec("another", BACK, "back-now", "x", "y", window="anna")
    pc.logs_out("anna")                                                     # the desktop goes, and the question with it
    assert pc.answer("another")[0] == 127


def test_an_open_program_of_somebody_who_is_no_administrator_any_more(pc):
    """The dashboard was opened by an administrator, whose rights were then taken away. The click still asks for a password, and only another administrator's counts."""
    pc.screen("anna")
    pc.desktop("anna")
    pc.program("dashboard", "anna")
    pc.administrators("carl")
    for argv in ((MODE, "general"), (BACK, "back-now", "x", "y"), ("/usr/bin/tgos", "mode", "general"), ("/usr/bin/true",)):
        assert pc.pkexec("dashboard", *argv, window="anna")["people"] == ["carl"], argv
        assert not pc.types("anna", "anna"), argv
        assert pc.answer("dashboard")[0] == 127, argv
    assert pc.next_start() == USUAL
    pc.pkexec("dashboard", MODE, "general", window="anna")                   # control: with the right password the same click works
    assert pc.types("anna", "carl") and pc.answer("dashboard")[0] == 0 and pc.next_start() == GENERAL


def test_who_may_have_the_pc_measured_without_a_password(pc):
    """The one yes of TGOS (D-073): for the programs of the person at the screen, also while it is locked. Nobody else gets it, and nobody is asked."""
    def says(*who):
        return [pc.says(name, TRIGGER) for name in who]
    pc.screen("anna")
    for name, who, ssh in (("annas", "anna", False), ("bens", "ben", False), ("far", "anna", True)):
        pc.program(name, who, ssh=ssh)
    assert says("annas", "bens") == ["yes", "no"]
    pc.screen("anna", locked=["anna"])
    assert says("annas") == ["yes"]                                          # polkit does not know the lock
    pc.screen("ben", "anna", locked=["anna"])
    assert says("annas", "bens") == ["no", "yes"]
    pc.screen("", network=["anna"])
    assert says("annas", "far") == ["no", "no"]
    pc.screen("anna", network=["anna"])
    assert says("annas", "far") == ["yes", "no"]                             # what she starts over the network below her own systemd (`systemd-run --user`) counts as the desktop's


def test_polkitd_runs_tgos_rules_files(pc_with_open_actions):
    """polkitd leaves out a rules file that its JavaScript (duktape) cannot run, with a line in the journal. Then the .policy files decide, which say yes to everything here."""
    pc, named = pc_with_open_actions
    pc.screen("anna")
    pc.program("annas", "anna")
    units, remapper = "org.freedesktop.systemd1.manage-units", "inputremapper"
    assert {a: pc.says("annas", a) for a in named - {units, remapper}} == {a: "password" for a in named - {units, remapper}}
    assert [pc.says("annas", units, unit="uupd.service", verb=v) for v in ("stop", "set-property", "start", "ref")] == ["password", "password", "yes", "yes"]
    here = "/usr/bin/input-remapper-control --command "
    assert [pc.says("annas", remapper, command_line=here + c) for c in ("start-daemon", "autoload")] == ["password", "no"]
    assert pc.says("annas", "org.example.not-named") == "yes"                # control
    pc.screen("ben", "anna")
    assert pc.says("annas", "org.spice-space.lowlevelusbaccess") == "no"


@pytest.fixture
def pc_with_open_actions():
    code = "".join(re.sub(r"//[^\n]*", "", f.read_text()) for f in (REPO / "image/files/usr/share/polkit-1/rules.d").glob("*.rules"))
    named = set(re.findall(r'"(org\.[\w.-]+)"', code)) | {"inputremapper"}
    assert len(named) > 20
    one = polkit_pc.PC(REPO, extra={"/usr/share/polkit-1/actions/lab.policy": "<policyconfig>" + "".join(map(YES.format, sorted(named | {"org.example.not-named"}))) + "</policyconfig>"})
    yield one, named
    one.end()
