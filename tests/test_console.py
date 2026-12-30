"""The console mode's settings (tgos.console.facts), its service's answers, its program's rules (tgos.console.app), what its files are made of, and how they are installed."""
import importlib.util
import json
import os
import re
import shutil
import signal
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from consolebus import Bus
from test_dashboard_simple import pc
from tgos.console import app, buttons, facts as F, library as Y, pictures, service
from tgos.dashboard import updates as U

ROOT = Path(__file__).resolve().parents[1]
CONSOLE = ROOT / "packaging/console"
QML = sorted((CONSOLE / "qml").glob("*.qml"))

# As kscreen-doctor of Plasma 6.8.4 writes it, with its colors: a TV that is on with HDR, and a monitor that is off
KSCREEN = """\x1b[01;32mOutput: \x1b[0;0m1 HDMI-A-1 6f1c
\t\x1b[01;32menabled\x1b[0;0m
\t\x1b[01;32mconnected\x1b[0;0m
\t\x1b[01;32mpriority 1\x1b[0;0m
\t\x1b[01;33mModes: \x1b[0;0m 1:3840x2160@60.00*!  2:3840x2160@120.00  3:1920x1080@119.88  4:1280x720@59.94
\t\x1b[01;33mHDR: \x1b[0;0menabled
\t\tSDR brightness: 200 nits
\tVrr: Automatic
\x1b[01;32mOutput: \x1b[0;0m2 DP-1 77aa
\t\x1b[01;31mdisabled\x1b[0;0m
\tModes:  1:2560x1440@143.97*!
\tHDR: incapable
\tVrr: incapable
"""


# --- the picture --------------------------------------------------------------------------------------------------------------------------------------------------

def test_the_screens_that_are_on():
    [tv] = F.screens(KSCREEN)
    assert (tv["name"], tv["mode"], tv["hdr"], tv["vrr"]) == ("HDMI-A-1", "1", True, True)
    assert [m["hz"] for m in tv["modes"]] == [60.0, 120.0, 119.88, 59.94] and tv["modes"][3] == {"id": "4", "width": 1280, "height": 720, "hz": 59.94}
    [old] = F.screens(KSCREEN.replace("HDR: \x1b[0;0menabled", "HDR: incapable").replace("Automatic", "incapable"))
    assert old["hdr"] is None and old["vrr"] is None                        # nothing to switch, so no switch is shown
    assert F.screens("") == []


class Tv:
    """kscreen-doctor on a PC with one TV."""

    def __init__(self, wait=60.0, again=0.05):
        self.told, self.deaf = [], 0                                        # deaf: so many changes that the TV doesn't take
        self.picture = F.Picture(ask=lambda: self.text, tell=self.tell, wait=wait, again=again)
        self.text = KSCREEN

    def tell(self, *what):
        self.told.append(what[0].removeprefix("output.HDMI-A-1."))
        if self.deaf:
            self.deaf -= 1
            return
        tv, off = self.text.split("Output: \x1b[0;0m2")
        key, value = what[0].rsplit(".", 2)[1:]
        if key == "mode":
            tv = re.sub(rf"( {value}:\S+)", r"\1*", re.sub(r"\*!?", "", tv), count=1)
        elif key == "hdrAndWcg":
            tv = re.sub(r"0;0m(en|dis)abled(\n\t\tSDR)", rf"0;0m{value}d\2", tv)
        else:
            tv = re.sub(r"Vrr: \w+", f"Vrr: {value.title()}", tv)
        self.text = tv + "Output: \x1b[0;0m2" + off


def soon(true, seconds=5.0):
    end = time.monotonic() + seconds
    while not true() and time.monotonic() < end:
        time.sleep(0.01)
    return true()


CHANGES = [({"mode": "4"}, "mode.4", "mode.1"), ({"hdr": False}, "hdrAndWcg.disable", "hdrAndWcg.enable"), ({"vrr": False}, "vrrpolicy.never", "vrrpolicy.automatic")]


@pytest.mark.parametrize("value, there, back", CHANGES, ids=["resolution", "HDR", "variable refresh rate"])
def test_a_new_picture_goes_back_by_itself_unless_somebody_sees_it(value, there, back):
    tv = Tv(wait=0.2)
    [key] = value
    old = tv.picture.screen()[key]
    assert tv.picture.change({"name": "HDMI-A-1"} | value)[key] == value[key]
    assert soon(lambda: tv.picture.back is None) and tv.told == [there, back] and tv.picture.screen()[key] == old
    assert tv.picture.keep() == {"kept": False}                              # an answer that comes too late is no yes
    tv = Tv(wait=0.2)
    tv.picture.change(value)
    assert tv.picture.keep() == {"kept": True}
    time.sleep(0.5)
    assert tv.told == [there] and tv.picture.screen()[key] == value[key]


def test_a_second_change_before_the_first_is_kept_goes_back_to_what_was_seen_last():
    tv = Tv()
    tv.picture.change({"mode": "4"})
    tv.picture.change({"mode": "3"})
    tv.picture.change({"hdr": False})
    tv.picture.restore()
    tv.picture.restore()                                                     # there is nothing left to take back
    assert tv.told[:3] == ["mode.4", "mode.3", "hdrAndWcg.disable"] and sorted(tv.told[3:]) == ["hdrAndWcg.enable", "mode.1"] and tv.picture.screen() == F.screens(KSCREEN)[0]


@pytest.mark.parametrize("trouble", ["the TV is off for a moment", "it doesn't take the old picture", "another TV without it"])
def test_going_back_is_tried_until_the_old_picture_is_there(trouble):
    """A person who sees nothing switches the TV off and on, or to another input: in that moment it is no screen, and the one try was lost."""
    tv = Tv()
    tv.picture.change({"mode": "4"})
    if trouble == "another TV without it":
        tv.text = tv.text.replace("1:3840x2160@60.00", "")
        tv.picture.restore()
        assert tv.told == ["mode.4"] and tv.picture.back is None             # it has a picture of its own
        return
    text = tv.text
    if "off" in trouble:
        tv.text = ""
    else:
        tv.deaf = 3
    tv.picture.restore()
    assert tv.picture.back
    time.sleep(0.2)
    tv.text = text if "off" in trouble else tv.text
    assert soon(lambda: tv.picture.back is None) and tv.picture.screen()["mode"] == "1" and set(tv.told[1:]) == {"mode.1"}


def test_the_time_of_the_first_change_does_not_end_the_second_one():
    """Its timer goes off while the second change is being made, and waits for its turn. It took the new picture away at once."""
    tv = Tv(wait=0.05)
    with tv.picture.lock:
        tv.picture.change({"mode": "4"})
        time.sleep(0.3)
        tv.picture.wait = 60
        tv.picture.change({"mode": "3"})
    time.sleep(0.3)
    assert tv.told == ["mode.4", "mode.3"] and tv.picture.back


def test_a_change_that_failed_goes_back_at_once():
    tv = Tv()
    tv.deaf = 1
    with pytest.raises(F.Failed):
        tv.picture.change({"mode": "4"})
    assert soon(lambda: tv.picture.back is None) and tv.told == ["mode.4"]    # nothing had changed


def test_only_what_the_tv_has_can_be_chosen():
    tv = Tv()
    for value in ({"mode": "9"}, {"mode": "1; rm"}, {"hdr": "yes"}, {"what": 1}, {"mode": None}, {"vrr": 1}):
        with pytest.raises(F.Failed):
            tv.picture.change({"name": "HDMI-A-1"} | value)
    assert tv.told == [] and tv.picture.back is None
    for name in ("DP-1", "HDMI-A-2"):                                        # off, or not there: never the first one in its place
        with pytest.raises(F.Failed):
            tv.picture.screen(name)
        with pytest.raises(F.Failed):
            tv.picture.change({"name": name, "mode": "4"})
    tv.text = ""
    with pytest.raises(F.Failed):
        tv.picture.screen()


def test_a_screen_that_kscreen_doctor_did_not_find_is_an_error(monkeypatch):
    """It writes that, and ends with 0."""
    monkeypatch.setattr(F, "run", lambda argv, seconds=10: "Output HDMI-A-1 not found.\n")
    with pytest.raises(F.Failed, match="not found"):
        F.tell_kscreen("output.HDMI-A-1.mode.1")


# --- updates and security ------------------------------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("said, ready, other, after", [
    ({}, False, False, ""), ({"loaded": {"version": "0.9.1"}}, True, False, "0.9.1"), ({"next": {"version": "0.1.10"}}, False, True, "0.1.10"), ({"updating": True}, False, False, "")],
    ids=["nothing new", "a new version is loaded", "somebody chose the older version", "an update runs"])
def test_what_the_page_updates_is_told(monkeypatch, said, ready, other, after):
    """After somebody went back to an older version, console mode offered "Restart to update"."""
    doc = {"format": U.STATUS_FORMAT, "running": "0.9.0", "follows": "", "daily": ""} | said
    monkeypatch.setattr(F.subprocess, "run", lambda argv, **k: subprocess.CompletedProcess(argv, 0, json.dumps(doc), ""))
    told = F.updates()
    assert (told["running"], told["ready"], told["other"], told["busy"], told["look"]) == ("0.9.0", ready, other, "updating" in said, False) and after in told["after"] and bool(told["after"]) == bool(after)
    doc["trouble"] = "The disk is full."
    assert F.updates()["look"]
    doc["format"] = "something else"
    assert "error" in F.answer("updates", {})


@pytest.mark.parametrize("age, asks", [(20, 0), (3600, 1), (None, 1)], ids=["fresh", "old", "never measured"])
def test_the_page_security_measures_again_when_the_last_measurement_is_old(monkeypatch, age, asks):
    """On a PC that is all right it showed a warning, from a quarter of an hour after the last check."""
    from tgos.dashboard import actions, model, sources
    now, ran = time.time(), []

    def gather(**_):
        got = 5 if ran else age
        status = None if got is None else pc() | {"meta": {"generated_at": now - got, "boot_id": "b"}}
        return model.Inputs(status=status, status_source="helper" if status else "none", now=now, local_boot_id="b")
    monkeypatch.setattr(sources, "gather", gather)
    monkeypatch.setattr(actions, "unit_startable", lambda unit: unit == actions.STATUS_UNIT)
    monkeypatch.setattr(F, "run", lambda argv, seconds=10: ran.append(argv) or "")
    told = F.security()
    assert len(ran) == asks and all(argv[:2] == ["systemd-run", "--user"] and argv[-3:] == [actions.PKEXEC, actions.TRIGGER, "status"] for argv in ran)       # NoNewPrivileges: pkexec can't work in the service itself
    assert (told["look"], told["title"]) == ("pass", "This PC meets the security requirements"), told


def test_the_page_security_says_what_is_wrong(monkeypatch):
    from tgos.dashboard import model, sources
    bad, now = pc(secure_boot=False), time.time()
    monkeypatch.setattr(sources, "gather", lambda **_: model.Inputs(status=bad | {"meta": {"generated_at": now - 20, "boot_id": "b"}}, status_source="helper", now=now, local_boot_id="b"))
    told = F.security()
    assert told["look"] != "pass" and "meets" not in told["title"], told


# --- launchers, and opening after signing in -------------------------------------------------------------------------------------------------------------------------

def entry(folder, name):
    (folder / "applications").mkdir(parents=True, exist_ok=True)
    (folder / "applications" / name).write_text(f"[Desktop Entry]\nIcon={name.split('.')[-2]}\n" if "." in name[:-8] else "[Desktop Entry]\n")


def test_the_launchers_that_are_here(tmp_path):
    assert F.launchers([tmp_path]) == []
    entry(tmp_path / "a", "net.lutris.Lutris.desktop")
    entry(tmp_path / "b", "steam.desktop")
    entry(tmp_path / "b", "com.heroicgameslauncher.hgl.desktop")
    entry(tmp_path / "b", "com.epicgames.launcher.desktop")
    found = F.launchers([tmp_path / "a", tmp_path / "b"])
    assert [(x["id"], x["name"], bool(x["about"])) for x in found] == [("steam", "Steam", False), ("heroic", "Heroic", False), ("lutris", "Lutris", True), ("epic", "Epic Games", True)]      # the last two need a mouse
    assert [x["icon"] for x in found] == ["", "hgl", "Lutris", "launcher"]
    windows = (CONSOLE / "qml/Windows.qml").read_text()
    houses = dict(re.findall(r'(\w+): \{ names: \[([^\]]*)\], unit:', windows))
    assert set(houses) == {x["id"] for x in found}                          # it knows the windows of each of them
    assert all(name == name.lower() for names in houses.values() for name in re.findall('"([^"]*)"', names))      # and compares in small letters


def functions(file, *names):
    """These functions of one of the screens as node reads them: without the types."""
    text, out = (CONSOLE / "qml" / file).read_text(), []
    for name in names:
        head = re.search(rf"^    function {name}\((.*?)\)(?:: \w+)? \{{", text, re.M)
        end = depth = head.end() - 1
        while depth := {"{": 1, "}": -1}.get(text[end], 0) + (depth if end > head.end() - 1 else 0):
            end += 1
        out.append(f"{name} = function({re.sub(r': [a-z]+', '', head[1])}) {text[head.end() - 1:end + 1]};")
    return "\n".join(out)


