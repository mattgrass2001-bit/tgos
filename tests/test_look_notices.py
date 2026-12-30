"""The notices, their list and the clock's panel of the look (packaging/look). There is no Plasma here: the real thing is tried in the lab. These find what can be found by reading,
and each one holds a fault that was made or that a second look found."""
import configparser
import json
import os
import inspect
import re
import subprocess
from pathlib import Path

import pytest

import test_look
from test_look import LOOK, SHARE, check, contrast, program, without_words

FILES = LOOK / "files"
NOTICES = FILES / "usr/lib64/qt6/qml/org/tgos/notices"
POPUP, CLOCK = SHARE / "plasma/plasmoids/org.kde.plasma.notifications", SHARE / "plasma/plasmoids/org.kde.plasma.digitalclock"
APPLETS = FILES / check.APPLETS
QMLS = sorted([*NOTICES.glob("*.qml"), *POPUP.rglob("*.qml"), *CLOCK.rglob("*.qml")])


def text(name):
    return next(f for f in QMLS if f.name == name).read_text()


@pytest.mark.parametrize("link", sorted(APPLETS.glob("org.tgos.*.so")), ids=lambda p: p.name)
def test_an_item_of_ours_stands_before_kdes_and_has_its_program_behind_it(link):
    """Without the second name Plasma takes KDE's item; without the link our file has none of KDE's types, and the item is a red cross."""
    about = next(f for f in (SHARE / "plasma/plasmoids").glob("*/metadata.json") if json.loads(f.read_text()).get("X-Plasma-RootPath") == link.stem)
    said = json.loads(about.read_text())
    assert said["KPlugin"]["Id"] == about.parent.name and link.is_symlink() and os.readlink(link) == f"{about.parent.name}.so"
    assert said["KPackageStructure"] == "Plasma/Applet" and (about.parent / "contents/ui/main.qml").is_file()


def test_every_package_of_ours_with_a_second_name_has_the_link():
    for about in (SHARE / "plasma/plasmoids").glob("*/metadata.json"):
        second = json.loads(about.read_text()).get("X-Plasma-RootPath")
        assert not second or (APPLETS / f"{second}.so").is_symlink() or "import plasma.applet." not in "".join(f.read_text() for f in about.parent.rglob("*.qml")), about.parent.name


def test_the_texts_of_kde_are_found_under_the_second_name(tmp_path):
    """Plasma looks for the translations of an item under its second name: without the links the notices are English in every language."""
    words = tmp_path / "usr/share/locale/de/LC_MESSAGES"
    words.mkdir(parents=True)
    for name in "plasma.digitalclock", "plasma.notifications", "plasma.kickoff", "kscreen":
        (words / f"plasma_applet_org.kde.{name}.mo").write_text(name)
    for _ in range(2):
        subprocess.run(["bash", LOOK / "install.sh", tmp_path], check=True, capture_output=True)
    assert {p.name: p.read_text() for p in words.glob("*.tgos.*")} == {f"plasma_applet_org.tgos.{n.split('.')[-1]}.mo": n for n in ("plasma.digitalclock", "plasma.notifications", "kscreen")}


def test_notices_come_at_the_top_and_a_persons_choice_wins(tmp_path):
    """Plasma would put them beside the clock, over the taskbar's panels. The place is a default in /etc/xdg: the settings page still changes it. The base leaves the notices of unknown programs out of the list."""
    file = tmp_path / "etc/xdg/plasmanotifyrc"
    file.parent.mkdir(parents=True)
    file.write_text("[Applications][@other]\nShowInHistory=false\n")
    subprocess.run(["bash", LOOK / "install.sh", tmp_path], check=True, capture_output=True)
    said = file.read_text()
    assert "[Notifications]\nPopupPosition=TopRight\n" in said and "[Applications][@other]\nShowInHistory=true\n" in said


