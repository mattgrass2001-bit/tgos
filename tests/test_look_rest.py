"""The choice of screens, the list of words for Chinese, Japanese and Korean, the on-screen keyboard and the sounds of the look (packaging/look). There is no Plasma here: the real
thing is tried in the lab. These find what can be found by reading and by running the program that draws the sounds."""
import array
import configparser
import json
import re
import subprocess
import sys
import wave
from pathlib import Path

import pytest

import test_look as look

FILES = look.LOOK / "files"
MODULES = FILES / look.check.MODULES
CHOICE, SCREENS = FILES / "usr/libexec/org/kde/kscreen/osd", MODULES / "org/tgos/screens"
KEYS, STYLE = MODULES / "org/kde/plasma/keyboard/lib", MODULES / "QtQuick/VirtualKeyboard/Styles/Breeze/style.qml"
TRAY, WRITING = (look.SHARE / "plasma/plasmoids" / name for name in ("org.kde.kscreen", "org.kde.plasma.kimpanel"))
QMLS = sorted(f for folder in (CHOICE, SCREENS, KEYS, STYLE.parent, TRAY, WRITING) for f in folder.rglob("*.qml"))


@pytest.fixture(scope="module")
def sounds(tmp_path_factory):
    out = tmp_path_factory.mktemp("sounds")
    for _ in range(2):                                       # the second time over the first, as a second build does
        subprocess.run([sys.executable, "-I", "-B", look.LOOK / "draw/sounds.py", out], check=True)
    return out / "tgos"


def test_the_sounds_are_the_same_at_every_build(sounds, tmp_path):
    subprocess.run([sys.executable, "-I", "-B", look.LOOK / "draw/sounds.py", tmp_path], check=True)
    one, two = ({f.relative_to(root): f.read_bytes() for f in root.rglob("*") if f.is_file()} for root in (sounds, tmp_path / "tgos"))
    assert one == two and len(one) > 40


def test_a_sound_is_short_and_quiet_and_does_not_click(sounds):
    for file in sorted(f for f in sounds.rglob("*.wav") if not f.is_symlink()):
        with wave.open(str(file)) as said:
            assert (said.getnchannels(), said.getsampwidth()) == (1, 2)
            data, length = array.array("h", said.readframes(said.getnframes())), said.getnframes() / said.getframerate()
        assert 0.05 < length <= 0.8, file.name
        assert 32767 * 10 ** (-22 / 20) < max(map(abs, data)) < 32767 * 10 ** (-12 / 20), f"{file.name} is lost in the room, or louder than KDE's"
        assert max(map(abs, data[:5] + data[-48:])) < max(map(abs, data)) / 100, f"{file.name} begins or ends at once, and that is heard as a click"


def test_every_name_of_a_sound_leads_to_one_and_the_sign_in_never_fails_over_it(sounds):
    names = {f.name for f in (sounds / "stereo").iterdir()}
    assert {"message-new-instant.wav", "dialog-question.wav", "dialog-warning.wav", "dialog-error.wav", "device-added.wav", "device-removed.wav", "audio-volume-change.wav", "screen-capture.wav",
            "trash-empty.wav"} <= names
    assert all(f.exists() for f in (sounds / "stereo").iterdir()), "a link to nothing"
    # libcanberra asks for the empty file first, and else goes on in Ocean, which has a tune for each
    assert {n for n in names if n.startswith("service-")} == {"service-login.disabled", "service-logout.disabled"}
    # KDE plays these two only when a person has turned them on. A "no" of the theme then makes its service plasma-startupsound fail at every sign-in (seen on a real PC)
    assert {n for n in names if n.startswith("desktop-")} == {"desktop-login.wav", "desktop-logout.wav"}
    about = configparser.ConfigParser()
    about.read(sounds / "index.theme")
    assert about["Sound Theme"]["Inherits"] == "ocean,freedesktop" and about["Sound Theme"]["Directories"] in about, "an alarm and a call come from there"


