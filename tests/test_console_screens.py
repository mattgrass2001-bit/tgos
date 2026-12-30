"""The screens of console mode (packaging/console/qml) with a real Qt, on a PC that is made up: lab/console/screens.py runs console mode's own program, and lab/console/screens.qml has the cases.

Qt is the one of the package PySide6-Essentials, in the version that the base has, or the PC's own. Nothing of the PC is asked or changed: no session bus, no screen, no KDE.
"""
import importlib.util
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
QML = ROOT / "packaging/console/qml"
SPEC = importlib.util.spec_from_file_location("console_screens", ROOT / "lab/console/screens.py")
screens = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(screens)


@pytest.fixture(scope="module")
def qt():
    if found := importlib.util.find_spec("PySide6"):
        return Path(found.submodule_search_locations[0]) / "Qt"
    if not all(Path("/usr/lib64/qt6/qml/QtQuick", part, "qmldir").is_file() for part in ("Effects", "Shapes", "Window")):
        pytest.skip("PySide6-Essentials is not installed")
    return None


def test_what_the_buttons_do_on_every_screen(qt):
    code, said = screens.run(qt=qt)
    assert code == 0, said


@pytest.mark.parametrize("file, old, new, word", [
    ("Windows.qml", "return fresh.length ? fresh : found }", "return of(w => w.name !== mine) }", "quitting a game"),
    ("Notices.qml", "held.ways[on ? 1 : 0]", "held.ways[on ? 0 : 1]", "turns off"),
    ("Main.qml", "function back(): void {", "function back(): void { nothing.like.that();", "leads home"),
    ("Main.qml", "    visible: true\n", "    visible: true\n    Timer { interval: 1000; running: true; onTriggered: Qt.quit() }\n", "nobody confirms"),
    ("Main.qml", "if (alone) { bye(shell ? 3 : 0) }", "if (alone) { Qt.exit(0) }", "lets the PC restart"),
    ("Main.qml", "else { home.refuse() }", "else { Qt.quit() }", "leads home"),
    ("Windows.qml", '["steam", "steamwebhelper"]', "[]", "Steam"),
    ("Main.qml", "if (!windows.item.back(last) && !(under && windows.item.back(under.win)) && running) { front() }", "", "what was in front"),
    ("Main.qml", "session.item?.suspend()", "session.item?.requestShutdown(session.item.skip)", "sleeps"),
    ("Main.qml", "        close.accepted = false;\n        if (asked ||", "        if (asked ||", "Alt+F4"),
    ("Main.qml", "if (!shell && !slow) { done(); return }", "done(); return;", "back before console mode closes"),
    ("Notices.qml", "active: notices.alone && !desktop.registered", "active: false", "every program's notices"),
    ("Main.qml", "opacity: veil.value * (1 - switcher.shown)", "opacity: 1 - switcher.shown", "lie over a program"),
    ("Main.qml", "target: window.glass ? 0 : 1", "target: 1", "lie over a program"),
    ("Windows.qml", "if (fills && foremost) { fit(foremost);", "if (fills && foremost) {", "gets the whole screen"),
    ("Main.qml", "!over && !slow && !tried && ", "!over && ", "while the desktop is still ending"),
    ("Home.qml", "textureSize: Look.dots(shape.width, shape.height)", "", "4K screen"),
    ("Words.qml", "renderType: Text.NativeRendering", "renderType: Text.CurveRendering", "4K screen"),
    ("Words.qml", "scale: 1 / (words.sheet * words.inside)", "scale: 1 / words.sheet", "never stretched"),
    ("Main.qml", "transform: Translate { y: 40 * pages.near }", "scale: 1 + 0.08 * pages.near", "the ring on the way in"),
    ("Intro.qml", "if (!visible) { dial.end() }", "{ }", "the first window's ring stands still"),
    ("Main.qml", "stage = 2; Look.intro?.close();", "stage = 2;", "the ring on the way in"),
    ("Main.qml", "; onFinished: window.stage = 3", "", "the ring on the way in"),
    ("Main.qml", "if (yields || early()) { return }", "if (yields) { return }", "the ring on the way in"),
    ("Main.qml", 'going === "desktop" && !calm', 'going === "desktop"', "without animations"),
    ("Main.qml", "settings.laid = visiting; if (visiting) {", "settings.laid = false; if (false) {", "the settings and everything else from the menu"),
    ("Main.qml", "if (visiting && !over && !laid && ours && !yields)", "if (false)", "the settings and everything else from the menu"),
    ("Windows.qml", "!houses.steam.names.includes(w.name) && !w.full", "!w.full", "left as they are"),
    ("Main.qml", "if (visiting && list.wants(seen)) { last = seen.win }", "if (visiting && list.wants(seen)) { }", "get lost behind our screens"),
    ("Main.qml", "if (lost) { visiting = clear = false; under = null }", "", "as soon as the game has closed"),
    ("Scene.qml", "readonly property int foot: 386", 'readonly property int foot: place === "game" ? 340 : 386', "stay where they are"),
    ("Backdrop.qml", '!on && back.image !== "" && ', "!on && ", "without a picture"),
    ("Main.qml", "window.behind || window.clear && !window.over && !window.laid ? [] : window.top.hints", "false ? [] : window.top.hints", "stands at one place"),
    ("Library.qml", "topMargin: 152; bottomMargin: 128 }", "topMargin: 152 }", "stands at one place"),
    ("Windows.qml", "raise([seen]);", "front();", "after a crash the game stays in front"),
    ("Main.qml", 'window.again = ""; toast.say(', 'window.again = ""; (() => { })(', "at home it says so once"),
    ("Main.qml", '(answer.busy || answer.error) && going !== "desktop"', "answer.busy || answer.error", "on the way to a desktop that is still ending"),
    ("Main.qml", 'window.theirs && window.going !== "desktop"', "window.theirs", "on the way from a game to the desktop"),
    ("Main.qml", '{ in: window.theirs ? "game" : "home" }', '{ in: "home" }', "whether a program is in front, for a crash"),
    ("ConsolePage.qml", 'password.on ? sure() : turn("password")', 'turn("password")', "the PC asks for the password"),
    ("ConsolePage.qml", "...password.fixed ? [] :", "...", "the PC asks for the password"),
    ("Above.qml", "if (!seen) { visible = false }", "", "over a game the volume"),
    ("Main.qml", "(ours || !above.item ? toast : above.item).say", "toast.say", "over a game the volume"),
    ("Main.qml", "{ floats = true; fades = false } else", "{ rise() } else", "take nothing away"),
    ("Main.qml", "fades = true; floats = false; sinks", "floats = false; fades = true; sinks", "take nothing away"),
    ("Main.qml", 'window.floats ? "hold" : ', "", "take nothing away"),
    ("Main.qml", "if (floats && w && !stays) { list.front() }", "", "our window in its place"),
    ("Main.qml", " && !windows.item.bare(through)", "", "plain ground"),
    ("Windows.qml", "; if (bare(foremost)) { soon.start() }", "", "plain ground"),
    ("Windows.qml", "if (once && !whole && windows.game(one))", "if (false)", "plain ground"),
    ("Windows.qml", "if (returns[win] <= 5)", "if (true)", "left alone in the end"),
    ("Over.qml", "if (over.open) { over.taken() }", "", "a TV that is turned off"),
    ("Main.qml", ' || over === "typing" || !pad.item?.here', ' || !pad.item?.here', "types on a real keyboard"),
    ("Main.qml", ' || over === "typing" || !pad.item?.here', ' || over === "typing"', "the last controller goes"),
    ("Main.qml", '{ steam: windows.item?.still("steam") ?? false }', "{}", "back before console mode closes"),
    ("Meter.qml", "meter.said?.lines[index] ?? ({})", "meter.said && sensors.item ? sensors.item.read()[index] : ({})", "once a second"),
    ("Meter.qml", "property bool calm: false\n", "property bool calm: false\n    NumberAnimation { target: body; property: 'radius'; from: 10; to: 20; duration: 900; loops: -1; running: true }\n", "once a second"),
    ("Main.qml", "(list.game(w) || !!running && !running.tool && list.its().includes(w))", "true", "once a second"),
    ("Menu.qml", "about: menu.game ? \"\" : to; value: menu.game ? to : \"\"", "about: to", "once a second"),
    ("Main.qml", 'source: "Meter.qml"; active: window.shell && window.stage === 3', 'source: "Meter.qml"; active: window.stage === 3', "stays as it was chosen"),
    ("Meter.qml", "if (menu || behind) { return }", "", "beside the menu over a game"),
    ("Meter.qml", "meter.lies || meter.sums ? 1 : 0", "meter.counts || meter.sums ? 1 : 0", "beside the menu over a game"),
    ("Main.qml", '(over === "power" || !wanted) ? "menu" : ""', 'over === "power" ? "menu" : ""', "a notice in the menu"),
    ("Pointer.qml", "if (was && at.x === was.x && at.y === was.y) { return }", "", "comes only when somebody really moves the mouse"),
    ("News.qml", "y += c.height + 12 }", "y += 150 }", "cleared together"),
    ("News.qml", "else if (at === -2) { slide.target = most }", "", "cleared together"),
    ("News.qml", "else if (mine) {", "else if (!mine) {", "cleared together"),
    ("Notices.qml", 'if (kind === "default" || kind === "press")', "if (false)", "a notice in the menu"),
    ("Over.qml", "anchors.fill: parent; z: 2;", "anchors.fill: parent; z: 1;", "really moves the mouse"),
    ("Pointer.qml", "pointer.moves < 3 || way <= 12", "way <= 12", "really moves the mouse"),
    ("Pointer.qml", "        parent: pointer.parent ", "        // ", "the mouse lights"),
    ("Main.qml", "enabled: window.stage > 1 && !window.over && !window.going", "enabled: true", "the mouse lights"),
    ("Rows.qml", "if (pinned < 0) { pinned = wanted } ", "", "a long list stays"),
    ("Settings.qml", "settings.aim = index }", "settings.index = index }", "on the way of the mouse"),
    ("Meter.qml", "if (!visible && shown.value > 0 && !meter.gone) { meter.gone = true; back.restart() }", "{ }", "once a second"),
    ("Main.qml", 'if (over || page !== "home" || !ours) { return }', "", "comes late"),
    ("Main.qml", "if (!over && visiting) { Qt.callLater(returns) }", "", "given up in the menu over its launcher")],
    ids=["quitting closes every program", "'Go back' turns the PC off", "an error in a function", "it ends by itself after a second", "it ends before the cases are over", "B at home ends it",
         "Steam's window counts as the game", "nothing leads from the menu back to the game", "Sleep turns the PC off", "Alt+F4 leaves nothing behind", "nobody waits for the desktop", "nobody takes the notices",
         "a page of ours stands behind the menu", "the program behind the menu can't be seen", "a window keeps the size it had on the desktop", "console mode covers what somebody opened", "a picture is drawn small and enlarged", "letters are drawn in another way", "a button stretches its words", "a page stretches its words",
         "the first window goes on drawing", "the first window stays open", "the ring never ends", "a press counts before anything can be seen", "the ring moves although animations are off",
         "the settings take the place of the game", "nothing leads back into the game", "Steam gets KWin's full screen", "a password window stays behind", "nothing is there while a game closes",
         "the name of a game jumps when its page opens", "the picture of another game stays", "what the buttons do lies over a game", "covers lie under what the buttons do",
         "console mode covers the game after a crash", "nobody hears of the crash", "the desktop is ended while it comes", "a crash on the way to the desktop leads back", "a crash forgets the game", "the password goes without a question", "a locked setting is offered",
         "the small window stays over the game", "a message is told behind the game", "the menu takes the keys away from the game", "the menu blinks as it closes",
         "the game hears what is pressed in the menu", "a game lies behind the next program", "another program shows behind a small game", "nothing goes behind a small game", "a game stays small",
         "a game and we fight over its size", "a menu that nobody can see", "a password goes into the game", "nobody can close the menu",
         "Steam stays in Big Picture", "the overlay draws with each number of a sensor", "something in the overlay moves", "the overlay lies over any program", "a line of the menu lies under Power", "the overlay is on the desktop too", "the numbers beside the menu are the menu's own", "the overlay is there though it is off", "one leap told again brings the arrow", "a notice from the menu forgets the menu", "a notice lies over the next one", "the last notice is out of sight", "the lit notice is out of sight", "a notice is closed before its program hears of the press", "the arrow of a button lies over ours", "one leap brings the arrow", "nothing hears of the mouse", "what lies behind the menu is lit", "a list slides under the arrow", "a section opens on the way to another",
         "the overlay stays away after the TV was off", "a late list of stores takes the menu's place", "the launcher stays behind our window"])
