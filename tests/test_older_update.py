"""An update that brings an older TGOS version than the running one is removed again (image/files/usr/libexec/tgos/tgos-failed-updates; KI-350, D-304).

bootc compares digests only, and the signature of an old version stays good (E-055), so whoever can change what the address names could bring back a version
whose flaws are known. The stand-in for rpm-ostree and bootc is test_failed_updates.py's.
"""
import json

import pytest

from test_failed_updates import (BACK, BAD, GOOD, NEXT, PC, REF, ask, daily_update, dep, desk, fu, listed, on, restart, shutdown_after_bootc,      # noqa: F401
                                 started, told, v)
from tgos.dashboard import notice

OLD, NEW = v("0.1.9"), v("0.1.10")
CLEANUP = ["rpm-ostree", "cleanup", "--pending"]


def pc_with(fu, *others, running=NEW):
    return on(fu, PC([dep(running, GOOD, booted=True), *others]))


def said(fu, prio=None):
    return [m for p, m in fu.logged if prio in (None, p)]


# --- the daily update ---------------------------------------------------------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("old", ["0.1.9", "0.1.1", "0.0.99"])
def test_an_older_version_is_removed_again(fu, old):
    pc = pc_with(fu)
    assert daily_update(fu, pc, BAD, v(old)) == 0
    assert pc.next_start() == GOOD and CLEANUP in pc.calls and not any(d.get("staged") for d in pc.deps)
    line = next(m for m in said(fu, 4) if m.startswith("the update loaded version"))
    assert f"{v(old)} (ghcr.io/" in line and f"is older than the running version, {NEW}" in line and "It was removed again; an older version does not come by itself" in line
    assert "failed" not in line


@pytest.mark.parametrize("new", ["0.1.11", "0.2.0", "1.0.0", "0.1.10"])
def test_a_newer_version_and_another_build_of_the_same_number_stay(fu, new):
    """0.1.10 is newer than 0.1.9, although "10" sorts before "9". Developer builds all have the number of the last release."""
    pc = pc_with(fu)
    daily_update(fu, pc, BAD, v(new))
    assert pc.next_start() == BAD and listed(fu) == []


def test_ten_is_newer_than_nine(fu):
    pc = pc_with(fu, running=OLD)
    daily_update(fu, pc, BAD, NEW)
    assert pc.next_start() == BAD and listed(fu) == []


@pytest.mark.parametrize("base", ["20261101", "20261231"])
def test_the_bazzite_bases_date_does_not_matter(fu, base):
    """A take-back is a new version with a higher number, perhaps on an older base (D-088)."""
    pc = pc_with(fu)
    daily_update(fu, pc, BAD, v("0.1.9", base))
    assert pc.next_start() == GOOD
    daily_update(fu, pc, NEXT, v("0.1.11", base))
    assert pc.next_start() == NEXT


@pytest.mark.parametrize("running, new", [("45.20261207", OLD), (NEW, "45.20261101"), (NEW, ""), ("", OLD)], ids=["from-stock-bazzite", "to-stock-bazzite", "no-version", "running-no-version"])
def test_without_two_tgos_numbers_nothing_is_removed(fu, running, new):
    pc = pc_with(fu, running=running)
    daily_update(fu, pc, BAD, new)
    assert pc.next_start() == BAD and listed(fu) == []


@pytest.mark.parametrize("ref", ["ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos-dev:latest", "ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos:0.1.9",
                                 "ostree-unverified-registry:ghcr.io/mattgrass2001-bit/tgos-nvidia:stable"])
def test_another_address_is_a_persons_choice(fu, ref):
    """`ujust tgos-updates dev`, `hold` or `nvidia` loaded a version of another address, and an update then loads that address's newest one."""
    pc = pc_with(fu)
    fu.main(["x", "before", "uupd"])
    pc.update(BAD, OLD)
    pc.deps[0]["container-image-reference"] = ref
    fu.main(["x", "after", "uupd"])
    assert pc.next_start() == BAD and listed(fu) == []


def test_the_same_address_in_another_form_is_the_same_address(fu):
    """An installation from Bazzite may follow the address without the signature rule's form (ostree-unverified-registry)."""
    pc = pc_with(fu)
    fu.main(["x", "before", "uupd"])
    pc.update(BAD, OLD)
    pc.deps[0]["container-image-reference"] = "ostree-unverified-registry:" + REF.split("docker://")[1]
    fu.main(["x", "after", "uupd"])
    assert pc.next_start() == GOOD


