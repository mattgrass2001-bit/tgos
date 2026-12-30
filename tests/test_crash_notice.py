"""E-520, D-251: `tgos-dashboard --crash-notice` tells each person once, in plain words, that the whole PC crashed.

The reports here come from the program that writes them (tgos-crash-report), run on made-up dumps as in test_crash_report.py, or are changed copies."""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

import pytest

from test_crash_report import BUTTON, FATAL, FLOOD, HOT, WATCHDOG, NOTED, NOW, NULL, OLD, PC, REPO, lines_of, noted_on_boot, panic
from tgos import problems
from tgos.dashboard import notice
from tgos.dashboard.__main__ import main, parse_args

DAY = 86400
STAYS_OFF = " If it crashes again, it won't restart by itself: hold the power button to turn it off. One normal restart sets that back. Click to see the report."
HARDWARE = ("0 Kernel panic - not syncing: Fatal machine check", FATAL[1])


@pytest.fixture
def pc(tmp_path, monkeypatch):
    monkeypatch.setenv("TZ", "America/Chicago")
    time.tzset()
    (tmp_path / "pc").mkdir()
    yield PC(tmp_path / "pc", monkeypatch)
    monkeypatch.undo()
    time.tzset()


def read(path: Path):
    """sources.read_root_json without its test of the owner (these files are the test's own)."""
    return json.loads(path.read_text()), "", ""


def crash(pc, *lines, at=0, kind="Panic", state="open", ends=0, version="0.1.10", armed=True):
    """One crash `at` seconds after the first, and the start after it."""
    pc.clock = NOW + at
    pc.session.unlink(missing_ok=True)
    (pc.root / "var/lib/tgos/crash/armed").unlink(missing_ok=True)
    pc.before(state, ends, armed=armed, version=version)
    pc.crashed(panic(*(lines or (*NULL, *FATAL)), kind=kind, at=int(NOW) - 60 + at))
    pc.collect()


def found(pc):
    return notice.crashes(pc.root / "var/lib/tgos/problems", read)


def say(pc, version="0.1.10", now=NOW, stopped=False, told=()):
    got = notice.crash_notice_for(found(pc), version, now, frozenset(told), stopped)
    return got and (got[0].title, got[0].body)


def test_a_panic(pc):
    crash(pc)
    assert say(pc) == ("This PC crashed and had to restart",
                       "The system hit an error on December 22 at 15:37 and stopped. Anything you hadn't saved is gone. If it was just this once, you don't need to do anything. Click to see the report.")
    n, report = notice.crash_notice_for(found(pc), "0.1.10", NOW)
    assert n.page == "problems" and n.on_screen == notice.STAYS and report == "system-crash-20261222T213754Z"


def test_an_error_and_then_no_shutdown(pc):
    crash(pc, *NULL, kind="Oops")
    assert say(pc) == ("This PC stopped without being shut down",
                       "The system hit an internal error on December 22 at 15:37, and after that the PC stopped. That error can be why. Click to see the report.")


def test_crashes_of_one_version_are_counted_and_name_the_way_back(pc):
    crash(pc)
    crash(pc, at=DAY)
    crash(pc, at=-9 * DAY, version="0.1.9")                                      # long before it
    crash(pc, at=3 * DAY)
    title, body = say(pc, now=NOW + 3 * DAY)
    assert title == "This PC has crashed 3 times since December 22"
    assert body == ("The last time was on December 25 at 15:37. If it began with the update to TGOS 0.1.10, the Updates page says whether this PC can go back. "
                    "If not, check for heat and overclocking. Click to see what to do.")
    assert say(pc, version="0.1.11", now=NOW + 3 * DAY)[0] == "This PC crashed and had to restart"        # another version runs now: no word about going back


def test_only_crashes_of_the_running_version_are_counted_and_none_of_a_shutdown(pc):
    crash(pc)
    crash(pc, at=DAY)
    crash(pc, at=2 * DAY, state="stopping")
    crash(pc, at=3 * DAY)
    assert say(pc, now=NOW + 3 * DAY)[0] == "This PC has crashed 3 times since December 22"
    crash(pc, at=4 * DAY, version="0.1.9")
    assert say(pc, now=NOW + 4 * DAY)[0] == "This PC crashed and had to restart"


def test_a_hardware_error_wins_over_the_count(pc):
    crash(pc)
    crash(pc, *HARDWARE, at=DAY)
    title, body = say(pc, now=NOW + DAY)
    assert title == "This PC stopped because of a hardware error"
    assert body == ("It has crashed 2 times since December 22, and the hardware reported an error. That's usually an overclock, a memory profile (XMP or EXPO), heat, the power supply or a failing part. "
                    "Click to see what to do.")
    assert say(pc, version="0.1.11", now=NOW + DAY)[1].startswith("It was on December 23 at 15:37. That's usually an overclock,")


