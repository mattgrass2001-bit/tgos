"""One password is for one change of the mode, and the question says which (KI-415, D-375), with the real polkitd and `tgos-mode` (polkit_pc.py). polkit remembers for whom a question was answered: a program (its process
number and start time), with `auth_admin_keep` for five minutes, and does not look again at the person's session or groups meanwhile. It needs root with CAP_SYS_ADMIN and polkitd: it is run by hand, see ../README.md."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(REPO / "tests"), str(Path(__file__).parent)]

import polkit_pc  # noqa: E402
from test_bootentries import system  # noqa: E402,F401  (fixture: a made-up /boot, /sysroot and root folder)

pytestmark = pytest.mark.skipif(bool(why := polkit_pc.missing()), reason=f"the real polkitd with people of its own {why}")
MODE = "/usr/libexec/tgos/tgos-mode"


@pytest.fixture
def pc(system):  # noqa: F811
    boot, sysroot, root = system
    (boot / "grub2/grubenv").write_bytes(b"# GRUB Environment Block\nsaved_entry=x\n".ljust(1024, b"#"))
    one = polkit_pc.PC(REPO, {boot: "/boot", sysroot: "/sysroot", root: "/"})
    one.screen("anna")
    one.desktop("anna")
    one.program("dashboard", "anna")
    yield one
    one.end()


@pytest.mark.parametrize("meanwhile", ["nothing", "another person at the screen", "no administrator any more", "logged out"])
def test_one_password_is_for_one_change_of_the_mode(pc, meanwhile):
    """A yes to Protected Gaming Mode is no yes to General mode, not for the same program a moment later either, and not at all when its person has left the screen or is no administrator any more."""
    pc.pkexec("dashboard", MODE, "protected", window="anna")
    assert pc.types("anna", "anna") and pc.answer("dashboard")[0] == 0       # control: the password was right, and root did it
    if meanwhile == "another person at the screen":
        pc.screen("ben", "anna", locked=["anna"])
    elif meanwhile == "no administrator any more":
        pc.administrators("carl")
    elif meanwhile == "logged out":
        pc.logs_out("anna")
        pc.screen("ben")
    said = pc.says("dashboard", pc.action([MODE, "general"]))
    if said == "yes":
        pc.pkexec("dashboard", MODE, "general")
    assert (said, pc.next_start()) == ("password", "the usual entry")
    if meanwhile == "nothing":
        pc.pkexec("dashboard", MODE, "general", window="anna")
        assert pc.types("anna", "anna") and pc.answer("dashboard")[0] == 0 and pc.next_start() == "tgos-general-0"


def test_the_question_says_which_mode(pc):
    """The window is the only thing that a person sees of a program's request. General mode starts without the protections, so it has to say so; KI-99 was the same for `pkexec tgos`."""
    for word in ("general", "protected", "status"):
        assert word in pc.pkexec("dashboard", MODE, word, window="anna")["text"]
        pc.types("anna", "anna", "wrong")
        assert pc.answer("dashboard")[0] == 127


def test_whose_programs_may_have_the_pc_measured_without_a_password(pc):
    """The one yes of TGOS (D-073, INV-18), as polkit gives it."""
    def says(name):
        return pc.says(name, "org.tgos.dashboard.trigger")
    pc.program("over-the-network", "anna", ssh=True)
    pc.program("bens", "ben")
    assert says("dashboard") == "yes" and says("bens") == "no"
    pc.screen("anna", locked=["anna"])
    assert says("dashboard") == "yes"                                          # a locked desktop is still the active one
    pc.screen("ben", "anna", locked=["anna"])
    assert says("dashboard") == "no" and says("bens") == "yes"
    pc.screen("anna", network=["anna"])
    assert says("over-the-network") == "no" and says("dashboard") == "yes"     # what she starts below her own systemd (`systemd-run --user`) counts as the desktop's, from wherever she starts it
    pc.screen("", network=["anna"])
    assert says("over-the-network") == says("dashboard") == "no"