def test_a_module_that_has_a_file_of_ours_takes_it(tmp_path):
    """As long as a module's list has the line "prefer", Qt takes KDE's file inside the program, and ours is never seen."""
    folders = {f.parent.relative_to(FILES) for f in (FILES / "usr/lib64/qt6/qml/org/kde").rglob("*.qml")}
    assert folders
    for folder in [*folders, Path("usr/lib64/qt6/qml/org/kde/other")]:
        (tmp_path / folder).mkdir(parents=True)
        (tmp_path / folder / "qmldir").write_text(f"module a\nprefer :/qt/qml/{folder}/\nplugin b\n")
    subprocess.run(["bash", LOOK / "install.sh", tmp_path], check=True, capture_output=True)
    assert all((tmp_path / f / "qmldir").read_text() == "module a\nplugin b\n" for f in folders)
    assert "prefer" in (tmp_path / "usr/lib64/qt6/qml/org/kde/other/qmldir").read_text(), "a module without a file of ours was changed"


def test_the_module_names_its_files():
    said = (NOTICES / "qmldir").read_text()
    named = dict(re.findall(r"^(?:singleton )?(\w+) 1\.0 (\w+\.qml)$", said, re.M))
    # the preview needs types of KDE's item, which a clock without the notices does not have: it is only loaded where a notice has a file
    assert named == {p.stem: p.name for p in NOTICES.glob("*.qml") if p.name not in ("Preview.qml", "Made.qml")} and all(f"singleton {name} 1.0 {name}.qml" in said for name in ("Store", "Ways"))
    assert 'source: "Preview.qml"' in text("Card.qml") and 'source: "Made.qml"' in text("Answers.qml")
    assert [f.name for f in NOTICES.glob("*.qml") if f.name not in ("Preview.qml", "Made.qml") and "import plasma.applet." in f.read_text()] == []


@pytest.mark.parametrize("file", QMLS, ids=lambda f: f"{f.parts[-4][-12:]}-{f.stem}")
def test_a_file_is_whole_and_keeps_the_rules_of_the_look(file):
    body = without_words(file.read_text())
    for one, two in "()", "[]", "{}":
        assert body.count(one) == body.count(two), f"{one} and {two}"
    ids = re.findall(r"\bid: (\w+)", body)
    assert len(ids) == len(set(ids)), "two things have one name"
    raw = file.read_text()
    assert not re.search(r'color: "(?!transparent)|#[0-9a-fA-F]{6}', raw), "a color that is no color of the scheme"
    if file.name == "Endless.qml":               # it turns to and fro for as long as nobody knows how far a job is, and stands still where movements are off
        assert "longDuration > 1" in body
        body = body.replace("duration: 1000", "")
    if file.name == "Holding.qml":               # it fills up in the time that a button has to be held
        assert "NumberAnimation on full { from: 0; to: 1; duration: Math.max(1, dial.time) }" in body
    assert not re.search(r"duration: \d|Animator\b|SpringAnimation|SmoothedAnimation|Screen\.devicePixelRatio", body), "movements follow the system's speed"
    assert not re.search(r"\bMouseArea \{", body) or re.search(r"\bPress \{|\bpressed\b", body), "a place that can be pressed and shows nothing"
    lines = [line for line in re.findall(r"(?m)^\s*(import [\w.]+).*$", raw)]
    assert len(lines) == len(set(lines)), "a module is imported twice"


def test_no_words_of_a_notice_are_cut_off():
    """Its title and its words get as many lines as they need, and what is longer than the screen can be scrolled, with a mark that says so."""
    card = text("Card.qml")
    assert "maximumLineCount" not in card and re.findall(r"elide: (\S+)", card) == ["Text.ElideNone"]
    assert len(re.findall(r"wrapMode: Text\.Wrap\b", card)) >= 4 and "Bar { view: view; opacity: wanted ? 1 : 0 }" in card
    push = (LOOK / "files/usr/lib64/qt6/qml/org/tgos/look/Push.qml").read_text()
    assert "wrapMode: Text.Wrap" in push and "elide" not in push, "the words of a button come from other programs"