def by_node(world, code):
    """What CODE returns when the names it uses are WORLD's."""
    p = subprocess.run([shutil.which("node") or pytest.skip("no node"), "-e", f"const world = {{{world}}}; console.log(JSON.stringify(new Function('world', 'with (world) {{' + {json.dumps(code)} + '}}')(world)))"], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def by_windows(open_, code):
    """What CODE returns inside Windows.qml, with these windows open: (name, program, unit[, is it an X11 window]). A window that is put into `open` later is made with w()."""
    file = (CONSOLE / "qml/Windows.qml").read_text()
    lists = {name: re.sub(r"\s+// .*", "", re.search(rf"^    readonly property var {name}: (.*?)\n(?=    \S)", file, re.M | re.S)[1]) for name in ("small", "prompts", "houses", "launchers", "system")}
    names = re.findall(r"^    function (\w+)\(", file, re.M)
    given = "open: [], foremost: null, fills: false, grown: [], looked: [], start: null, before: [], late: false, playing: false, closing: false, ending: false, counted: 0, others: [], asked: null, awaited: null, lives: false, shown: [], unseen: '', unit: '', first: 0, since: 0, me: '', mine: 'org.tgos.console', asks: [], heard: []"
    code = f"""{" ".join(f"{name} = {js};" for name, js in lists.items())} {functions("Windows.qml", *names)}
        const w = (name, pid, unit, x11) => ({{ name, pid, unit, x11: !!x11, win: name + pid, full: false, index: 0, model: {{ display: name, IsActive: false }} }});
        const timer = {{ interval: 6000, runs: false, start() {{ this.runs = true }}, stop() {{ this.runs = false }}, restart() {{ this.runs = true }} }};
        gone = timer; patience = {{ restart() {{ }} }}; of = test => open.filter(test); raise = found => found.length > 0; opened = () => heard.push("opened"); either = w => heard.push(["either", w.name]);
        entered = (number, name) => heard.push(["entered", number, name]); Qt = {{ callLater(what) {{ what() }} }}; ask = (what, value, done) => asks.push([what, value, done]);
        open = {json.dumps([list(one) for one in open_])}.map(one => w(...one)); {code}"""
    return by_node(", ".join([given] + [f"{name}: 0" for name in [*lists, *names, "gone", "patience", "opened", "either", "entered", "ask", "Qt"] if name != "me"]), code)


GAME, CHAT = ("steam_app_400", 11, "app-steam-app400-7.scope"), ("discord", 12, "app-discord@1.service")


@pytest.mark.parametrize("adopted, open_, its", [
    (CHAT, [GAME, CHAT], [CHAT]), (GAME, [GAME, CHAT], [GAME]),
    (("editor", 13, "app-steam@1.service"), [GAME, ("editor", 13, "app-steam@1.service"), ("a tool of Steam's", 14, "app-steam@1.service")], [("editor", 13, "app-steam@1.service")]),
    (("a.exe", 15, "app-heroic@1.service"), [("a.exe", 15, "app-heroic@1.service"), ("b.exe", 16, "app-heroic@1.service")], [("a.exe", 15, "app-heroic@1.service")]),
    (("java", 17, "app-editor@1.service"), [("java", 18, "app-minecraft@1.service"), ("java", 17, "app-editor@1.service")], [("java", 17, "app-editor@1.service")]),
    (CHAT, [GAME, CHAT, CHAT], [CHAT, CHAT]), (("chat", 12, None), [GAME, ("chat", 12, None)], [("chat", 12, None)])])
def test_quitting_a_program_closes_nothing_but_that_program(adopted, open_, its):
    """The center button over a program that was open already makes it the one that "Quit" and "Force quit" are for. A game behind it lost what was not saved."""
    found = by_windows(open_, f"""adopt(open.find(w => w.name === {json.dumps(adopted[0])} && w.pid === {adopted[1]}));
        return [false, true].map(later => {{ late = later; return its().map(w => [w.name, w.pid, w.unit]) }});""")
    assert found == [[list(w) for w in its]] * 2                            # also when nothing new has opened for a while


def test_only_windows_that_are_asked_to_close_hold_up_a_restart():
    """KWin asks no X11 window, so neither Steam nor a Proton game holds anything up. Turning off said that they "aren't closing", and waited for two minutes."""
    assert by_windows([(*GAME, True), ("steam", 9, "app-steam@1.service", True), ("org.tgos.console", 8, "")], "look(); return others") == []
    assert by_windows([(*GAME, True), ("org.kde.kate", 9, "app-kate@1.service")], "look(); return others") == ["org.kde.kate"]


@pytest.mark.parametrize("reply, x11", [('{ value: { clientMachine: new Text("localhost") } }', True), ('{ value: { clientMachine: new Text("") } }', False), ('{ value: {} }', False), ('{ value: null }', False), ('{ isError: true, value: { clientMachine: new Text("x") } }', False)])
def test_kwin_says_which_window_is_an_x11_one(reply, x11):
    """Qt's D-Bus module gives a text as an object. Taken as "true", every window counted as an X11 one, and a restart asked nobody whether to save."""
    said = re.search(r"reply\.finished\.connect\(\(\) => (\{.*\})\);", (CONSOLE / "qml/Windows.qml").read_text())[1]
    assert by_node("one: { x11: false }", f"class Text {{ constructor(t) {{ this.value = t }} toString() {{ return this.value }} }} const reply = {reply}; (() => {said})(); return one.x11") is x11


def test_a_game_that_nobody_follows_is_seen():
    """"Start Portal instead?", and the first game opens all the same: once Portal is quit, the menu has to know it."""
    first, second = ("steam_app_620", 21, "app-steam-app620-9.scope"), GAME
    assert by_windows([], f"""follow({{ id: "steam:400" }}); open.push(w(...{json.dumps(second)})); count(); look(); const alone = unseen; open.push(w(...{json.dumps(first)})); look();
        return [alone, playing, its().map(w => w.name), unseen]""") == ["", True, ["steam_app_400"], "steam_app_62021"]
    assert by_windows([CHAT, ("steam", 9, "app-steam@1.service")], "look(); return unseen") == ""       # a program of the desktop is not a game, and neither is a store


def test_the_game_that_was_given_up_is_not_taken_for_the_next_one():
    """Two games of Heroic after one another: nothing says which of them a window belongs to. "Quit" closed both, under the name of the second."""
    a, b = ("cyber.exe", 31, "app-heroic@1.service"), ("witch.exe", 32, "app-heroic@1.service")
    opens = lambda doubt: f"""follow({{ id: "heroic:gog:2" }}, {doubt}); open.push(w(...{json.dumps(a)})); count(); if (heard[0]?.[0] === "either") {{ adopt(open[0]) }} open.push(w(...{json.dumps(b)})); count(); look();
        return [heard[0], its().map(w => w.name), unseen]"""
    assert by_windows([], opens("true")) == [["either", "cyber.exe"], ["cyber.exe"], "witch.exe32"]
    assert by_windows([], opens("false"))[:2] == ["opened", ["cyber.exe", "witch.exe"]]
    a, b = ("steam_app_default", 31, "app-heroic@1.service"), ("steam_app_default", 32, "app-heroic@1.service")         # what umu calls the window of a game that it doesn't know
    assert by_windows([], opens("true")) == [["either", "steam_app_default"], ["steam_app_default"], "steam_app_default32"]


@pytest.mark.parametrize("entry, first", [("steam:400", GAME), ("heroic:gog:1", None)])
def test_a_program_that_fills_the_screen_is_not_the_game(entry, first):
    """Firefox showed a video in full screen beside a game, and "Quit game" closed both."""
    other = ("org.mozilla.firefox", 51, "app-flatpak-org.mozilla.firefox-7.scope")
    assert by_windows([], f"""follow({{ id: "{entry}" }}); {f"open.push(w(...{json.dumps(first)}));" if first else ""} const film = w(...{json.dumps(other)}); film.full = film.fills = true; open.push(film); count(); return its().map(w => w.name)""") == ([first[0]] if first else [])
    assert by_windows([], f"""follow({{ id: "heroic:gog:1" }}); const it = w("a.exe", 52, null); it.full = it.fills = true; open.push(it); count(); const early = playing; it.unit = "init.scope"; count(); return [early, playing]""") == [False, True]


def test_a_game_that_was_open_before_can_be_shown_and_quit():
    """Heroic starts no second copy of a game that is open. After 20 seconds the old window counted, and in the next moment nothing did: "Running", and no way to show or quit it."""
    game = ("cyber.exe", 31, "app-heroic@1.service")
    assert by_windows([game], 'follow({ id: "heroic:gog:1" }); count(); const soon = playing; late = true; count(); count(); return [soon, playing, its().map(w => w.name)]') == [False, True, ["cyber.exe"]]


def test_a_small_question_can_be_quit_when_it_is_what_the_menu_is_for():
    assert by_windows([("org.kde.kdialog", 41, "app-x@1.service")], "adopt(open[0]); return [playing, its().map(w => w.name)]") == [True, ["org.kde.kdialog"]]


def test_the_way_back_leads_to_the_program_that_holds_up_the_restart():
    assert by_windows([("org.kde.kate", 9, "app-kate@1.service"), (*GAME, True)], "let seen; raise = found => { seen = found.map(w => w.name); return true }; show(); return seen") == ["org.kde.kate"]


def test_what_opens_after_kwin_has_asked_holds_nothing_up():
    kate, late = ("org.kde.kate", 9, "app-kate@1.service"), ("witcher.exe", 10, "app-heroic@1.service")
    assert by_windows([kate], f"""look(); const all = []; fix(true); all.push(others); open.push(w(...{json.dumps(late)})); look(); all.push(others); open.shift(); look(); all.push(others); fix(false); all.push(others); return all""") \
        == [["org.kde.kate"], ["org.kde.kate"], [], ["witcher.exe"]]


@pytest.mark.parametrize("entry, name", [('{ id: "steam", tool: true }', "org.kde.kdialog"), ('{ id: "steam:400" }', "org.gnome.zenity"), ('{ id: "heroic:gog:2" }', "zenity"), ('{ id: "lutris:7" }', "yad")])
def test_a_small_question_of_a_launchers_script_is_no_game(entry, name):
    """Steam's first start showed its welcome message as a game called "KDialog"."""
    assert by_windows([], f"follow({entry}); open.push(w('{name}', 41, 'app-steam@1.service')); count(); look(); return [heard, playing, unseen, asking().map(w => w.name)]") == [[], False, "", [name]]


@pytest.mark.parametrize("change, answer, then", [
    ("", {"alive": True}, [True, True, True]), ("", {"alive": False}, [False, False, False]), ("", {"error": "no service"}, [False, False, False]), ("quit();", None, [False, False, False]), ("first -= 400000;", None, [False, False, False]),
    ("since -= 100000;", None, [False, False, False]), ("unit = '';", None, [False, False, False]), ("unseen = 'another game';", None, [False, False, False]), ("start.house = 'epic';", None, [False, False, False])])          # Epic's launcher is a Windows program itself, so something of it always runs
def test_a_game_whose_launcher_has_closed_is_still_starting(change, answer, then):
    """The game's own launcher was gone for more than 6 seconds before the game opened: the screens said that it had ended, and a second press of Play started it again."""
    found = by_windows([], f"""follow({{ id: "steam:400" }}); open.push(w(...{json.dumps(GAME)})); count(); first = Date.now(); open = []; count(); const waits = gone.runs && gone.interval === 6000; gone.runs = false; {change} check();
        const [one] = asks; if (one) {{ one[2]({json.dumps(answer)}) }} const now = [playing, closing, gone.runs], alive = lives;
        open = [w(...{json.dumps(GAME)})]; count(); const after = lives; open = []; count(); return [alive === now[0] && !after && waits && gone.interval === (ending ? 1500 : start.house === "epic" ? 30000 : 6000), one?.slice(0, 2), ...now]""")
    assert found == [True, ["alive", {"unit": GAME[2]}] if answer else None, *then]


def test_what_of_a_game_still_runs(tmp_path, monkeypatch):
    def folder(name, events="", *pids):
        (tmp_path / "app.slice" / name).mkdir(parents=True)
        (tmp_path / "app.slice" / name / "cgroup.events").write_text(f"populated {events}\nfrozen 0\n")
        (tmp_path / "app.slice" / name / "cgroup.procs").write_text("".join(f"{pid}\n" for pid in pids))
    wine = tmp_path / "wineserver"
    wine.write_text("#!/bin/sh\nread x\n")
    wine.chmod(0o755)
    p = subprocess.Popen([wine], stdin=subprocess.PIPE)
    try:
        for _ in range(100):
            if Path(f"/proc/{p.pid}/comm").read_text() == "wineserver\n":
                break
            time.sleep(0.02)
        folder("app-steam-app400-7.scope", "1")
        folder("app-steam-app620-8.scope", "0")
        folder("app-heroic@1.service", "1", os.getpid(), 2 ** 30)
        folder("app-flatpak-com.heroicgameslauncher.hgl-5.scope", "1", os.getpid(), p.pid)
        said = {name: F.alive({"unit": name}, tmp_path)["alive"] for name in ("app-steam-app400-7.scope", "app-steam-app620-8.scope", "app-steam-app500-9.scope", "app-heroic@1.service", "app-flatpak-com.heroicgameslauncher.hgl-5.scope", "", "../app-steam-app400-7.scope", "*")}
        assert [name for name, is_ in said.items() if is_] == ["app-steam-app400-7.scope", "app-flatpak-com.heroicgameslauncher.hgl-5.scope"]
    finally:
        p.stdin.close()
        p.wait()
    assert F.answer("alive", {}) == {"alive": False}


@pytest.mark.parametrize("over, held, active, then", [
    ("sure", True, True, ["sure", "refused"]), ("sure", True, False, ["sure", "in front"]), ("leaving", False, True, ["leaving", "refused"]), ("leaving", False, False, ["leaving", "in front"]),
    ("typing", False, True, ["typing", "refused"]), ("typing", False, False, ["typing", "in front"]),
    ("sure", False, True, ["menu", ""]), ("", False, True, ["menu", ""])])
def test_the_center_button_hides_no_question_that_holds_up_a_restart(over, held, active, then):
    """The PC restarts after two minutes, whatever is on the screen. Half a password isn't thrown away either."""
    world = f"""over: {json.dumps(over)}, active: {json.dumps(active)}, ours: {json.dumps(active)}, did: "", visiting: false, center: 0, stays: 0, switcher: {{ }}, release() {{ }}, back() {{ }}, sure: {{ request: {{ held: {json.dumps(held)} }} }}, rise() {{ world.did = "in front" }}, lifts: false,
        top: {{ refuse() {{ world.did = "refused" }} }}, windows: {{ item: {{ }} }}"""
    assert by_node(world, functions("Main.qml", "stays", "center") + "center(); return [over, did]") == then


@pytest.mark.parametrize("change, asks", [("", 1), ("held = null", 0), ("answered = 7", 0), ("going = ''", 0), ("over = 'sure'; sure.request = { held: true }", 0), ("over = 'menu'", 1), ("over = 'sure'", 1)])
def test_the_question_that_holds_up_a_restart_stays_until_it_is_answered(change, asks):
    """HOLD runs when KWin asks, and after everything else that comes over the screens. It asks once, and in front: the program's own window may lie over it."""
    main = (CONSOLE / "qml/Main.qml").read_text()
    assert re.search(r"onHeldChanged: if \(held\) \{ hold\(\) \}", main) and "if (held) { Qt.callLater(hold) } else if (!over) { Qt.callLater(claim) }" in main
    world = """over: "leaving", held: { id: 7 }, answered: -1, going: "restart", shell: false, asked: true, others: ["Kate"], hold: 0, fronts: 0, asks: 0, answers: [], sure: { request: {} }, qsTr: text => text, rise() { world.fronts++ },
        windows: { item: { show() { } } }, notices: { item: { go(on) { world.answers.push(on) } } },
        host: { question(request, yes, no) { world.asks++; world.sure.request = request; world.over = "sure"; world.yes = yes; world.no = no } }, yes: 0, no: 0"""
    code = "String.prototype.arg = function(x) { return this.replace(/%\\d/, x) };" + functions("Main.qml", "hold")
    assert by_node(world, f"{code} {change}; hold(); hold(); return [asks, fronts]") == [asks, asks]
    assert by_node(world, f"{code} others = []; hold(); return sure.request.title").startswith("A program isn")        # whatever holds it up, the question has words
    if not change:
        assert by_node(world, f"{code} going = ''; shell = true; hold(); return [asks, going]") == [1, "end"]             # without the desktop nobody else can answer it
        assert by_node(world, f"{code} going = 'desktop'; shell = true; hold(); return asks") == 0
        assert by_node(world, f"{code} hold(); over = ''; no(); return going") == ""       # the next one that KWin asks is not ours
        assert by_node(world, f"{code} hold(); over = ''; yes(); hold(); return [asks, answers, over, asked]") == [1, [True], "leaving", True]
        assert by_node(world, f"{code} hold(); over = ''; no(); hold(); return [asks, answers, over, asked]") == [1, [False], "", False]


PLAYING = """over: "", page: "home", yields: false, early: () => false, running: null, store: null, wanted: null, visiting: false, since: 0, dropped: null, there: false, asks: [], follows: [], open: [], pressed: null, closed: 0, unseen: "", adopts: [], did: [], home: { ready: true, games: [], row: [], index: 0 }, claim: 0, drop: 0, ended: 0, shop: 0,
        starting: { begin(g) { this.game = g; this.opened = false }, opened: false }, ahead: { restart() { } }, front() { world.did.push("front") }, top: { refuse() { world.did.push("refused") }, act() { world.did.push("act") } }, adopt(w) { world.adopts.push(w.win) },
        host: { ask(what, value) { world.asks.push([what, value.id]) } }, release(counts) { const was = world.pressed; world.pressed = null; if (was && counts) { was.act() } },
        windows: { item: { there: true, closing: false, lives: false, quit() { }, giveUp() { world.did.push("no longer waits") }, follow(entry, doubt) { world.follows.push([entry.id, doubt]); return world.open.includes(entry.id) }, of(test) { return [{ win: "a" }, { win: "b" }].filter(test) } } }, play: 0, quit: 0, press: 0"""


def by_main(code):
    return by_node(PLAYING, functions("Main.qml", "play", "quit", "press", "claim", "drop") + code)


def test_a_store_that_is_open_is_asked_for_its_big_screen_too():
    """With Steam's small window open on the desktop, "Get games" brought that one to the front, which is made for a mouse."""
    steam = "play({ id: 'steam', tool: true })"
    assert by_main(f"open = ['steam']; {steam}; return [asks, page, starting.opened]") == [[["launch", "steam"]], "starting", True]
    assert by_main(f"running = {{ id: 'steam', tool: true }}; there = true; {steam}; return [asks, did]") == [[["launch", "steam"]], ["front"]]
    assert by_main(f"running = {{ id: 'steam', tool: true }}; {steam}; return [asks, did]") == [[], ["front"]]         # it is still starting: asked again, it would start twice
    assert by_main("open = ['steam:400']; play({ id: 'steam:400' }); return asks") == []        # a game that is open is not started again


def test_the_next_game_of_a_launcher_knows_that_another_one_may_still_open():
    a, b = "{ id: 'heroic:gog:1' }", "{ id: 'heroic:gog:2' }"
    given_up = lambda first, second: f"play({first}); play({second}); const asked = over; quit(); return [asked, follows, running.id]"
    assert by_main(given_up(a, b)) == ["change", [["heroic:gog:1", False], ["heroic:gog:2", True]], "heroic:gog:2"]
    assert by_main(given_up("{ id: 'steam:1' }", "{ id: 'steam:2' }"))[1][1] == ["steam:2", False]          # Steam's windows say which game they are
    assert by_main(given_up(a, "{ id: 'lutris:2' }"))[1][1] == ["lutris:2", False]
    assert by_main(f"play({a}); quit(); play({a}); return follows")[1] == ["heroic:gog:1", False]
    assert by_main(f"play({a}); quit(); dropped.at -= 200000; play({b}); return follows")[1] == ["heroic:gog:2", False]


def test_a_game_that_nobody_waits_for_anymore_may_still_open():
    """A slow first start: after 90 seconds B, and another game. The first one then opened under the name of the second, and "Quit" closed both."""
    a, b = "{ id: 'heroic:gog:1' }", "{ id: 'heroic:gog:2' }"
    assert by_main(f"play({a}); drop(); play({b}); return [follows[1], did]") == [["heroic:gog:2", True], ["no longer waits"]]
    assert by_main(f"play({a}); drop(); play({{ id: 'epic:f' }}); return follows[1]") == ["epic:f", True]          # Lutris and Heroic start games of Epic's too
    assert by_main(f"play({a}); drop(); play({{ id: 'steam:2' }}); return follows[1]") == ["steam:2", False]
    main = (CONSOLE / "qml/Main.qml").read_text()
    assert "if (starting.gaveUp) { drop() }" in main and "onTriggered: window.drop() }" in main and main.count("dropped = ") == 1


def test_a_game_that_still_runs_without_a_window_is_not_started_again():
    """Its own launcher had closed and the game was on its way. "Keep playing" started it a second time, and another game started without a question."""
    a, b = "{ id: 'heroic:gog:1' }", "{ id: 'heroic:gog:2' }"
    waits = f"play({a}); there = true; windows.item.closing = true; windows.item.lives = true;"
    assert by_main(f"{waits} play({a}); return [asks.length, did]") == [1, ["front"]]
    assert by_main(f"{waits} play({b}); const asked = over; quit(); return [asked, running.id, follows[1]]") == ["change", "heroic:gog:2", ["heroic:gog:2", True]]
    assert by_main(f"{waits} windows.item.lives = false; play({b}); return [over, running.id]") == ["", "heroic:gog:2"]          # that one has ended


def test_a_game_that_nobody_follows_is_the_running_one_when_nothing_else_is():
    assert by_main("unseen = 'b'; claim(); return adopts") == ["b"]
    for busy in ("running = { id: 'steam:1' }", "home.ready = false", "over = 'menu'", "page = 'starting'", "unseen = ''"):
        assert by_main(f"unseen = 'b'; {busy}; claim(); return adopts") == [], busy


def test_a_press_that_was_meant_for_a_game_that_crashed_starts_nothing():
    """A game crashed while its player pressed A: the home screen came with that game chosen, and the next press started it again."""
    a = "press(true); press(false);"
    assert by_main(f"{a} return did") == ["act"]
    assert by_main(f"closed = Date.now() - 900; {a} closed -= 600; {a} closed -= 1100; {a} return did") == ["refused", "refused", "act"]      # as long as the presses go on


@pytest.fixture
def started(tmp_path, monkeypatch):
    """What the person's systemd was asked to start, on a PC with Steam and Lutris."""
    entry(tmp_path, "steam.desktop")
    entry(tmp_path, "net.lutris.Lutris.desktop")
    monkeypatch.setattr(F, "data_folders", lambda: [tmp_path])
    monkeypatch.setattr(F, "LISTED", {})
    ran = []
    monkeypatch.setattr(F, "run", lambda argv, seconds=10: ran.append(argv) or "")
    return ran


def test_a_launcher_is_started_by_the_persons_systemd_and_never_by_us(started):
    assert F.answer("launch", {"id": "lutris"}) == {} and F.answer("launch", {"id": "steam"}) == {}
    assert all(argv[:2] == ["systemd-run", "--user"] and "--scope" not in argv for argv in started)
    assert [argv[argv.index("kstart"):] for argv in started] == [["kstart", "--application", "net.lutris.Lutris"], ["kstart", "--application", "steam", "--url", "steam://open/bigpicture"]]
    for value in ({"id": "heroic"}, {"id": "/bin/sh"}, {}):
        assert "error" in F.answer("launch", value)
    assert len(started) == 2


def test_a_game_is_started_through_its_launchers_own_entry(started, monkeypatch):
    """Not through the desktop portal: with two programs for the address that asks with a window for a mouse, and the launcher then runs in the portal's unit, where TGOS's rules for launchers don't reach it."""
    listed = [Y.Game("steam:400", "Portal", "Steam", "steam://rungameid/400"), Y.Game("steam:620", "Portal 2", "Steam", "steam://rungameid/620", flatpak=True), Y.Game("heroic:legendary:x", "X", "Epic Games", "heroic://launch?appName=x&runner=legendary")]
    monkeypatch.setattr(Y, "games", lambda home, left_out=None: listed)
    apps = {}
    monkeypatch.setattr(F, "handler", lambda address: apps.get(address.partition(":")[0], ""))
    assert F.answer("play", {"id": "steam:400"}) == {}
    [argv] = started
    assert argv[:2] == ["systemd-run", "--user"] and argv[argv.index("kstart"):] == ["kstart", "--application", "steam", "--url", "steam://rungameid/400"]
    assert "error" in F.answer("play", {"id": "steam:620"})                  # a game of the other Steam, which is not here
    assert "nothing here opens" in F.answer("play", {"id": "heroic:legendary:x"})["error"]
    apps["heroic"] = "heroic-made-by-hand.desktop"                          # a launcher that came as a single file has registered itself
    assert F.answer("play", {"id": "heroic:legendary:x"}) == {} and started[-1][-4:] == ["--application", "heroic-made-by-hand", "--url", listed[2].open]
    for value in ({"id": "steam:1"}, {"id": "steam://run/1"}, {}, {"id": ["steam:400"]}, {"id": "steam:400", "open": "file:///etc/passwd"}):
        F.answer("play", value)
    assert [argv[-1] for argv in started[2:]] == ["steam://rungameid/400"]    # an address is never taken from whoever asks


@pytest.mark.parametrize("cgroup, unit", [
    ("0::/user.slice/user-1000.slice/user@1000.service/app.slice/app-steam-app400-812.scope", "app-steam-app400-812.scope"), ("0::/user.slice/user-1000.slice/user@1000.service/app.slice/app-steam@6f.service/sub", "app-steam@6f.service"),
    ("0::/user.slice/user-1000.slice/session-2.scope", ""), ("0::/user.slice/user-1000.slice/user@1000.service/init.scope", ""), ("0::/", "")])
def test_the_unit_of_a_program(monkeypatch, tmp_path, cgroup, unit):
    (tmp_path / "77").mkdir()
    (tmp_path / "77/cgroup").write_text(cgroup + "\n")
    monkeypatch.setattr(F, "Path", lambda path: tmp_path / path.removeprefix("/proc/"))
    assert F.unit(77) == unit
    assert [F.unit(x) for x in (78, 1, 0, -5, None, "77", "../77")] == [""] * 7


def test_a_game_that_hangs_is_ended_and_nothing_else(monkeypatch):
    """It is asked politely first. Of Steam's games the whole unit goes; the launcher's own unit never does, and a part of the desktop is not touched."""
    polite = subprocess.Popen(["sleep", "60"])
    deaf = subprocess.Popen([sys.executable, "-c", "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print(flush=True); time.sleep(60)"], stdout=subprocess.PIPE)
    desktop = subprocess.Popen(["sleep", "60"])
    deaf.stdout.readline()
    units, ran = {polite.pid: "app-steam@6f.service", deaf.pid: "app-steam-app400-812.scope", desktop.pid: "plasma-kwin_wayland.service"}, []
    monkeypatch.setattr(F, "unit", units.get)
    monkeypatch.setattr(F, "run", lambda argv, seconds=10: ran.append(argv) or "")
    try:
        assert F.stop({"pids": [polite.pid, deaf.pid, desktop.pid, 1, 0, -1, "7", None, 2 ** 30]}, patience=0.3) == {"ended": 2}
        assert (polite.wait(5), deaf.wait(5)) == (-signal.SIGTERM, -signal.SIGKILL) and desktop.poll() is None
        assert ran == [["systemctl", "--user", "kill", "--signal=KILL", "app-steam-app400-812.scope"]]
        assert F.stop({}) == F.stop({"pids": [polite.pid]}) == {"ended": 0}
    finally:
        for p in (polite, deaf, desktop):
            p.kill()
            p.wait()
            if p.stdout:
                p.stdout.close()


def test_opening_after_signing_in(tmp_path):
    file = tmp_path / "autostart/org.tgos.Console.desktop"
    assert F.start({}, file) == {"on": False}
    assert F.start({"on": True}, file) == {"on": True}
    text = file.read_text()
    assert "\nExec=tgos-console\n" in text and "\nTryExec=tgos-console\n" in text and [p.name for p in file.parent.iterdir()] == [file.name]      # TryExec: a version without console mode opens nothing
    assert F.start({"on": "no"}, file) == {"on": True}                      # only a clear answer changes it
    file.write_text(text + "Hidden=true\n")                                  # KDE's own switch for it leaves the file there
    assert F.start({}, file) == {"on": False} and F.start({"on": True}, file) == {"on": True}
    assert F.start({"on": False}, file) == {"on": False} and not file.exists()
    assert F.autostart({"XDG_CONFIG_HOME": str(tmp_path)}) == file


# --- the service ------------------------------------------------------------------------------------------------------------------------------------------------------

def test_an_answer_is_always_a_dictionary(monkeypatch):
    monkeypatch.setitem(F.ANSWERS, "bad", lambda v: 1 / 0)
    monkeypatch.setitem(F.ANSWERS, "good", lambda v: {"got": v})
    assert json.loads(service.reply("good", '{"a": 1}')) == {"got": {"a": 1}} and json.loads(service.reply("good", "")) == {"got": {}}
    for what, given in (("bad", "{}"), ("nothing", "{}"), ("good", "[1]"), ("good", "{"), ("good", "7")):
        assert list(json.loads(service.reply(what, given))) == ["error"]
    assert json.loads(service.reply("good", json.dumps({"a": "x" * service.LONGEST}))) == {"got": {}}       # too long to be one of ours


def test_the_journal_says_why_a_question_was_not_answered(capsys):
    """The screens only say that it didn't work. What was asked for stays out of the journal: it can be a password one day."""
    service.reply("launch", '{"id": "something private"}')
    said = capsys.readouterr()
    assert "'launch': Failed: no such launcher here" in said.err and "private" not in said.err + said.out


class Ended(BaseException):
    pass


@pytest.fixture
def serving(monkeypatch):
    """service.main() on a made-up bus, without controllers. Call it: it runs until the service has ended, and gives back the bus."""
    def end(code):
        raise Ended(code)
    monkeypatch.setattr(service.os, "_exit", end)
    monkeypatch.setattr(service.pad, "serve", lambda bus, known, used: None)

    def main(plan):
        bus = Bus(monkeypatch)
        plan(bus)
        with pytest.raises(Ended, match="0"):
            service.main()
        return bus
    return main


def test_the_service_answers_and_ends_when_the_screens_are_gone(serving, monkeypatch):
    monkeypatch.setattr(F, "PICTURE", Tv().picture)
    got = []

    def plan(bus):
        bus.at(1, lambda: got.append(bus.call(":1.7", service.PATH, "Ask", "start", "{}")))
        bus.at(3, lambda: got.append(bus.call(":1.8", service.PATH, "Show")))        # a second start of console mode; it stays for no moment
        bus.at(60, lambda: got.append("still there"))
        bus.at(70, bus.leaves, ":1.7")
    monkeypatch.setitem(F.ANSWERS, "start", lambda v: {"on": False})
    bus = serving(plan)
    assert got == [[('{"on": false}',)], [()], "still there"] and bus.names == {service.NAME, pictures.NAME, f"org.kde.StatusNotifierHost-{os.getpid()}"} and bus.said == [("Wanted",)]


def test_the_service_has_the_pictures_counted(serving, monkeypatch):
    """KWin has the script while the overlay is over a game, and not a moment longer than the screens are there."""
    monkeypatch.setattr(F, "PICTURE", Tv().picture)
    said = json.dumps({"pictures": 118, "ms": 1000, "longest": 14})

    def plan(bus):
        ask = lambda second, method, value: bus.at(second, bus.call, ":1.7" if method == "Count" else ":1.2", pictures.PATH, method, value)
        ask(1, "Say", said)                     # from a script that was left over, for example
        ask(2, "Count", True)
        ask(3, "Say", said)
        ask(4, "Say", "{")
        ask(5, "Count", False)
        ask(6, "Say", said)                     # it was on its way
        ask(7, "Count", True)
        bus.at(60, lambda: bus.kwin.append("a minute"))
        bus.at(70, bus.leaves, ":1.7")
    bus = serving(plan)
    name = f"tgos-pictures-{os.getpid()}-"
    assert bus.said == [("Came", 118, 14)]
    assert bus.kwin == [("loadScript", str(pictures.SCRIPT), name + "1"), ("start",), ("unloadScript", name + "1"), ("loadScript", str(pictures.SCRIPT), name + "2"), ("start",), "a minute", ("unloadScript", name + "2"), "sent"]


def test_a_service_that_nobody_asks_ends(serving):
    before = time.monotonic()
    serving(lambda bus: bus.at(5, bus.call, ":1.8", service.PATH, "Show"))
    assert time.monotonic() - before < 5


def test_the_old_picture_is_back_before_the_service_ends(serving, monkeypatch):
    """Console mode crashed while it asked "Can you see this?", and the TV was off for a moment: the one try to go back failed, and the picture that nobody saw stayed."""
    tv = Tv()
    monkeypatch.setattr(F, "PICTURE", tv.picture)
    monkeypatch.setitem(F.ANSWERS, "screen", tv.picture.change)

    def off():
        off.text, tv.text = tv.text, ""

    def plan(bus):
        bus.at(1, bus.call, ":1.7", service.PATH, "Ask", "screen", '{"mode": "4"}')
        bus.at(5, off)
        bus.at(6, bus.leaves, ":1.7")
        bus.at(16, lambda: setattr(tv, "text", off.text))
    serving(plan)
    assert tv.told == ["mode.4", "mode.1"] and tv.picture.back is None


def test_a_question_that_takes_long_does_not_keep_the_name(serving, monkeypatch):
    """Otherwise the next console mode asks a service that is ending, and stays without games."""
    held = threading.Event()
    monkeypatch.setattr(F, "PICTURE", Tv().picture)
    monkeypatch.setitem(F.ANSWERS, "games", lambda v: held.wait(20) and {} or {})

    def plan(bus):
        bus.at(1, bus.call, ":1.7", service.PATH, "Ask", "games", "")
        bus.at(2, bus.leaves, ":1.7")
    before = time.monotonic()
    serving(plan)
    held.set()
    assert time.monotonic() - before < 5


def test_another_program_has_the_services_name(serving, capsys):
    serving(lambda bus: setattr(bus, "taken", True))
    assert "another program has the name org.tgos.ConsoleService" in capsys.readouterr().err


def test_the_screens_ask_only_what_the_service_answers():
    asked = {m for f in QML for called in re.findall(r"""\bask\(([^,]+),|for \(const what of \[([^\]]+)\]\) \{ ask\(what,""", f.read_text()) for m in re.findall('"(\\w+)"', "".join(called))}
    assert asked == set(F.ANSWERS)


# --- the program ------------------------------------------------------------------------------------------------------------------------------------------------------

def test_one_console_mode_at_a_time(tmp_path, monkeypatch):
    first = app.only_one(str(tmp_path))
    assert first is not None and app.only_one(str(tmp_path)) is None
    came = []
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(app, "bring_forward", lambda: came.append(1) or 0)
    monkeypatch.setattr(app, "show", lambda *a: pytest.fail("a second window"))
    assert app.main(["--in-its-place"]) == 0 and came == [1]
    os.close(first)
    monkeypatch.setenv("TGOS_CONSOLE_SCREENS", str(tmp_path / "nothing.qml"))
    assert app.main([]) == 1


OWNER = "/usr/lib/systemd/user/tgos-console.service"


@pytest.mark.parametrize("pid, main, file, wrong", [("812", "812", OWNER, False), ("977", "812", OWNER, True), ("977", "0", OWNER, True), ("812", "812", "/home/u/.config/systemd/user/tgos-console.service", True),
                                                   ("812", "", "", False), ("", "812", OWNER, False)],
                         ids=["it is the service", "another program", "another program, and ours never ran", "a service of the same name", "systemd says nothing", "nobody has the name"])
def test_who_answers_the_screens(pid, main, file, wrong):
    """Any program of the person can take the name on the bus first, and the page Security would show what it says."""
    asked = []

    def run(argv, **_):
        asked.append(argv)
        out = f"u {pid}" if "GetConnectionUnixProcessID" in argv and pid else {"MainPID": main, "FragmentPath": file}.get(argv[-2], "")
        return subprocess.CompletedProcess(argv, 0 if out or "StartServiceByName" in argv else 1, out + "\n", "")
    who = app.stranger(run)
    assert "StartServiceByName" in asked[0] and bool(who) == wrong and (not wrong or pid in who)


def test_console_mode_ends_when_somebody_else_answers(monkeypatch, capsys):
    ran = []
    monkeypatch.setattr(app, "stranger", lambda: "process 977 has the name")
    app.beware(lambda argv, **_: ran.append(argv), ran.append)
    assert ran[0][:2] == [app.SHOW_NOTICE, "--urgency=critical"] and ran[1:] == [app.REFUSES] and "process 977" in capsys.readouterr().err
    monkeypatch.setattr(app, "stranger", lambda: "")
    app.beware(lambda argv, **_: ran.append(argv), ran.append)
    assert len(ran) == 2


def test_a_text_for_qt():
    s, kept = app.string("Hé 🎮")
    assert s.length == 5 and kept.raw[:s.length * 2].decode("utf-16-le") == "Hé 🎮"


@pytest.mark.parametrize("file", QML, ids=lambda f: f.name)
def test_no_id_hides_a_property(file):
    """In QML an id wins over every property of that name, without a word: `id: early` on a timer hid the property `early`, and "Quit Hades?" read "Hades is still starting"."""
    text = re.sub(r"//.*", "", file.read_text())
    names = set(re.findall(r"\bproperty (?:alias|\w+(?:<\w+>)?) (\w+)", text)) | set(re.findall(r"\b(?:function|signal) (\w+)", text))
    assert names & set(re.findall(r"^\s*(?:\w+ \{ )?id: (\w+)", text, re.M)) == set()


# --- the files --------------------------------------------------------------------------------------------------------------------------------------------------------

def test_the_colors_are_the_systems():
    colors = ROOT / "packaging/look/draw/colors.py"
    if not colors.is_file():
        pytest.skip("this checkout has no look")
    spec = importlib.util.spec_from_file_location("look_colors", colors)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    ours = dict(re.findall(r'property color (\w+): "#(\w+)"', (CONSOLE / "qml/Look.qml").read_text()))
    dark, light = module.DARK, module.LIGHT
    assert ours == {"text": dark["text"], "mute": dark["mute"], "panel": dark["view"], "raised": dark["button"], "active": dark["active"], "good": dark["good"], "warn": dark["warn"], "bad": dark["bad"],
                    "blue": dark["select"], "ink": light["text"], "inkMute": light["mute"], "edge": "1a" + dark["text"]}


def test_every_drawing_that_is_named_is_there():
    drawn = set(re.findall(r'^    "([\w-]+)": "M', (CONSOLE / "qml/lines.js").read_text(), re.M))
    named = set()
    for f in QML:
        text = re.sub(r'===? "[^"]*"', "", f.read_text())
        for part in re.findall(r"\b(?:icon|drawing): ([^,;}\n]+)", text) + re.findall(r"Line \{[^}]*?name: ([^;}\n]+)", text) + re.findall(r"\b(?:say|tell)\([^\n]*?, ([^\n]*?)\)", text):
            named |= set(re.findall(r'"([a-z][a-z0-9-]*)"', part))
    assert len(drawn) > 35 and named <= drawn, sorted(named - drawn)
    assert {"wifi", "wifi-off", "wifi-low", "tv", "x", "circle-alert", "battery-low"} <= named      # what the search has to find


def test_text_is_big_enough_for_a_couch_and_has_four_sizes_and_two_weights():
    look = (CONSOLE / "qml/Look.qml").read_text()
    assert [int(re.search(rf"readonly property int {name}: (\d+)", look)[1]) for name in ("small", "plain", "large", "title")] == [28, 32, 44, 56]
    for f in QML:
        text = f.read_text()
        sizes = [found[1] for part in re.split(r"\bWords \{", text)[1:] if (found := re.search(r"\bsize: ([^;}\n]*)", part))]
        assert f.name in ("Name.qml", "Sign.qml", "Plate.qml", "Dial.qml") or not [size for size in sizes if re.search(r"\d{2}", size)], f.name        # a game's name, the letter in the round sign of a button, a name in place of a picture and the ring have their own
        assert set(re.findall(r"weight: Font\.(\w+)", text)) <= {"DemiBold", "Bold"} or f.name == "Words.qml", f.name
        assert "Font.Bold" not in text or f.name == "Name.qml", f.name


def test_every_text_is_one_of_ours():
    """Words.qml draws letters for the dots of the screen. One text that Qt draws by itself is stretched with the sheet, and looks ragged once KDE's part for icons has been loaded (E-1168)."""
    for f in QML:
        text = re.sub(r"//.*", "", f.read_text())
        assert f.name == "Words.qml" or not re.search(r"(?:^|[\s;{])(?:Text|TextEdit|TextInput|Label) \{|renderType|pixelSize|pointSize", text), f.name
    assert not re.search(r"setTextRenderType|setDefaultTextRenderType", (ROOT / "src/tgos/console/app.py").read_text())           # says it for the whole program, and that part says something else later


# --- the ring on the way in and out ----------------------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("own, systems, moves", [
    ("", "", True), ("[KDE]\nAnimationDurationFactor=0\n", "", False), ("[KDE]\nLookAndFeelPackage=x\nAnimationDurationFactor=0.0\n", "", False), ("[KDE]\nAnimationDurationFactor=0.25\n", "", True),
    ("[Other]\nAnimationDurationFactor=0\n", "", True), ("[KDE]\nx=1\n\n[Other]\nAnimationDurationFactor=0\n", "", True), ("[KDE]\nAnimationDurationFactor=\n", "", True),
    ("", "[KDE]\nAnimationDurationFactor=0\n", False), ("[KDE]\nAnimationDurationFactor=1\n", "[KDE]\nAnimationDurationFactor=0\n", True), (None, "[KDE]\nAnimationDurationFactor=0\n", False), (None, None, True)])
