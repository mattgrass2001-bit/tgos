"""The system tray of the look (packaging/look). There is no Plasma here: the real thing is tried in the lab. These find what can be found by reading and by running parts of a file,
and each one holds a fault that was made, or one that would take a sign away from somebody."""
import json
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET

import pytest

import test_look
from test_look import LOOK, SHARE, check, without_words

PACKAGE = SHARE / "plasma/plasmoids/org.kde.plasma.systemtray"
UI = PACKAGE / "contents/ui"
QMLS = sorted(PACKAGE.rglob("*.qml"))
TYPES = "const PlasmaCore = { Types: { UnknownStatus: 0, PassiveStatus: 1, ActiveStatus: 2, NeedsAttentionStatus: 3, RequiresAttentionStatus: 4, HiddenStatus: 5 } };"


def text(name):
    return (UI / name).read_text()


def run(program):
    node = shutil.which("node")
    if not node:
        pytest.skip("there is no node to run a part of the file with")
    return json.loads(subprocess.run([node, "-e", f"console.log(JSON.stringify((() => {{ {program} }})()))"], check=True, capture_output=True, text=True).stdout)


@pytest.mark.parametrize("file", QMLS, ids=lambda f: f.stem)
def test_a_file_is_whole_and_keeps_the_rules_of_the_look(file):
    test_look.test_a_file_of_the_bar_is_whole(file)
    test_look.test_a_file_keeps_to_the_measures_that_all_screens_share(file)
    raw, body = file.read_text(), without_words(file.read_text())
    assert not re.search(r'color: "|#[0-9a-fA-F]{6}|duration: \d|opacity: 0?\.\d', raw), "colors come from the scheme, times from the system"
    assert not re.search(r"Animator\b|SpringAnimation|SmoothedAnimation|Screen\.devicePixelRatio", body), "they run too fast on a second, slower screen"
    assert not re.search(r"\bi18nc?p?\(", body), "KDE's texts are in a catalog with another name than this item has here: i18nd"
    assert len(re.findall(r"\bText \{", body)) == body.count("textFormat: Text.PlainText"), "a program can name itself <img src=...>"
    assert not re.search(r"property \w+ (left|right|top|bottom|baseline|parent|state|data|children|anchors)\b", body), "Item has it already, and the whole tray stays away"


def test_plasma_takes_it_as_a_tray():
    """KDE's program behind the file keeps the list. Without the link, or as an ordinary applet, there is no tray in the bar at all."""
    said = json.loads((PACKAGE / "metadata.json").read_text())
    link = LOOK / "files" / check.APPLETS / f"{said['X-Plasma-RootPath']}.so"
    assert said["KPlugin"]["Id"] == PACKAGE.name and link.is_symlink() and str(link.readlink()) == f"{PACKAGE.name}.so"
    assert said["X-Plasma-ContainmentType"] == "CustomEmbedded" and re.search(r"^ContainmentItem \{", text("main.qml"), re.M)
    assert [x for x in check.LANGUAGES if not said["KPlugin"].get(f"Name[{x}]")] == []
    around = (PACKAGE / "contents/applet/CompactApplet.qml").read_text()         # Plasma looks for this name in the package, and gives it three things
    assert all(f"property Item {name}\n" in around for name in ("compactRepresentation", "fullRepresentation", "plasmoidItem")) and 'objectName: "org.kde.desktop-CompactApplet"' in around


def test_what_a_person_has_set_stays_as_it_was():
    """KDE's program and its settings page write these names, and old accounts have them. With another name or default, a sign that was hidden comes back, or one that was always shown goes."""
    entries = ET.parse(PACKAGE / "contents/config/main.xml").iter("{http://www.kde.org/standards/kcfg/1.0}entry")
    said = {e.get("name"): (e.get("type").lower(), e[0].text) for e in entries}
    lists = "extraItems", "disabledStatusNotifiers", "hiddenItems", "shownItems", "knownItems"
    assert said == {**{name: ("stringlist", None) for name in lists}, **{name: ("bool", "false") for name in ("showAllItems", "reverseIconOrder", "scaleIconsToFit", "pin")}, "iconSpacing": ("int", "2")}
    assert set(re.findall(r"\bchosen\.(\w+)", "".join(map(text, ("main.qml", "Entry.qml", "Board.qml", "Arrow.qml"))))) <= set(said)
    page = re.search(r'source: "([^"]+)"', (PACKAGE / "contents/config/config.qml").read_text())[1]
    name = re.search(r'import "kde" as Kde\n\nKde\.(\w+) \{\}', text(page))[1]
    assert f"\n{name} 1.0 qrc:/qt/qml/plasma/applet/org/kde/plasma/systemtray/ConfigGeneral.qml\n" in text("kde/qmldir")