def test_text_of_other_programs_is_no_markup_where_none_is_meant():
    """A title or a name such as "<b>" stands there as it was written. Only the words of a notice have markup, as the standard says, and only the small kind."""
    for name in "Card.qml", "List.qml":
        blocks = re.findall(r"(?s)\bText \{.*?\n\s*\}", text(name))
        assert all("textFormat: Text." in block for block in blocks), name
        assert "RichText" not in text(name) and "AutoText" not in text(name), name
    assert text("Card.qml").count("StyledText") == 1


def test_a_press_that_was_meant_for_something_else_does_nothing():
    """A notice that comes under the pointer took a click that was meant for the window below it (UI-16). For its first half second it takes none."""
    card, popup = without_words(text("Card.qml")), text("Popup.qml")
    assert re.search(r"MouseArea \{ anchors \{[^}]*\} enabled: !card\.ready;[^}]*acceptedButtons: Qt\.AllButtons[^}]*\}\s*\}\s*$", card), "it has to lie above everything else"
    assert "ready: false" in popup and re.search(r"interval: 500; onTriggered: card\.ready = true", popup) and "awake.restart()" in popup
    assert re.search(r"onThereChanged: \{[^}]*card\.ready = false;", popup), "it counts from the moment in which it is seen"
    # one exception: the notice of a drive, when the system's own one was at that place until a moment ago
    assert [x.strip() for x in re.findall(r"card\.ready = (?!false)[^;}]*", popup)] == ["card.ready = true", "card.ready = drive && Date.now() - Ways.detected < 500"]


def test_an_answer_that_is_being_written_is_not_lost():
    popup = text("Popup.qml")
    assert re.search(r"running: place\.stays > 0 && \(place\.listed \|\| \(place\.visible && \(!card\.touched \|\| place\.held > 0\) && !holding\.running\)\) && !\(card\.answering && \(window\.active \|\| card\.unsent\)\)", popup)
    assert "takeFocus: card.answering" in popup, "a notice never takes the keyboard by itself"


def test_a_notice_is_seen_above_a_game_on_the_other_screen():
    """UI-04: with two screens an ordinary notice lay behind the game that fills the first one, and counted as told."""
    popup = text("Popup.qml")
    assert "isCritical: !place.aside && (place.critical || place.lifted ||" in popup and "lifted = covered();" in popup and "IsFullScreen" in popup and "IsMinimized" in popup and "ScreenGeometry" in popup


def test_the_clock_counts_what_nobody_has_seen():
    """KDE's own number stops at the first notice that is still on the screen: with one that stays, the bell in the bar never came."""
    assert "unreadNotificationsCount" not in "".join(f.read_text() for f in QMLS)


def test_a_notice_is_closed_from_the_keyboard_and_the_list_goes_on():
    """The panel closed with the first notice that was closed, and after a deletion the keyboard was nowhere."""
    card, list_ = text("Card.qml"), text("List.qml")
    assert "Keys.onDeletePressed: if (note.closable) { close() }" in card
    assert "function close(): void { closed(); model.close(at) }" in card
    assert "onClosed: if (activeFocus) { gone.row = line.index; gone.restart() }" in list_ and "onTriggered: board.near(row)" in list_


def test_the_bell_is_in_the_tray_only_without_our_clock():
    main, clock = text("Popup.qml") and (POPUP / "contents/ui/main.qml").read_text(), (CLOCK / "contents/ui/main.qml").read_text()
    assert "Plasmoid.status: Store.clocks.length > 0 ? PlasmaCore.Types.HiddenStatus" in main
    assert "Component.onDestruction: count(false)" in clock and "onInBarChanged: count(inBar)" in clock, "a clock that was taken away still counts, and no bell comes back"