def test_whether_animations_are_turned_off_is_known_before_the_first_picture(tmp_path, own, systems, moves):
    for folder, text in (("home", own), ("etc", systems)):
        (tmp_path / folder).mkdir()
        if text is not None:
            (tmp_path / folder / "kdeglobals").write_text(text)
    assert app.moving(tmp_path / "home", f"{tmp_path}/nowhere:{tmp_path}/etc") is moves


def test_the_ring_gets_what_it_draws_with():
    """A name in Dial.qml that the drawing doesn't know, or the other way around, shows nothing at all, and Qt says so only where there is a graphics card."""
    drawing, item = (CONSOLE / "qml/dial.frag").read_text(), (CONSOLE / "qml/Dial.qml").read_text()
    needs = set(re.findall(r"^    float (\w+);", drawing, re.M)) - {"qt_Opacity"} | set(re.findall(r"uniform sampler2D (\w+);", drawing))
    given = set(re.findall(r"^        (?:readonly )?property (?:real|var) (\w+):", item.split("ShaderEffect {")[1].split("\n    }")[0], re.M))
    assert needs == given == {"t", "away", "back", "wide", "grain", "span", "emblem"} and set(re.findall(r'uniform: "(\w+)"', item)) == {"t", "away"}


# --- the installation -----------------------------------------------------------------------------------------------------------------------------------------------------