@pytest.mark.parametrize("version", ["0.1.10", "0.1.9"])
def test_a_hardware_error_is_told_also_if_another_crash_came_after_it(pc, version):
    """Faulty hardware shows as different crashes, and only one of them says what it is. Told once, it does not hide a later crash."""
    crash(pc, *HARDWARE)
    crash(pc, at=600, version=version)
    n, report = notice.crash_notice_for(found(pc), version, NOW + 700)
    assert n.title == "This PC stopped because of a hardware error" and report == "system-crash-20261222T213754Z"
    assert n.body.startswith("It crashed 2 times on December 22, and the hardware reported an error." if version == "0.1.10" else "It was on December 22 at 15:37.")
    assert notice.crash_notice_for(found(pc), version, NOW + 700, frozenset([report]))[0].title == ("This PC crashed 2 times on December 22" if version == "0.1.10" else "This PC crashed and had to restart")


def sudden_end(pc, *bits, at=0, last=None):
    """A start that ended without a shutdown and without a dump, `at` seconds after the first. `bits`: what the PC noted about it."""
    pc.clock = NOW + at
    pc.session.unlink(missing_ok=True)
    pc.before("open")
    pc.kernel_said, pc.last_line = [NOTED.format(1, x) for x in bits], {OLD: last or pc.clock - 60}
    for listed in (pc.root / "sys/firmware/efi/efivars").iterdir():               # a new start lists no dump that was deleted in the one before
        listed.unlink()
    pc.collect()


@pytest.mark.parametrize("bits, title, body", [
    ((HOT, BUTTON), "This PC switched itself off because it got too hot", "Anything you hadn't saved is gone. Check that all fans turn, that no dust blocks the air and that the PC has room around it. Click to see what to do."),
    ((FLOOD,), "This PC stopped because of a hardware error", "That's usually an overclock, a memory profile (XMP or EXPO), heat, the power supply or a failing part. Click to see what to do."),
    ((WATCHDOG, BUTTON), "This PC froze and restarted itself", "Anything you hadn't saved is gone. Click to see what to do."), ((BUTTON,), None, None)])
def test_a_pc_that_went_off_because_of_its_hardware_is_told(pc, tmp_path, bits, title, body):
    """E-760, D-389: nobody saw a crash screen, and the page Problems is not where a player looks first. A freeze, a power loss and the power button need no notice (D-251)."""
    sudden_end(pc, *bits)
    assert say(pc) == (title and (title, body))
    assert run(pc, tmp_path / "anna") == ([title] if title else []) and run(pc, tmp_path / "anna") == []


def disk_stopped(pc, *bits, at=0):
    """A start in which the disk stopped saving files and that was switched off after it, `at` seconds after the first."""
    noted_on_boot(pc, OLD, at=NOW - 60 + at)
    sudden_end(pc, *bits, at=at, last=NOW - 120 + at)


def test_a_disk_that_stopped_saving_files_is_told_and_what_to_do_first(pc, tmp_path):
    disk_stopped(pc)
    n, report = notice.crash_notice_for(found(pc), "0.1.10", NOW)
    assert (n.title, n.body) == ("The disk stopped saving files", "Copy your important files from the disk that TGOS is on to another one now: it or its cable may be failing. Something went wrong while saving on December 22 at about 15:37, "
                                 "so TGOS stopped writing to it to protect your files. What you did after that isn't saved. Click to see what to do.")
    assert n.urgent and n.on_screen == notice.STAYS and n.page == "problems" and report == "system-crash-20261222T213754Z"
    assert say(pc, stopped=True)[1] == n.body                                    # what the next crash would do can wait
    assert run(pc, tmp_path / "anna") == [n.title] and run(pc, tmp_path / "anna") == [] and run(pc, tmp_path / "anna", now=NOW + DAY) == []


def test_with_two_disks_the_notice_says_which_one(pc):
    disk_stopped(pc)
    noted_on_boot(pc, OLD, at=NOW + 3 * DAY, kind="home-read-only")
    sudden_end(pc, at=3 * DAY, last=NOW + 3 * DAY - 60)
    title, body = say(pc, now=NOW + 3 * DAY)
    assert title == "The disk stopped saving files again" and body.startswith("Copy your important files from the disk with your home folder to another one now: it or its cable may be failing.")
    longest = body.replace("December 25", "September 25").replace("December 22", "September 22").replace("happened 2", "happened 10")
    assert len(longest) <= 345 and "happened 10 times since September 22" in longest
    said = say(pc, now=NOW + 20 * DAY)[1]                                        # in the new year
    assert "on December 25, 2026, at about " in said and "since December 22. " in said and len(said) + 3 <= 345                      # with September twice, and 10 times