def test_it_is_removed_every_day_and_the_next_version_comes(fu):
    pc = pc_with(fu, dep(OLD, BAD))
    for unit in ("uupd", "uupd-manual", "uupd"):
        daily_update(fu, pc, BAD, OLD, unit)
        assert pc.next_start() == GOOD and len(pc.deps) == 2
    assert [(e["digest"], e["by"]) for e in fu.load()] == [(BAD, "older")]
    daily_update(fu, pc, NEXT, v("0.1.11"))
    assert pc.next_start() == NEXT


def test_an_older_version_that_a_person_loaded_stays_and_comes_off_the_list(desk):
    """`sudo bootc upgrade` by hand, then the daily update."""
    pc = pc_with(desk)
    daily_update(desk, pc, BAD, OLD)
    assert listed(desk) == [BAD]
    pc.update(BAD, OLD)
    daily_update(desk, pc, BAD, OLD)
    assert pc.next_start() == BAD
    assert any("is older than the running version" in m and "it was loaded before this update (by hand?): it stays" in m for m in said(desk, 5))
    restart(pc)
    assert desk.main(["x", "record"]) == 0 and listed(desk) == []
    daily_update(desk, pc, BAD, OLD)
    assert pc.next_start() == BAD


def test_a_version_loaded_by_hand_the_first_time_stays_too(fu):
    pc = pc_with(fu)
    pc.update(BAD, OLD)
    daily_update(fu, pc, BAD, OLD)
    assert pc.next_start() == BAD and listed(fu) == []


def test_what_the_older_version_replaced_is_named(fu):
    """An update from yesterday that waited for the restart. Only one version can be loaded, so it went when the older one came."""
    pc = pc_with(fu)
    pc.update(NEXT, v("0.1.11"))
    daily_update(fu, pc, BAD, OLD)
    assert pc.next_start() == GOOD and any("0.1.11" in m and "is not loaded any more either" in m for m in said(fu, 4))


def test_an_older_version_that_cannot_be_removed_is_told_and_tried_again(fu):
    pc = pc_with(fu)
    pc.held = 10 ** 6
    assert daily_update(fu, pc, BAD, OLD) == 1
    assert pc.next_start() == BAD
    assert any("is older than the running version" in m and "it could not be removed again" in m for m in said(fu, 3))
    pc.held = 0
    assert daily_update(fu, pc, BAD, OLD) == 0
    assert pc.next_start() == GOOD


def test_an_older_version_that_nobody_could_look_at_is_looked_at_by_the_next_update(fu):
    """Review: rpm-ostree gave no answer after the update for so long that `after` gave up. The next update must not take the version for a person's choice."""
    pc = pc_with(fu)
    fu.main(["x", "before", "uupd"])
    pc.update(BAD, OLD)
    pc.service = False
    assert fu.main(["x", "after", "uupd"]) == 1
    pc.service = True
    assert daily_update(fu, pc, BAD, OLD) == 0
    assert pc.next_start() == GOOD and listed(fu) == [BAD]


def test_the_same_for_an_update_that_was_loaded_by_hand_before(fu):
    pc = pc_with(fu)
    pc.update(BAD, OLD)
    fu.main(["x", "before", "uupd"])
    pc.service = False
    assert fu.main(["x", "after", "uupd"]) == 1
    pc.service = True
    daily_update(fu, pc, BAD, OLD)
    assert pc.next_start() == BAD


def test_without_a_note_from_before_the_update_nothing_is_compared(fu):
    """Review: `before` failed, and a person may have loaded the older version."""
    pc = pc_with(fu)
    pc.update(BAD, OLD)
    assert fu.main(["x", "after", "uupd"]) == 0
    assert pc.next_start() == BAD and listed(fu) == []


def test_what_a_person_left_meanwhile_stays_on_the_list(fu, monkeypatch):
    """`ujust tgos-updates back` writes the list while `after` waits for rpm-ostree."""
    pc = pc_with(fu)
    settled = fu.settled

    def meanwhile(patient=True):
        fu.save([{"digest": NEXT, "by": "user"}])
        return settled(patient)
    monkeypatch.setattr(fu, "settled", meanwhile)
    daily_update(fu, pc, BAD, OLD)
    assert [(e["digest"], e["by"]) for e in fu.load()] == [(NEXT, "user"), (BAD, "older")]