KWINS = "closeWaylandWindows cancellogout getWindowInfo clientMachine loadScript unloadScript callDBus windowActivated damaged isEffectLoaded loadEffect"


@pytest.fixture
def base(tmp_path):
    """A folder that has what console mode takes from the base."""
    for module in {m for f in QML for m in re.findall(r"^import ([a-zA-Z][\w.]*)", f.read_text(), re.M)}:
        folder = tmp_path / "usr/lib64/qt6/qml" / module.replace(".", "/")
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "qmldir").write_text("")
    (tmp_path / "usr/lib64/qt6/qml/org/kde/layershell/LayerShellQtQml.qmltypes").write_text(" ".join(f'"{name}"' for f in QML for name in re.findall(r"LayerShell\.Window\.(\w+)", f.read_text())))
    (tmp_path / "usr/lib64/qt6/plugins/ksystemstats").mkdir(parents=True)
    for part, names in (("gpu", "totalVram usedVram usage temperature"), ("cpu", "usage averageTemperature"), ("memory", "physical used total")):
        (tmp_path / f"usr/lib64/qt6/plugins/ksystemstats/ksystemstats_plugin_{part}.so").write_text(names, encoding="utf-16-le")
    (tmp_path / "usr/lib64/libtaskmanager.so.6").write_text("StackingOrder")
    (tmp_path / "usr/lib64/libQt6WaylandClient.so.6").write_text("QT_WAYLAND_DISABLED_INTERFACES left_ptr")
    (tmp_path / "usr/lib64/libwayland-cursor.so.0").write_text("XCURSOR_PATH default")
    units = tmp_path / "usr/lib/systemd/user"
    units.mkdir(parents=True)
    (units / "plasma-plasmashell.service").write_text("[Service]\nType=dbus\nBusName=org.kde.plasmashell\n")
    (units / "plasma-core.target").write_text("[Unit]\nWants=plasma-plasmashell.service\n")
    for unit in ("plasma-ksmserver.service", "plasma-ksplash.service", "plasma-kwin_wayland.service", "graphical-session.target"):
        (units / unit).write_text("")
    for file, text in (("lib64/qt6/plugins/plasma/kcms/systemsettings/kcm_landingpage.so", ""), ("share/systemsettings/categories/settings-root-category.desktop", "X-KDE-System-Settings-Category=rootcategory\n")):
        (tmp_path / "usr" / file).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / "usr" / file).write_text(text)
    (tmp_path / "usr/share/dbus-1/services").mkdir(parents=True)
    (tmp_path / "usr/share/dbus-1/services/org.kde.LogoutPrompt.service").write_text("")
    (tmp_path / "usr/lib64/libQt6Core.so.6.12.1").write_text("libglib-2.0.so.0")
    (tmp_path / "usr/bin").mkdir(parents=True)
    for program in ("kscreen-doctor", "kstart", "systemd-run", "systemctl", "busctl", "pkexec", "qsb-qt6"):
        (tmp_path / "usr/bin" / program).write_text("")
    (tmp_path / "usr/bin/qsb-qt6").write_text('#!/bin/sh\ncp "$5" "$4"\n')           # qsb-qt6 --glsl VERSIONS -o INTO FROM
    (tmp_path / "usr/bin/qsb-qt6").chmod(0o755)
    (tmp_path / "usr/bin/ksmserver").write_text("isShuttingDown")
    (tmp_path / "usr/bin/kwin_wayland").write_text("Effect-hidecursor InactivityDuration HideOnTyping", encoding="utf-16-le")
    (tmp_path / "usr/share/kwin/builtin-effects").mkdir(parents=True)
    (tmp_path / "usr/share/kwin/builtin-effects/hidecursor.json").write_text("{}")
    (tmp_path / "usr/lib64/libsystemd.so.0").write_text("".join(f"{name}\0" for name in re.findall(r"sd_\w+", (CONSOLE.parents[1] / "src/tgos/console/button.py").read_text())))
    (tmp_path / "usr/lib64/libkwin.so.6").write_text(KWINS)
    lines, numbers = [f"{n:024x}00000000,Pad,a:b1,b:b2," for n in range(100)], [struct.pack("<HHI8x", n, 0x054c, 34) for n in range(0x05c4, 0x05c4 + 50)]
    (tmp_path / "usr/lib64/libSDL3.so.0").write_bytes("\0".join(["", *lines, ""]).encode() + b"".join(numbers) + bytes(16))
    return tmp_path


def install(root):
    return subprocess.run(["bash", str(CONSOLE / "install.sh"), str(root)], capture_output=True, text=True, env=os.environ | {"PYTHON": sys.executable, "QSB": str(root / "usr/bin/qsb-qt6")})


def test_the_installation(base):
    p = install(base)
    assert p.returncode == 0, p.stderr
    shown = {f.name for f in (base / "usr/share/tgos/console").iterdir()}
    assert shown == {f.name for f in (CONSOLE / "qml").iterdir()} | {buttons.TABLE.name, "dial.frag.qsb", "pointer"} and buttons.TABLE.parent == app.SCREENS.parent
    for file, module in (("usr/bin/tgos-console", "tgos.console.app"), ("usr/libexec/tgos/tgos-console-service", "tgos.console.service"), ("usr/libexec/tgos/tgos-console-shell", "tgos.console.shell"),
                         ("usr/libexec/tgos/tgos-console-button", "tgos.console.button")):
        text = (base / file).read_text()
        assert module in text and "@" not in text and os.access(base / file, os.X_OK)
    unit = (base / "usr/lib/systemd/user/tgos-console.service").read_text()
    bus = (base / "usr/share/dbus-1/services/org.tgos.ConsoleService.service").read_text()
    assert "ExecStart=/usr/libexec/tgos/tgos-console-service" in unit and f"BusName={service.NAME}" in unit and f"Name={service.NAME}" in bus and "SystemdService=tgos-console.service" in bus
    for name, target in (("tgos-console-first.service", "plasma-core.target"), ("tgos-console-button.service", "graphical-session.target")):
        link = base / f"usr/lib/systemd/user/{target}.wants/{name}"
        assert link.is_symlink() and link.resolve() == (base / "usr/lib/systemd/user" / name).resolve() and link.is_file(), "nothing starts it"
    assert (base / f"usr/share/applications/{app.APP}.desktop").is_file() and app.SCREENS == Path("/usr/share/tgos/console/Main.qml")


@pytest.mark.parametrize("gone", ["usr/lib64/qt6/qml/org/kde/taskmanager", "usr/bin/kstart", "usr/bin/qsb-qt6", "usr/bin/kscreen-doctor", "usr/lib64/libSDL3.so.0", "usr/lib/systemd/user/plasma-plasmashell.service",
                                  "usr/lib64/libsystemd.so.0", "usr/bin/ksmserver", "usr/lib64/qt6/qml/org/kde/layershell/LayerShellQtQml.qmltypes",
                                  "usr/lib64/qt6/plugins/ksystemstats/ksystemstats_plugin_gpu.so", "usr/lib64/libQt6WaylandClient.so.6", "usr/lib64/libwayland-cursor.so.0",
                                  "usr/share/kwin/builtin-effects/hidecursor.json", "usr/bin/kwin_wayland"])