def test_a_disk_is_told_however_long_the_pc_was_off(pc, tmp_path):
    """An old crash is no news after a week. The disk still fails, and the person goes on using it."""
    noted_on_boot(pc, OLD, at=NOW - 60)
    sudden_end(pc, at=400 * DAY, last=NOW - 120)                                 # the next start, more than a year later
    later = NOW + 400 * DAY
    assert "on December 22, 2026, at about 15:37, so TGOS" in say(pc, now=later)[1]
    assert run(pc, tmp_path / "anna", now=later) == ["The disk stopped saving files"] and run(pc, tmp_path / "anna", now=later) == []


def test_an_account_that_is_new_hears_of_no_disk_of_months_ago(pc, tmp_path):
    """It was told to copy its important files now, before it had any. The disk can have been replaced long ago."""
    disk_stopped(pc)
    crash(pc, at=600)
    assert say(pc, now=NOW + 29 * DAY)[0] == "The disk stopped saving files" and say(pc, now=NOW + 31 * DAY) is None
    assert run(pc, tmp_path / "new", now=NOW + 90 * DAY) == []


def test_a_report_about_a_disk_from_before_that_note_counts_from_its_own_time(pc):
    disk_stopped(pc)
    for saved in (None, True, "x", -5, NOW - 90 * DAY):
        for f in (pc.root / "var/lib/tgos/problems").glob("*.json"):
            data = json.loads(f.read_text())
            data["crash"].pop("saved", None)
            f.write_text(json.dumps(data | {"crash": data["crash"] | ({} if saved is None else {"saved": saved})}))
        assert say(pc, now=NOW + 29 * DAY)[0] == "The disk stopped saving files" and say(pc, now=NOW + 31 * DAY) is None, saved


def test_a_disk_that_does_it_again_is_told_again_and_how_often(pc, tmp_path):
    disk_stopped(pc)
    disk_stopped(pc, at=DAY)
    assert run(pc, tmp_path / "anna", now=NOW + DAY) == ["The disk stopped saving files again"] and run(pc, tmp_path / "anna", now=NOW + DAY) == []        # two bad starts, one notice
    disk_stopped(pc, at=2 * DAY)
    assert say(pc, now=NOW + 2 * DAY)[1].endswith(" It's happened 3 times since December 22. Click to see what to do.") and run(pc, tmp_path / "anna", now=NOW + 2 * DAY)
    disk_stopped(pc, at=12 * DAY)
    assert say(pc, now=NOW + 12 * DAY)[0] == "The disk stopped saving files"     # nothing for a week before that


def test_the_disk_goes_before_a_crash_and_a_hot_pc(pc, tmp_path):
    disk_stopped(pc, HOT)
    crash(pc, at=600)
    crash(pc, *HARDWARE, at=1200)
    assert run(pc, tmp_path / "anna", now=NOW + 1300) == ["The disk stopped saving files"] and not run(pc, tmp_path / "anna", now=NOW + 1300)
    crash(pc, at=2 * DAY)
    assert say(pc, now=NOW + 2 * DAY, told=[c["id"] for c in found(pc)[1:]])[0].startswith("This PC has crashed ")


def test_a_crash_whose_log_the_bios_keeps_is_told(pc):
    pc.before("open")
    pc.crashed(panic(*NULL, *FATAL))
    pc.firmware, pc.last_line = {}, {OLD: NOW - 60}
    pc.collect()
    assert say(pc) == ("This PC stopped without being shut down", "The system hit an error, and the PC stopped. Anything you hadn't saved is gone. Click to see what to do.")


def test_crashes_with_an_older_version_too_are_no_single_one(pc):
    """It crashes with an update, the person goes back, and it crashes again: "you don't need to do anything" is wrong then, and going back is no way out."""
    for n in range(5):
        crash(pc, at=n * DAY, version="0.1.11")
    title, body = say(pc, now=NOW + 4 * DAY)
    assert title == "This PC crashed and had to restart" and "This PC was running TGOS 0.1.11, and runs 0.1.10 now. The PC has crashed 5 times since December 22. Click to see what to do." in body
    crash(pc, at=5 * DAY)
    title, body = say(pc, now=NOW + 5 * DAY)
    assert "The PC has crashed 6 times since December 22." in body and "just this once" not in body
    crash(pc, at=30 * DAY)
    assert "just this once" not in say(pc, now=NOW + 30 * DAY)[1] and say(pc, version="0.1.12", now=NOW + 30 * DAY)[1].count("just this once") == 1      # the others are long ago