def test_a_screen_that_does_the_wrong_thing_is_noticed(qt, tmp_path, file, old, new, word):
    """Otherwise the test above could be green because it sees nothing."""
    shutil.copytree(QML, tmp_path / "qml")
    text = (QML / file).read_text()
    assert text.count(old) == 1
    (tmp_path / "qml" / file).write_text(text.replace(old, new))
    code, said = screens.run([word], tmp_path / "qml", qt)
    assert code and "BAD" in said, said


def test_screens_that_cannot_be_shown_end_the_program(qt, tmp_path):
    """Without a window nobody could close it, and it would keep the lock: console mode would never open again until somebody signs out."""
    shutil.copytree(QML, tmp_path / "qml")
    (tmp_path / "qml/Main.qml").write_text("import QtQuick\n\nWindow { nothing: }\n")
    code, said = screens.run(["leads home"], tmp_path / "qml", qt, seconds=20)
    assert code == 1 and "can't be shown" in said and "did not end" not in said, said


@pytest.mark.parametrize("then, good", [("", True), ("    Timer { interval: 100; running: true; onTriggered: Qt.quit() }\n", False)], ids=["to its end", "it ends by itself"])
def test_opening_every_page_counts_only_when_it_got_to_its_end(qt, tmp_path, then, good):
    """screens.py --kde, with one page that is made up: KDE's own parts are in the image only."""
    (tmp_path / "Main.qml").write_text("""import QtQuick

Window {
    property bool trial
    property string page: "home"
    property var top: ({ page: "TheOnlyPage_QMLTYPE_1", sections: ["it"] })
    property var windowsItem: 1
    property var noticesItem: 1
    visible: true
""" + then + "}\n")
    code, said = screens.run(qml=tmp_path, qt=qt, kde=True, seconds=20)
    assert (code == 0, "END TheOnlyPage" in said, "BAD" in said) == (good, good, not good), said