def test_a_base_that_lacks_a_part_stops_the_build(base, gone):
    shutil.rmtree(base / gone) if (base / gone).is_dir() else (base / gone).unlink()
    p = install(base)
    assert p.returncode != 0 and (Path(gone).name in p.stderr or "Hide Cursor" in p.stderr and ("kwin" in gone)) and not (base / "usr/bin/tgos-console").exists()


@pytest.mark.parametrize("lost, says", [("cancellogout", "KWin no longer asks"), ("clientMachine", "KWin no longer says"), ("damaged", "KWin no longer tells a script"), ("unloadScript", "KWin no longer tells a script"), ("loadEffect", "Hide Cursor")])
def test_a_kwin_that_asks_in_another_way_stops_the_build(base, lost, says):
    """KWin's question about programs that do not close is known by its name, and console mode puts it on the TV. And KWin says which windows are X11 ones, which it doesn't ask, and tells a script of
    ours about the pictures of a game."""
    (base / "usr/lib64/libkwin.so.6").write_text(KWINS.replace(lost, ""))
    p = install(base)
    assert p.returncode != 0 and says in p.stderr


def test_the_arrow_of_the_mouse(base, monkeypatch):
    """Its file as Wayland's library reads it: a list of sizes, and for each a picture with the place where it points. One that can't be divided by the scale would end the program, and one with more than
    64 dots at 200 % would take the arrow away from the graphics card."""
    assert install(base).returncode == 0
    data = (base / "usr/share/tgos/console/pointer/default/cursors/left_ptr").read_bytes()
    magic, head, _version, many = struct.unpack_from("<4s3I", data)
    assert (magic, head) == (b"Xcur", 16)
    sides, end = {}, 16 + 12 * many
    for kind, size, at in struct.iter_unpack("<3I", data[16:end]):
        long, same, nominal, version, wide, high, x, y, wait = struct.unpack_from("<9I", data, at)
        assert at == end and (long, same, nominal, version, wait) == (36, kind, size, 1, 0) and kind == 0xFFFD0002 and wide == high and x == y < wide / 8
        dots = [data[at + 36 + 4 * i:at + 40 + 4 * i] for i in range(wide * high)]
        assert all(max(dot[:3]) <= dot[3] for dot in dots), "a color above its alpha shines at the edges"
        assert dots[y * wide + x][3] > 200 and dots[-1][3] == 0 and sum(dot[3] == 255 for dot in dots) > 0.1 * wide * high
        sides[size], end = wide, at + 36 + 4 * wide * high
    assert end == len(data) and sides[24] == 32 and sides[48] == 64 and all(sides[24 * scale] % scale == 0 for scale in (1, 2, 3, 4)) and all(sides[size] % 2 == 0 for size in (48, 64, 72, 96))
    for name in ("XCURSOR_PATH", "QT_WAYLAND_DISABLED_INTERFACES"):
        monkeypatch.delenv(name, raising=False)
    app.pointer(base / "nowhere")
    assert "XCURSOR_PATH" not in os.environ, "without the file Qt keeps the arrow of the desktop"
    app.pointer(base / "usr/share/tgos/console/pointer")
    assert os.environ["XCURSOR_PATH"] == str(base / "usr/share/tgos/console/pointer") and os.environ["QT_WAYLAND_DISABLED_INTERFACES"] == "wp_cursor_shape_manager_v1"
    monkeypatch.delenv("XCURSOR_PATH"), monkeypatch.delenv("QT_WAYLAND_DISABLED_INTERFACES")


def test_a_layer_that_lost_a_name_stops_the_build(base):
    names = base / "usr/lib64/qt6/qml/org/kde/layershell/LayerShellQtQml.qmltypes"
    names.write_text(names.read_text().replace('"KeyboardInteractivityNone"', ""))
    p = install(base)
    assert p.returncode != 0 and names.name in p.stderr


def test_a_list_of_windows_that_lost_their_order_stops_the_build(base):
    (base / "usr/lib64/libtaskmanager.so.6").write_text("StackingOrders are gone".replace("StackingOrder", "Order"))
    p = install(base)
    assert p.returncode != 0 and "list of windows" in p.stderr


@pytest.mark.parametrize("file, name, said", [("libQt6WaylandClient.so.6", "left_ptr", "desktop's arrow"), ("libwayland-cursor.so.0", "XCURSOR_PATH", "desktop's arrow")])
def test_an_arrow_that_would_come_from_elsewhere_stops_the_build(base, file, name, said):
    file = base / "usr/lib64" / file
    file.write_text(file.read_text().replace(name, ""))
    p = install(base)
    assert p.returncode != 0 and said in p.stderr and file.name in p.stderr


def test_the_menu_over_a_game_takes_no_key_either():
    """The game stays the window in use. Many a game leaves the full screen when it isn't: Battlefield 4 was a small window beside the menu. The mouse is for the menu, so this one hears it."""
    text = (CONSOLE / "qml/Over.qml").read_text()
    asked = dict(re.findall(r"^ +LayerShell\.Window\.(\w+): (.*)$", text, re.M))
    assert (asked["layer"], asked["keyboardInteractivity"], asked["activateOnShow"]) == ("LayerShell.Window.LayerOverlay", "LayerShell.Window.KeyboardInteractivityNone", "false")
    assert asked["scope"] == '"on-screen-display"' and "Qt.WindowDoesNotAcceptFocus" in text and "WindowTransparentForInput" not in text and not re.search(r"Keys|requestActivate", text)


def test_the_window_over_a_game_takes_no_key_no_pointer_and_no_touch():
    """lab/console/screens.py leaves the lines of the layer out, because its stand-ins can't have them. Without them, or with a window that takes the keys, a game would stop as soon as somebody turns the volume."""
    text = (CONSOLE / "qml/Above.qml").read_text()
    asked = dict(re.findall(r"^ +LayerShell\.Window\.(\w+): (.*)$", text, re.M))
    assert (asked["layer"], asked["keyboardInteractivity"], asked["activateOnShow"]) == ("LayerShell.Window.LayerOverlay", "LayerShell.Window.KeyboardInteractivityNone", "false")
    assert asked["scope"] == '"on-screen-display"'                               # KWin's own movement for windows that open stays away from these
    assert {"Qt.WindowTransparentForInput", "Qt.WindowDoesNotAcceptFocus"} <= set(re.search(r"^ +flags: (.*)$", text, re.M)[1].split(" | "))
    assert not re.search(r"MouseArea|Handler|Keys|requestActivate", text)


# --- a new picture that nobody has answered for ------------------------------------------------------------------------------------------------------------------------

def noted(tv, folder, wait=60.0):
    """A picture with its note and its entry for the next sign-in, on the PC of TV. Each call is a new service on it."""
    return F.Picture(ask=lambda: tv.text, tell=tv.tell, wait=wait, again=0.05, note=folder / "state/tgos/console-picture.json", sign_in=folder / "autostart/org.tgos.Console.picture.desktop")


def files(folder):
    return sorted(p.name for p in folder.rglob("*") if p.is_file())


BOTH = ["console-picture.json", "org.tgos.Console.picture.desktop"]


@pytest.mark.parametrize("value, there, back", CHANGES, ids=["resolution", "HDR", "variable refresh rate"])
def test_the_old_picture_comes_back_when_the_service_or_the_pc_ended_before_the_answer(tmp_path, value, there, back):
    """KWin has kept the new picture by then, and a TV that shows nothing stayed black after every sign-in."""
    tv = Tv()
    noted(tv, tmp_path).change({"name": "HDMI-A-1"} | value)
    assert files(tmp_path) == BOTH and tv.told == [there]
    entry = (tmp_path / "autostart/org.tgos.Console.picture.desktop").read_text()
    assert "\nExec=systemctl --user start tgos-console.service\n" in entry and "\nTryExec=tgos-console\n" in entry
    later = noted(tv, tmp_path)
    later.recover()
    assert soon(lambda: later.back is None) and tv.told == [there, back] and tv.picture.screen() == F.screens(KSCREEN)[0]
    assert soon(lambda: files(tmp_path) == [])                               # nothing of it runs at the sign-in after that
    later.recover()
    assert later.back is None and len(tv.told) == 2


def test_nothing_is_left_for_the_next_sign_in_after_an_answer(tmp_path):
    tv = Tv()
    picture = noted(tv, tmp_path, wait=0.2)
    picture.change({"mode": "4"})
    assert picture.keep() == {"kept": True} and files(tmp_path) == []
    picture.change({"mode": "3"})
    assert files(tmp_path) == BOTH and soon(lambda: files(tmp_path) == []) and tv.told[-1] == "mode.4"


def test_the_note_knows_every_step_of_a_trial(tmp_path):
    """The PC can end between the note and the change, or after a second change: what is shown then is still ours, and what was there before the first one comes back."""
    tv = Tv()
    first = noted(tv, tmp_path)
    first.change({"mode": "4"})
    first.change({"hdr": False})
    first.timer.cancel()
    first.restore, tv.deaf = lambda turn: None, 1                            # it ends here and does not go back by itself any longer
    with pytest.raises(F.Failed):
        first.change({"mode": "3"})
    now = tv.picture.screen()
    assert files(tmp_path) == BOTH and (now["mode"], now["hdr"]) == ("4", False)
    later = noted(tv, tmp_path)
    later.recover()
    assert soon(lambda: files(tmp_path) == []) and tv.picture.screen() == F.screens(KSCREEN)[0]


@pytest.mark.parametrize("since", ["somebody chose another picture", "somebody chose the old one", "a month has passed", "the note can't be read", "another version wrote the note", "the note is gone"])
def test_an_old_note_changes_nothing(tmp_path, since):
    tv = Tv()
    noted(tv, tmp_path).change({"mode": "4"})
    note = tmp_path / "state/tgos/console-picture.json"
    if "chose" in since:
        tv.tell("output.HDMI-A-1.mode." + ("3" if "another" in since else "1"))
    elif "month" in since:
        [(uuid, trial)] = json.loads(note.read_text()).items()
        note.write_text(json.dumps({uuid: trial | {"at": time.time() - 40 * 86400}}))
    elif "gone" in since:
        note.unlink()
    else:
        note.write_text('{"back": ' if "read" in since else '{"back": {"name": "HDMI-A-1", "hdr": true, "places": {}}, "tried": {}}')
    told, text = len(tv.told), tv.text
    later = noted(tv, tmp_path)
    later.recover()
    assert soon(lambda: files(tmp_path) == []) and later.back is None and len(tv.told) == told and tv.text == text


def test_a_tv_that_is_off_at_the_next_sign_in_is_waited_for(tmp_path):
    tv = Tv()
    noted(tv, tmp_path).change({"mode": "4"})
    text, tv.text = tv.text, ""
    later = noted(tv, tmp_path)
    later.recover()
    time.sleep(0.2)
    assert later.back and files(tmp_path) == BOTH                            # and when the service ends before the TV comes, the sign-in after that does it
    tv.text = text
    assert soon(lambda: files(tmp_path) == []) and tv.told == ["mode.4", "mode.1"]


def test_a_full_disk_does_not_keep_the_picture_from_changing(tmp_path, capsys):
    tv = Tv()
    (tmp_path / "state").write_text("in the way")
    picture = noted(tv, tmp_path)
    picture.change({"mode": "4"})
    picture.restore()
    assert tv.told == ["mode.4", "mode.1"] and "not written down" in capsys.readouterr().out


OURS = F.PICTURE


@pytest.fixture(autouse=True)
def nobodys_picture(monkeypatch):
    """No test looks for a note on the PC that it runs on, or asks for its picture."""
    monkeypatch.setattr(F, "PICTURE", Tv().picture)


def test_the_service_has_a_note(tmp_path):
    assert OURS.note.parts[-2:] == ("tgos", BOTH[0]) and OURS.sign_in.name == BOTH[1] and OURS.sign_in.parent == F.autostart().parent
    assert F.trial({"XDG_STATE_HOME": str(tmp_path)}) == tmp_path / "tgos/console-picture.json" and F.trial({"XDG_STATE_HOME": "x"}) == F.trial({}) == Path.home() / ".local/state/tgos/console-picture.json"


def test_the_service_goes_back_at_its_start(serving, monkeypatch, tmp_path):
    """The sign-in after a trial starts it, and nobody asks it anything. It ends by itself."""
    tv = Tv()
    noted(tv, tmp_path).change({"mode": "4"})
    picture = noted(tv, tmp_path)
    monkeypatch.setattr(F, "PICTURE", picture)

    def plan(bus):
        gio = sys.modules["gi.repository"].Gio
        own = gio.bus_own_name_on_connection
        monkeypatch.setattr(gio, "bus_own_name_on_connection", lambda bus_, name, flags, got, lost: got and bus.later(got, bus_, name) or own(bus_, name, flags, got, lost))
    serving(plan)
    assert tv.told == ["mode.4", "mode.1"] and files(tmp_path) == []


def test_the_service_goes_back_when_it_is_stopped(serving, monkeypatch, tmp_path):
    """At the end of the session systemd sends it a signal, in the middle of the 15 seconds."""
    tv = Tv()
    picture = noted(tv, tmp_path)
    monkeypatch.setattr(F, "PICTURE", picture)
    monkeypatch.setitem(F.ANSWERS, "screen", picture.change)
    got, before = [], signal.signal(signal.SIGTERM, lambda *_: got.append("nobody listens"))

    def plan(bus):
        bus.at(1, bus.call, ":1.7", service.PATH, "Ask", "screen", '{"mode": "4"}')
        bus.at(20, lambda: os.kill(os.getpid(), signal.SIGTERM))
        bus.at(200, lambda: got.append("it runs on") or bus.quit())
    try:
        serving(plan)
    finally:
        signal.signal(signal.SIGTERM, before)
    assert got == [] and tv.told == ["mode.4", "mode.1"] and files(tmp_path) == []


# --- two screens ---------------------------------------------------------------------------------------------------------------------------------------------------------

def two(tv=(0, 0, 1, 1), monitor=(1920, 0), copies=0):
    """kscreen-doctor on a PC with a TV and a monitor side by side: (left, top, scale, rotation), (left, top). COPIES: the TV shows the picture of the monitor."""
    left, top, scale, turned = tv
    return f"""Output: 1 HDMI-A-1 6f1c
\tenabled
\treplication source:{copies}
\tModes:  1:1920x1080@60.00*!  2:1280x720@59.94  3:2560x1440@59.95  4:1920x1080@50.00
\tGeometry: {left},{top} 1920x1080
\tScale: {scale}
\tRotation: {turned}
\tVrr: incapable
\tHDR: incapable
Output: 2 DP-1 77aa
\tenabled
\treplication source:0
\tModes:  5:1920x1080@60.00*!  6:1280x720@60.00
\tGeometry: {monitor[0]},{monitor[1]} 1920x1080
\tScale: 1
\tRotation: 1
\tVrr: incapable
\tHDR: incapable
"""


class Desk(Tv):
    """kscreen-doctor on a PC with two screens."""

    def __init__(self, text):
        super().__init__()
        self.text = text

    def tell(self, *what):
        self.told.append([w.removeprefix("output.") for w in what])
        for w in what:
            _output, name, key, value = w.split(".")
            parts = re.split(r"(?=Output: )", self.text)
            for i, part in enumerate(parts):
                if f" {name} " in part:
                    parts[i] = (re.sub(rf"( {value}:\S+)", r"\1*", re.sub(r"\*", "", part), count=1) if key == "mode" else re.sub(r"Geometry: \S+", f"Geometry: {value}", part))
            self.text = "".join(parts)


@pytest.mark.parametrize("tv, monitor, mode, to", [
    ((0, 0, 1, 1), (1920, 0), "2", "1280,0"), ((0, 0, 1, 1), (1920, 0), "3", "2560,0"), ((0, 0, 1, 1), (0, 1080), "2", "0,720"), ((0, 0, 1.5, 1), (1280, 0), "2", "853,0"),
    ((0, 0, 1, 2), (1080, 0), "3", "1440,0"), ((0, 0, 1, 1), (1920, 800), "2", "1280,440"),
    ((1920, 0, 1, 1), (0, 0), "2", None), ((0, 0, 1, 1), (1920, 0), "4", None), ((0, 1080, 1, 1), (0, 0), "3", None)],
    ids=["smaller", "larger", "below", "with a scale", "on its side", "lower than the TV's middle", "the TV is on the right", "only another refresh rate", "the TV is below"])
