"""The console mode's settings (tgos.console.facts), its service's answers, its program's rules (tgos.console.app), what its files are made of, and how they are installed."""
import importlib.util
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from consolebus import Bus
from test_dashboard_simple import pc
from tgos.console import app, facts as F, library as Y, service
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
    (folder / "applications" / name).write_text("[Desktop Entry]\n")


def test_the_launchers_that_are_here(tmp_path):
    assert F.launchers([tmp_path]) == []
    entry(tmp_path / "a", "net.lutris.Lutris.desktop")
    entry(tmp_path / "b", "steam.desktop")
    entry(tmp_path / "b", "com.heroicgameslauncher.hgl.desktop")
    entry(tmp_path / "b", "com.epicgames.launcher.desktop")
    found = F.launchers([tmp_path / "a", tmp_path / "b"])
    assert [(x["id"], x["name"], bool(x["about"])) for x in found] == [("steam", "Steam", False), ("heroic", "Heroic", False), ("lutris", "Lutris", True), ("epic", "Epic Games", True)]      # the last two need a mouse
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
    lists = {name: re.sub(r"\s+// .*", "", re.search(rf"^    readonly property var {name}: (.*?)\n(?=    \S)", file, re.M | re.S)[1]) for name in ("small", "houses", "launchers", "system")}
    names = re.findall(r"^    function (\w+)\(", file, re.M)
    given = "open: [], start: null, before: [], late: false, playing: false, closing: false, ending: false, counted: 0, others: [], asked: null, lives: false, unseen: '', unit: '', first: 0, since: 0, me: '', mine: 'org.tgos.console', asks: [], heard: []"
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
    assert by_windows([], f"""follow({{ id: "{entry}" }}); {f"open.push(w(...{json.dumps(first)}));" if first else ""} const film = w(...{json.dumps(other)}); film.full = true; open.push(film); count(); return its().map(w => w.name)""") == ([first[0]] if first else [])
    assert by_windows([], f"""follow({{ id: "heroic:gog:1" }}); const it = w("a.exe", 52, null); it.full = true; open.push(it); count(); const early = playing; it.unit = "init.scope"; count(); return [early, playing]""") == [False, True]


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
    world = f"""over: {json.dumps(over)}, active: {json.dumps(active)}, did: "", visiting: false, center: 0, release() {{ }}, back() {{ }}, sure: {{ request: {{ held: {json.dumps(held)} }} }}, requestActivate() {{ }},
        top: {{ refuse() {{ world.did = "refused" }} }}, windows: {{ item: {{ front() {{ world.did = "in front" }} }} }}"""
    assert by_node(world, functions("Main.qml", "center") + "center(); return [over, did]") == then


@pytest.mark.parametrize("change, asks", [("", 1), ("held = null", 0), ("answered = 7", 0), ("going = ''", 0), ("over = 'sure'; sure.request = { held: true }", 0), ("over = 'menu'", 1), ("over = 'sure'", 1)])
def test_the_question_that_holds_up_a_restart_stays_until_it_is_answered(change, asks):
    """HOLD runs when KWin asks, and after everything else that comes over the screens. It asks once, and in front: the program's own window may lie over it."""
    main = (CONSOLE / "qml/Main.qml").read_text()
    assert re.search(r"onHeldChanged: if \(held\) \{ hold\(\) \}", main) and "onOverChanged: if (held) { Qt.callLater(hold) }" in main
    world = """over: "leaving", held: { id: 7 }, answered: -1, going: "restart", asked: true, others: ["Kate"], hold: 0, fronts: 0, asks: 0, answers: [], sure: { request: {} }, qsTr: text => text, requestActivate() { },
        windows: { item: { front() { world.fronts++ }, show() { } } }, notices: { item: { go(on) { world.answers.push(on) } } },
        host: { question(request, yes, no) { world.asks++; world.sure.request = request; world.over = "sure"; world.yes = yes; world.no = no } }, yes: 0, no: 0"""
    code = "String.prototype.arg = function(x) { return this.replace(/%\\d/, x) };" + functions("Main.qml", "hold")
    assert by_node(world, f"{code} {change}; hold(); hold(); return [asks, fronts]") == [asks, asks]
    assert by_node(world, f"{code} others = []; hold(); return sure.request.title").startswith("A program isn")        # whatever holds it up, the question has words
    if not change:
        assert by_node(world, f"{code} hold(); over = ''; no(); return going") == ""       # the next one that KWin asks is not ours
        assert by_node(world, f"{code} hold(); over = ''; yes(); hold(); return [asks, answers, over, asked]") == [1, [True], "leaving", True]
        assert by_node(world, f"{code} hold(); over = ''; no(); hold(); return [asks, answers, over, asked]") == [1, [False], "", False]


