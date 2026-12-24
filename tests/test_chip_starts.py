"""No order of starts, restarts, updates and choices, with a security chip that refuses, is silent or works again in between, leaves a PC that restarts without end (KI-535, D-460).
UNIT: tests/chipboot.py is a simulation around the real programs. Its long walks, with power cuts, are in evidence/no-security-chip/README.md."""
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


@pytest.mark.parametrize("grub, line, instead", [
    ("static", 'again measured=again:$version', 'again measured=$version'),                                          # tries once more for ever
    ("nocount", '[ "$seen" != "$version:$going" ]', "true"),                                                          # waits for a count that nobody counts
    ("mkconfig", '[ "$counter" = -1 ]', "false"),                                                                     # the end of a count goes over the choice
    ("static", '[ -n "$version" ] && [ "$measured" = "$version" ]', "false")])
def test_the_walk_sees_a_program_that_does_not_end_it(tmp_path, grub, line, instead):
    text = chipboot.CANNOT_MEASURE.read_text()
    assert text.count(line) == 1
    (broken := tmp_path / "broken.sh").write_text(text.replace(line, instead))
    (tmp_path / "pc").mkdir()
    r = walked(tmp_path / "pc", grub=grub, script=broken)
    assert bool(r["endless"]) is (instead != "false" or grub == "mkconfig")
