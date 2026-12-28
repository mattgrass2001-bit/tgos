"""No order of starts, restarts, updates and choices, with a security chip that refuses, is silent or works again in between, leaves a PC that restarts without end (KI-535, D-460).
UNIT: tests/chipboot.py is a simulation around the real programs. Its long walks, with power losses, are in evidence/no-security-chip/README.md."""
import pytest

import chipboot


def walked(tmp_path, **how):
    r = chipboot.walk(tmp_path, chip_changes=1, **how)
    assert r["not visited"] == 0 and r["states"] > 100
    return r


@pytest.mark.parametrize("grub", chipboot.KINDS)
def test_a_pc_comes_to_rest_and_back_to_protected_gaming_mode(tmp_path, grub):
    r = walked(tmp_path, grub=grub)
    assert (r["endless"], r["stays general"]) == ([], [])


@pytest.mark.parametrize("grub", chipboot.KINDS)
def test_an_update_whose_kernel_finds_no_chip_gives_way(tmp_path, grub):
    """It stays, in General mode, where nothing counts, and where it comes right after two starts in a row that were not recorded: the note says no more then that the version before could (D-460, "Consequences")."""
    r = walked(tmp_path, grub=grub, no_driver=["N"])
    assert r["endless"] == []
    for steps, end in r["stays general"]:
        assert end == ("N", "general") and (grub == "nocount" or sum("instead" in s or "general" in s for s in steps)), steps


def test_the_way_back_to_0_1_10_does_not_bring_the_endless_restarts_back(tmp_path):
    """0.1.10 itself restarts without end on such a PC. A PC that has left it must not end there again by itself."""
    r = walked(tmp_path, first="O", updates=["A"])
    assert r["endless"] and all({v for v, *_ in end} == {"O"} for _, end in r["endless"])
    assert not [steps for steps, _ in r["endless"] if any("A loaded" in s for s in steps) and not any("(1)" in s for s in steps)]


@pytest.mark.parametrize("grub", chipboot.KINDS)
@pytest.mark.parametrize("chip", ["silent", "refuses"])
@pytest.mark.parametrize("sessions, starts", [("NA", 3), ("NAN", 3), ("NANA", 3)])
def test_a_version_that_was_started_once_by_hand_does_not_take_over(tmp_path, grub, chip, sessions, starts):
    """The attack on D-460: with a chip that fails right after that, the version in use counted as one that never recorded a start, and the PC left it, with its settings, for the older one."""
    pc = chipboot.PC(["N", "A"], chipboot.Initramfs(tmp_path, grub))
    for v in sessions:
        assert pc.start(None if v == "N" else 1) == "healthy" and (pc.booted, pc.mode) == (v, "protected")
        pc.shut_down()
    pc.chip = chip
    said = []
    while pc.start() != "healthy":
        said.append((pc.booted, pc.said.splitlines()[1]))
    assert (pc.booted, pc.mode, pc.menu) == ("N", "general", ["N", "A"]) and len(said) == starts - 1, said


@pytest.mark.parametrize("grub", ["static", "mkconfig"])
def test_a_version_that_was_picked_by_hand_and_is_not_recorded_leaves_no_trace(tmp_path, grub):
    """Not the count, not what is known of the other one, and the next start is the one that comes by itself."""
    pc = chipboot.PC(["N", "A"], chipboot.Initramfs(tmp_path, grub))
    assert pc.start() == "healthy"
    pc.shut_down()
    before = dict(pc.env)
    pc.chip = "refuses"
    assert pc.start(1) == "restarts" and "the version that it normally starts" in pc.said
    pc.env.pop("tgos_count_seen")
    assert {k: v for k, v in pc.env.items() if k != chipboot.SUCCESS} == {k: v for k, v in before.items() if k != chipboot.SUCCESS}
    pc.chip = "ok"
    assert pc.start() == "healthy" and (pc.booted, pc.mode) == ("N", "protected")


@pytest.mark.parametrize("grub, line, instead", [
    ("static", 'again measured=again:$known', 'again measured=$known'),                                          # tries once more forever
    ("nocount", '[ "$seen" != "$version:$going" ]', "true"),                                                          # waits for a count that nobody counts
    ("mkconfig", '[ "$counter" = -1 ]', "false")])                                                                    # the end of a count goes over the choice
def test_the_walk_sees_a_program_that_does_not_end_it(tmp_path, grub, line, instead):
    text = chipboot.CANNOT_MEASURE.read_text()
    assert text.count(line) == 1
    (broken := tmp_path / "broken.sh").write_text(text.replace(line, instead))
    (tmp_path / "pc").mkdir()
    assert chipboot.walk(tmp_path / "pc", chip_changes=1, grub=grub, script=broken, until_endless=True)["endless"]
