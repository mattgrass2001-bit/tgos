"""Saved reports about something that went wrong (src/tgos/problems.py, format tgos-problem/1; E-530, D-255), and the dashboard's page for them."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest

from tgos import problems as P

ME = os.geteuid()


def one(n=1, **k) -> P.Problem:
    when = 1797397424 + n * 60
    return P.Problem(**({"kind": "game_quit", "id": P.make_id("game/Call of Duty\u00ae: X", when), "time": P.utc(when), "title": f"Report {n}", "summary": "Why.",
                         "sections": [P.Section("What TGOS saw", ["a", "b"])]} | k))


def write(folder: Path, data, name=None, mode=0o644) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    data = data if isinstance(data, (str, bytes)) else json.dumps(data)
    p = folder / f"{name or json.loads(data)['id']}.json"
    p.write_bytes(data if isinstance(data, bytes) else data.encode())
    p.chmod(mode)
    return p


def test_a_report_comes_back_as_it_was_written(tmp_path):
    p = one()
    assert p.id == "game-20261216T050444Z-call-of-duty-x"
    P.save(p, tmp_path / "x")
    (back,), bad = P.read_folder(tmp_path / "x", ME)
    assert bad == [] and back.to_json() == p.to_json() and back.text_readable and Path(back.text_file).read_text() == P.as_text(p)
    assert (tmp_path / "x").stat().st_mode & 0o777 == 0o700
    assert {f.stat().st_mode & 0o777 for f in (tmp_path / "x").iterdir()} == {0o600}


def test_the_oldest_go_when_there_are_too_many(tmp_path):
    for n in range(6):
        P.save(one(n), tmp_path, keep=4)
    found, _ = P.read_folder(tmp_path, ME)
    assert [p.title for p in found] == ["Report 5", "Report 4", "Report 3", "Report 2"] and len(list(tmp_path.iterdir())) == 8


def test_the_players_and_roots_reports_together_newest_first(tmp_path):
    P.save(one(1), tmp_path / ".local/state/tgos/problems")
    crash = one(5, kind="system_crash", id="system-crash-20261216T051000Z", title="The PC crashed").to_json()
    write(tmp_path / "sys", crash)
    (tmp_path / "sys/system-crash-20261216T051000Z.txt").write_text("kernel log")
    found, bad = P.read_all(tmp_path, {}, tmp_path / "sys", ME)
    assert [(p.title, p.by_root) for p in found] == [("The PC crashed", True), ("Report 1", False)] and bad == []
    assert P.read_all(tmp_path, {"XDG_STATE_HOME": str(tmp_path / "other")}, tmp_path / "none", ME) == ([], [])


def test_roots_folder_counts_only_if_nobody_else_can_write_it(tmp_path):
    write(tmp_path / "sys", one().to_json())
    assert len(P.read_folder(tmp_path / "sys", ME)[0]) == 1
    (tmp_path / "sys").chmod(0o777)
    assert P.read_folder(tmp_path / "sys", ME, by_root=True) == ([], ["the folder with the system's reports: others can change what's in it"])       # and it is said, not left out in silence
    (tmp_path / "sys").chmod(0o755)
    assert P.read_folder(tmp_path / "sys", ME + 1) == ([], ["the folder with your reports: it belongs to another user"])
    (tmp_path / "link").symlink_to(tmp_path / "sys")
    found, (bad,) = P.read_folder(tmp_path / "link", ME)
    assert found == [] and bad.startswith(f"{P.CLOSED}your reports: ")
    assert P.read_folder(tmp_path / "none", ME) == ([], [])                         # no report yet: nothing to say


def test_two_looks_at_the_folders_differ_when_a_report_came(tmp_path, monkeypatch):
    """An open page looks every ten seconds, and reads the reports only then."""
    monkeypatch.setattr(P, "SYSTEM_DIR", tmp_path / "sys")
    mine = P.user_dir(tmp_path, {})
    looks = [P.files(tmp_path, {})]
    P.save(one(1), mine)
    looks.append(P.files(tmp_path, {}))
    write(tmp_path / "sys", one(2, kind="system_crash").to_json())
    looks.append(P.files(tmp_path, {}))
    os.utime(mine / f"{one(1).id}.json", (1, 1))                                    # the same name, written again
    looks.append(P.files(tmp_path, {}))
    assert looks[0] == [] and [len(x) for x in looks] == [0, 1, 2, 2] and looks[2] != looks[3] == P.files(tmp_path, {})


@pytest.mark.parametrize("change", [{"format": "tgos-report/1"}, {"id": "other"}, {"kind": "X y"}, {"kind": "system_crash"}, {"kind": ["game_quit"]}, {"time": "yesterday"}, {"time": None},
                                    {"title": ""}, {"title": 5}, {"summary": None}])
def test_what_is_no_report_is_named_and_left_out(tmp_path, change):
    write(tmp_path, one().to_json() | change, name=one().id)
    found, bad = P.read_folder(tmp_path, ME)
    assert found == [] and len(bad) == 1 and bad[0].startswith(one().id)


def test_files_that_are_no_plain_small_file_of_the_owner(tmp_path):
    doc = one().to_json()
    write(tmp_path, doc, mode=0o666)
    write(tmp_path, "[" * 60000, name="deep")
    write(tmp_path, b"\xff\xfe", name="bytes")
    write(tmp_path, json.dumps(doc | {"id": "big", "summary": "x" * P.MAX_FILE}), name="big")
    write(tmp_path, '{"format": "tgos-problem/1", "format": "tgos-problem/1"}', name="twice")
    (tmp_path / "link.json").symlink_to("/etc/passwd")
    os.mkfifo(tmp_path / "pipe.json")
    (tmp_path / "dir.json").mkdir()
    found, bad = P.read_folder(tmp_path, ME)
    assert found == [] and len(bad) == 8


def test_every_text_is_made_harmless_and_short(tmp_path):
    doc = one(title="\x1b[31mred\u202e", summary="s\n" * 5000).to_json()
    doc["sections"] = [{"heading": "h" * 999, "lines": ["l" * 9999, 5, None] * 50}, 7, {"heading": 5, "lines": []}] * 30
    doc["boot_id"] = "../../x"
    p = P.parse(doc, doc["id"])
    assert "\x1b" not in p.title and "\u202e" not in p.title and len(p.summary) <= P.MAX_SUMMARY + 3 and "\n" not in p.summary
    assert len(p.sections) <= P.MAX_SECTIONS and all(len(s.heading) <= P.MAX_TITLE + 3 and len(s.lines) <= P.MAX_LINES and
                                                    all(len(x) <= P.MAX_LINE + 3 for x in s.lines) for s in p.sections)
    assert p.boot_id == ""


def test_where_the_text_lies_is_said_without_the_name_of_the_home(tmp_path):
    P.save(one(), tmp_path / "s")
    (p,), _ = P.read_folder(tmp_path / "s", ME)
    assert P.where(p, tmp_path) == f"As text: ~/s/{p.id}.txt"
    p.text_readable = False
    assert P.where(p, tmp_path).endswith("An administrator can read it.")
    p.text_file = ""
    assert P.where(p, tmp_path) == ""                                               # it helps nobody to know, and the page copies the same words


def test_nothing_is_written_that_could_not_be_read_again(tmp_path):
    for bad in (one(id="../x"), one(kind="x"), one(title=""), one(sections=[P.Section("h", ["x" * 9000] * 60)])):
        with pytest.raises(ValueError):
            P.save(bad, tmp_path / "x")
    assert not (tmp_path / "x").exists()


@pytest.mark.parametrize("when", ["9999-12-31T23:59:59Z", "0001-01-01T00:00:00Z", "2019-12-31T23:59:59Z", "2026-02-30T00:00:00Z", pytest.param(P.utc(time.time() + 3 * 86400), id="in three days")])
def test_a_date_that_cannot_be_is_no_report_and_stops_nothing(tmp_path, when):
    """One file with the year 9999 kept the whole dashboard from opening (a finding of the review)."""
    write(tmp_path, one().to_json() | {"time": when}, name=one().id)
    P.save(one(3), tmp_path)
    found, bad = P.read_folder(tmp_path, ME)
    assert [p.title for p in found] == ["Report 3"] and len(bad) == 1
    assert isinstance(P.local_time(when), str)


def test_each_folder_holds_only_what_its_writer_writes(tmp_path):
    """A program that runs as the player cannot leave a "crash of the PC" that looks like root's, and the page names the writer."""
    write(tmp_path / ".local/state/tgos/problems", one(kind="system_crash").to_json())
    write(tmp_path / "sys", one(2).to_json())
    found, bad = P.read_all(tmp_path, {}, tmp_path / "sys", ME)
    assert found == [] and len(bad) == 2
    assert P.written_by(one(by_root=True)) == "Saved by the system." and P.written_by(one()) == "Saved in your own folder."