def test_a_full_disk_does_not_keep_it_in(fu, monkeypatch):
    pc = pc_with(fu)
    monkeypatch.setattr(fu, "save", lambda entries: (_ for _ in ()).throw(OSError(28, "No space left on device")))
    assert daily_update(fu, pc, BAD, OLD) == 0
    assert pc.next_start() == GOOD and any("cannot be written" in m for m in said(fu, 4))


# --- the list -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------


def test_one_older_version_at_a_time_and_the_failed_ones_stay_on_the_list(fu):
    pc = pc_with(fu)
    failed = {"digest": "sha256:" + "d" * 64, "version": v("0.1.12"), "failed_at": "2026-12-20T00:00:00Z"}
    fu.save([failed])
    for d, old in ((BAD, OLD), (NEXT, v("0.1.8"))):
        daily_update(fu, pc, d, old)
    assert [(e["digest"], e.get("by")) for e in fu.load()] == [(failed["digest"], None), (NEXT, "older")]
    daily_update(fu, pc, failed["digest"], v("0.1.12"))
    assert pc.next_start() == GOOD and any("failed its start-up health check on this PC" in m for m in said(fu, 4))


def test_after_going_back_further_the_version_is_an_ordinary_update(fu):
    """0.1.9 was refused on 0.1.10; then the person went back to 0.1.8, for which it is the newer one."""
    pc = pc_with(fu, dep(v("0.1.8"), NEXT))
    daily_update(fu, pc, BAD, OLD)
    pc.deps = [dep(v("0.1.8"), NEXT, booted=True), dep(NEW, GOOD)]
    daily_update(fu, pc, BAD, OLD)
    assert pc.next_start() == BAD


def test_back_goes_to_the_refused_older_version(fu, monkeypatch, capsys):
    """0.1.10 was taken back: the address names 0.1.9, which is still on this PC. It is a good way back, although it is on the list."""
    pc = pc_with(fu, dep(OLD, BAD))
    daily_update(fu, pc, BAD, OLD)
    ask(fu, monkeypatch, "y")
    assert fu.main(["x", "back"]) == 0
    assert "Keep 0.1.9 and skip 0.1.10?" in capsys.readouterr().out and pc.next_start() == BAD
    assert (GOOD, "user") in [(e["digest"], e["by"]) for e in fu.load()]
    restart(pc)
    fu.main(["x", "record"])
    assert listed(fu) == [GOOD]


def test_a_refused_version_that_then_fails_here_is_listed_as_failed(fu):
    pc = pc_with(fu, dep(OLD, BAD))
    daily_update(fu, pc, BAD, OLD)
    pc.journal = BACK
    fu.main(["x", "record"])
    assert [(e["digest"], e.get("by")) for e in fu.load()] == [(BAD, None)]


def test_released_versions_find_only_what_failed_or_was_left_here_under_entries(fu):
    """0.1.8 to 0.1.10 skip everything under "entries" as a version that failed here. One of them may be the version to go back to, and the offered one a good update for it (D-377)."""
    pc = pc_with(fu)
    fu.save([{"digest": NEXT, "version": v("0.1.12")}, {"digest": "sha256:" + "d" * 64, "version": v("0.1.13"), "by": "user"}])
    daily_update(fu, pc, BAD, OLD)
    doc = json.loads(fu.STATE.read_text())
    assert doc["format"] == "tgos-failed-updates/1" and [e["digest"] for e in doc["entries"]] == [NEXT, "sha256:" + "d" * 64]
    assert [e["digest"] for e in doc["offered"]] == [BAD] and listed(fu) == [NEXT, "sha256:" + "d" * 64, BAD]
    pc.journal, pc.deps = BACK, [dep(NEW, GOOD, booted=True), dep(OLD, BAD)]
    fu.main(["x", "record"])                                # loaded by hand, and it failed here: now it is one for them too
    assert [e["digest"] for e in json.loads(fu.STATE.read_text())["entries"]][-1] == BAD and "offered" not in [k for k, x in json.loads(fu.STATE.read_text()).items() if x]


# --- what the person is told -------------------------------------------------------------------------------------------------------------------------------------------------------


