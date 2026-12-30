"""The menus of a right click: their words, what they rely on in KDE's programs, and the desktop's file with our changes. What the entries do is seen on a running desktop (lab case the-menus-of-a-right-click)."""
import json
import re
from pathlib import Path

import pytest
import test_look as look

LOOK, MENU, check = look.LOOK, look.MENU / "contents/ui", look.check
BUILD = LOOK / "build"
FILES, WORDS, OTHER = ((BUILD / part).read_text() for part in ("filemenu/items.cpp", "filemenu/words.cpp", "menus/menus.cpp"))
desktop = look.program(LOOK / "desktop.py")
NAMES = re.sub(r"//.*", "", re.search(r"(?s)enum class Word \{(.*?)\};", (BUILD / "filemenu/words.h").read_text())[1]).replace(" ", "").replace("\n", "").strip(",").split(",")
LISTS = {language: re.findall(r'u"([^"]*)"', words) for language, words in re.findall(r'(?m)^    \{"(\w+)", \{(.*)\}\},$', WORDS)}


def test_every_language_of_the_start_menu_has_every_word():
    kept = (MENU / "words.js").read_text()
    of_the_menu = {language: json.loads(words) for language, words in re.findall(r"^    (\w+): (\[.*\]),$", kept.split("const KEYS")[0], re.M)}
    assert set(LISTS) == set(of_the_menu) and next(iter(LISTS)) == "en", "the first is the one for all others"
    assert f"std::array<const char16_t *, {len(NAMES)}>" in WORDS
    keys = re.findall(r'"(\w+)"', kept.split("const KEYS")[1].split("]")[0])
    for language, words in LISTS.items():
        assert len(words) == len(NAMES) and all(words), language
        assert {n for n, w in zip(NAMES, words) if "%1" in w} == {"ShortcutName", "CopiedTo", "NotEnded", "NeedsPassword", "StillClosing"}, language
        assert "/" not in words[NAMES.index("ShortcutName")], "it is the name of a file"
        for ours, theirs in (("Pin", "pin"), ("Unpin", "unpin"), ("PinBar", "pinBar"), ("UnpinBar", "unpinBar"), ("Search", "search")):
            assert words[NAMES.index(ours)] == of_the_menu[language][keys.index(theirs)], f"{language}: the same thing has the same name in Files and in the start menu"


def test_every_word_is_shown_somewhere():
    asked = "".join(p.read_text() for p in [*MENU.glob("*.qml"), LOOK / "desktop.py", LOOK / "taskbar.py"])
    named = set(re.findall(r'\bword\("(\w+)"\)', asked))
    assert named <= set(NAMES), "a word that is in no list shows as nothing"
    code = FILES + OTHER + "".join((BUILD / part).read_text() for part in ("filemenu/shortcut.cpp", "menus/endtask.cpp"))
    assert [n for n in NAMES if n not in named and not re.search(rf"\bWord::{n}\b", code)] == []