def test_the_other_screen_stays_beside_the_tv(tmp_path, tv, monitor, mode, to):
    """KWin left it where it was: the mouse could not get over the gap, or both showed the same part of the desktop."""
    pc = Desk(two(tv, monitor))
    before, picture = pc.text.replace("!", ""), noted(pc, tmp_path)
    picture.change({"name": "HDMI-A-1", "mode": mode})
    assert pc.told == [[f"HDMI-A-1.mode.{mode}"] + ([f"DP-1.position.{to}"] if to else [])]          # in one call
    picture.restore()
    assert pc.text.replace("!", "") == before
    picture.change({"name": "HDMI-A-1", "mode": mode})
    later = noted(pc, tmp_path)
    later.recover()
    assert soon(lambda: files(tmp_path) == []) and pc.text.replace("!", "") == before
    later.change({"name": "HDMI-A-1", "mode": mode})
    pc.tell("output.DP-1.position.0,2000")                                   # somebody has moved it since
    last = noted(pc, tmp_path)
    last.recover()
    assert soon(lambda: files(tmp_path) == []) and last.screen("HDMI-A-1")["mode"] == "1" and last.screen("DP-1")["place"] == [0, 2000]


def test_a_tv_that_shows_the_picture_of_the_monitor():
    """The page showed the monitor's resolutions as the TV's, and changed the monitor."""
    pc = Desk(two(copies=2))
    assert [(s["name"], s["same"]) for s in F.screens(pc.text)] == [("HDMI-A-1", ["DP-1"]), ("DP-1", ["HDMI-A-1"])] and [s["same"] for s in F.screens(two())] == [[], []]
    pc.picture.change({"name": "HDMI-A-1", "mode": "3"})                     # it takes no room of its own, so nothing moves
    pc.picture.keep()
    pc.picture.change({"name": "DP-1", "mode": "6"})
    assert pc.told == [["HDMI-A-1.mode.3"], ["DP-1.mode.6"]]


class Sockets:
    """kscreen-doctor on a PC whose screens come and go. As KWin does it, a picture and a uuid belong to the screen, on whichever socket it is."""
    SIZES = {"1": (1920, 1080), "2": (1280, 720), "3": (2560, 1440)}

    def __init__(self, **plugged):
        self.told, self.asked, self.mode, self.place = [], 0, {"tv": "1", "monitor": "1"}, {"tv": "0,0", "monitor": "1920,0"}
        self.plug(**plugged)

    def plug(self, **plugged):
        self.plugged = {name.replace("_", "-"): its for name, its in plugged.items()}

    @property
    def text(self):
        self.asked += 1
        return "".join(f"Output: {i} {name} {its}\n\tenabled\n\treplication source:0\n\tModes: " + " ".join(f"{n}:{w}x{h}@60.00" + "*" * (n == self.mode[its]) for n, (w, h) in self.SIZES.items())
                       + "\n\tGeometry: {} {}x{}\n\tScale: 1\n\tRotation: 1\n\tHDR: incapable\n".format(self.place[its], *self.SIZES[self.mode[its]]) for i, (name, its) in enumerate(self.plugged.items(), 1))

    def tell(self, *what):
        self.told.append(what)
        for w in what:
            _output, name, key, value = w.split(".")
            getattr(self, {"mode": "mode", "position": "place"}[key])[self.plugged[name]] = value


@pytest.mark.parametrize("ended", [True, False], ids=["the PC was turned off", "console mode stayed open"])
def test_a_tv_that_is_gone_keeps_nobody_from_changing_another_screen(tmp_path, ended):
    """Every pick for the screen that was there ended with "That didn't work", because the TV's old picture had to come back first."""
    pc = Sockets(HDMI_A_1="tv")
    picture = noted(pc, tmp_path, wait=60 if ended else 0.2)
    picture.change({"mode": "2"})
    pc.plug(HDMI_A_2="monitor")
    if ended:
        picture = noted(pc, tmp_path)
        picture.recover()
    picture.wait = 60
    time.sleep(0.3)
    for mode in ("2", "3"):
        assert picture.change({"name": "HDMI-A-2", "mode": mode})["mode"] == mode and picture.keep() == {"kept": True}
    assert pc.mode == {"tv": "2", "monitor": "3"} and files(tmp_path) == BOTH and picture.keep() == {"kept": False}
    pc.plug(HDMI_A_2="monitor", HDMI_A_1="tv")
    assert soon(lambda: files(tmp_path) == []) and pc.mode == {"tv": "1", "monitor": "3"}


def test_the_old_picture_comes_back_on_another_socket(tmp_path):
    """Somebody who sees nothing plugs the TV in elsewhere, and KWin takes the new picture along."""
    pc = Sockets(HDMI_A_1="tv", DP_1="monitor")
    noted(pc, tmp_path).change({"name": "HDMI-A-1", "mode": "2"})
    assert (pc.mode["tv"], pc.place["monitor"]) == ("2", "1280,0")
    pc.plug(HDMI_A_1="monitor", HDMI_A_2="tv")
    later = noted(pc, tmp_path)
    later.recover()
    assert soon(lambda: files(tmp_path) == []) and (pc.mode["tv"], pc.mode["monitor"], pc.place["monitor"]) == ("1", "1", "1920,0")


def test_an_answer_counts_for_the_screen_that_was_asked_about(tmp_path):
    pc = Sockets(HDMI_A_1="tv", DP_1="monitor")
    picture = noted(pc, tmp_path)
    for name in ("HDMI-A-1", "DP-1"):
        picture.change({"name": name, "mode": "2"})
    both = json.loads((tmp_path / "state/tgos/console-picture.json").read_text())
    assert picture.keep() == {"kept": True} and list(both) == ["tv", "monitor"]
    later = noted(pc, tmp_path)
    later.recover()
    assert soon(lambda: files(tmp_path) == []) and pc.mode == {"tv": "1", "monitor": "2"}


def test_a_yes_on_another_screen_is_no_answer(tmp_path):
    """The TV shows nothing and somebody pulls its plug. The question "Can you see this?" moves to the monitor then, where everybody can see it."""
    pc = Sockets(HDMI_A_1="tv", DP_1="monitor")
    picture = noted(pc, tmp_path)
    picture.change({"name": "HDMI-A-1", "mode": "2"})
    pc.plug(DP_1="monitor")
    assert picture.keep() == {"kept": False} and files(tmp_path) == BOTH
    picture.restore()
    pc.plug(HDMI_A_1="tv", DP_1="monitor")
    assert soon(lambda: files(tmp_path) == []) and pc.mode["tv"] == "1"
    picture.change({"name": "HDMI-A-1", "mode": "2"})
    picture.ask = lambda: F.run(["/nobody/has/this"])                        # kscreen-doctor doesn't answer: the word of somebody who sees the picture counts
    assert picture.keep() == {"kept": True} and files(tmp_path) == [] and pc.mode["tv"] == "2"


def test_a_tv_that_stays_away_is_looked_for_less_and_less(tmp_path, monkeypatch, capsys):
    """The service started kscreen-doctor every 3 seconds for as long as console mode was open, also behind a game."""
    clock, timers = [1000.0], []

    class Timer:
        def __init__(self, seconds, what, given):
            timers.append((seconds, what, given))

        def start(self):
            pass
        cancel = start
    monkeypatch.setattr(F, "threading", SimpleNamespace(Timer=Timer, RLock=threading.RLock))
    monkeypatch.setattr(F, "time", SimpleNamespace(time=time.time, monotonic=lambda: clock[0]))
    pc = Sockets(HDMI_A_1="tv")
    picture = noted(pc, tmp_path, wait=15.0)
    picture.again = 3.0
    picture.change({"mode": "2"})
    pc.plug()

    def goes_off():
        seconds, what, given = next(t for t in reversed(timers) if t[1].__self__ is picture)       # not one that another test has left
        clock[0] += seconds
        what(*given)
        return seconds
    assert goes_off() == 15.0
    away, pc.asked, gone = clock[0], 0, []
    while clock[0] < away + 4 * 3600:
        gone.append((clock[0] - away, goes_off()))
    assert all(seconds <= max(3.01, since / 9) for since, seconds in gone) and round(max(seconds for _since, seconds in gone)) == 60 and pc.asked < 300, pc.asked
    assert capsys.readouterr().out.count("not back yet") == 1
    pc.plug(HDMI_A_1="tv")
    goes_off()
    assert pc.mode["tv"] == "1" and files(tmp_path) == []


def page_of_the_picture(world, code):
    text = (CONSOLE / "qml/PicturePage.qml").read_text()
    rows = re.search(r"^    rows: (.*?)\n\n", text, re.M | re.S)[1]
    return by_node("mode: null, changing: '', qsTr: text => text, act: 0, sizes: 0, speeds: 0, which: 0, socket: 0, got: 0, asked: [], chosen: null, host: { choose(title, options) { world.chosen = options } }, "
                   "ask(what, value) { this.asked.push([what, value]) }, " + world, functions("PicturePage.qml", "socket", "which", "got") + f"const rows = {rows}; {code}")


def test_with_two_screens_that_show_the_same_the_page_asks_which():
    assert page_of_the_picture('screen: { name: "DP-1", same: [], hdr: null, vrr: null }', "return rows") == []
    code = "rows[0].act(); const names = chosen.map(o => [o.text, o.marked]); chosen.forEach(o => o.what()); return [rows.map(r => [r.key, r.value]), names, asked]"
    assert page_of_the_picture('screen: { name: "DP-1", same: ["HDMI-A-1", "eDP-1", "Virtual-1"], hdr: null, vrr: null }', code) == [
        [["which", "DisplayPort 1"]], [["DisplayPort 1", True], ["HDMI 1", False], ["Virtual-1", False], ["Built-in screen", False]],
        [["screen", {"name": n}] for n in ("HDMI-A-1", "Virtual-1", "eDP-1")]]


@pytest.mark.parametrize("does, plugged, on, screen, asked, shown", [
    ("plugged", "HDMI-A-2", ["HDMI-A-2"], "HDMI-A-1", ["HDMI-A-2"], "HDMI-A-2"), ("plugged", "", [], "HDMI-A-1", [], "HDMI-A-1"), ("plugged", "HDMI-A-1", ["HDMI-A-1"], None, [], None),
    ("failed", "HDMI-A-2", ["HDMI-A-2"], "HDMI-A-1", ["HDMI-A-1", "HDMI-A-2"], "HDMI-A-2"), ("failed", "DP-1", ["DP-1", "HDMI-A-1"], "HDMI-A-1", ["HDMI-A-1"], "HDMI-A-1"), ("failed", "HDMI-A-1", [], "HDMI-A-1", ["HDMI-A-1"], "HDMI-A-1")],
    ids=["another socket", "no screen for a moment", "the page has just opened", "a pick for the TV that is gone", "a pick that failed for another reason", "nothing can be read"])
def test_the_page_follows_a_tv_that_somebody_plugs_in_elsewhere(does, plugged, on, screen, asked, shown):
    """It went on with the screen that was gone, and each pick ended with "That didn't work"."""
    text = (CONSOLE / "qml/PicturePage.qml").read_text()
    world = f"plugged: {json.dumps(plugged)}, screen: {json.dumps(screen and {'name': screen})}, failed: false, changing: 'mode', look: 0, got: 0, said: [], qsTr: text => text, asked: [], host: {{ say(words) {{ world.said.push(words) }} }}, " \
            f"ask(what, value, done) {{ world.asked.push(value.name); done({json.dumps(on)}.includes(value.name) ? {{ name: value.name }} : {{ error: 'gone' }}) }}"
    code = re.search(r"onPluggedChanged: (.*)", text)[1] if does == "plugged" else "got({ error: 'gone' })"
    assert by_node(world, functions("PicturePage.qml", "look", "got") + f"{code}; return [asked, screen && screen.name, said.length]") == [asked, shown, does == "failed"]


# --- updates that don't come, and findings that nobody names --------------------------------------------------------------------------------------------------------------

from test_failed_updates import BAD, GOOD, TIMER_ON, dep, fu, page, ref  # noqa: E402, F401 - the program itself says how each of these PCs is


OFF = {**TIMER_ON, "uupd.timer": {**TIMER_ON["uupd.timer"], "UnitFileState": "disabled", "ActiveState": "inactive"}}
SOON = {**TIMER_ON, "uupd.timer": {**TIMER_ON["uupd.timer"], "UnitFileState": "disabled"}}
STOPPED = {**TIMER_ON, "uupd.timer": {**TIMER_ON["uupd.timer"], "ActiveState": "inactive"}}
MASKED = {**TIMER_ON, "uupd.timer": {"LoadState": "masked", "UnitFileState": "masked", "ActiveState": "inactive"}}
ARRIVE = "Updates arrive by themselves."


def updates_of(monkeypatch, doc):
    with monkeypatch.context() as m:
        m.setattr(F.subprocess, "run", lambda argv, **k: subprocess.CompletedProcess(argv, 0, json.dumps(doc), ""))
        return F.updates()


@pytest.mark.parametrize("address, shows, more, words", [
    ("tgos:stable", TIMER_ON, {}, ARRIVE), ("tgos:0.1.9", TIMER_ON, {}, "Updates are on hold"), ("tgos@" + GOOD, TIMER_ON, {}, "Updates are on hold"), ("tgos:0.1.9", OFF, {"updating": True}, "Updates are on hold"),
    ("tgos:stable", OFF, {}, "Automatic updates are off"), ("tgos:stable", MASKED, {}, "Automatic updates are off"), ("tgos:stable", {**TIMER_ON, "uupd.service": {"LoadState": "masked"}}, {}, "Automatic updates are off"),
    ("tgos:stable", {}, {}, "Open the security dashboard"), ("tgos:stable", OFF, {"updating": True}, "Checking for updates"), ("tgos:stable", TIMER_ON, {"updating": True}, "Checking for updates"),
    ("tgos-nvidia:stable", TIMER_ON, {}, ARRIVE), ("tgos-dev:latest", TIMER_ON, {}, ARRIVE), ("tgos:stable", SOON, {}, "Open the security dashboard"), ("tgos:stable", STOPPED, {}, "Open the security dashboard"),
    ("../ublue-os/bazzite:stable", TIMER_ON, {}, "Open the security dashboard"), ("tgos:old", TIMER_ON, {}, "Open the security dashboard")],
    ids=["as it should be", "held on a version", "held on a build", "held, and the daily update runs", "the timer is off", "the timer is masked", "the service is masked", "systemd says nothing",
         "off, and somebody updates by hand", "the daily update runs", "the image for NVIDIA cards", "developer builds", "the timer is off from the next restart on", "the timer is stopped", "Bazzite's address", "an old address"])
def test_the_page_updates_says_when_none_come(fu, capsys, monkeypatch, address, shows, more, words):  # noqa: F811
    """"Updates arrive by themselves" stood there on a PC that is on hold, and on one whose daily update is switched off."""
    doc = page(fu, capsys, [dep("45.20261214-tgos.0.1.9", GOOD, booted=True) | {"container-image-reference": ref(address).replace("mattgrass2001-bit/../", "")}], shows=shows) | more
    said = by_node(f"said: {json.dumps(updates_of(monkeypatch, doc))}, qsTr: text => text, words: 0", functions("UpdatesPage.qml", "words") + "return words(said)")
    assert said.startswith(words) and (said == ARRIVE) == (words == ARRIVE)


def test_a_change_of_the_same_version_is_no_update(fu, capsys, monkeypatch):  # noqa: F811
    """After `rpm-ostree kargs` the page offered "Restart to update"."""
    old, new = dep("45.20261214-tgos.0.1.9", GOOD, booted=True), dep("45.20261214-tgos.0.1.9", GOOD, staged=True, checksum="d" * 64)
    for loaded, ready in ((new, False), (dep("45.20261221-tgos.0.1.10", BAD, staged=True), True)):
        told = updates_of(monkeypatch, page(fu, capsys, [loaded, old]))
        assert (told["ready"], told["other"]) == (ready, not ready) and ("this version again" in told["after"]) != ready