def test_the_person_is_told_once_at_the_next_start(desk):
    pc = pc_with(desk)
    daily_update(desk, pc, BAD, OLD)
    kept = pc.deps
    assert started(desk, kept) == ("older_offered", "0.1.9", "0.1.10")
    say = notice.update_notice_for(told(desk))
    assert say.title == "TGOS did not install an older version" and "An update offered 0.1.9, and this PC runs 0.1.10." in say.body and say.page == "updates"
    assert started(desk, kept)[0] == "none"
    daily_update(desk, on(desk, pc), BAD, OLD)              # the next day, the same offer
    assert started(desk, kept)[0] == "none"
    daily_update(desk, on(desk, pc), NEXT, v("0.1.8"))      # another one
    assert started(desk, kept) == ("older_offered", "0.1.8", "0.1.10")


def test_an_offer_that_was_made_to_another_version_is_a_new_one(desk):
    """The person went back since, or the list came from a backup."""
    pc = pc_with(desk)
    desk.save([{"digest": BAD, "version": OLD, "image": REF, "by": "older", "told": True, "came_back_to": v("0.1.11"), "failed_at": "2026-12-01T04:00:00Z"}])
    daily_update(desk, pc, BAD, OLD)
    assert pc.next_start() == GOOD and any(f"is older than the running version, {NEW}" in m for m in said(desk, 4)), said(desk, 4)
    assert started(desk, pc.deps) == ("older_offered", "0.1.9", "0.1.10") and started(desk, pc.deps)[0] == "none"


def test_a_version_that_failed_here_is_not_called_only_an_older_one(desk):
    """It failed when 0.1.8 ran, and 0.1.10 runs now: that it did not start here is the more important word, and one that outlives the next newer version."""
    pc = pc_with(desk)
    desk.save([{"digest": BAD, "version": OLD, "image": REF, "came_back_to": v("0.1.8"), "failed_at": "2026-12-01T04:00:00Z"}])
    daily_update(desk, pc, BAD, OLD)
    assert pc.next_start() == GOOD and [(e["digest"], e.get("by"), e["came_back_to"]) for e in desk.load()] == [(BAD, None, v("0.1.8"))]


def test_a_more_important_word_goes_first_and_the_offer_is_told_at_the_start_after_it(desk):
    pc = pc_with(desk)
    daily_update(desk, pc, BAD, OLD)
    new = [dep(NEW, GOOD, booted=True), dep(v("0.1.11"), NEXT)]
    assert started(desk, new, journal=BACK)[0] == "went_back"
    assert started(desk, new)[0] == "older_offered"


def test_an_offer_that_is_not_older_any_more_is_not_told(desk):
    pc = pc_with(desk)
    daily_update(desk, pc, BAD, OLD)
    assert started(desk, [dep(v("0.1.8"), NEXT, booted=True)])[0] == "none"


def test_an_offer_before_a_newer_version_came_is_not_told(desk):
    """Review: 0.1.9 one day, 0.1.11 the next, and only then a restart."""
    pc = pc_with(desk)
    daily_update(desk, pc, BAD, OLD)
    daily_update(desk, pc, NEXT, v("0.1.11"))
    assert listed(desk) == []
    new = [dep(v("0.1.11"), NEXT, booted=True), dep(NEW, GOOD)]
    assert started(desk, new)[0] == "updated" and started(desk, new)[0] == "none"


def test_an_update_that_brings_nothing_does_not_forget_the_offer(desk):
    """No network the next day: nothing is loaded, which says nothing about the address."""
    pc = pc_with(desk)
    daily_update(desk, pc, BAD, OLD)
    daily_update(desk, pc, GOOD, NEW)
    assert started(desk, pc.deps)[0] == "older_offered"


def test_an_offer_that_cannot_be_marked_as_told_is_told_and_the_journal_says_what_failed(desk, monkeypatch):
    pc = pc_with(desk)
    daily_update(desk, pc, BAD, OLD)
    monkeypatch.setattr(desk, "save", lambda entries: (_ for _ in ()).throw(OSError(28, "No space left on device")))
    assert started(desk, pc.deps)[0] == "older_offered"
    assert any("the message about the older version comes again at the next start" in m for m in said(desk, 4)) and not any("the note for the desktop" in m for m in said(desk))


def test_the_notice_without_versions_still_reads_well():
    say = notice.update_notice_for({"format": notice.UPDATE_FORMAT, "kind": "older_offered", "left": "", "now": None})
    assert "An update offered an older version, and this PC runs a newer one." in say.body