def test_the_count_does_not_begin_again_with_the_version_that_the_person_went_back_to(pc):
    """With one more crash it said "has crashed 2 times" after "6 times" the day before, and asked whether it began with the version that the person had gone back to."""
    for n in range(7):
        crash(pc, at=n * DAY, version="0.1.11" if n < 5 else "0.1.10")
    title, body = say(pc, now=NOW + 6 * DAY)
    assert title == "This PC has crashed 7 times since December 22"
    assert body == "The last time was on December 28 at 15:37. It happened with another version of TGOS too, so it's probably not an update. Check for heat and overclocking. Click to see what to do."
    crash(pc, at=20 * DAY)
    assert say(pc, now=NOW + 20 * DAY)[0] == "This PC has crashed 3 times since December 27"      # the others are long ago


def test_one_crash_with_the_version_before_does_not_hide_the_way_back(pc):
    crash(pc, version="0.1.9")
    for n in range(4, 7):
        crash(pc, at=n * DAY)
    title, body = say(pc, now=NOW + 6 * DAY)
    assert title == "This PC has crashed 4 times since December 22" and "If it began with the update to TGOS 0.1.10, the Updates page says whether this PC can go back." in body


def test_a_full_memory_is_the_advice_also_across_an_update(pc):
    full = ("0 Kernel panic - not syncing: System is deadlocked on memory", FATAL[1])
    for n in range(4):
        crash(pc, *full, at=n * DAY, version="0.1.9" if n < 2 else "0.1.10")
    assert "Close big programs before you play" in say(pc, now=NOW + 3 * DAY)[1]


def test_old_crashes_are_not_told_again_after_many_freezes(pc, tmp_path):
    """Their names fell out of the list of what a person was told, while their reports were still there."""
    for n in range(8):
        crash(pc, at=n * 600)
    assert len(run(pc, tmp_path / "anna")) == 1
    for n in range(8, 34):
        sudden_end(pc, WATCHDOG, at=n * 600)
        assert run(pc, tmp_path / "anna") == ["This PC froze and restarted itself"]
    assert run(pc, tmp_path / "anna") == []


@pytest.mark.parametrize("bits", [(HOT,), (FLOOD,), (WATCHDOG,)])
def test_a_crash_after_another_sudden_end_is_not_just_this_once(pc, tmp_path, bits):
    """Yesterday the person read to check the fans; today "you don't need to do anything" would be wrong."""
    sudden_end(pc, *bits)
    assert len(run(pc, tmp_path / "anna")) == 1
    pc.kernel_said = []
    crash(pc, at=DAY)
    title, body = say(pc, now=NOW + DAY, told={c["id"] for c in found(pc)[1:]})
    assert title == "This PC crashed and had to restart" and "just this once" not in body and body.endswith("Anything you hadn't saved is gone. Click to see what to do.")
    crash(pc, at=30 * DAY)
    assert "just this once" in say(pc, version="0.1.12", now=NOW + 30 * DAY)[1]


def test_after_a_hardware_error_and_another_crash_the_next_one_can_stop_the_pc(pc):
    crash(pc, *HARDWARE)
    crash(pc, at=3600, ends=2)
    title, body = say(pc, now=NOW + 3700, stopped=True)
    assert title == "This PC stopped because of a hardware error" and "it won't restart by itself: hold the power button" in body and len(body) <= notice.BODY


def test_crashes_of_one_day_are_not_since_a_day(pc):
    crash(pc)
    crash(pc, at=600)
    title, body = say(pc, now=NOW + 700)
    assert title == "This PC crashed 2 times on December 22" and body.startswith("The last time was at 15:47. ")


def test_freezes_push_no_crash_log_out_and_the_count_says_that_it_can_be_too_low(pc):
    """Nine crashes and as many freezes: five of the logs were gone, and "crashed 5 times since December 24" was wrong in both."""
    for n in range(9):
        crash(pc, at=2 * n * 600)
        sudden_end(pc, WATCHDOG, at=(2 * n + 1) * 600)
    folder = pc.root / "var/lib/tgos/problems"
    assert len(list(folder.glob("*.raw"))) == 9 and len(found(pc)) == 18
    pc.kernel_said = []
    crash(pc, at=18 * 600)
    assert say(pc, now=NOW + 11000)[0] == "This PC crashed at least 10 times on December 22"
    for n in range(19, 25):
        sudden_end(pc, WATCHDOG, at=n * 600)
    assert len(list(folder.glob("*.raw"))) == 10 and len(found(pc)) == 20


def test_ten_kept_reports_are_at_least_ten_crashes(pc):
    for n in range(12):
        crash(pc, at=600 * n)
    assert len(found(pc)) == notice.REPORTS_KEPT == pc.prog.KEEP and say(pc, now=NOW + 7300)[0] == "This PC crashed at least 10 times on December 22"