def test_the_settings_of_a_clock_stay_the_same():
    """KDE's pages write them and old accounts have them: a name that is missing here would lose what a person chose."""
    kept = (CLOCK / "contents/config/main.xml").read_text()
    names = set(re.findall(r'<entry name="(\w+)"', kept))
    assert {"showLocalTimezone", "displayTimezoneFormat", "showDate", "showSeconds", "customDateFormat", "dateFormat", "enabledCalendarPlugins", "autoFontAndSize", "fontFamily", "boldText", "italicText",
            "fontWeight", "fontStyleName", "fontSize", "selectedTimeZones", "lastSelectedTimezone", "wheelChangesTimezone", "showWeekNumbers", "firstDayOfWeek", "use24hFormat", "dateDisplayFormat", "pin"} <= names
    used = set(re.findall(r"\bchosen\.(\w+)", "".join(f.read_text() for f in CLOCK.rglob("*.qml"))))
    assert used <= names, "a setting that nobody writes"


def test_every_language_has_every_word():
    words = (NOTICES / "words.js").read_text()
    keys = re.findall(r'"(\w+)"', words.split("const KEYS")[1].split("]")[0])
    lists = re.findall(r"^    (\w+): (\[.*\]),$", words, re.M)
    menu = re.findall(r"^    (\w+): \[", (SHARE / "plasma/plasmoids/org.kde.plasma.kickoff/contents/ui/words.js").read_text().split("const KEYS")[0], re.M)
    assert sorted(name for name, _ in lists) == sorted(menu), "the languages of the start menu"
    assert all(len(json.loads(said)) == len(keys) and all(json.loads(said)) for _, said in lists)
    assert [k for k in keys if not re.search(rf"\bwords\.{k}\b", "".join(f.read_text() for f in QMLS))] == [], "a word that nobody shows"


def test_the_colors_of_a_reply_can_be_read():
    """The words of a field that is empty, and those on the filled button, in both schemes."""
    for scheme in "TGOSDark", "TGOSLight":
        said = configparser.ConfigParser(interpolation=None)
        said.read(FILES / f"usr/share/color-schemes/{scheme}.colors")
        for group, words in ("Colors:Selection", "ForegroundNormal"), ("Colors:Window", "ForegroundInactive"):
            assert contrast(said[group][words], said[group]["BackgroundNormal"]) >= 4.5, (scheme, group)


def test_the_panel_gets_its_height_in_one_step():
    """With 60 notices the window stayed at a height from the middle of its way, and the calendar was missing: the compositor was a step behind an animation of the window's height."""
    said = without_words(text("Day.qml"))
    head = said[:said.index("Flickable {")]
    assert "Layout.preferredHeight: tall" in head and "Behavior" not in head
    assert re.search(r"onWantedChanged: if \(!settled \|\| wanted > tall\) { tall = wanted } else { closing\.restart\(\) }", head)
    assert "forceLayout()" in text("List.qml"), "the panel asks for its height before the list is on the screen"


def test_a_panel_full_of_notices_opens_soon():
    """The first opening with 60 notices took 1.3 seconds: each one made a menu, a text field and its buttons, and each opening made all days of the calendar anew."""
    card = without_words(text("Card.qml"))
    for made in "Field {", "Act {", "Extras.Menu {":
        assert made not in card or card.index("Component {") < card.index(made) < card.index("    ColumnLayout {"), made
    assert re.search(r"active: card\.answers\.length > 0 \|\| card\.note\.hasReplyAction === true \|\| card\.job\n", card)
    assert "if (away) { days.resetToToday() }" in text("Month.qml") and "if (!same(day, today)) { day = today }" in text("Month.qml")
    # what is hidden says "not visible" of everything in it, so a line that asks what is visible in it would stay hidden
    assert ".visible" not in without_words(text("Answers.qml"))


