"""The count of the pictures for console mode's performance overlay (src/tgos/console/pictures.py, packaging/console/qml/pictures.js), and what of it is kept (facts.py)."""
import json
import os
import re
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from tgos.console import facts, pictures

REPO = Path(__file__).resolve().parents[1]
JS = REPO / "packaging/console/qml/pictures.js"


@pytest.mark.parametrize("said, means", [
    ({"pictures": 118, "ms": 1000, "longest": 14}, (118, 14)), ({"pictures": 60, "ms": 1201, "longest": 33}, (50, 33)), ({"pictures": 0, "ms": 1000, "longest": 0}, (0, 0)),
    ({"pictures": 1, "ms": 0, "longest": 1}, None), ({"pictures": -1, "ms": 1000, "longest": 1}, None), ({"pictures": 1, "ms": 1000}, None), ({"pictures": "many", "ms": 1000, "longest": 1}, None),
    ({"pictures": 1, "ms": 1000, "longest": 10**12}, (1, 10**6)), ({"pictures": 10**9, "ms": 1000, "longest": 1}, None), ([1, 2, 3], None), ({"pictures": None, "ms": 1000, "longest": 1}, None),
    ({"pictures": 1, "ms": 1000, "longest": 1, "more": "x" * 300}, None)])
def test_what_the_script_says(said, means):
    assert pictures.means(json.dumps(said)) == means


@pytest.mark.parametrize("said", ["", "{", "[" * 150, '{"pictures": 1e999, "ms": 1, "longest": 1}', '{"pictures": NaN, "ms": 1, "longest": 1}'])
def test_what_nobody_can_read(said):
    assert pictures.means(said) is None


def test_the_script_is_in_kwin_only_while_it_is_wanted(tmp_path):
    asked = []
    s = pictures.Script(lambda *what: asked.append(what), tmp_path / "note", Path("/x/pictures.js"), 7)
    s.count(False)
    assert asked == []
    s.count(True)
    assert asked == [("loadScript", "(ss)", ("/x/pictures.js", "tgos-pictures-7-1")), ("start", None, ())]
    asked.clear()
    s.count(True)                               # KWin may have started anew
    s.count(False)
    s.count(False)
    assert asked == [("unloadScript", "(s)", ("tgos-pictures-7-1",)), ("loadScript", "(ss)", ("/x/pictures.js", "tgos-pictures-7-2")), ("start", None, ()), ("unloadScript", "(s)", ("tgos-pictures-7-2",))]


def test_the_script_of_a_service_that_was_killed_is_taken_away(tmp_path):
    """Its successor has the same name on the bus and answers every script, so the old one would count on beside the new one."""
    asked, note = [], tmp_path / "note"
    pictures.Script(lambda *what: None, note, who=7).count(True)
    s = pictures.Script(lambda *what: asked.append(what), note, who=8)
    assert asked == [("unloadScript", "(s)", ("tgos-pictures-7-1",))] and not note.exists()
    s.count(True)
    assert note.read_text() == "tgos-pictures-8-1"
    s.count(False)
    assert not note.exists()
    asked.clear()
    note.write_text("somebody-elses-script")
    pictures.Script(lambda *what: asked.append(what), note)
    assert asked == []
    pictures.Script(lambda *what: asked.append(what), tmp_path / "no such folder/note", who=9).count(True)
    assert [what[0] for what in asked] == ["loadScript", "start"]


def test_a_script_that_is_left_over_starts_nothing():
    """The bus starts the program that a name belongs to when it is asked for. So the script says what it counts to a name that no file of the bus has."""
    named = "".join(f.read_text() for f in (REPO / "packaging").rglob("*.service"))
    assert f"NAME = \"{pictures.NAME}\"" in JS.read_text() and pictures.NAME not in named and pictures.NAME.startswith("org.tgos.")
    assert all(f'"{word}"' in JS.read_text() for word in (pictures.PATH, pictures.FACE, "Say"))


def test_the_script_asks_the_game_for_nothing():
    """It hears that a picture came. No process, no title and no place of a window is read, and nothing of a window is changed."""
    text = re.sub(r"//.*", "", JS.read_text())
    assert set(re.findall(r"\b(?:of|w)\.(\w+)", text)) == {"damaged"} and set(re.findall(r"\bworkspace\.(\w+)", text)) == {"activeWindow", "windowActivated"}


KWIN = """
let now = 1000; Date.now = () => now;
const sent = [], timers = [], signal = () => { const all = []; return { connect: f => all.push(f), disconnect: f => { const i = all.indexOf(f); if (i < 0) { throw Error("not connected") } all.splice(i, 1) }, emit: () => all.slice().forEach(f => f()), all: all } };
const window_ = () => ({ damaged: signal() });
const workspace = { activeWindow: null, windowActivated: signal() };
class QTimer { constructor() { this.timeout = signal(); this.runs = false; timers.push(this) } start() { this.runs = true } stop() { this.runs = false } }
let hears = true;
const callDBus = (name, path, face, member, said, answer) => { sent.push(JSON.parse(said)); if (hears) { answer() } };
const front = w => { workspace.activeWindow = w; workspace.windowActivated.emit() };
const pass = ms => { now += ms };
const second = ms => { for (const t of timers) { if (t.runs) { t.timeout.emit() } } };
"""