def test_another_version_than_the_one_that_crashed_is_named(pc):
    """An update crashes at each start, and GRUB takes the older version: that is when the player has to know which one it was."""
    crash(pc, version="0.1.11")
    assert " This PC was running TGOS 0.1.11, and runs 0.1.10 now. " in say(pc)[1] and "was running" not in say(pc, version="0.1.11")[1] and "was running" not in say(pc, version="")[1]


def test_where_the_memory_ran_out_each_time_the_advice_is_about_that(pc):
    full = ("0 Kernel panic - not syncing: System is deadlocked on memory", FATAL[1])
    crash(pc, *full)
    crash(pc, *full, at=DAY)
    assert "Close big programs before you play" in say(pc, now=NOW + DAY)[1] and "overclocking" not in say(pc, now=NOW + DAY)[1]
    crash(pc, at=2 * DAY)
    assert "overclocking" in say(pc, now=NOW + 2 * DAY)[1]


def test_every_notice_fits_on_the_screen(pc):
    """Plasma shows three lines of a title and eight of a body, and nothing says that more follows (E-760)."""
    reasons, seen = [*pc.prog.REASONS, "too_hot", "watchdog", "unread", "disk"], set()
    for reason in reasons:
        for panics in (True, False):
            for n in (1, 2, 10):
                for theirs in ("0.1.10-dev.20261222", "0.1.9-dev.20261222", ""):
                    rows = [{"id": f"system-crash-202609{29 - x:02d}T213754Z", "when": NOW - 84 * DAY - x * 60 * (1 if n == 2 else 1440), "notice": True, "panic": panics, "reason": reason, "version": theirs,
                             "last_restart": True, "saved": NOW - 84 * DAY} for x in range(n)]
                    for stopped in (True, False):
                        rows = [{**r, "home": stopped} for r in rows]                       # the longer name of the disk with one of them
                        got, _ = notice.crash_notice_for(rows, "0.1.10-dev.20261222", NOW - 84 * DAY, stopped=stopped)
                        seen.add(got.title)
                        assert len(got.title) <= 80 and len(got.body) <= 345 and re.search(r"Click to see (the report|what to do)\.$", got.body) and "TGOS can't" not in got.body, got
    assert len(seen) == 9


@pytest.mark.parametrize("began, crashed_at, login", [(-40 * DAY, 0, -40 * DAY), (73 * 365 * DAY, 73 * 365 * DAY, 0)], ids=["the clock's battery is empty", "the clock stood in 2099"])
def test_a_crash_is_told_and_shown_whatever_the_clock_says(pc, began, crashed_at, login):
    """At the login the network may not have set the time yet. And root's own report is not refused because its time lies ahead."""
    pc.clock = NOW + login
    pc.before("open")
    pc.crashed(panic(*NULL, *FATAL, at=int(NOW) + crashed_at))
    pc.collect()
    folder = pc.root / "var/lib/tgos/problems"
    folder.chmod(0o755)
    shown, bad = problems.read_folder(folder, os.geteuid(), by_root=True)
    assert say(pc, now=NOW + login)[0] == shown[0].title == "This PC crashed and had to restart" and bad == []


def test_an_error_that_stopped_nothing_is_not_counted_as_a_crash(pc):
    crash(pc)
    crash(pc, *NULL, kind="Oops", at=DAY)
    assert say(pc, now=NOW + DAY)[0] == "This PC stopped without being shut down"
    crash(pc, at=2 * DAY)
    assert say(pc, now=NOW + 2 * DAY)[0] == "This PC has crashed 2 times since December 22"


def test_that_the_next_crash_stops_the_pc_is_said_only_while_it_is_so(pc):
    """The person may log in days and shutdowns after the third crash."""
    crash(pc, ends=2)
    assert say(pc, stopped=True)[1].endswith(STAYS_OFF) and STAYS_OFF not in say(pc)[1] and "just this once" not in say(pc, stopped=True)[1]
    crash(pc, *HARDWARE, at=DAY, ends=2)
    assert STAYS_OFF not in say(pc, now=NOW + DAY, stopped=True)[1]                    # the kernel restarts the PC after a hardware error in any case


@pytest.mark.parametrize("answer, stopped", [("no: 3 starts in a row ended without a shutdown\n", True), ("no: 12 starts in a row ended without a shutdown\n", True), ("yes\n", False), ("no: disk\n", False),
                                             ("no: the note about the last start was damaged\n", False), ("", False), (None, False)])
def test_the_answer_for_this_start_is_read(tmp_path, answer, stopped):
    (tmp_path / "panic").write_text("0\n")
    if answer is not None:
        (tmp_path / "allow").write_text(answer)
    assert notice.stays_stopped(tmp_path / "allow", tmp_path / "panic") is stopped