# ---- which sign stands where: the four functions of main.qml that say so, with a list and a clock of our own ------------------------------------------

def places(steps):
    """STEPS is JavaScript. `add(NAME, STATUS)` brings a sign, `leave(sign)` takes it away, `later(MS)` lets time go by, `bar()` and `list()` say what is seen."""
    parts = [re.sub(r"\): \w+ \{", ") {", re.sub(r"(\w+): (?:var|double|Item)\b", r"\1", m[0], count=0)) for m in re.finditer(r"(?ms)^    function (?:gone|placeOf|arrange)\(.*?^    \}\n", text("main.qml"))]
    assert len(parts) == 3
    return run(TYPES + """
        let clock = 1e9, waits = 0, open = false, current = null, settled = true, most = 100, signs = [], lines = [], went = {}, restless = {}, held = [];
        const Date = { now: () => clock }, all = { objects: [], objectAt: i => all.objects[i] }, chosen = { shownItems: [] }, arrow = {}, board = { turn() {} }, rest = 0;
        const Plasmoid = { systemTrayModel: { rowCount: () => all.objects.length, index: i => i, mapToSource: i => ({ row: i }) }, stackItemAfter() {} };
        const Qt = { callLater() {} }, again = { restart() { waits = clock + 2000 } }, arrangeSoon = () => {};
        const add = (key, status, at = all.objects.length) => {
            const sign = { key, whole: true, place: "", rank: 0, since: 0, calls: false, model: { status, effectiveStatus: status }, put(place, rank) { this.place = place; this.rank = rank } };
            all.objects.splice(at, 0, sign); arrange(); return sign };
        const says = (sign, status) => { sign.model = { status, effectiveStatus: status }; arrange() };
        const leave = sign => { all.objects.splice(all.objects.indexOf(sign), 1); gone(sign); arrange() };
        const later = ms => { clock += ms; if (waits && clock >= waits) { waits = 0; arrange() } };
        const names = entries => entries.map(sign => sign ? sign.key : "-").join(" "), bar = () => names(signs), list = () => names(lines);
        """ + "".join(parts) + steps)


def test_a_sign_that_is_turned_on_and_off_quickly_moves_no_other():
    """A program that takes its sign away and brings it again, over and over: the ones beside it jumped to and fro under the pointer. One that has gone for good leaves no gap."""
    assert places("""
        add("a", 2); let b = add("b", 2); add("c", 2); const seen = [bar()];
        for (let i = 0; i < 3; ++i) { leave(b); seen.push(bar()); later(500); b = add("b", 2, 1); seen.push(bar()); later(500) }
        leave(b); later(2100); seen.push(bar()); return seen""") == ["a b c", "a c", "a b c", "a - c", "a b c", "a - c", "a b c", "a c"]
    assert places("""
        add("a", 2); const b = add("b", 2); const seen = [];
        says(b, 1); seen.push(bar()); later(500); says(b, 2); seen.push(bar()); says(b, 1); later(2100); seen.push(bar(), list()); return seen""") == ["a b", "a b", "a", "b"]


def test_nothing_changes_its_place_while_somebody_looks():
    """A press on a line must reach the one that was read there, not the one that has just come above it."""
    assert places("""
        const a = add("a", 2), b = add("b", 1); add("c", 1); open = true;
        says(b, 2); says(a, 1); add("new", 1, 0); const seen = [bar(), list()]; open = false; later(2100); arrange(); later(2100); arrange(); return [...seen, bar(), list()]""") == ["a", "b c new", "b", "new a c"]


def test_with_forty_programs_none_is_lost():
    """What the bar has no room for stands behind the arrow. One that calls, and one that is set to "always shown", keep a place. One that is hidden while the look's clock is there is nowhere."""
    seen = places("""
        most = 8; chosen.shownItems = ["p38"];
        for (let i = 0; i < 40; ++i) { add("p" + i, 2) }
        all.objects[39].calls = true; add("clock", 5); arrange(); return [bar(), list()]""")
    bar, behind = (x.split() for x in seen)
    assert bar == [f"p{i}" for i in (0, 1, 2, 3, 4, 5, 38, 39)] and behind == [f"p{i}" for i in range(6, 38)]
    assert "readonly property int start: lines.length > 0 ? cell : 0 " in text("main.qml") and "visible: home.start > 0\n" in text("Arrow.qml"), "no arrow with nothing behind it"