def test_what_needs_attention_is_named_on_the_page_security(monkeypatch):
    """The text ended with "1 thing needs your attention: see below", and there was nothing below."""
    from tgos.dashboard import model, sources
    now, status = time.time(), pc()
    for without, titles in (("admin", ["An administrator account on this PC has no password"]), (None, [])):
        monkeypatch.setattr(sources, "gather", lambda **_: model.Inputs(status=status | {"meta": {"generated_at": now - 20, "boot_id": "b"}}, status_source="helper", now=now, local_boot_id="b", without_password=without))
        told = F.security()
        assert told["look"] == "pass" and told["attention"] == titles and "below" not in told["text"] and ("needs your attention." in told["text"]) == bool(titles)
        assert page_of_security(told) == [[told["title"], ""], [told["text"], *(["•  " + titles[0], ON_THE_DESKTOP] if titles else [])]]


ON_THE_DESKTOP = "The security dashboard on the desktop says what to do."


def page_of_security(said):
    """What its line says, and what the text below says, line by line."""
    return by_node(f"said: {json.dumps(said)}, qsTr: text => ({{ toString: () => text, arg: n => text.replace('%1', n) }}), words: 0, first: 0",
                   functions("SecurityPage.qml", "words", "first") + "const top = first(said.title); return [[top.text, top.about], words(said).toString().split('\\n')]")


def test_no_finding_is_cut_off_on_the_page_security():
    """A line of the card has room for some 60 letters and nobody can go to one that is only read: "its main key is a test key that's publicly kno…"."""
    from tgos import whygame
    long = [whygame.WARNED["SB-1"], whygame.OLD_LOADER, whygame.FILES_NOT_REACHED, *(bad for _good, bad in whygame.PLAIN.values())][:7]
    assert min(map(len, long[:3])) > 64
    said = {"look": "fail", "title": "This virtual machine didn't meet the security requirements when it was last checked", "text": "", "attention": long}
    assert page_of_security(said) == [["This virtual machine didn't meet the security requirements", "when it was last checked"], [*("•  " + t for t in long[:5]), "And 2 more.", ON_THE_DESKTOP]]
    assert page_of_security(said | {"look": "pass", "text": "It passed.", "attention": long[:1]})[1] == ["It passed.", "•  " + long[0], ON_THE_DESKTOP]
    rows = re.search(r"^    rows: (.*)$", (CONSOLE / "qml/SecurityPage.qml").read_text(), re.M)[1]
    assert rows.count("first(") == 1 and rows.count("text:") == 1 and "attention.map" not in rows            # no finding in a line: only what the check says, and the way to the desktop


# --- a question that hangs ------------------------------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("what", ["games", "updates", "security"])
def test_a_question_that_hangs_holds_up_no_other(serving, monkeypatch, what):
    """Each "games" kept one of three workers for as long as a drive didn't answer. After the third one no game started, and "Keep it" for a new picture didn't arrive either."""
    held, asked, got = threading.Event(), [], []
    monkeypatch.setattr(F, "PICTURE", Tv().picture)
    monkeypatch.setitem(F.ANSWERS, what, lambda v: asked.append(1) or held.wait(20) and {"at": "last"})
    monkeypatch.setitem(F.ANSWERS, "start", lambda v: {"on": False})

    def plan(bus):
        for second in range(1, 5):
            bus.at(second, lambda: got.append(bus.call(":1.7", service.PATH, "Ask", what, "{}")))
        bus.at(5, lambda: got.extend(bus.call(":1.7", service.PATH, "Ask", other, "{}") for other in ("start", "keep")))
        bus.at(55, lambda: said.extend(got[-2:]) or held.set())
        bus.at(100, bus.leaves, ":1.7")
    said = []
    serving(plan)
    held.set()
    assert said == [[('{"on": false}',)], [('{"kept": false}',)]]
    assert got[:4] == [[('{"at": "last"}',)]] * 4 and asked == [1]           # one reading, and all four hear of it


# --- the pages of the settings, the library, and what lies over them ----------------------------------------------------------------------------------------------------

def screen(file, world):
    """One of the screens as an object for node: its functions, over the names of WORLD."""
    names = re.findall(r"^    function (\w+)\(", (CONSOLE / "qml" / file).read_text(), re.M)
    return f"(world => {{ with (world) {{ {functions(file, *names)} }} return world }})({{ {', '.join(n + ': 0' for n in names)}, {world} }})"


def bound(file, name, of, deep=4):
    """What the screen gives its property NAME now, read from the object OF. DEEP is how far in the line stands."""
    text = (CONSOLE / "qml" / file).read_text()
    rest, end, depth = text[re.search(rf"^ {{{deep}}}(?:readonly )?(?:property \w+ )?{name}: ", text, re.M).end():], 0, 0
    while depth or rest[end] != "\n":
        depth += {"{": 1, "(": 1, "[": 1, "}": -1, ")": -1, "]": -1}.get(rest[end], 0)
        end += 1
    value = re.sub(r"\s+// .*$", "", rest[:end])
    return f"(world => {{ with (world) {{ {value if value.startswith(('{', 'if ')) else f'return ({value})'} }} }})({of})"


HOST = """host = { choose(title, options) { log.push("choose " + title); host.options = options }, question(request, yes) { log.push("ask " + request.title); host.yes = yes; host.text = request.text }, say(words) { log.push("say " + words) }, desktop(not, why) { log.push("desktop " + why.title) },
    type(request, done) { log.push("type " + request.title); host.done = done }, pick(text) { host.options.find(o => o.text === text).what() } }"""
WORDS = "String.prototype.arg = function(x) { return this.replace(/%\\d/, x) }; const qsTr = text => text, log = [];"
NET = """const net = (name, more) => Object.assign({ index: 0, name, key: "wifi " + name, place: "wifi " + name, wireless: true, cable: false, saved: true, secret: true, locked: false, active: false, busy: false, ending: false, failed: false, fresh: false, company: false,
    model: { Uuid: "u " + name, ConnectionPath: "/c/" + name, DevicePath: "/d/w", SpecificPath: "/a/" + name, Ssid: name } }, more), cable = (uuid, socket, more) => net("Cable", Object.assign({ key: uuid, place: "cable " + socket, wireless: false, cable: true, secret: false, model: { Uuid: uuid, ConnectionPath: "/c/" + uuid, DevicePath: "/d/" + socket, SpecificPath: "" } }, more));"""


def network_page(nets, code, failed=""):
    """CODE on the page of the networks. `row(name).act()` is a press; `log` is what came of it."""
    return by_node("", f"""{WORDS} {NET} const {HOST}, all = {nets}; all.forEach((n, i) => {{ n.index = i; n.failed ||= n.key === {json.dumps(failed)} }});
        const wifi = {{ there: true, on: true, all, find: key => all.find(n => n.key === key), leave: n => log.push("leave " + n.name), forget: n => log.push("forget " + n.name), connect: (n, password) => log.push("connect " + n.name + " " + password) }};
        const page = {screen("NetworkPage.qml", "wifi, host, qsTr")}; page.nets = {bound("NetworkPage.qml", "nets", "page")};
        const rows = {bound("NetworkPage.qml", "rows", "page")}, row = name => rows.find(r => r.text === name); {code}""")


def test_a_cable_that_was_disconnected_can_be_connected_again():
    """It left the list, and the page asked for a cable that was plugged in."""
    assert network_page('[cable("u1", "eth0"), net("Living Room")]', 'row("Cable").act(); return [row("Cable").value, log]') == ["Not connected", ["connect Cable "]]
    assert network_page('[cable("u1", "eth0", { active: true })]', 'row("Cable").act(); host.pick("Disconnect"); return [row("Cable").marked, log]') == [True, ["choose Cable", "leave Cable"]]
    # one line for each socket, however many networks are saved for it: the one in use, or the one that was used last
    assert network_page('[cable("u1", "eth0", { active: true }), cable("u2", "eth0"), cable("u3", "eth1"), cable("u4", "eth1")]', "return rows.map(r => r.key)") == ["wifi", "u1", "u3"]


def test_forgetting_a_network_asks_first():
    assert network_page('[net("Home", { active: true })]', 'row("Home").act(); host.pick("Forget this network"); const before = [...log]; host.yes(); return [before, log.slice(before.length)]') == [["choose Home", "ask Forget Home?"], ["forget Home"]]


def test_a_saved_network_that_does_not_connect_takes_another_password():
    """The router has a new one. Each press tried the old one again, for 25 seconds."""
    nets = '[net("Home"), net("Work", { secret: false })]'
    assert network_page(nets, 'row("Home").act(); return log') == ["connect Home "]
    assert network_page(nets, 'row("Home").act(); host.pick("Type the password again"); host.done("new one"); return log', "wifi Home") == ["choose Home", "type Password for Home", "connect Home new one"]
    assert network_page(nets, 'row("Home").act(); host.pick("Try again"); return log', "wifi Home") == ["choose Home", "connect Home "]
    assert network_page(nets, 'row("Home").act(); host.pick("Forget this network"); host.yes(); return log', "wifi Home") == ["choose Home", "ask Forget Home?", "forget Home"]
    assert network_page(nets, 'row("Work").act(); return host.options.map(o => o.text)', "wifi Work") == ["Try again", "Forget this network"]      # a name and a password open it: that needs the desktop


def wifi(code):
    """CODE on Wifi.qml and Joining.qml, with a made-up router. `lines` are the networks in reach and `known` the saved ones; `saves(name)` is the PC that saves one more, `it.take()` KDE's list that has settled."""
    return by_node("", f"""{WORDS} {NET} const {HOST}, home = net("Home"), work = net("Work", {{ saved: false, model: {{ Uuid: "", ConnectionPath: "", DevicePath: "/d/w", SpecificPath: "/a/Work", Ssid: "Work" }} }}), wired = cable("u1", "eth0"), known = [home, wired];
        let lines = [home, work, wired];
        const clock = () => {{ const c = {{ on: false, restart() {{ c.on = true }}, stop() {{ c.on = false }} }}; return c }}, saves = (name, more) => {{ const n = net(name, Object.assign({{ model: {{ Uuid: "new", ConnectionPath: "/c/new", DevicePath: "/d/w", Ssid: name }} }}, more)); lines.unshift(n); known.push(n); return n }};
        const handler = {{ activateConnection: path => log.push("start " + path), addAndActivateConnection: (d, ap, password) => log.push("add " + ap + " " + (password ?? "")), deactivateConnection: path => log.push("stop " + path), removeConnection: path => log.push("remove " + path) }};
        const its = (cable, wire, air) => {bound("Wifi.qml", "joining", "{ cable, wire, air }", deep=12)}, it = {screen("Wifi.qml", """all: [], on: true, over: false, host, handler, qsTr, air: null, wire: null, Network: { Enums: { Activated: 2 } }, list: { get count() { return lines.length }, itemAt: i => ({ index: i, now: Object.assign(lines[i], { index: i, joining: its(lines[i].cable, it.wire, it.air) }) }) },
            kept: { get count() { return known.length }, itemAt: i => ({ model: { ...known[i].model, ConnectionState: known[i].active ? 2 : 4 } }) }""")};
        const joining = () => {screen("Joining.qml", 'from: it, asked: "", failed: "", fresh: null, gone: null, qsTr, patience: clock(), rest: clock()')}, unwanted = () => {bound("Joining.qml", "unwanted", "it.air")}, air = it.air = joining(), wire = it.wire = joining(); it.take(); {code}""")


def test_a_network_that_is_connecting_can_be_called_off():
    """The line said "Connecting" for 25 seconds more, and then that it couldn't connect."""
    assert wifi('it.connect(home, ""); it.leave(home); return [air.asked, air.patience.on, log]') == ["", False, ["start /c/Home", "stop /c/Home"]]
    # one that wasn't saved goes altogether, also when the PC saves it only now, and the PC is free to look for one it knows
    assert wifi('it.connect(work, "password"); it.leave(work); const early = unwanted(); saves("Work"); return [air.asked, !!air.fresh, early, unwanted(), log]') == ["", False, "", "/c/new", ["add /a/Work password"]]
    assert wifi('it.connect(work, ""); saves("Work"); it.leave(work); return unwanted()') == "/c/new"
    # and when another one is pressed meanwhile
    assert wifi('it.connect(work, "password"); saves("Work"); it.connect(home, ""); return [air.asked, unwanted(), air.patience.on, log]') == ["wifi Home", "/c/new", True, ["add /a/Work password", "start /c/Home"]]
    # called off, and tried once more at once: the second try is not thrown away
    assert wifi('it.connect(work, "wrong"); it.leave(work); it.connect(work, "password"); saves("Work"); return unwanted()') == ""
    # another network that is saved on the desktop meanwhile stays
    assert wifi('it.connect(work, "wrong"); saves("Cafe"); it.leave(work); return unwanted()') == ""


def test_a_new_password_takes_the_place_of_the_old_one_only_when_it_works():
    old = 'it.connect(home, ""); air.gaveUp(); it.connect(home, "password"); '
    assert wifi(old + 'saves("Home", { active: true }); it.take(); return [unwanted(), air.failed, log]') == ["", "", ["start /c/Home", "say Couldn’t connect.", "add /a/Home password", "remove /c/Home", "say Connected to Home"]]
    assert wifi(old + 'saves("Home"); it.take(); air.gaveUp(); return [unwanted(), air.failed, log.slice(-1)]') == ["/c/new", "wifi Home", ["say Couldn’t connect. Check the password."]]
    assert wifi(old + 'saves("Home"); home.active = true; it.take(); return [unwanted(), log.slice(-1)]') == ["/c/new", ["say Connected to Home"]]         # the old one was right after all
    assert wifi('it.connect(home, ""); air.gaveUp(); home.active = true; it.take(); return [air.failed, log.length]') == ["", 2]                                # late, but it is there
    # it was right after all while the new password was being typed: nothing is left to do
    assert wifi('it.connect(home, ""); air.gaveUp(); home.active = true; it.connect(home, "password"); return [air.asked, air.failed, log.slice(2)]') == ["", "", ["say Connected to Home"]]


def test_a_connected_network_is_told_although_its_line_was_a_connected_one_before():
    """With the Wi-Fi connected too, the cable took the place of its line, where nothing changed: it stayed at "Connecting", and "Couldn't connect" came although it was connected."""
    assert wifi('home.active = true; it.take(); it.connect(wired, ""); wired.active = true; lines = [wired, home]; it.take(); return [wire.asked, wire.patience.on, log]') == ["", False, ["start /c/u1", "say Connected"]]
    assert wifi('home.active = true; it.connect(wired, ""); it.take(); it.take(); return [wire.asked, log]') == ["u1", ["start /c/u1"]]
    assert network_page('[cable("u1", "eth0", { active: true })]', 'return [row("Cable").value, row("Cable").marked]', failed="u1") == ["", True]
    # the page gets the networks only when KDE's list has settled: in between, a line was half one network and half another, and the controller moved to it
    text = (CONSOLE / "qml/Wifi.qml").read_text()
    assert "onNowChanged: Qt.callLater(wifi.take)" in text and "onItemRemoved: Qt.callLater(wifi.take)" in text and len(re.findall(r"\ball = ", text)) == 1


def test_the_wifi_and_the_cable_do_not_end_each_others_attempt():
    """A press on the cable threw away the network that was being joined, although its password was right."""
    both = 'it.connect(work, "password"); const n = saves("Work"); it.take(); it.connect(wired, ""); '
    assert wifi(both + 'const kept = unwanted(); n.active = true; it.take(); wired.active = true; it.take(); return [kept, unwanted(), log]') == ["", "", ["add /a/Work password", "start /c/u1", "say Connected to Work", "say Connected"]]
    fails = re.search(r"onConnectionActivationFailed: (.*) \}$", (CONSOLE / "qml/Wifi.qml").read_text(), re.M)[1]
    assert wifi(both + f'const wifi = it, fails = {fails}; fails("/c/u1"); const first = [wire.failed, air.asked]; fails("/c/new"); return [first, air.failed, log.slice(2)]') == [
        ["u1", "wifi Work"], "wifi Work", ["say Couldn’t connect.", "say Couldn’t connect. Check the password."]]
    # what the PC says of one that nobody waits for anymore, or of the old password, is not about this attempt
    assert wifi(f'const wifi = it, fails = {fails}; it.connect(home, ""); air.gaveUp(); it.connect(home, "password"); fails("/c/Home"); return air.asked') == "wifi Home"
    assert wifi(both + f'const wifi = it, fails = {fails}; it.connect(home, ""); fails("/c/new"); return air.asked') == "wifi Home"