@pytest.mark.parametrize("line, good", [
    ("Backdrop.qml:40:9: QML Image: Cannot open: file:///nowhere.png", True),
    ("Backdrop.qml:40:9: QML Image: Cannot open: file:///nowhere.png.svg", False),
    ("Plate.qml:46:9: QML Image: Cannot open: file:///nowhere.png", False),
    ("Dial.qml:50:9: QML Image: Cannot open: shield.svg", False),
    ("Main.qml:7: TypeError: Cannot read property 'x' of null", False)])
def test_only_the_picture_that_a_case_leaves_out_may_be_missing(monkeypatch, line, good):
    monkeypatch.setattr(screens.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=0, stderr=f"{line}\nqml: END 1 cases, 0 bad\n".encode()))
    code, said = screens.run()
    assert (code == 0) == good and line in said


@pytest.mark.parametrize("kde", [False, True])
def test_no_bus_of_this_pc_is_reached(monkeypatch, kde):
    """KDE's own parts would search for networks over the system bus, which disturbs a game that is running."""
    seen = {}
    monkeypatch.setattr(screens.subprocess, "run", lambda *a, env, **k: seen.update(env) or SimpleNamespace(returncode=0, stderr=b"qml: END 1 cases, 0 bad\n"))
    assert screens.run(kde=kde)[0] == 0
    for bus in ("SESSION", "SYSTEM"):
        kind, _, path = seen[f"DBUS_{bus}_BUS_ADDRESS"].partition("=")
        assert kind == "unix:path" and not Path(path).exists()