@pytest.mark.parametrize("value, stopped", [("0\n", True), ("5\n", False), ("30\n", False), ("-1\n", False), (None, False)])
def test_where_this_systems_own_setting_restarts_the_pc_nothing_else_is_said(tmp_path, value, stopped):
    """kernel.panic = 5 in sysctl.d, for example: tgos-panic-restart-end leaves it alone."""
    (tmp_path / "allow").write_text("no: 3 starts in a row ended without a shutdown\n")
    if value is not None:
        (tmp_path / "panic").write_text(value)
    assert notice.stays_stopped(tmp_path / "allow", tmp_path / "panic") is stopped


@pytest.mark.parametrize("gone", [False, True])
@pytest.mark.parametrize("ends_after, then, stopped", [(3, "0\n", True), (3, "30\n", False), (3, "5\n", False), (None, None, False)])
def test_a_login_before_the_health_check_waits_for_its_end(tmp_path, ends_after, then, stopped, gone):
    """Until the check has passed kernel.panic is TGOS's own 30, noted in /run/tgos-panic-restart. Then tgos-panic-restart-end puts the system's own setting back and
    writes "ended" into the note, or deletes it where that can't be written (KI-757). After a failed check it never does (D-135), and a crash goes on restarting the PC."""
    (tmp_path / "allow").write_text("no: 3 starts in a row ended without a shutdown\n")
    for name in ("panic", "early"):
        (tmp_path / name).write_text("30\n")
    slept = []

    def sleep(seconds):
        slept.append(seconds)
        if len(slept) == ends_after:
            (tmp_path / "panic").write_text(then)
            (tmp_path / "early").unlink() if gone else (tmp_path / "early").write_text("ended\n")
    assert notice.stays_stopped(tmp_path / "allow", tmp_path / "panic", tmp_path / "early", sleep) is stopped
    assert sum(slept) == (ends_after or 120)
    initramfs = (REPO / "image/files/usr/lib/dracut/modules.d/99tgos-pin/tgos-panic-restart.sh").read_text()
    assert f"MARK={notice.EARLY_PANIC}\n" in initramfs and "WAIT=30\n" in initramfs


def test_it_is_the_collectors_own_answer(pc):
    pc.before("open", 2)
    pc.collect()
    (pc.root / "panic").write_text("0\n")
    assert notice.stays_stopped(pc.root / "run/tgos-crash/allow", pc.root / "panic")
    assert (str(notice.CRASH_ANSWER), str(notice.KERNEL_PANIC)) == ("/run/tgos-crash/allow", "/proc/sys/kernel/panic")


@pytest.mark.parametrize("ends", [0, 2])
def test_the_whole_way_from_the_reports_to_the_words(pc, tmp_path, monkeypatch, capsys, ends):
    """With the program's own places, on this made-up PC: only the clock and what puts the notice on the screen are stand-ins."""
    crash(pc, ends=ends)
    (pc.root / "panic").write_text("0\n")
    folder, sent = pc.root / "var/lib/tgos/problems", []
    folder.chmod(0o755)
    monkeypatch.setattr(notice.crashes, "__defaults__", (folder, read))
    monkeypatch.setattr(notice.stays_stopped, "__defaults__", (pc.root / "run/tgos-crash/allow", pc.root / "panic", pc.root / "early", None))
    monkeypatch.setattr(notice.running_version, "__defaults__", (pc.root / "etc/os-release",))
    assert notice.crash_main(tmp_path, {}, now=lambda: pc.clock, show=lambda n, **k: sent.append(n) or True) == 0
    assert [(n.title, n.page) for n in sent] == [("This PC crashed and had to restart", "problems")]
    assert sent[0].body.endswith(STAYS_OFF) is (ends == 2)
    crash(pc, at=9 * DAY, version="0.1.11")
    crash(pc, at=10 * DAY, version="0.1.11")
    notice.crash_main(tmp_path, {}, now=lambda: pc.clock, show=lambda n, **k: sent.append(n) or True)
    assert sent[1].title == "This PC has crashed 2 times since December 31" and "update to TGOS 0.1.11" in sent[1].body
    # and the program with which lab/edge-cases.py asks for the words on a whole PC
    of_the_lab = re.search(r'^WHAT_THE_NOTICE_SAYS = """(.+?)^"""', (REPO / "lab/edge-cases.py").read_text(encoding="utf-8"), re.M | re.S)[1]
    monkeypatch.setattr(notice, "crash_main", lambda home, env, show, real=notice.crash_main: real(home, env, now=lambda: pc.clock, show=show))
    monkeypatch.setattr("sys.path", [*sys.path])
    exec(of_the_lab, {})
    assert capsys.readouterr().out.splitlines()[-1] == sent[1].body


@pytest.mark.parametrize("how", [{"state": "stopping"}, {"armed": False}, {"kind": "Oops", "state": "stopping"}], ids=str)
def test_what_did_not_end_a_session_gives_no_notice(pc, how):
    crash(pc, *(NULL if how.get("kind") else ()), **how)
    assert len(found(pc)) == 1 and say(pc) is None