def test_the_choice_of_screens_answers_kdes_program():
    """The program looks in its own folder for the module and calls these three by name. Without one of them Meta+P shows an empty window that takes the keyboard."""
    said, text = (CHOICE / "qmldir").read_text(), (CHOICE / "OsdSelector.qml").read_text()
    assert re.search(r"(?m)^module org\.kde\.kscreen\.osd$", said) and re.search(r"(?m)^OsdSelector [\d.]+ OsdSelector\.qml$", said)
    assert re.search(r"(?m)^    property var actions\b", text) and re.search(r"(?m)^    signal clicked\(int \w+\)", text) and re.search(r"(?m)^    function moveRight\(\)", text)
    # Escape, the cross and the way to the settings change nothing, and all of them have to say so: only this closes the window
    assert "unchanged: 0" in text and len(re.findall(r"root\.clicked\(root\.unchanged\)", text)) == 3 and "case Qt.Key_Escape: root.clicked(root.unchanged)" in text


def test_a_layout_of_the_screens_can_only_be_chosen_with_two_of_them():
    """KDE's program does nothing at all with three, and nothing would say why."""
    text = (SCREENS / "Layouts.qml").read_text()
    assert "enabled: layouts.screens === 2" in text and "visible: layouts.screens !== 2" in text
    assert "screens: Plasmoid.connectedOutputCount" in (TRAY / "contents/ui/Screens.qml").read_text() and "Application.screens.length)" in (CHOICE / "OsdSelector.qml").read_text()


def test_every_language_has_the_words_for_the_screens():
    text = (SCREENS / "words.js").read_text()
    lists = {name: json.loads(words) for name, words in re.findall(r"(?m)^    (\w+): (\[.*\]),$", text)}
    assert set(lists) == {"en", *look.check.LANGUAGES} and all(len(words) == 1 and words[0] for words in lists.values())
    # the names that KDE's program hands over in English: written as KDE writes them, or the line stays English
    known = {"Only use external screen", "Only use built-in screen", "Mirror screens", "Extend to left of built-in screen", "Extend to right of built-in screen"}
    ours = {name: dict(re.findall(r'"([^"]+)": "([^"]+)"', words)) for name, words in re.findall(r"(?s)(\w+): \{(.*?)\}", text.split("const LAYOUTS")[1].split("};")[0])}
    assert set(ours) == {"de", "fr", "it", "nb", "pt"} and all(set(words) <= known for words in ours.values())


def test_the_switch_for_presentation_mode_shows_what_the_system_said():
    """The power service can refuse. Its answer is the result; the job itself has no error then, and the switch stood at on while the screen went dark."""
    text = (TRAY / "contents/ui/main.qml").read_text()
    assert "if (job.result === true) { presenting = on }" in text and text.count("presenting = ") == 1


def test_an_account_keeps_the_settings_of_its_input_method():
    """KDE's own page writes them, under these names: with another one the page would do nothing."""
    entries = dict(re.findall(r'<entry name="(\w+)" type="\w+"><default>([^<]*)</default>', (WRITING / "contents/config/main.xml").read_text()))
    assert entries == {"vertical_lookup_table": "false", "use_default_font": "true", "font": "", "hiddenList": "", "scaleIconsToFit": "false"}
    used = set(re.findall(r"\b(?:chosen|Plasmoid\.configuration)\.(\w+)", "".join(f.read_text() for f in WRITING.rglob("*.qml"))))
    assert used == set(entries)


def test_the_list_of_words_is_a_window_that_wayland_shows():
    """KDE's is a tooltip that belongs to no window. Nobody could choose a word: the list never came. And it must not take the keyboard or a click from the program below."""
    text = (WRITING / "contents/ui/Candidates.qml").read_text()
    assert "PlasmaCore.Window {" in text and "Shell.Window.layer: Shell.Window.LayerOverlay" in text and "Qt.ToolTip" not in text and "Shell.Window.wantsToBeOnActiveScreen: true" in text
    assert "KeyboardInteractivityNone" in text and "Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus" in text
    assert "wrapMode: Text.Wrap" in text and "maximumLineCount: 2" in text, "a copied page as one candidate fills the screen"