def test_a_flood_of_notices_has_a_limit():
    """bench/noticeperf.py measures on a running desktop; here only that a slow one fails."""
    judge = program(LOOK.parents[1] / "bench/noticeperf.py").judge
    fine = [{"count": n, "cpu": 20 * n, "wait": 90} for n in (1, 1, 10, 100)]
    assert judge(fine, 250, 50) == [] and judge([{"count": 1, "cpu": 900, "wait": 900}, *fine], 250, 50) == [], "the first one reads the files"
    assert len(judge([*fine, {"count": 30, "cpu": 20 * 30, "wait": 400}], 250, 50)) == 1 and len(judge([*fine, {"count": 30, "cpu": 60 * 30, "wait": 90}], 250, 50)) == 1
    moving = [{"count": 1, "cpu": 400, "wait": 90}] * 2
    assert judge([*moving, {"count": 10, "cpu": 800, "wait": 90}], 250, 50) == [], "the movement on the screen is the same for one and for ten"
    assert len(judge([*moving, {"count": 10, "cpu": 1000, "wait": 90}], 250, 50)) == 1


def test_while_the_list_is_open_no_card_lies_on_it_or_on_the_bar():
    """Found on a test PC: a notice that stays was moved below the open list, onto the bar, and "Clear" left those that were still waiting for a place on the screen."""
    store, popup, board, card = text("Store.qml"), text("Popup.qml"), text("List.qml"), text("Card.qml")
    assert "visible: place.there" in popup and "readonly property bool there: visible && !listed" in popup and "readonly property bool listed: Store.open && inList" in popup
    assert '"@other"' in popup and "place.x - (Store.open ? width" in popup, "a notice that the list does not have keeps its card, beside the list"
    assert "interval: place.listed ? 1 :" in popup, "those that wait for a place go into the list at once"
    assert "Kde.Globals.obstructingDialog === window || Store.open" in popup
    assert "onClicked: Store.empty()" in board and re.search(r"function empty\(\): void \{[^}]*cleared\(\);\s*clear\(\);", store) and "function onCleared()" in popup
    assert "if (at === who) { at = null }" in store, "of two clocks the second one opens before the first one closes"
    assert "Keys.enabled: listed\n" in card, "Delete closes a notice also from its button"
    assert re.search(r"Accessible\.role: Accessible\.StaticText\s+Accessible\.name: text", board), "a screen reader says that there is nothing"


@pytest.mark.parametrize("file", QMLS, ids=lambda f: f"{f.parts[-4][-12:]}-{f.stem}")
def test_a_file_keeps_to_the_measures_of_every_other_screen(file, monkeypatch):
    if file.name == "Button.qml":                # the letters of the clock are a person's choice
        monkeypatch.setattr(test_look, "MEASURES", {name: said for name, said in test_look.MEASURES.items() if name not in ("weight", "pointSize")})
    if file.name == "Endless.qml":
        monkeypatch.setitem(test_look.OTHER_TIMES, file.name, {"duration": {"1000"}, r"easing\.type": {"Easing.InOutSine"}})
    if file.name == "Holding.qml":
        monkeypatch.setitem(test_look.OTHER_TIMES, file.name, {"duration": {"Math.max(1"}})
    test_look.test_a_file_keeps_to_the_measures_that_all_screens_share(file)


def test_the_dial_of_a_held_button_leads_into_console_mode():
    """The program that listens for the button gives the time (tgos.console.button), the colors are those of the ring that opens console mode, and the notice goes when that ring's window is there."""
    from tgos.console import button
    dial, card, popup = text("Holding.qml"), text("Card.qml"), text("Popup.qml")
    ring = (LOOK.parent / "console/qml/dial.frag").read_text()
    for name in "COLD", "WARM", "HOT":
        assert re.search(rf"\b{name} = vec3\(([^)]*)\)", ring)[1] == re.search(rf"color {name.lower()}: Qt\.rgba\((.*), 1\)", dial)[1]
    hint = re.search(r'"(x-tgos-hold)", "i"', inspect.getsource(button.Bus.show))[1]
    assert card.count(f'"{hint}"') == 2 and f'held: model.hints?.["{hint}"] ?? 0' in popup and '=== "org.tgos.Console"' in popup
    assert "stays: held > 0 ? held + 4000 :" in popup and "!card.touched || place.held > 0" in popup, "it goes by itself, also when nobody takes it away: KDE gives urgent notices no end"
    assert (LOOK.parent / "console/org.tgos.Console.desktop").is_file()