def test_roots_reports_are_not_pushed_off_the_page():
    crash = one(0, kind="system_crash", by_root=True)
    found = [*(one(n) for n in range(60, 0, -1)), crash]
    assert len(P.to_show(found)) == P.SHOWN and P.to_show(found)[-1] is crash and P.to_show(found)[0].title == "Report 60"


def test_the_new_report_stays_whatever_the_dates_of_the_others(tmp_path):
    ahead = time.time() + 30 * 86400
    for n in range(4):                                              # written while the clock was wrong
        doc = one().to_json() | {"id": P.make_id(f"game/Ahead {n}", ahead + n), "time": P.utc(ahead)}
        write(tmp_path, doc)
    P.save(one(9), tmp_path, keep=4)
    names = sorted(f.stem for f in tmp_path.glob("*.json"))
    assert one(9).id in names and len(names) == 4


def test_one_game_that_restarts_does_not_push_the_others_out(tmp_path):
    P.save(one(0, id=P.make_id("game/Other", 1797397424)), tmp_path)
    for n in range(1, 20):
        P.save(one(n), tmp_path, keep=12)
    names = [f.stem for f in tmp_path.glob("*.json")]
    assert len(names) == P.KEEP_OF_ONE + 1 and any(n.endswith("-other") for n in names)