def test_the_keyboard_has_every_name_that_kdes_program_asks_for():
    """Its window and its lists are inside the program and read these. One that is missing is no error: the keyboard comes without its ground, or with letters of no size."""
    said = (KEYS / "BreezeConstants.qml").read_text()
    for name in "keyboardBackgroundColor", "popupHighlightColor", "popupHighlightBorderColor", "fontFamily", "buttonRadius":
        assert re.search(rf"readonly property \w+ {name}: ", said), name
    style = STYLE.read_text()
    assert all(re.search(rf"(?m)^    readonly property \w+ {name}: ", style) for name in ("theme", "targetKeyboardHeight", "aspectRatio"))
    assert re.search(r"property BreezeConstants theme", (KEYS / "BreezePopup.qml").read_text())
    # Qt asks the style for these, and a key without its panel is not drawn at all
    panels = "key backspaceKey languageKey enterKey hideKey shiftKey spaceKey symbolKey modeKey handwritingKey".split()
    lists = "characterPreview alternateKeysList selectionList popupList languageList functionPopupList traceInputKeyPanel traceCanvas".split()
    for part in [f"{p}Panel" for p in panels] + [f"{p}Delegate" for p in lists] + ["keyboardBackground", "selectionHandle", "navigationHighlight", "fullScreenInputCursor"]:
        assert re.search(rf"(?m)^    {part}: ", style), part


@pytest.mark.parametrize("file", QMLS, ids=lambda f: f"{f.relative_to(FILES).parts[-4][-12:]}-{f.stem}")
def test_a_file_is_whole_and_keeps_the_rules_of_the_look(file):
    look.test_a_file_of_the_bar_is_whole(file)
    raw, body = file.read_text(), look.without_words(file.read_text())
    if file != STYLE:                                        # its letters grow with the keys, and the keys with the screen
        look.test_a_file_keeps_to_the_measures_that_all_screens_share(file)
    assert not re.search(r'color: "(?!transparent)|#[0-9a-fA-F]{6}', raw), "a color that is no color of the scheme"
    assert not re.search(r"duration: \d|Animator\b|SpringAnimation|SmoothedAnimation|Screen\.devicePixelRatio", body), "movements follow the system's speed"
    for block in re.findall(r"(?s)\bText \{.*?\n\s*\}", raw):
        assert "textFormat: Text.PlainText" in block, "words that come from another program are no markup"


def test_the_build_puts_them_where_they_are_found(tmp_path):
    """The sounds are drawn and chosen, a choice in the account wins because it stands in the account's own file, and Qt takes our keys and not the ones inside KDE's module."""
    lists = [path.relative_to(FILES) / "qmldir" for path in (KEYS, STYLE.parent)]
    for path in lists:
        (tmp_path / path).parent.mkdir(parents=True)
        (tmp_path / path).write_text("module a\nprefer :/qt/qml/a/\nplugin b\n")
    for _ in range(2):
        subprocess.run(["bash", look.LOOK / "install.sh", tmp_path], check=True, capture_output=True)
    assert (tmp_path / "usr/share/sounds/tgos/stereo/dialog-error.wav").is_file()
    assert "[Sounds]\nTheme=tgos\n" in (tmp_path / "etc/xdg/kdeglobals").read_text()
    # in the looks' defaults Plasma would delete a person's own choice at each change between light and dark
    assert all("Sounds" not in f.read_text() for f in (tmp_path / "usr/share/plasma/look-and-feel").glob("org.tgos.*/contents/defaults"))
    assert [(tmp_path / path).read_text() for path in lists] == ["module a\nplugin b\n"] * 2
    assert (tmp_path / CHOICE.relative_to(FILES) / "OsdSelector.qml").stat().st_mode & 0o777 == 0o644


def test_enter_changes_nothing_when_nobody_knows_how_the_screens_stand():
    """The first line turns a screen off. A key that was meant for a game or a letter must not press it: a line is marked at the start only when it is the way it is now."""
    text = (CHOICE / "OsdSelector.qml").read_text()
    begin = text.split("function begin(): void {")[1].split("\n            }\n")[0]
    assert "property int at: -1" in text and "else { at = -1; all.forceActiveFocus() }" in begin and "Math.max(0" not in begin
