"""E-520, D-251: `tgos-dashboard --crash-notice` tells each person once, in plain words, that the whole PC crashed.

The reports here come from the program that writes them (tgos-crash-report), run on made-up dumps as in test_crash_report.py, or are changed copies."""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

import pytest

from test_crash_report import FATAL, NOW, NULL, PC, REPO, panic
from tgos import problems
from tgos.dashboard import notice
from tgos.dashboard.__main__ import parse_args

DAY = 86400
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


def say(pc, version="0.1.10", now=NOW):
    got = notice.crash_notice_for(found(pc), version, now)
    return got and (got[0].title, got[0].body)


def test_a_panic(pc):
    crash(pc)
    assert say(pc) == ("This PC crashed and had to restart",
                       "The core of the system (the kernel) stopped with an error on 22 December at 15:37. Anything that was not saved is lost. Click to see the report.")
    n, report = notice.crash_notice_for(found(pc), "0.1.10", NOW)
    assert n.page == "problems" and n.on_screen == notice.STAYS and report == "system-crash-20261222T213754Z"


def test_an_error_and_then_no_shutdown(pc):
    crash(pc, *NULL, kind="Oops")
    assert say(pc) == ("This PC stopped without being shut down",
                       "Before that, on 22 December at 15:37, the system reported an internal error. TGOS cannot tell whether the two belong together. Click to see the report.")


def test_crashes_of_one_version_are_counted_and_name_the_way_back(pc):
    crash(pc)
    crash(pc, at=DAY)
    crash(pc, at=2 * DAY, version="0.1.9")
    crash(pc, at=3 * DAY)
    title, body = say(pc, now=NOW + 3 * DAY)
    assert title == "This PC has crashed 3 times since 22 December"
    assert body.startswith("Each time TGOS 0.1.10 was running. If this began with that version, the page Updates says whether this PC can go back.")
    assert say(pc, version="0.1.11", now=NOW + 3 * DAY)[0] == "This PC crashed and had to restart"        # another version runs now: no word about going back


def test_a_hardware_error_wins_over_the_count(pc):
    crash(pc)
    crash(pc, *HARDWARE, at=DAY)
    title, body = say(pc, now=NOW + DAY)
    assert title == "The processor reported a hardware error" and "Switch overclocks off first." in body and "23 December at 15:37" in body and "Updates" not in body


def test_the_last_restart_is_announced(pc):
    crash(pc, ends=2)
    assert say(pc)[1].endswith(" If it crashes again before a normal shutdown, it will not restart by itself.")


@pytest.mark.parametrize("how", [{"state": "stopping"}, {"armed": False}, {"kind": "Oops", "state": "stopping"}], ids=str)
def test_what_did_not_end_a_session_gives_no_notice(pc, how):
    crash(pc, *(NULL if how.get("kind") else ()), **how)
    assert len(found(pc)) == 1 and say(pc) is None


def test_a_start_that_ended_without_a_report_gives_no_notice(pc):
    pc.before("open")
    pc.collect()
    assert pc.report("unclean-end") and found(pc) == [] and say(pc) is None


@pytest.mark.parametrize("later, tells", [(-3600, True), (6.9 * DAY, True), (7.1 * DAY, False), (-2 * DAY, False)])
def test_only_a_crash_of_the_last_week_is_news(pc, later, tells):
    crash(pc)
    assert (say(pc, now=NOW - 60 + later) is not None) is tells


@pytest.mark.parametrize("change", [{"format": "x"}, {"id": "system-crash-20260101T000000Z"}, {"crash": None}, {"crash": []}, {"crash": {"notice": 1}}, {"title": ""}, {"time": "2099-01-01T00:00:00Z"}], ids=str)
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
def run(pc, home: Path, shows=(True,), now=NOW):
    sent, answers = [], iter(shows)

    def show(n, seconds, on_sent):
        ok = next(answers)
        if ok:
            on_sent()
            sent.append(n.title)
        return ok
    home.mkdir(exist_ok=True)
    assert notice.crash_main(home, {}, lambda s: None, lambda: now, lambda: found(pc), lambda: "0.1.10", show) == 0
    return sent


def test_each_person_is_told_once_also_days_later(pc, tmp_path):
    crash(pc)
    anna, bo = tmp_path / "anna", tmp_path / "bo"
    assert run(pc, anna) and not run(pc, anna) and not run(pc, anna, now=NOW + DAY)
    assert run(pc, bo, now=NOW + 3 * DAY) and not run(pc, bo, now=NOW + 3 * DAY)
    assert (anna / ".local/state/tgos/crash-told").read_text() == "system-crash-20261222T213754Z\n"
    crash(pc, at=4 * DAY)
    assert run(pc, anna, now=NOW + 4 * DAY) and not run(pc, anna, now=NOW + 4 * DAY)


def test_a_notice_that_could_not_be_shown_is_tried_again_and_then_kept_for_the_next_login(pc, tmp_path):
    crash(pc)
    assert run(pc, tmp_path / "anna", shows=[False] * notice.TRIES) == [] and not (tmp_path / "anna/.local").exists()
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
def test_the_unit_runs_it_in_the_desktop_session_only_where_there_is_a_report():
    unit = (REPO / "image/files/usr/lib/systemd/user/tgos-crash-notice.service").read_text().splitlines()
    for line in ("ConditionPathExistsGlob=/var/lib/tgos/problems/system-crash-*.json", "ExecStart=/usr/bin/tgos-dashboard --crash-notice", "PartOf=graphical-session.target",
                 "After=graphical-session.target"):
        assert line in unit, line
    assert parse_args(["--crash-notice"]).crash_notice
    build = (REPO / "image/build/build.sh").read_text()
    assert "ln -sfn ../tgos-crash-notice.service /usr/lib/systemd/user/graphical-session.target.wants/tgos-crash-notice.service" in build


def test_the_page_that_a_click_opens_exists():
    assert parse_args(["--page", "problems"]).page == "problems"


def test_the_names_are_those_that_the_collector_gives():
    text = (REPO / "image/files/usr/libexec/tgos/tgos-crash-report").read_text()
    assert 'f"system-crash-{stamp(when)}"' in text and notice.CRASH.fullmatch("system-crash-20261222T213754Z") and not notice.CRASH.fullmatch("unclean-end-20261222T213754Z")
    assert re.search(r'at\("/var/lib/tgos/problems"\)', text) and str(problems.SYSTEM_DIR) == "/var/lib/tgos/problems"
