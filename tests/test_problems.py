"""Saved reports about something that went wrong (src/tgos/problems.py, format tgos-problem/1; E-530, D-255), and the dashboard's page for them."""
from __future__ import annotations

import json
import os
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
    assert P.read_folder(tmp_path / "sys", ME) == ([], [])
    (tmp_path / "sys").chmod(0o755)
    assert P.read_folder(tmp_path / "sys", ME + 1) == ([], [])                      # somebody else's
    (tmp_path / "link").symlink_to(tmp_path / "sys")
    assert P.read_folder(tmp_path / "link", ME) == ([], [])


@pytest.mark.parametrize("change", [{"format": "tgos-problem/2"}, {"id": "other"}, {"kind": "x"}, {"kind": ["game_quit"]}, {"time": "yesterday"}, {"time": None},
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
    assert P.where(p, tmp_path) == "The text file of this report is gone."


def test_nothing_is_written_that_could_not_be_read_again(tmp_path):
    for bad in (one(id="../x"), one(kind="x"), one(title=""), one(sections=[P.Section("h", ["x" * 9000] * 60)])):
        with pytest.raises(ValueError):
            P.save(bad, tmp_path / "x")
    assert not (tmp_path / "x").exists()