def test_status_says_why_it_is_skipped_and_offers_the_way_back(fu):
    pc = pc_with(fu, dep(OLD, BAD))
    daily_update(fu, pc, BAD, OLD)
    f = fu.facts()
    assert len(f["skipped"]) == 1 and f["skipped"][0].startswith(f"0.1.9 ({BAD[7:19]}), older than 0.1.10, which ran here when an update offered it on 20")
    assert f["back"]["possible"] is True and f["back"]["keep"] == "0.1.9" and f["back"]["done"] is False and f["back"]["failed"] is False


# --- at a shutdown -------------------------------------------------------------------------------------------------------------------------------------------------------------------------


def test_at_a_shutdown_ostree_is_told_not_to_write_it(fu):
    """bootc names the loaded version, and `before` noted the running one."""
    pc = pc_with(fu)
    assert shutdown_after_bootc(fu, pc, BAD, OLD) == 0
    assert ["ostree", "admin", "lock-finalization"] in pc.calls and pc.next_start() == GOOD
    assert any("is older than the running version" in m and "It does not start: the PC shuts down" in m for m in said(fu, 4))


@pytest.mark.parametrize("entries, waits", [([], False), ([{"digest": NEXT, "by": "older", "version": OLD}], False), ([{"digest": NEXT}], True)], ids=["nothing", "an older one", "a failed one"])
def test_a_shutdown_waits_for_rpm_ostree_only_when_a_version_failed_here(fu, entries, waits):
    """Review: without that every PC would wait up to two minutes when it is switched off during an update by rpm-ostree."""
    pc = pc_with(fu)
    fu.save(entries)
    fu.main(["x", "before", "uupd"])
    pc.state, pc.working, pc.units = "stopping", {"steps": 40, "update": (BAD, OLD)}, {"rpm-ostreed.service"}
    pc.calls.clear()
    assert fu.main(["x", "after", "uupd"]) == 0
    assert (fu.clock["now"] > 1000) is waits and (["rpm-ostree", "status", "--json"] in pc.calls) is waits


def test_at_a_shutdown_a_listed_older_version_is_known_by_its_digest(fu):
    """With added packages bootc names no version, only the image's digest (built_on)."""
    pc = pc_with(fu)
    daily_update(fu, pc, BAD, OLD)
    fu.main(["x", "before", "uupd"])
    pc.update(BAD, OLD)
    pc.deps[0]["requested-packages"] = ["cowsay"]
    pc.state, pc.service = "stopping", False
    assert fu.main(["x", "after", "uupd"]) == 0
    assert pc.next_start() == GOOD


def test_the_other_updaters_note_keeps_the_running_version(fu):
    """Review: two updaters at once, and a shutdown on bootc's path while the second one works."""
    pc = pc_with(fu)
    fu.main(["x", "before", "uupd"])
    pc.update(BAD, OLD)
    fu.before_file("uupd-manual").write_text("\n".join([BAD, "{}", json.dumps({"version": NEW, "container-image-reference": REF})]) + "\n")
    fu.main(["x", "after", "uupd"])
    note = fu.before_file("uupd-manual").read_text().splitlines()
    assert note[:2] == ["", ""] and json.loads(note[2])["version"] == NEW
    pc.update(BAD, OLD)
    pc.state, pc.service = "stopping", False
    fu.main(["x", "after", "uupd-manual"])
    assert pc.next_start() == GOOD


def test_at_a_shutdown_a_newer_version_is_written(fu):
    pc = pc_with(fu)
    assert shutdown_after_bootc(fu, pc, BAD, v("0.1.11")) == 0
    assert ["ostree", "admin", "lock-finalization"] not in pc.calls and pc.next_start() == BAD


@pytest.mark.parametrize("third", ["", "{", "[]", "null", '{"version": 7}'])
def test_a_damaged_note_of_the_running_version_removes_nothing(fu, third):
    pc = pc_with(fu)
    fu.main(["x", "before", "uupd"])
    f = fu.before_file("uupd")
    f.write_text("\n".join([*f.read_text().splitlines()[:2], third]) + "\n")
    pc.update(BAD, OLD)
    pc.state, pc.service = "stopping", False
    assert fu.main(["x", "after", "uupd"]) == 0 and pc.next_start() == BAD


def test_the_note_names_the_running_version(fu):
    pc_with(fu)
    fu.main(["x", "before", "uupd"])
    assert json.loads(fu.before_file("uupd").read_text().splitlines()[2]) == {"version": NEW, "container-image-reference": REF}