PLAYING = """over: "", page: "home", running: null, store: null, wanted: null, visiting: false, since: 0, dropped: null, there: false, asks: [], follows: [], open: [], pressed: null, closed: 0, unseen: "", adopts: [], did: [], home: { ready: true, games: [], row: [], index: 0 }, claim: 0, drop: 0, ended: 0, shop: 0,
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
    monkeypatch.setattr(service.pad, "serve", lambda bus, known: None)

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
    assert got == [[('{"on": false}',)], [()], "still there"] and bus.names == {service.NAME} and bus.said == [("Wanted",)]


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
    asked = {m for f in QML for called in re.findall(r"""\bask\(([^,]+),""", f.read_text()) for m in re.findall('"(\\w+)"', called)}
    assert asked == set(F.ANSWERS)


# --- the program ------------------------------------------------------------------------------------------------------------------------------------------------------

def test_one_console_mode_at_a_time(tmp_path, monkeypatch):
    first = app.only_one(str(tmp_path))
    assert first is not None and app.only_one(str(tmp_path)) is None
    came = []
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(app, "bring_forward", lambda: came.append(1) or 0)
    monkeypatch.setattr(app, "show", lambda *a: pytest.fail("a second window"))
    assert app.main([]) == 0 and came == [1]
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
    assert ran[0][:2] == [app.SHOW_NOTICE, "--urgency=critical"] and ran[1:] == [1] and "process 977" in capsys.readouterr().err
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
        for part in re.findall(r"\b(?:icon|drawing): ([^,;}\n]+)", text) + re.findall(r"Line \{[^}]*?name: ([^;}\n]+)", text) + re.findall(r"say\([^\n]*?, ([^\n]*?)\)", text):
            named |= set(re.findall(r'"([a-z][a-z0-9-]*)"', part))
    assert len(drawn) > 35 and named <= drawn, sorted(named - drawn)
    assert {"wifi", "wifi-off", "wifi-low", "tv", "x", "circle-alert", "battery-low"} <= named      # what the search has to find


def test_text_is_big_enough_for_a_couch_and_has_two_weights():
    for f in QML:
        text = f.read_text()
        assert all(int(n) >= 28 for n in re.findall(r"pixelSize: (\d+)", text) if n != "22"), f.name                 # 22: the letter in the round sign of a button
        assert set(re.findall(r"weight: Font\.(\w+)", text)) <= {"DemiBold", "Bold"} and ("Font.Bold" not in text or f.name == "Name.qml"), f.name


# --- the installation -----------------------------------------------------------------------------------------------------------------------------------------------------

@pytest.fixture
def base(tmp_path):
    """A folder that has what console mode takes from the base."""
    for module in {m for f in QML for m in re.findall(r"^import ([a-zA-Z][\w.]*)", f.read_text(), re.M)}:
        folder = tmp_path / "usr/lib64/qt6/qml" / module.replace(".", "/")
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "qmldir").write_text("")
    (tmp_path / "usr/bin").mkdir(parents=True)
    for program in ("kscreen-doctor", "kstart", "systemd-run", "systemctl", "busctl", "pkexec"):
        (tmp_path / "usr/bin" / program).write_text("")
    (tmp_path / "usr/lib64/libkwin.so.6").write_text("closeWaylandWindows cancellogout getWindowInfo clientMachine")
    return tmp_path


def install(root):
    return subprocess.run(["bash", str(CONSOLE / "install.sh"), str(root)], capture_output=True, text=True, env=os.environ | {"PYTHON": sys.executable})


def test_the_installation(base):
    p = install(base)
    assert p.returncode == 0, p.stderr
    shown = {f.name for f in (base / "usr/share/tgos/console").iterdir()}
    assert shown == {f.name for f in (CONSOLE / "qml").iterdir()}
    for file, module in (("usr/bin/tgos-console", "tgos.console.app"), ("usr/libexec/tgos/tgos-console-service", "tgos.console.service")):
        text = (base / file).read_text()
        assert module in text and "@" not in text and os.access(base / file, os.X_OK)
    unit = (base / "usr/lib/systemd/user/tgos-console.service").read_text()
    bus = (base / "usr/share/dbus-1/services/org.tgos.ConsoleService.service").read_text()
    assert "ExecStart=/usr/libexec/tgos/tgos-console-service" in unit and f"BusName={service.NAME}" in unit and f"Name={service.NAME}" in bus and "SystemdService=tgos-console.service" in bus
    assert (base / f"usr/share/applications/{app.APP}.desktop").is_file() and app.SCREENS == Path("/usr/share/tgos/console/Main.qml")


@pytest.mark.parametrize("gone", ["usr/lib64/qt6/qml/org/kde/taskmanager", "usr/bin/kstart", "usr/bin/kscreen-doctor"])
def test_a_base_that_lacks_a_part_stops_the_build(base, gone):
    shutil.rmtree(base / gone) if (base / gone).is_dir() else (base / gone).unlink()
    p = install(base)
    assert p.returncode != 0 and Path(gone).name in p.stderr and not (base / "usr/bin/tgos-console").exists()


@pytest.mark.parametrize("has, says", [("closeWaylandWindows getWindowInfo clientMachine", "KWin no longer asks"), ("closeWaylandWindows cancellogout getWindowInfo", "KWin no longer says")])
def test_a_kwin_that_asks_in_another_way_stops_the_build(base, has, says):
    """KWin's question about programs that do not close is known by its name, and console mode puts it on the TV. And KWin says which windows are X11 ones, which it doesn't ask."""
    (base / "usr/lib64/libkwin.so.6").write_text(has)
    p = install(base)
    assert p.returncode != 0 and says in p.stderr