def test_a_sign_keeps_what_it_is_when_another_one_comes():
    """KDE's sorted list says "everything has changed" when a program comes: each sign became its neighbor, with the neighbor's open menu. They are made from the list before that,
    and what Plasma takes away is forgotten at once: its program may be gone already."""
    said = text("main.qml")
    assert re.search(r"(?s)Instantiator \{\n        id: all\n.*?model: Plasmoid\.systemTrayModel\.sourceModel\n.*?onObjectRemoved: \(index, entry\) => tray\.gone\(entry\)\n", said)
    assert "all.objectAt(order.mapToSource(order.index(i, 0)).row)" in said
    assert re.search(r"function onAppletRemoved\(applet\) \{ if \(tray\.open && .*tray\.close\(\)", said)


# ---- the pop-up ---------------------------------------------------------------------------------------------------------------------------------------

def test_nothing_in_the_pop_up_is_cut_off():
    """Weather, printers and vaults do not say how high they want to be, some only how low they must not be. What a low screen has no room for can be scrolled."""
    said = text("Sheet.qml")
    rules = {name: re.search(rf"readonly property real {name}: (.*)\n", said)[1] for name in ("least", "most", "wants", "tall")}
    program = "const board = { home: { letters: 1.4 } }; return %s.map(full => { %s return tall })" % ("%s", "".join(f"const {name} = {rule};" for name, rule in rules.items()))

    def item(minimum=-1, preferred=-1, maximum=-1, implicit=0):
        return {"implicitHeight": implicit, "Layout": {"minimumHeight": minimum, "preferredHeight": preferred, "maximumHeight": maximum}}
    items = [None, item(), item(minimum=600), item(preferred=100), item(preferred=100, minimum=250), item(implicit=500), item(maximum=200), item(preferred=700, maximum=300)]
    assert run(program % json.dumps(items)) == [0, 448, 600, 100, 250, 500, 200, 300]
    assert "height: Math.min(tall, board.room)\n" in said and "contentHeight: Math.max(height, sheet.least)\n" in said
    assert not re.search(r"\bappletInterface\s*:", without_words(text("main.qml"))), "Plasma would open it in the size that somebody once gave to KDE's tray"


def test_the_keys_reach_what_is_seen():
    """What waits for its turn has the keyboard as soon as it is made: the arrow keys and Escape did nothing in the list. And the content before was still there, below the new one."""
    board, sheet = text("Board.qml"), text("Sheet.qml")
    assert re.search(r"^FocusScope \{\n    id: sheet\n", sheet, re.M) and re.search(r"\bFocusScope \{ id: shelf; visible: false;", board)
    assert re.search(r"for \(const old of \[\.\.\.whole\.contentItem\.children\]\) \{ if \(old !== full\) \{ board\.store\(old\) \} \}\n        if \(!full\)", sheet)
    assert "Keys.onEscapePressed: if (canGoBack) { goBack() } else { home.close() }" in board and "enabled: here\n" in sheet
    for name in "Entry.qml", "Arrow.qml":
        assert all(key in text(name) for key in ("activeFocusOnTab: true", "Keys.onReturnPressed", "Keys.onEnterPressed", "Keys.onSpacePressed", "Accessible.role: Accessible.Button", "Accessible.onPressAction", "chosen: ")), name


def test_every_language_has_every_word():
    """KDE's catalog has no short name for the hidden ones. A language that is in no list gets what is closest in KDE's, or English, and never an empty title."""
    said = text("words.js").replace(".pragma library\n", "")
    words, keys = run(said + "return [WORDS, KEYS]")
    assert set(words) == {"en", *check.LANGUAGES} and all(len(w) == len(keys) and all(w) for w in words.values())
    assert all([key for key, word in zip(keys, w) if "%1" in word] == ["quit"] for w in words.values())
    assert set(re.findall(r"\bwords\.(\w+)", "".join(without_words(f.read_text()) for f in QMLS))) == set(keys)
    title = said + 'const kde = (domain, context, text) => ({ "Status and Notifications": "KDE" })[text] ?? text; return NAMES.map(x => of(x, kde)).map(w => [w.hidden, w.quit])'
    names = ["de_AT", "pt_BR", "pt_PT", "nn_NO", "zh_HK", "zh_SG", "C", "hu_HU"]
    row = [[w[0], w[2]] for w in (words[x] for x in ("de", "pt_BR", "pt", "nb", "zh_TW", "zh_CN", "en"))]
    assert run(title.replace("NAMES", json.dumps(names))) == [*row, ["KDE", "Quit %1"]]
