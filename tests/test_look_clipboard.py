"""The clipboard and the choice of emoji of the look (packaging/look). There is no Plasma here: the real thing is tried in the lab. These find what can be found by reading,
and each one holds a fault that was made, or one that nobody would see before the pop-up stays away."""
import json
import re
import subprocess
import xml.etree.ElementTree as ET

import pytest

import test_look
from test_look import LOOK, SHARE, check, without_words

FILES = LOOK / "files"
OURS = FILES / "usr/lib64/qt6/qml/org/tgos/clipboard"
KDES = "usr/lib64/qt6/qml/org/kde/plasma/private/clipboard"
ITEM = SHARE / "plasma/plasmoids/org.kde.plasma.clipboard"
EMOJI = "usr/bin/org/kde/plasma/emoji/app"
POPUP, CHOICE = FILES / KDES / "KlipperPopup.qml", FILES / EMOJI / "Emojier.qml"
QMLS = sorted([*OURS.glob("*.qml"), *ITEM.rglob("*.qml"), POPUP, CHOICE])


def text(name):
    return next(f for f in QMLS if f.name == name).read_text()


@pytest.mark.parametrize("file", QMLS, ids=lambda f: f.stem)
def test_a_file_is_whole_and_keeps_to_the_measures_that_all_screens_share(file, monkeypatch):
    monkeypatch.setitem(test_look.OTHER_TIMES, "Emojier.qml", {"pixelSize": {"Math.round(cell.height * 0.62)"}})         # an emoji is a picture, as large as its place
    test_look.test_a_file_of_the_bar_is_whole(file)
    test_look.test_a_file_keeps_to_the_measures_that_all_screens_share(file)
    assert not re.search(r"Animator|SmoothedAnimation|SpringAnimation|opacity: 0\.[1-9]", without_words(file.read_text()))


def test_kdes_program_finds_what_it_calls_by_name():
    """klipperpopup.cpp calls these and connects to this signal without a check: with another name Meta+V shows a window of the wrong size, or one that never closes."""
    said = without_words(POPUP.read_text())
    assert "signal requestHidePopup\n" in said
    for name, kind in ("updateContentSize", "size"), ("editClipboardContent", "int"), ("showBarcode", "int"):
        assert re.search(rf"function {name}\(\w+: {kind}\)", said), name


def test_both_stand_where_qt_looks_before_it_takes_kdes(tmp_path):
    """KDE's module says that its files inside count; KDE's program for emoji has no such line, but Qt looks in a program's own folder first."""
    names = tmp_path / KDES / "qmldir"
    names.parent.mkdir(parents=True)
    names.write_text("module org.kde.plasma.private.clipboard\nplugin klipperplugin\nprefer :/qt/qml/org/kde/plasma/private/clipboard/\n")
    subprocess.run(["bash", LOOK / "install.sh", tmp_path], check=True, capture_output=True)
    assert "prefer" not in names.read_text() and "plugin klipperplugin\n" in names.read_text() and (names.parent / "KlipperPopup.qml").is_file()
    said = (tmp_path / EMOJI / "qmldir").read_text()
    assert "\nmodule org.kde.plasma.emoji.app\n" in said and "\nEmojier 254.0 Emojier.qml\n" in said and (tmp_path / EMOJI / "Emojier.qml").is_file()


def test_the_sign_stands_behind_the_arrow_until_somebody_wants_it():
    about = json.loads((ITEM / "metadata.json").read_text())
    assert about["KPlugin"]["Id"] == ITEM.name and about["X-Plasma-RootPath"] == "org.tgos.clipboard", "without the second name Plasma takes KDE's"
    assert re.findall(r"Plasmoid\.status: (.*)", text("main.qml")) == ["PlasmaCore.Types.PassiveStatus"], "KDE's turns up in the bar with everything that is copied"
    keys = [e.get("name") for e in ET.parse(ITEM / "contents/config/main.xml").iter() if e.tag.endswith("entry")]
    assert keys == ["barcodeType"], "an account that goes back to KDE's item finds its choice again"