def test_the_button_that_matters_stands_at_the_far_right():
    """The first one that a program names is its main one, and every question of the system has that one at the right."""
    flow = re.search(r"\n    Flow \{.*?\n    \}\n", text("Answers.qml"), re.S)[0]
    assert "layoutDirection: Qt.RightToLeft" in flow
    assert flow.index("suspendJob") < flow.index("killJob"), "Cancel is at the left"


def test_answers_that_do_not_fit_beside_each_other_stand_below_each_other():
    """KDE's question about a Bluetooth device has three long ones: the last one stood alone in a second line (E-1100)."""
    flow = re.search(r"\n    Flow \{.*?\n    \}\n", text("Answers.qml"), re.S)[0]
    assert "sum + it.implicitWidth + spacing, -spacing) > width" in flow
    assert "width: parent?.stacked ? parent.width : Math.min(implicitWidth" in text("Answers.qml")
    assert not re.search(r"\bvisible: (?!answers\.offers)", flow), "a hidden line would count nobody"


def test_beside_the_pointer_stands_the_date_and_only_what_somebody_asked_for():
    main = (CLOCK / "contents/ui/main.qml").read_text()
    assert "toolTipMainText: clock.dateTime.toLocaleDateString(Qt.locale(), Locale.LongFormat)" in main
    assert re.search(r"toolTipSubText: \[chosen\.showSeconds === 1 \? time\(clock\.dateTime, true\) : \"\", \.\.\.elsewhere\]", main)
    assert re.search(r'name="showSeconds".*?<default>0</default>', (CLOCK / "contents/config/main.xml").read_text(), re.S)
    assert "z => z !== root.chosen.lastSelectedTimezone" in main, "the bar has that time already"


def test_what_a_second_review_found_does_not_come_back():
    store, card, popup, answers = text("Store.qml"), text("Card.qml"), text("Popup.qml"), text("Answers.qml")
    clock, bell = (CLOCK / "contents/ui/main.qml").read_text(), (POPUP / "contents/ui/main.qml").read_text()
    # made by an item of a bar, the cards end the whole desktop at the next notice after that bar was taken away
    assert "Qt.createComponent(card, Component.PreferSynchronous, globals.popupInstantiator)" in store and "createComponent" not in bell and "Store.deal(Kde.Globals" in bell
    assert not re.search(r"\bbreak\b", store[store.index("function count()"):store.index("readonly property Connections news")]), "news in an older notice stands below notices that were seen"
    assert "place.behind !== undefined) && !Kde.DragHelper.dragActive" in popup, "a picture that is dragged out opens its own notice"
    assert "clocks.find(" in store and "if (clock) { clock.expanded = true }" in store and "function onWanted" not in clock, "of two clocks one opens"
    assert "if (!zones.includes(chosen.lastSelectedTimezone)) { chosen.lastSelectedTimezone = zones[0]" in clock and "zoned.valid ? zoned : here" in clock
    assert "card.note.dismissed = !away" in card and '"window-restore"' in card, "a copy that was put away comes back"
    assert r"replace(/<br\s*\/?>/gi" in card and '"quot"' in card
    assert "moving: owner.job && !owner.ended\n" in answers and "Endless {" in answers, "a copy of unknown size does not look dead"
    assert "onOpenedChanged: if (opened) { Store.look(root) } else { Store.seen(root) }" in clock and "function onLooked() { Kde.Globals.popupNotificationsModel.hideInhibitionSummary() }" in bell


@pytest.mark.parametrize("package", [POPUP, CLOCK], ids=lambda p: p.name)
def test_the_name_of_a_part_is_said_in_every_language(package):
    said = json.loads((package / "metadata.json").read_text())["KPlugin"]
    assert all(said.get(f"Name[{language}]") for language in check.LANGUAGES)