def test_the_build_asks_for_every_name_that_the_menus_know_kdes_entries_by(tmp_path):
    listed = {name for names in check.MENUS.values() for name in names.split()}
    known = set(re.findall(r'\{QStringLiteral\("(\w+)"\), Kind::', FILES)) | set(re.findall(r'inherits\("(K?\w+)"\)', FILES)) | set(re.findall(r'besides\(\w+, "(\w+)"', FILES)) | set(re.findall(r'invokeMethod\(m_host, "(\w+)"', FILES))
    assert len(known) > 40 and known <= listed, known - listed
    where = "usr/bin/dolphin"
    for file, names in check.MENUS.items():
        (tmp_path / file).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / file).write_bytes(b"\0" + b"".join(b"\0" + n.encode() + b"\0" for n in names.split()[::2]) + b"\0\0\0" + b"".join((n + "\0").encode("utf-16le") for n in names.split()[1::2]))
    button = tmp_path / check.PACKAGES / "org.kde.plasma.kickoff/contents/ui/main.qml"
    button.parent.mkdir(parents=True)
    button.write_text((MENU / "main.qml").read_text())
    layer = tmp_path / check.PACKAGES / "org.kde.desktopcontainment/contents/ui/FolderViewLayer.qml"
    layer.parent.mkdir(parents=True)
    assert [line for line in check.right_click(tmp_path) if not line.startswith("the program")] == [
        f"our entries in {layer.relative_to(tmp_path)}, for the menu of the desktop", f'{check.KRUNNER}, for "Run" in the menu of the start button',
        "usr/bin/kioclient, which shortcuts start", "usr/bin/kde-open, which shortcuts start", f'KDE\'s own list of programs in {check.TASKBAR[0]}/contents/config/main.xml, for "Pin to Taskbar"']
    for opener in check.OPENERS:
        (tmp_path / opener).touch()
    buttons = tmp_path / check.TASKBAR[0] / "contents/config/main.xml"
    buttons.parent.mkdir(parents=True)
    buttons.write_text('<entry name="launchers" type="StringList">\n <label>x</label>\n <default>applications:a.desktop,preferred://browser</default>\n</entry>')
    layer.write_text("import org.tgos.menus")
    (tmp_path / check.KRUNNER).parent.mkdir(parents=True)
    (tmp_path / check.KRUNNER).touch()
    gone = check.right_click(tmp_path)
    programs = [re.fullmatch(r"the program ([\w.-]+), for the menu of the start button", line)[1] for line in gone]
    assert len(programs) == 9 and {"org.kde.konsole", "systemsettings", "org.kde.plasma-systemmonitor"} < set(programs)
    (tmp_path / "usr/share/applications").mkdir(parents=True)
    for name in programs:
        (tmp_path / f"usr/share/applications/{name}.desktop").touch()
    assert check.right_click(tmp_path) == []
    (tmp_path / where).write_bytes((tmp_path / where).read_bytes().replace(b"view_mode\0", b"view_modes\0").replace("view_mode\0".encode("utf-16le"), "view_modes\0".encode("utf-16le")))
    assert check.right_click(tmp_path) == [f'"view_mode" in {where}, for the menu of a right click']


@pytest.mark.parametrize("name, longer", [("del", "model"), ("trash", "emptytrash"), ("remove", "autoremove")])
def test_a_short_name_is_not_found_at_the_end_of_a_longer_one(name, longer, tmp_path):
    folder = next(file for file in check.MENUS if file.endswith("libfolderplugin.so"))
    (tmp_path / check.PACKAGES / "org.kde.plasma.kickoff/contents/ui").mkdir(parents=True)
    (tmp_path / check.PACKAGES / "org.kde.plasma.kickoff/contents/ui/main.qml").write_text("")
    (tmp_path / folder).parent.mkdir(parents=True)
    for code_page in "utf-8", "utf-16le":
        said = f'"{name}" in {folder}, for the menu of a right click'
        (tmp_path / folder).write_bytes(b"\0\0" + f"{longer}\0".encode(code_page))
        assert said in check.right_click(tmp_path)
        (tmp_path / folder).write_bytes(b"\0\0" + f"{name}\0".encode(code_page))
        assert said not in check.right_click(tmp_path)


def test_an_entry_that_opens_a_program_has_the_programs_name():
    """The bar's menu said "Task Manager" and opened a program whose window and whose place in the start menu say "System Monitor"."""
    button = (MENU / "main.qml").read_text()
    opening = [part for part in re.findall(r"(?s)PlasmaCore\.Action \{(.*?)\n    \}\n", button) if re.search(r'more\.start\("', part)]
    assert opening
    for part in opening:
        program = re.search(r'more\.start\("([\w.-]+)"\)', part)[1]
        assert f'about: root.more?.program("{program}")' in part and 'text: (about.name ?? "").replace(/&/g, "&&")' in part and "word(" not in part, program
    assert not any("Task Man" in word for word in LISTS["en"])


def test_the_menu_of_a_tile_comes_with_the_release_of_the_button():
    """One that opens during the press keeps the release, and Qt then gives the tile no second press."""
    for name in "Game.qml", "Entry.qml":
        text = (MENU / name).read_text()
        assert "menuWanted(" not in "".join(re.findall(r"onPressed:.*", text)) and re.search(r"onClicked: mouse => \{ if \(mouse\.button === Qt\.RightButton\) \{ \w+\.menuWanted\(", text), name
        assert re.search(r"onPressAndHold: mouse => \{ if \(finger[^{]*\) \{ \w+\.menuWanted\(.*\} else \{ mouse\.accepted = false \} \}", text), f"{name}: a finger has no right button, and a long press with the mouse is a click"