def test_the_module_names_its_files():
    named = dict(re.findall(r"^(\w+) 1\.0 (\w+\.qml)$", (OURS / "qmldir").read_text(), re.M))
    assert named == {p.stem: p.name for p in OURS.glob("*.qml")}


def test_what_was_copied_is_shown_as_text_and_never_all_of_it():
    """A page that was copied has HTML in it, with pictures from somewhere. And a text can have five million letters: Qt lays out all that it gets, and the bar stands still."""
    for file in QMLS:
        said = without_words(file.read_text())
        assert len(re.findall(r"(?<![\w.])Text \{", said)) == len(re.findall(r"textFormat: Text\.PlainText", said)), file.name
    assert not re.search(r"\btext: (entry\.)?(whole|model\.display)\b", text("Entry.qml"))
    assert re.search(r"slice\(from, from \+ .*1000", text("Entry.qml")) and "whole.length < 500000" in text("Entry.qml") and "currentText.slice(0, 200)" in text("main.qml")


def test_a_secret_is_called_one():
    """KDE keeps no password. The entry before it must not look as if Ctrl+V would paste that one."""
    tip = re.search(r"toolTipSubText: (.*?)\n    \w", text("main.qml"), re.S)[1]
    assert 0 < tip.index("hasPassword") < tip.index("currentText")
    assert re.search(r"now = [^;]*!secret", text("Board.qml")) and "clearSecret()" in text("Board.qml")


def test_a_window_of_its_own_is_mirrored_by_itself():
    """The bar mirrors its pop-ups for Arabic and Hebrew. Nobody does it for these two, and the first one had its buttons on the text."""
    for file in POPUP, CHOICE:
        assert "LayoutMirroring.enabled: Application.layoutDirection === Qt.RightToLeft" in file.read_text() and "LayoutMirroring.childrenInherit: true" in file.read_text(), file.name


def test_the_emoji_that_is_shown_is_the_one_that_is_copied():
    """With reused cells Qt 6.12 showed the emoji of the search before in the places of the new ones, and pressed, they were the wrong ones."""
    assert "reuseItems" not in text("Emojier.qml")


def test_the_choice_of_emoji_closes_when_somebody_goes_on_the_second_time_too():
    """A hidden window goes on saying that it is active, so nothing changes when it is shown again."""
    assert re.search(r"onVisibleChanged: if \(visible\) \{ had = active;", text("Emojier.qml"))


def test_every_borrowed_text_can_be_looked_up():
    """The build looks for each of them in twenty languages, and can only do that where the words stand in the file."""
    for file in QMLS:
        assert not re.findall(r'\bi18nd(?:c?p?)\((?!"[^"]+", "(?:[^"\\]|\\.)*"(?:, "(?:[^"\\]|\\.)*")?\))[^\n]*', file.read_text()), file.name
    assert {catalog for catalog, _, _ in check.borrowed(QMLS)} > {"klipper", "org.kde.plasma.emojier"}


def test_a_changed_entry_is_looked_for_in_kdes_list_and_not_in_what_a_search_left():
    """After a search the entry falls out of the list as soon as it has its new text. Its name was gone then, and Ctrl+V gave the text that was copied before."""
    board, change = (next(f for f in QMLS if f.name == name).read_text() for name in ("Board.qml", "Change.qml"))
    assert "entry.display =" not in change and "saved(name, text)" in change
    body = board.split("function exchange(")[1].split("\n    }\n")[0]
    assert "history.sourceModel" in body and "found" not in body and body.index("twin !== undefined") < body.index("all.setData("), "KDE refuses a text that it has already"


def test_a_key_that_is_held_takes_one_entry_out():
    board = next(f for f in QMLS if f.name == "Board.qml").read_text()
    lines = board.splitlines()
    assert [line.strip() for line in lines if "remove(list.currentItem)" in line and "event.isAutoRepeat" not in line] == []