def test_a_start_that_ended_without_a_report_gives_no_notice(pc):
    pc.before("open")
    pc.collect()
    assert pc.report("unclean-end") and found(pc) == [] and say(pc) is None


@pytest.mark.parametrize("later, tells", [(-3600, True), (6.9 * DAY, True), (7.1 * DAY, False), (-40 * DAY, True)])
def test_only_a_crash_of_the_last_week_is_news(pc, later, tells):
    """-40 days: the battery of the clock is empty, so the login comes before the network has set the time."""
    crash(pc)
    assert (say(pc, now=NOW - 60 + later) is not None) is tells


@pytest.mark.parametrize("change", [{"format": "x"}, {"id": "system-crash-20260101T000000Z"}, {"crash": None}, {"crash": []}, {"crash": {"notice": 1}}, {"title": ""}, {"time": "2019-01-01T00:00:00Z"}], ids=str)
def test_a_report_of_another_shape_says_nothing(pc, change):
    crash(pc)
    f = next((pc.root / "var/lib/tgos/problems").glob("system-crash-*.json"))
    f.write_text(json.dumps({**json.loads(f.read_text()), **change}))
    assert say(pc) is None


def test_values_of_another_type_name_nothing(pc):
    crash(pc)
    f = next((pc.root / "var/lib/tgos/problems").glob("system-crash-*.json"))
    d = json.loads(f.read_text())
    f.write_text(json.dumps({**d, "crash": {"notice": True, "panic": True, "reason": ["machine_check"], "version": "a\nb", "last_restart": "yes"}}))
    assert say(pc)[0] == "This PC crashed and had to restart" and not found(pc)[0]["last_restart"] and found(pc)[0]["version"] == ""


@pytest.mark.skipif(os.geteuid() != 0, reason="needs root to make a file of another user")
def test_a_file_that_is_not_roots_is_not_used(pc, capsys):
    crash(pc)
    folder = pc.root / "var/lib/tgos/problems"
    folder.chmod(0o755)
    f = next(folder.glob("system-crash-*.json"))
    assert notice.crashes(folder)
    os.chown(f, 1000, 1000)
    assert notice.crashes(folder) == [] and "not root" in capsys.readouterr().err
    os.chown(f, 0, 0)
    f.chmod(0o666)
    assert notice.crashes(folder) == []


# --- once per crash and person ---------------------------------------------------------------------------------------------------------------
def run(pc, home: Path, shows=(True,), now=NOW, click=False, sleep=lambda s: None):
    sent, answers = [], iter(shows)

    def show(n, seconds, on_sent, on_open):
        assert seconds == 12 * 60 * 60
        ok = next(answers)
        if ok:
            on_sent()
            sent.append(n.title)
            if click:
                on_open()
        return ok
    home.mkdir(exist_ok=True)
    assert notice.crash_main(home, {}, sleep, lambda: now, lambda: found(pc), lambda: "0.1.10", show, lambda: False) == 0
    return sent


def test_each_person_is_told_once_also_days_later(pc, tmp_path):
    crash(pc)
    anna, bo = tmp_path / "anna", tmp_path / "bo"
    assert run(pc, anna) and not run(pc, anna) and not run(pc, anna, now=NOW + DAY)
    assert run(pc, bo, now=NOW + 3 * DAY) and not run(pc, bo, now=NOW + 3 * DAY)
    assert (anna / ".local/state/tgos/crash-told").read_text() == "system-crash-20261222T213754Z\n"
    crash(pc, at=4 * DAY)
    assert run(pc, anna, now=NOW + 4 * DAY) and not run(pc, anna, now=NOW + 4 * DAY)


def test_a_full_disk_does_not_take_the_list_of_what_was_told(pc, tmp_path, monkeypatch):
    crash(pc)
    assert run(pc, tmp_path / "anna")
    file, real = tmp_path / "anna/.local/state/tgos/crash-told", Path.write_text
    crash(pc, at=DAY)

    def full(path, text, *a, **k):
        real(path, "")
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(Path, "write_text", full)
    assert run(pc, tmp_path / "anna", now=NOW + DAY) and file.read_text() == "system-crash-20261222T213754Z\n"


def test_a_crash_told_while_the_clock_was_ahead_hides_no_later_one(pc, tmp_path):
    crash(pc, at=5 * DAY)
    assert run(pc, tmp_path / "anna", now=NOW + 5 * DAY)
    crash(pc)                                                                    # the clock is right again: five days earlier
    assert run(pc, tmp_path / "anna", now=NOW + 60) and not run(pc, tmp_path / "anna", now=NOW + 60) and not run(pc, tmp_path / "anna", now=NOW + 5 * DAY)