def test_turning_the_wifi_off_ends_the_attempt():
    """"Couldn't connect" came 18 seconds later, and the network that never worked stayed saved."""
    off = f'it.on = false; {bound("Wifi.qml", "onOnChanged", "it")}; lines = []; it.take(); '
    assert wifi('it.connect(work, "wrong"); saves("Work"); it.take(); ' + off + 'const gone = unwanted(); return [gone, air.asked, air.patience.on, log]') == ["/c/new", "", False, ["add /a/Work wrong"]]
    assert wifi('it.connect(work, "wrong"); ' + off + 'const early = unwanted(); saves("Work"); return [early, unwanted()]') == ["", "/c/new"]           # the PC saves it only now
    # a saved one with the same name that was out of reach, perhaps for another adapter, stays
    assert wifi('known.push(net("Work", { model: { Uuid: "u9", ConnectionPath: "/c/9", Ssid: "Work" } })); it.connect(work, "wrong"); ' + off + 'return unwanted()') == ""


def test_two_sockets_have_two_lines_that_differ():
    """They can share one saved network. Both lines were called "Cable" then and had the same key, and a press on the second one restarted the first."""
    keys = [by_node("", "return " + bound("Wifi.qml", "key", f'{{ wireless: false, model: {{ DeviceName: "{socket}", Uuid: "u1" }} }}', deep=12)) for socket in ("eth0", "eth1")]
    assert keys == ["cable eth0 u1", "cable eth1 u1"]
    names = 'const names = () => { it.take(); return it.all.filter(n => n.cable).map(n => n.name) }; '
    assert wifi(names + 'const one = names(); lines.unshift(cable("u1", "eth1")); const two = names(); lines.shift(); return [one, two, names()]') == [["Cable"], ["Cable 2", "Cable 1"], ["Cable"]]
    assert wifi(names + 'lines.unshift(cable("u2", "eth0")); return names()') == ["Cable", "Cable"]         # two saved networks for one socket: the page shows one line


def test_a_network_that_needs_a_name_is_not_forgotten_without_a_warning():
    """After "Forget it" a press on it said that it has to be set up on the desktop."""
    for kind, saved in ((2, True), (2, False), (1, True)):
        enums = "NoneSecurity: 0, StaticWep: 1, Wpa2Eap: 2"
        assert by_node("", "return " + bound("Wifi.qml", "company", f"{{ saved: {json.dumps(saved)}, model: {{ SecurityType: {kind} }}, Network: {{ Enums: {{ {enums} }} }} }}", deep=12)) == (kind == 2)
    nets = '[net("Work", { secret: false, company: true, active: ACTIVE, saved: SAVED }), net("Home", { active: ACTIVE }), net("Cafe", { secret: false, free: true, active: ACTIVE })]'
    active, away, new = (nets.replace("ACTIVE", a).replace("SAVED", s) for a, s in (("true", "true"), ("false", "true"), ("false", "false")))
    ask = 'row("{}").act(); host.pick("Forget this network"); return host.text'
    assert [network_page(active, ask.format(name)) for name in ("Work", "Home", "Cafe")] == ["You’ll need the desktop to set it up again.", "You’ll need its password to join it again.", "Your PC won’t join it by itself anymore."]
    assert network_page(away, 'row("Work").act(); return log') == ["connect Work "] and network_page(new, 'row("Work").act(); return log') == ["desktop Work needs the desktop"]


PADS = """const pad = (hci, address, more) => Object.assign({ ubi: "/org/bluez/" + hci + "/dev_" + address, address, name: "Pad", friendlyName: "Pad", icon: "input-gaming", paired: true, connected: true, trusted: true, battery: null,
    adapter: { removeDevice: d => log.push("remove " + d.address) }, call(what) { log.push(what + " " + address); return { error: 0, finished: { connect(done) { calls.push(done) } } } }, pair() { return this.call("pair") }, connectToDevice() { return this.call("connect") },
    disconnectFromDevice() { return this.call("disconnect") } }, more), calls = [];"""


def bluetooth(devices, code):
    page = 'manager: { devices, adapters: [] }, wait: false, there: true, on: true, looking: false, busy: {}, plain: name => name, host, pairing, enough: 0, qsTr'
    return by_node("", f"""{WORDS} {PADS} const {HOST}, devices = {devices}, pairing = {screen("Pairing.qml", "host, busy: {}, qsTr, added() { log.push('added') }")}, page = {screen("BluetoothPage.qml", page)};
        const rows = {bound("BluetoothPage.qml", "rows", "page")}; {code}""")


def test_a_controller_that_is_paired_on_two_adapters_has_two_lines():
    """Both had its address as their key, and the controller could not go past the first."""
    keys = bluetooth('[pad("hci0", "11"), pad("hci1", "11", { connected: false }), pad("hci1", "12")]', "return rows.map(r => r.key)")
    assert len(keys) == 5 and len(set(keys)) == 5


def test_forgetting_the_only_controller_asks_first():
    """After it nothing on the couch could add it again."""
    press = 'page.press(devices[0]); host.pick("Forget it"); const before = [...log]; host.yes?.(); return [before, log.slice(before.length)]'
    assert bluetooth('[pad("hci0", "11"), pad("hci0", "12", { connected: false }), pad("hci0", "13", { icon: "audio-headset" })]', press) == [["choose Pad", "ask Forget Pad?"], ["remove 11"]]
    assert bluetooth('[pad("hci0", "11"), pad("hci0", "12")]', press) == [["choose Pad", "remove 11"], []]                       # the other one can add it again
    assert bluetooth('[pad("hci0", "11", { connected: false })]', press) == [["choose Pad", "remove 11"], []]


@pytest.mark.parametrize("error, then", [(0, ["added", "connect 11", "say Connected to Pad"]), (1, ["say Couldn’t add Pad. Make its light blink again."])])
def test_a_controller_is_added_also_when_the_page_is_left(error, then):
    """The rest was left out then: it was paired, but not trusted and not connected, so it did not come back by itself."""
    settings = (CONSOLE / "qml/Settings.qml").read_text()
    assert re.search(r"^    Pairing \{ id: pairing; host: settings\.host \}", settings, re.M) and "{ host: settings.host, pairing: pairing }" in settings       # in the settings, not in the page
    ran = bluetooth('[pad("hci0", "11", { paired: false, connected: false, trusted: false })]', f"""const pair = devices[0].pair.bind(devices[0]); devices[0].pair = () => Object.assign(pair(), {{ error: {error} }});
        page.add(devices[0]); const busy = Object.keys(pairing.busy).length; for (const name in page) {{ delete page[name] }}
        while (calls.length) {{ calls.shift()() }} return [busy, Object.keys(pairing.busy).length, devices[0].trusted, log]""")
    assert ran == [1, 0, not error, ["pair 11"] + then]


@pytest.mark.parametrize("file, first", [("Sound.qml", ""), ("SoundPage.qml", "sink, ")])
def test_louder_never_makes_it_quieter(file, first):
    """KDE's volume goes up to 150 %. From there one press to the right led down to 100."""
    def turn(volume, muted, *by):
        return by_node("", f"""const sink = {{ volume: {volume} * 65536, muted: {json.dumps(muted)} }}, it = {screen(file, 'sink, there: true, get level() { return sink.volume / 65536 }, get muted() { return sink.muted }, PulseAudio: { NormalVolume: 65536 }')};
            return [{json.dumps(by)}.map(by => it.louder({first}by)), Math.round(sink.volume / 655.36), sink.muted]""")
    assert turn(1.3, False, 0.05) == [[False], 130, False] and turn(1.3, False, -0.05, -0.05) == [[True, True], 120, False]
    assert turn(1, False, 0.05) == [[False], 100, False] and turn(0.98, False, 0.05) == [[True], 100, False] and turn(0.03, False, -0.05, -0.05) == [[True, False], 0, False]
    assert turn(1, True, 0.05) == [[True], 100, False]                       # it can't be louder, but it can be heard again


def test_a_press_that_did_nothing_is_told():
    """The line then moves aside a little. Turning the sound on again is no such press."""
    assert by_node("", f"""const line = act => ({screen("Rows.qml", "index: 0, rows: [{ act }]")}).act(); return [line(() => {{ }}), line(() => true), line(() => false), line(null)]""") == [True, True, False, False]
    assert network_page('[net("Home", { busy: true, ending: true }), net("Work", { busy: true })]', 'return [row("Home").act(), row("Work").act(), log]') == [False, True, ["leave Work"]]
    assert bluetooth('[pad("hci0", "11")]', "page.busy[devices[0].ubi] = true; return [page.press(devices[0]), page.add(devices[0]), log]") == [False, False, []]
    muted = f"""const device = {{ name: "tv", volume: 0, muted: true }}, page = {screen("SoundPage.qml", "PulseAudio: { NormalVolume: 65536 }, OutputNames: { of: () => 'TV' }, plain: name => name, qsTr: text => text")};
        return page.block({{ count: 1, itemAt: () => ({{ device }}) }}, device, "out", "", "", "")[0].act() !== false && !device.muted"""
    assert by_node("", muted)


def test_the_chosen_game_stays_the_chosen_one():
    """A game that was installed or removed meanwhile put another one under the finger, and A opened that one."""
    world = """i: 0, get index() { return this.i }, set index(to) { if (to !== this.i) { this.i = to; onIndex() } }, row: [], at: "", column: 0, across: 7, ready: true, shops: false, used: false, going: false, visible: true, store: "", stores: [""], aim: null, pinned: -1,
        get game() { return this.row[this.i] ?? null }, nudge: { go: () => false }, slide: { jump() { } }"""

    def library(code, visible=True):
        return by_node("", f"""const games = names => [...names].map(id => ({{ id }})), onIndex = () => {bound("Library.qml", "onIndexChanged", "it")}, it = {screen("Library.qml", world.replace("visible: true", f"visible: {json.dumps(visible)}"))};
            const list = names => {{ it.row = games(names); {bound("Library.qml", "onRowChanged", "it")} }}, on = () => [it.game?.id, it.index, it.column].join(''); {code}""")
    assert library('list("abcdefghij"); it.move(1, 0); it.move(1, 0); const all = [on()]; for (const l of ["Xabcdefghij", "XYZUVabcdefghij", "bcdefghij", "bdc", "bd", ""]) { list(l); all.push(on()) } return all') == [
        "c22", "c33", "c70", "c11", "c22", "d12", "-10"]             # and when it is gone, the one in its place
    assert library('list("ab"); list("Xab"); return on()') == "a11"          # it is on the screen, so it was chosen
    assert library('list("ab"); list("Xab"); return on()', visible=False) == "X00"          # nobody has been there yet
    assert library('list("abc"); it.move(1, 0); list("Xabc"); return on()', visible=False) == "b22"
    assert library('list("abcdefghi"); it.move(0, 1); it.move(1, 0); it.move(0, -1); it.move(1, 0); it.move(0, 1); const short = on(); list("bacdefghi"); it.move(0, -1); return [short, on()]') == ["i82", "c22"]      # a short last row


def test_the_line_beside_one_that_went_away_is_chosen():
    """After "Forget it" no line was. One that is away for a moment, as a controller is while it is being added, is chosen again."""
    world = """key: "", get at() { return this.key }, set at(to) { if (to !== this.key) { this.key = to; this.missed = ""; onAt(to) } }, index: -1, last: 0, missed: "", going: false, rows: [], forget: { restart() { waits++ } }"""

    def lines(code):
        return by_node("", f"""let waits = 0; const all = [], onAt = to => all.push(to), it = {screen("Rows.qml", world)};
            const show = (keys, first) => {{ it.rows = [...keys].map(key => ({{ key, act: key === "-" ? undefined : () => true }})); const now = () => {{ it.index = it.rows.findIndex(r => r.key === it.at); {bound("Rows.qml", "onIndexChanged", "it")} }};
                if (first) {{ now() }} {bound("Rows.qml", "onRowsChanged", "it")}; now() }}; {code}""")
    for first in ("true", "false"):                                          # Qt says that the lines are others before or after it counts anew
        assert lines(f'show("abcd", {first}); it.at = "b"; show("abcd", {first}); show("acd", {first}); show("ac", {first}); show("a", {first}); show("", {first}); return all') == ["b", "c", "a", ""]
        assert lines(f'show("ab", {first}); it.at = "b"; show("ab", {first}); show("a-", {first}); show("ab", {first}); return all') == ["b", "a", "b"]      # it was away for a moment
        assert lines(f'show("ab", {first}); it.at = "b"; show("Xab", {first}); show("Xa", {first}); return all') == ["b", "a"]
        # the one that took its place goes too: it is still the first one that the person had chosen, and still for 15 seconds
        assert lines(f'show("wclu", {first}); it.at = "c"; show("wclu", {first}); show("wlu", {first}); show("wu", {first}); show("wlcu", {first}); return [all, waits]') == [["c", "l", "u", "c"], 1]
        # something was pressed meanwhile: the controller stays, and the next press is for the same line
        for press in ("act()", "move(1, 0)", "enter()"):
            assert lines(f'show("wclu", {first}); it.at = "c"; show("wclu", {first}); show("wlu", {first}); it.{press}; show("wclu", {first}); return all') == ["c", "l"]
    settings = (CONSOLE / "qml/Settings.qml").read_text()
    assert re.search(r'^ +onAtChanged: if \(settings\.inside && at === ""\) \{ settings\.inside = false \}', settings, re.M)            # out of the list only when no line is left


def test_a_list_finds_its_place_again_when_its_length_changes():
    """Qt makes all lines of a list anew then, and it stood at its top, with the chosen line out of sight."""
    rows, library = ((CONSOLE / "qml" / f).read_text() for f in ("Rows.qml", "Library.qml"))
    assert "Item focused: list.index >= 0 && list.index < each.count ? each.itemAt(list.index) : null" in rows and re.search(r"contentY: \{ model; return ", library)
    for text in (rows, library):                                             # and only a press lets it slide: otherwise the chosen line stays where it is
        assert re.search(r"Spring \{ id: slide; .*calm: \w+\.calm \|\| !\w+\.going && !slide\.running", text)


@pytest.mark.parametrize("file", ["Question.qml", "Choice.qml", "Typing.qml", "Scrim.qml", "Leaving.qml"])
def test_a_click_beside_a_question_reaches_nothing_behind_it(file):
    """Behind the question of the power button a click chose another game, and a second one started it."""
    text = (CONSOLE / "qml" / file).read_text()

    def around(at):
        """What the elements that hold this place say of themselves, without the root."""
        found, own, depth = [], "", 0
        for i in range(at - 1, -1, -1):
            depth += {"}": 1, "{": -1}.get(text[i], 0)
            own = own if depth > 0 else text[i] + own
            if depth < 0:
                found.append(own)
                own, depth = "", 0
        return found[:-1]
    areas = [m.start() for m in re.finditer(r"MouseArea \{ anchors\.fill: parent[;} ]", text)]
    assert any(all("anchors.fill: parent" in head for head in around(at)) for at in areas)


@pytest.mark.parametrize("file", ["Menu.qml", "Settings.qml"])
def test_a_panel_over_a_game_keeps_the_mouse_from_it(file):
    """Both lie over the game at the right edge, and everything beside them is the scrim."""
    text = (CONSOLE / "qml" / file).read_text()
    assert re.search(r"^    Scrim \{ .*anchors\.fill: parent;.* onPressed: ", text, re.M) and text.index("    Scrim {") < text.index("        Panel {")