def test_a_starter_from_outside_is_not_made_a_program():
    """KDE asks before it starts a .desktop file that is not marked as a program. Neither pinning nor a copy may be a way around the question."""
    tile = re.search(r"(?s)^Tile tileOf\(.*?^\}", FILES, re.M)[0]
    assert tile.index("isAuthorizedDesktopFile(path)") < tile.index('setScheme(QStringLiteral("applications"))'), "a file that KDE would ask about has no entry for pinning"
    shortcut = (BUILD / "filemenu/shortcut.cpp").read_text()
    both = re.findall(r"(?s)^(?:static )?void make(?:Program)?Shortcut\(.*?^\}", shortcut, re.M)
    assert len(both) == 2
    for made in both:
        assert re.search(r"put\(copyOf\(\w+\), .*, (?:trusted|KDesktopFile::isAuthorizedDesktopFile\(\w+\)), \w+, round\);", made), made[:80]
    assert "!service->menuId().isEmpty() || KDesktopFile::isAuthorizedDesktopFile(service->entryPath())" in OTHER


def kdes_desktop(root):
    for name, changes in desktop.CHANGES.items():
        file = root / desktop.PACKAGE / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(("<?xml version=\"1.0\"?>\n" if name.endswith("xml") else "import QtQuick\n") + "".join(f"// {i}\n{old}" for i, (old, _) in enumerate(changes)))


def test_the_menu_of_the_desktop_is_kdes_with_our_changes(tmp_path):
    kdes_desktop(tmp_path)
    desktop.change(tmp_path)
    now = {name: (tmp_path / desktop.PACKAGE / name).read_text() for name in desktop.CHANGES}
    for name, changes in desktop.CHANGES.items():
        assert all(new in now[name] for _, new in changes) and "Changed for TGOS on 20" in now[name][:300], "KDE's licenses ask for it"
    assert now["config/main.xml"].startswith("<?xml"), "nothing may stand before it"
    desktop.change(tmp_path)
    assert now == {name: (tmp_path / desktop.PACKAGE / name).read_text() for name in desktop.CHANGES}, "a second run changes nothing"


@pytest.mark.parametrize("name", desktop.CHANGES)
def test_the_build_stops_when_kde_has_changed_the_desktops_file(name, tmp_path):
    kdes_desktop(tmp_path)
    file = tmp_path / desktop.PACKAGE / name
    old = desktop.CHANGES[name][-1][0]
    file.write_text(file.read_text().replace(old, old.replace(old.strip()[:3], "???", 1)))
    with pytest.raises(SystemExit, match=re.escape(name)):
        desktop.change(tmp_path)


def test_desktop_and_start_menu_come_up_without_the_compiled_part():
    """An import of a module that is not there takes the whole file with it: no desktop, no start button."""
    for text in [p.read_text() for p in MENU.glob("*.qml")] + [new for changes in desktop.CHANGES.values() for _, new in changes]:
        assert not re.search(r"(?m)^\s*import org\.tgos\.menus", text)
    for text in (MENU / "main.qml").read_text(), (LOOK / "desktop.py").read_text():
        assert re.search(r"(?s)try \{\s*return Qt\.createQmlObject\(\"import org\.tgos\.menus.*?catch.*?return null", text)


recent = look.recent


def test_a_game_says_which_folder_it_is_in(recent, tmp_path):
    look.steam_game(tmp_path, 620, "Portal 2")
    listed = tmp_path / ".local/share/Steam/steamapps/appmanifest_620.acf"
    listed.write_text(listed.read_text().replace('"StateFlags"', '"installdir"\t"Portal 2"\n\t"StateFlags"'))
    assert recent.recent(tmp_path)[0]["folder"] == "", "it is not there"
    folder = tmp_path / ".local/share/Steam/steamapps/common/Portal 2"
    folder.mkdir(parents=True)
    assert recent.recent(tmp_path)[0]["folder"] == str(folder)
    for name in "", "..", "../common", ".":
        listed.write_text(re.sub(r'"installdir"\t"[^"]*"', f'"installdir"\t"{name}"', listed.read_text()))
        assert recent.recent(tmp_path)[0]["folder"] == "", "not the folder of all games, and none above it"
    for wrong in None, 5, "", "relative", "/nowhere", "/a\0b", "/\udcff":
        assert recent.place(wrong) == ""
