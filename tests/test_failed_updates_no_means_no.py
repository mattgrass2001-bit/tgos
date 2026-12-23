"""tgos-failed-updates: decisions that could be taken out without any test noticing (the stand-ins are those of tests/test_failed_updates.py).

Two kinds: "the lock holds" said although bootc says that it does not, and one version's note taken for another version's."""
from __future__ import annotations

import json

import pytest

from test_failed_updates import BACK, BAD, GOOD, PC, ask, by, dep, fu, listed, on, shutdown_after_bootc  # noqa: F401

OTHER = "sha256:" + "e" * 64
OUT = "could not be kept out of the boot menu at this shutdown: it starts next"


def took_back(fu):
    """A PC on which greenboot went back from 0.1.9 (BAD), so updates skip that version."""
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    assert listed(fu) == [BAD]
    return pc


def after_the_lock(fu, monkeypatch, pc, change):
    real = pc.run

    def run(cmd, timeout=120):
        out = real(cmd, timeout)
        if cmd == ["ostree", "admin", "lock-finalization"]:
            change()
        return out
    monkeypatch.setattr(fu, "run", run)


@pytest.mark.parametrize("holds", [True, False], ids=["control-it-holds", "it-does-not"])
def test_a_lock_that_bootc_does_not_see_is_not_called_a_lock(fu, monkeypatch, holds):
    """`ostree admin lock-finalization` ends with 0, and bootc says that the loaded version will be written into the boot menu all the same (`downloadOnly` false): the failed version starts
    next, and the program has to say so instead of "It does not start"."""
    pc = took_back(fu)
    after_the_lock(fu, monkeypatch, pc, lambda: None if holds else pc.deps[0].__setitem__("finalization-locked", False))
    assert shutdown_after_bootc(fu, pc, BAD, "0.1.9") == (0 if holds else 1)
    assert pc.next_start() == (GOOD if holds else BAD)                          # what ostree does at the end of this shutdown
    said = [m for _, m in fu.logged]
    assert any("It does not start" in m for m in said) is holds and any(OUT in m for m in said) is not holds, said
    assert fu.unchecked_file().exists()


@pytest.mark.parametrize("mark", [True, False], ids=["with-ostrees-mark", "without-it"])
def test_when_bootc_cannot_be_asked_after_the_lock_ostrees_own_mark_decides(fu, monkeypatch, mark):
    pc = took_back(fu)
    pc.lock_file = fu.LOCKED if mark else None
    after_the_lock(fu, monkeypatch, pc, lambda: setattr(pc, "bootc", False))
    assert shutdown_after_bootc(fu, pc, BAD, "0.1.9") == (0 if mark else 1), fu.logged
    assert [p for p, m in fu.logged if OUT in m] == ([] if mark else [3])


@pytest.mark.parametrize("noted, stays", [(BAD, False), (OTHER, True)], ids=["control-the-same-version", "another-version"])
def test_the_note_about_one_version_says_nothing_about_another_one(fu, noted, stays):
    """An update loaded NOTED and `after` could not remove it: the note says that no person chose that one. Then a person loads a listed version by hand, to try it once more. It is theirs,
    unless the note names it."""
    pc = took_back(fu)
    fu.save([*fu.load(), {"digest": OTHER, "version": "0.1.7", "failed_at": "2026-12-20T10:00:00Z"}])
    fu.BEFORE.mkdir(parents=True, exist_ok=True)
    fu.remember({"digest": noted, "info": None, "refused": True})
    pc.update(BAD, "0.1.9")
    assert fu.main(["x", "before", "uupd"]) == 0
    assert (fu.BEFORE / "loaded-before-uupd").read_text().splitlines()[0] == (BAD if stays else "")
    assert fu.main(["x", "after", "uupd"]) == 0
    assert pc.next_start() == (BAD if stays else GOOD)
    assert any("it was loaded before this update (by hand?): it stays" in m for _, m in fu.logged) is stays, fu.logged


def test_removing_a_version_clears_the_other_updaters_note_only_when_it_names_that_version(fu):
    """The updater app noted what was loaded when it began. `forget_still` takes the removed version out of such a note, and leaves another version there, which a person loaded."""
    pc = took_back(fu)
    fu.BEFORE.mkdir(parents=True, exist_ok=True)
    mine, theirs = fu.before_file("uupd-manual"), fu.before_file("someone")
    mine.write_text(OTHER + "\n" + json.dumps({"name": "0.1.7", "own": "", "kind": "update"}) + "\n{}\n")
    theirs.write_text(BAD + "\n" + json.dumps({"name": "0.1.9", "own": "", "kind": "update"}) + "\n{}\n")
    before = mine.read_text()
    assert fu.main(["x", "before", "uupd"]) == 0
    pc.update(BAD, "0.1.9")
    assert fu.main(["x", "after", "uupd"]) == 0 and pc.next_start() == GOOD
    assert mine.read_text() == before
    assert theirs.read_text() == "\n\n{}\n"


@pytest.mark.parametrize("by, comes_off", [("user", False), (None, True)], ids=["control-a-persons-choice", "greenboots"])
def test_an_unchecked_update_that_starts_healthy_ends_the_skip_unless_a_person_left_that_version(fu, by, comes_off):
    """The update at the last shutdown could not be checked, and it was a listed version. It has started healthy now. What greenboot noted ends with that (D-036); what a person left with
    `ujust tgos-updates back` does not (D-085)."""
    on(fu, PC([dep("0.1.9", BAD, booted=True), dep("0.1.8", GOOD)]))
    fu.save([{"digest": BAD, "failed_at": "2026-12-20T10:00:00Z"} | ({"by": by} if by else {})])
    fu.unchecked()
    assert fu.main(["x", "record"]) == 0
    assert listed(fu) == ([] if comes_off else [BAD]) and not fu.unchecked_file().exists()


@pytest.mark.parametrize("left_before, done", [(BAD, True), (OTHER, False)], ids=["control-this-version", "another-version"])
def test_back_is_already_done_only_for_the_version_that_a_person_left(fu, monkeypatch, capsys, left_before, done):
    """`ujust tgos-updates back` says "Already done: updates do not load 0.1.9 again" and stops. That is true only when 0.1.9 itself is on the list, not when a person left some other version once."""
    v = "45.20261207-tgos.{}".format
    on(fu, PC([dep(v("0.1.8"), GOOD, booted=True), dep(v("0.1.9"), BAD)]))
    fu.save([{"digest": left_before, "by": "user"}])
    ask(fu, monkeypatch, "y")
    assert fu.main(["x", "back"]) == 0
    assert ("Already done" in capsys.readouterr().out) is done
    assert (BAD, "user") in by(fu)                                              # what it says is so afterwards, either way