def script(steps: str) -> object:
    """What pictures.js does in a KWin that is made up."""
    node = shutil.which("node")
    if not node:
        pytest.skip("no node here")
    code = f"(() => {{ {KWIN}\nconst game = window_(), other = window_(); workspace.activeWindow = game;\n(() => {{ {JS.read_text()} }})();\n{steps} }})()"
    p = subprocess.run([node, "-e", f"console.log(JSON.stringify({code}))"], capture_output=True, text=True, timeout=30)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def test_the_script_counts():
    assert script("""
        for (let i = 0; i < 100; i++) { pass(i === 50 ? 30 : 10); game.damaged.emit() }
        second(); pass(500); second(); pass(500); second(); game.damaged.emit(); pass(20); game.damaged.emit(); second();
        return sent""") == [{"pictures": 100, "ms": 1020, "longest": 30}, {"pictures": 0, "ms": 500, "longest": 500}, {"pictures": 0, "ms": 500, "longest": 1000}, {"pictures": 2, "ms": 20, "longest": 1000}]


def test_two_pictures_in_one_millisecond_are_two():
    assert script("for (let i = 0; i < 500; i++) { pass(2); game.damaged.emit(); game.damaged.emit() } second(); return sent") == [{"pictures": 1000, "ms": 1000, "longest": 2}]


def test_the_time_that_the_pc_slept_is_no_slow_picture():
    assert script("""
        for (let i = 0; i < 50; i++) { pass(10); game.damaged.emit() }
        pass(7200000); second(); for (let i = 0; i < 100; i++) { pass(10); game.damaged.emit() } second();
        return sent""") == [{"pictures": 100, "ms": 1000, "longest": 10}]


def test_the_script_follows_the_window_in_use():
    assert script("""
        pass(10); game.damaged.emit(); front(other); pass(10); game.damaged.emit(); pass(5); other.damaged.emit(); front(other); second();
        front(null); other.damaged.emit(); pass(1000); second();
        return [sent, game.damaged.all.length, other.damaged.all.length]""") == [[{"pictures": 1, "ms": 15, "longest": 0}, {"pictures": 0, "ms": 1000, "longest": 0}], 0, 0]


def test_a_script_that_nobody_hears_stops():
    """The program it talks to was killed, so nobody takes it out of KWin."""
    assert script("""
        for (let i = 0; i < 4; i++) { hears = i === 3; pass(1000); second() }
        hears = false; for (let i = 0; i < 20; i++) { pass(1000); second() }
        return [sent.length, game.damaged.all.length, workspace.windowActivated.all.length, timers.some(t => t.runs)]""") == [9, 0, 0, False]


def test_several_settings_at_once_are_all_kept(tmp_path, monkeypatch):
    """Each question is answered in a thread of its own, and they share the file that the text is written to first."""
    sync = os.fsync
    monkeypatch.setattr(facts.os, "fsync", lambda f: (time.sleep(0.02), sync(f)))
    with ThreadPoolExecutor(3) as pool:
        said = list(pool.map(lambda show: facts.overlay({"show": show}, {"XDG_CONFIG_HOME": str(tmp_path)}), ["rate", "all", "off"] * 4))
    assert len(said) == 12 and all(one["show"] in facts.OVERLAY for one in said)


def test_what_the_overlay_shows_is_kept(tmp_path):
    env = {"XDG_CONFIG_HOME": str(tmp_path)}
    assert facts.overlay({}, env) == {"show": "off"}
    assert facts.overlay({"show": "all"}, env) == facts.overlay({}, env) == facts.overlay({"show": "nonsense"}, env) == {"show": "all"}
    (tmp_path / "tgos/console-overlay").write_text("\x00 something else")
    assert facts.overlay({}, env) == {"show": "off"}
    assert facts.ANSWERS["overlay"] is facts.overlay


@pytest.mark.parametrize("opened, steam, comes, closes", [("steam", True, True, True), ("steam", False, True, False), ("steam", True, False, False), (None, True, True, False), ("lutris", True, True, False)])
def test_steam_leaves_big_picture_with_us(monkeypatch, opened, steam, comes, closes):
    """Only when we opened it, when Steam is still there, and when the desktop is. Without Steam its address would start it."""
    did = []
    monkeypatch.setattr(facts, "BIG", [])
    monkeypatch.setattr(facts, "entry", lambda files: files[0] or files[1])
    monkeypatch.setattr(facts, "opens", lambda file, address="": did.append((file, address)))
    monkeypatch.setattr(facts.shell, "leave", lambda: {"desktop": comes})
    if opened:
        facts.answer("launch", {"id": opened})
    did.clear()
    assert [facts.answer("desktop", {"steam": steam}) for _ in range(2)] == [{"desktop": comes}] * 2
    assert did == [("steam.desktop", "steam://close/bigpicture")] * closes


def test_the_desktop_is_there_also_when_steam_does_not_answer(monkeypatch, capsys):
    def fails(*_):
        raise facts.Failed("no")
    monkeypatch.setattr(facts, "BIG", ["steam.desktop"])
    monkeypatch.setattr(facts, "opens", fails)
    monkeypatch.setattr(facts.shell, "leave", lambda: {"desktop": True})
    assert facts.answer("desktop", {"steam": True}) == {"desktop": True} and "Big Picture" in capsys.readouterr().err