def test_a_link_to_a_report_is_no_report(tmp_path):
    real = write(tmp_path / "elsewhere", one().to_json())
    (tmp_path / "x").mkdir()
    (tmp_path / "x" / real.name).symlink_to(real)
    found, bad = P.read_folder(tmp_path / "x", ME)
    assert found == [] and len(bad) == 1


def test_a_log_that_the_player_may_not_read_is_said_to_be_one(tmp_path, monkeypatch):
    P.save(one(), tmp_path)
    monkeypatch.setattr(P.os, "access", lambda *a, **k: False)
    assert P.read_folder(tmp_path, ME)[0][0].text_readable is False


def test_what_cannot_be_read_is_named_from_both_folders(tmp_path):
    write(tmp_path / ".local/state/tgos/problems", "{", name="mine")
    write(tmp_path / "sys", "{", name="roots")
    _found, bad = P.read_all(tmp_path, {}, tmp_path / "sys", ME)
    assert len(bad) == 2 and any("mine" in b for b in bad) and any("roots" in b for b in bad)


def test_a_report_from_a_day_when_the_clock_was_ahead_is_not_the_newest_for_years(tmp_path):
    folder = tmp_path / ".local/state/tgos/problems"
    now, later = time.time(), time.time() + 3 * 365 * 86400
    ahead = one(0, kind=next(iter(P.KINDS_OF_ROOT)), id=P.make_id("ahead", int(later)), time=P.utc(later))
    for n, age in ((1, 3000), (2, 1000)):
        P.save(one(n, id=P.make_id(f"n{n}", int(now - age)), time=P.utc(now - age)), folder)
    file = write(tmp_path / "sys", ahead.to_json())
    os.utime(file, (now - 2000, now - 2000))
    order = lambda: [p.title for p in P.read_all(tmp_path, {}, tmp_path / "sys", ME)[0]]  # noqa: E731
    assert order() == ["Report 2", "Report 0", "Report 1"]           # by the time at which its file was written
    os.utime(file, (now + 9e6, now + 9e6))
    assert order()[-1] == "Report 0"


def test_reports_keep_their_order_while_the_clock_is_behind(tmp_path, monkeypatch):
    """An empty clock battery: until the network sets the clock, every report on the disk is from "later", and was written before now."""
    now = time.time()
    for n in range(4):
        r = one(n, kind=next(iter(P.KINDS_OF_ROOT)), id=P.make_id(f"n{n}", int(now - n * 3600)), time=P.utc(now - n * 3600))
        file = write(tmp_path / "sys", r.to_json())
        os.utime(file, (now - 9 * 365 * 86400 + n * 60, ) * 2)
    monkeypatch.setattr(P.time, "time", lambda: now - 8 * 365 * 86400)
    assert [p.title for p in P.read_all(tmp_path, {}, tmp_path / "sys", ME)[0]] == ["Report 0", "Report 1", "Report 2", "Report 3"]


def test_a_synced_report_keeps_its_name_too(tmp_path, monkeypatch):
    synced = []
    real = os.fsync
    monkeypatch.setattr(os, "fsync", lambda fd: (synced.append(os.path.basename(os.readlink(f"/proc/self/fd/{fd}"))), real(fd))[1])
    P.save(one(1), tmp_path / "mine", sync=True)
    assert synced[-1] == "mine" and len(synced) == 3
    P.save(one(2), tmp_path / "mine")
    assert len(synced) == 3


@pytest.mark.parametrize("form, short, full", [("%H:%M:%S", ("00:05", "12:00", "23:36"), "23:36:07"), ("%r", ("12:05 AM", "12:00 PM", "11:36 PM"), "11:36:07 PM"), ("%I:%M:%S %p", ("12:05 AM", "12:00 PM", "11:36 PM"), "11:36:07 PM")])
def test_a_time_is_written_as_the_clock_of_the_bar_writes_it(monkeypatch, form, short, full):
    monkeypatch.setattr(P.locale, "nl_langinfo", lambda what: form if what == P.locale.T_FMT else "?")
    before = P.locale.setlocale(P.locale.LC_TIME)
    P.half_days.cache_clear()
    try:
        at = [P.dt.datetime(2026, 12, 28, *t).timestamp() for t in ((0, 5), (12, 0), (23, 36, 7))]
        assert tuple(P.clock(t) for t in at) == short and P.clock(at[2], True) == full
        assert P.local_time(P.utc(at[2])) == f"December 28, 2026 at {short[2]}"
        assert P.locale.setlocale(P.locale.LC_TIME) == before, "the region of the whole program has changed"
    finally:
        P.half_days.cache_clear()


def test_a_region_that_the_system_has_no_files_of_stops_no_report(monkeypatch):
    def none(what, name=None):
        if name == "":
            raise P.locale.Error("unsupported locale setting")
        return "C"
    monkeypatch.setattr(P.locale, "setlocale", none)
    P.half_days.cache_clear()
    try:
        assert P.half_days() is False
    finally:
        P.half_days.cache_clear()