def test_older_crashes_are_not_told_one_by_one_after_the_newest(pc, tmp_path):
    for day in range(3):
        crash(pc, at=day * DAY)
    assert len(run(pc, tmp_path / "anna", now=NOW + 2 * DAY)) == 1 and not run(pc, tmp_path / "anna", now=NOW + 2 * DAY)
    assert (tmp_path / "anna/.local/state/tgos/crash-told").read_text().split() == [f"system-crash-202612{d}T213754Z" for d in (22, 23, 24)]


def test_the_list_of_told_crashes_stays_short_and_holds_only_names_of_reports(pc, tmp_path):
    crash(pc)
    told = tmp_path / "anna/.local/state/tgos/crash-told"
    told.parent.mkdir(parents=True)
    told.write_text("".join(f"system-crash-20260101T0000{n:02d}Z\n" for n in range(notice.TOLD_KEPT + 20)) + "x\n../..\n\xff")
    assert run(pc, tmp_path / "anna")
    assert len(told.read_text().split()) == notice.TOLD_KEPT and told.read_text().endswith("system-crash-20261222T213754Z\n") and "x\n" not in told.read_text()


def test_a_click_opens_the_page_outside_the_unit_of_the_notice(pc, tmp_path, monkeypatch):
    """systemd ends all that is left of tgos-crash-notice.service when its program ends, and it ends right after the click."""
    crash(pc)
    started = []
    monkeypatch.setattr("subprocess.run", lambda argv, **k: started.append(argv))
    from tgos import whygame
    monkeypatch.setattr(whygame, "open_page", lambda real=whygame.open_page: real(lambda argv, **k: started.append(argv)))
    assert run(pc, tmp_path / "anna", click=True)
    assert started == [["systemd-run", "--user", "--collect", "--quiet", "--", "/usr/bin/tgos-dashboard", "--page", "problems"]]


def test_a_notice_that_could_not_be_shown_is_tried_again_and_then_kept_for_the_next_login(pc, tmp_path):
    crash(pc)
    waited = []
    assert run(pc, tmp_path / "anna", shows=[False] * notice.TRIES, sleep=waited.append) == [] and not (tmp_path / "anna/.local").exists()
    assert waited == [10] * 6                                                     # the desktop's service comes some time after the login
    assert run(pc, tmp_path / "anna", shows=[False, False, True])


def test_a_home_that_is_full_does_not_stop_the_notice(pc, tmp_path, capsys):
    crash(pc)
    (tmp_path / "anna").mkdir()
    (tmp_path / "anna/.local").write_text("not a folder")
    assert run(pc, tmp_path / "anna") and "not noted" in capsys.readouterr().err


def test_the_version_comes_from_os_release(tmp_path):
    f = tmp_path / "os-release"
    f.write_text('NAME="TGOS"\nTGOS_VERSION="0.1.11"\n')
    assert notice.running_version(f) == "0.1.11" and notice.running_version(tmp_path / "none") == ""
    assert "\"TGOS_VERSION\": a.tgos_version" in (REPO / "image/build/branding.py").read_text()


# --- how it starts -----------------------------------------------------------------------------------------------------------------------------
def test_the_unit_runs_it_in_the_desktop_session_only_where_there_is_a_report(monkeypatch):
    assert lines_of(REPO / "image/files/usr/lib/systemd/user/tgos-crash-notice.service") == [
        "[Unit]", "ConditionPathExistsGlob=/var/lib/tgos/problems/system-crash-*.json", "PartOf=graphical-session.target", "After=graphical-session.target",
        "[Service]", "Type=simple", "ExecStart=/usr/bin/tgos-dashboard --crash-notice"]
    assert parse_args(["--crash-notice"]).crash_notice
    monkeypatch.setattr(notice, "crash_main", lambda: 42)
    assert main(["--crash-notice"]) == 42
    build = (REPO / "image/build/build.sh").read_text()
    assert "ln -sfn ../tgos-crash-notice.service /usr/lib/systemd/user/graphical-session.target.wants/tgos-crash-notice.service" in build


def test_the_page_that_a_click_opens_exists():
    assert parse_args(["--page", "problems"]).page == "problems"


def test_the_names_are_those_that_the_collector_gives():
    text = (REPO / "image/files/usr/libexec/tgos/tgos-crash-report").read_text()
    assert 'f"system-crash-{stamp(when)}"' in text and notice.CRASH.fullmatch("system-crash-20261222T213754Z") and not notice.CRASH.fullmatch("unclean-end-20261222T213754Z")
    assert re.search(r'at\("/var/lib/tgos/problems"\)', text) and str(problems.SYSTEM_DIR) == "/var/lib/tgos/problems"
