"""What is plugged in, and what is playing: two parts of the bar's tray in the look (packaging/look). There is no Plasma here: the real thing is tried in the lab. These find what can be found
by reading, and each one holds a fault that was made, or one that would cost somebody data or a game."""
import json
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET

import pytest

import test_look
from test_look import LOOK, SHARE, check, icons, without_words    # noqa: F401  (icons is a fixture)

PACKAGES = SHARE / "plasma/plasmoids"
DEVICES, MEDIA = PACKAGES / "org.kde.plasma.devicenotifier", PACKAGES / "org.kde.plasma.mediacontroller"
QMLS = sorted([*DEVICES.rglob("*.qml"), *MEDIA.rglob("*.qml")])


def text(package, name):
    return (package / "contents/ui" / name).read_text()


def blocks(said, kind):
    """Every `KIND { ... }` of a file, with what is in it."""
    for start in re.finditer(rf"\b{kind} \{{", said):
        depth, end = 0, start.end() - 1
        while True:
            depth += {"{": 1, "}": -1}.get(said[end], 0)
            end += 1
            if not depth:
                yield said[start.start():end]
                break


@pytest.mark.parametrize("file", QMLS, ids=lambda f: f"{f.parts[-4].split('.')[-1]}-{f.stem}")
def test_a_file_is_whole_and_keeps_the_rules_of_the_look(file):
    test_look.test_a_file_of_the_bar_is_whole(file)
    test_look.test_a_file_keeps_to_the_measures_that_all_screens_share(file)
    raw = file.read_text()
    body = without_words(raw)
    assert set(re.findall(r'color: "(\w+)"', raw)) <= ({"white"} if file.name == "Position.qml" else set()) and not re.search(r"#[0-9a-fA-F]{6}", raw), "only the knob of a slider has a color of its own"
    assert not re.search(r"Animator\b|SpringAnimation|SmoothedAnimation", body), "they run too fast on a second, slower screen"
    assert not re.search(r"\bi18nc?p?\(", body), "KDE's texts are in a catalog with another name than this item has here: i18nd"


@pytest.mark.parametrize("package, says", [
    (DEVICES, {"X-Plasma-NotificationArea": "true", "X-Plasma-NotificationAreaCategory": "Hardware", "X-Plasma-Provides": ["org.kde.plasma.removabledevices"]}),
    (MEDIA, {"X-Plasma-NotificationArea": "true", "X-Plasma-NotificationAreaCategory": "SystemServices", "X-Plasma-Provides": ["org.kde.plasma.multimediacontrols"],
             "X-Plasma-DBusActivationService": "org.mpris.MediaPlayer2.*"}),
], ids=["devices", "media"])
def test_the_tray_knows_the_part_as_it_knew_kdes(package, says):
    """These words of KDE's own files put it into the tray, and the last one loads the player only when a program plays something. A new account has the part only with EnabledByDefault."""
    said = json.loads((package / "metadata.json").read_text())
    assert {k: said.get(k) for k in says} == says and said["KPlugin"]["EnabledByDefault"] is True
    assert [x for x in check.LANGUAGES if not said["KPlugin"].get(f"Name[{x}]")] == [], "the tray writes this name above the panel"


def test_the_settings_of_a_person_stay_and_the_pcs_own_disks_are_not_shown():
    """The names and defaults of KDE's file. With another name a choice is lost; with another default somebody finds the disk that Windows is on in a list with "Remove"."""
    said = {e.get("name"): e[0].text for e in ET.parse(DEVICES / "contents/config/main.xml").iter("{http://www.kde.org/standards/kcfg/1.0}entry")}
    assert said == {"removableDevices": "true", "nonRemovableDevices": "false", "allDevices": "false", "popupOnNewDevice": "true"}
    assert set(re.findall(r"\bchosen\.(\w+)", text(DEVICES, "main.qml"))) | {"nonRemovableDevices"} == set(said)


def test_a_drive_has_one_name_everywhere():
    """KDE's list called a stick without a name "28.9 GiB Removable Media" while Files and the desktop said "32 GB USB" (D-590). And KDE never sets how the last thing went before there was one, so a
    drive that another program mounted had an "Unknown error type"."""
    drive, rows = text(DEVICES, "Drive.qml"), text(DEVICES, "Rows.qml")
    assert drive.count("deviceDescription") == 1 and 'called: String(known.properties.HintName ?? "") || device.deviceDescription\n' in drive and "deviceDescription: drive.called," in rows
    known = next(blocks(drive, r"DBus\.Properties"))
    assert all(x in known for x in ("busType: DBus.BusType.System\n", 'service: "org.freedesktop.UDisks2"\n', 'iface: "org.freedesktop.UDisks2.Block"\n', 'startsWith("/org/freedesktop/UDisks2/")'))
    assert '"%1 free of %2", amount(device.deviceFreeSpace), amount(device.deviceSize)' in drive and "Locale.DataSizeSIFormat" in drive, "the name says GB, and so do Files"
    assert re.search(r'words: device\.deviceMessage === i18nd\("plasma_applet_org\.kde\.plasma\.devicenotifier", "Unknown error type"\) \? "" :', drive)


def test_a_stick_that_is_plugged_in_does_not_take_the_keyboard_from_a_game():
    """The window manager gives a panel the keyboard when it opens. So the panel never opens by itself: a notice comes, and not for what was there at the sign-in. The panel opens after a press on
    that notice, when the drive needs a repair or can't be opened."""
    came = text(DEVICES, "Came.qml")
    for file in DEVICES.rglob("*.qml"):
        opens = [line.strip() for line in without_words(file.read_text()).splitlines() if re.search(r"\bexpanded = (?!false)", line)]
        assert opens == (["came.owner.expanded = true;", "owner.expanded = true;"] if file.name == "Came.qml" else []), file.name
    assert re.search(r"if \(came\.pressed === udi && !well\) \{[^}]*came\.owner\.expanded = true;", came)
    assert re.search(r"(?s)function open\(udi: string\): bool \{(?:(?!\n    \}).)*if \(one\.damaged \|\| one\.ejects && !one\.mounted\) \{\s*owner\.expanded = true;", came)
    comes = re.search(r"onLastUdiChanged: if \((.*?)\) \{ came\.add\(lastUdi\) \}", text(DEVICES, "main.qml"))[1]
    assert comes == "lastDeviceAdded && !starting.running"


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
@pytest.mark.parametrize("line, left", [("{ opening: true, wished: false }", "a"), ("{ opening: false, wished: true }", "a"), ("{ opening: false, wished: false }", ""), ("undefined", "")])
def test_a_press_that_opened_nothing_is_forgotten(line, left):
    """A press while something else made the drive safe to unplug opened nothing and stayed in the memory: when unplugging failed a minute later, the panel opened by itself."""
    came = text(DEVICES, "Came.qml")
    settle = re.search(r"(?s)function settle\(\): void (\{.*?\n    \})", came)[1]
    r = subprocess.run(["node", "-e", f"let pressed = 'a'; const line = () => ({line}); (() => {settle})(); console.log(pressed)"], check=True, capture_output=True, text=True)
    assert r.stdout.strip() == left
    assert re.search(r"pressed = udi;\s*one\.open\(\);\s*settle\(\);", came) and came.count("pressed = udi;") == 1
    assert "Qt.callLater(came.settle);" in next(blocks(came, "onEnded: well =>"))
    assert "onUdiChanged: opening = asked = wished = false" in came, "KDE sorts its list: the line is about another drive then"


def test_a_drive_has_one_notice_where_all_notices_are():
    """It had a small window of its own at the bar, which came as the system's notice in the corner went: the thing to press on moved from one corner of the screen to another."""
    came = text(DEVICES, "Came.qml")
    assert not re.search(r"Dialog|Window|PopupPlacement", without_words("".join(f.read_text() for f in DEVICES.rglob("*.qml") if f.name != "Drives.qml")).replace("Window.activeFocusItem", ""))
    assert came.count('member: "Notify"') == 1 and "owner.chosen.popupOnNewDevice && !owner.expanded" in came
    # The old one goes right before the new one comes, which takes its place in the corner. It went a quarter of a second earlier, and a press in between went to the window behind it
    assert came.count("dismissUsbDeviceAddedNotification()") == 1
    assert re.search(r"if \(!came\.free && [^\n]*\{\s*came\.owner\.devices\.dismissUsbDeviceAddedNotification\(\);\s*came\.free = true;\s*interval = (\d\d);\s*restart\(\);\s*return;", next(blocks(came, "soon: Timer")))
    # and it takes a press at once. Any other notice takes none in its first half second
    popup = text(PACKAGES / "org.kde.plasma.notifications", "Popup.qml")
    assert '"x-tgos-drive": true' in came and 'drive: model.hints?.["x-tgos-drive"] === true\n' in popup and 'system = !drive && card.way === "usb";' in popup
    assert "Component.onDestruction: { count(false); if (system) { Ways.detected = Date.now() } }" in popup, "only when the old one was there until a moment ago: else the press was meant for a window (UI-16)"
    assert '"x-kde-appname": "plasma_workspace", "x-kde-eventId": "deviceAdded"' in came, "Plasma leaves a notice without a sender out of its list"
    assert "onHereChanged: Qt.callLater(came.tidy)" in came and "onObjectRemoved: Qt.callLater(came.tidy)" in came and 'member: "CloseNotification"' in came, "it goes when the drive is pulled out"
    assert came.count("asyncCall(") == 2 and re.search(r"tidy\(\);\s*\}, \(\) => \{", came), "with one function instead of two, Plasma never says the number of the notice"
    # Plasma refuses the same words twice within a second: of two parts with one name, the second had no notice
    refused = came[came.index("tidy();\n            }, () => {"):came.index("function tidy()")]
    assert "if (++refusals < 20) {" in refused and "fresh = [...fresh, udi];" in refused and int(re.search(r"soon\.interval = (\d+);", refused)[1]) > 1000
    assert re.search(r"refusals = 0;\s*free = false;\s*soon\.interval = 250;\s*soon\.restart\(\);", came)
    assert "...numbers" not in came and "fromEntries" not in came, "Qt's JavaScript has neither: the whole part of the tray was missing"


def test_a_drive_has_one_name_everywhere():
    """KDE's list called a stick without a name "28.9 GiB Removable Media" while Files said "32 GB USB" (D-590)."""
    drive, rows = text(DEVICES, "Drive.qml"), text(DEVICES, "Rows.qml")
    assert drive.count("deviceDescription") == 1 and 'called: String(known.properties.HintName ?? "") || device.deviceDescription\n' in drive and "deviceDescription: drive.called," in rows
    known = next(blocks(drive, r"DBus\.Properties"))
    assert all(x in known for x in ("busType: DBus.BusType.System\n", 'service: "org.freedesktop.UDisks2"\n', 'iface: "org.freedesktop.UDisks2.Block"\n', 'startsWith("/org/freedesktop/UDisks2/")'))
    assert "one.called" in text(DEVICES, "Came.qml")


def test_the_names_of_others_are_no_markup_and_the_systems_words_are_whole():
    """The name of a stick and the title of a song come from anywhere: "<img src=...>" stands there as it was written. And what the system says when it can't let go of a stick names the program
    that still uses it, at the end of the sentence."""
    for file in QMLS:
        said = file.read_text()
        assert all("textFormat: Text.PlainText" in block for block in blocks(said, "Text")), file.name
        assert not re.search(r"RichText|StyledText|AutoText|MarkdownText", said), file.name
    assert all("toolTipTextFormat: Text.PlainText" in text(p, "main.qml") for p in (DEVICES, MEDIA))
    status = [b for b in blocks(text(DEVICES, "Drive.qml"), "Text") if "text: drive.status" in b]
    assert len(status) == 1 and "wrapMode: Text.Wrap" in status[0] and not re.search(r"elide|maximumLineCount", status[0])


def test_a_press_on_a_line_never_repairs_and_never_unplugs():
    """A repair writes on the disk, and unplugging takes away what somebody wanted to open. Both have a button of their own. And the second of two quick presses on that button finds nothing below it."""
    said = text(DEVICES, "Drive.qml")
    opens = re.search(r"(?s)    function open\(\): void \{\n(.*?)\n    \}\n", said)[1]
    damaged = re.search(r"(?s)if \(damaged\) \{(.*?)\n        \}", opens)[1]
    assert "act(" not in damaged and "more = true" in damaged and opens.index("if (damaged)") < opens.index("act(")
    assert re.search(r"else if \(!ejects\) \{(?s:.*)act\(actions\.defaultActionName\)", opens) and opens.count("defaultActionName") == 1
    end = next(b for b in blocks(said, "MouseArea") if "id: main" in b)
    assert not re.search(r"^            (visible|enabled|onClicked)", end, re.M), "it takes the presses also when the button in it is gone"


def test_what_can_be_unplugged_is_said_only_when_it_is_true():
    """KDE keeps "can now be safely removed" with a line until the next time. The tick needs that it went well and that it is closed; a line that opens again has no tick."""
    safe = re.search(r"readonly property bool safe: (.*)", text(DEVICES, "Drive.qml"))[1]
    assert {'message !== ""', "!failed", "!mounted"} <= set(safe.split(" && "))
    assert re.search(r"onWordsChanged: heard = false\n", text(DEVICES, "Drive.qml")) and "if (!shown) { heard = true" in text(DEVICES, "Drive.qml")


def run(program):
    node = shutil.which("node")
    if not node:
        pytest.skip("there is no node to run a part of the file with")
    return json.loads(subprocess.run([node, "-e", f"console.log(JSON.stringify((() => {{ {program} }})()))"], check=True, capture_output=True, text=True).stdout)


def test_lines_say_goodbye_in_the_order_in_which_they_stood():
    """KDE takes the line of a stick out of its list the moment it has no power. Ours stays for five seconds at the same place. With three at once they changed places."""
    changes = re.search(r"(?s)rows\.parting = (\[\.\.\.rows\.parting\.filter.*?\]);\n", text(DEVICES, "Rows.qml"))[1]
    program = """
        const names = ["a", "b", "c", "d"], rows = { parting: [] }, order = %s;
        for (const name of order) { const index = names.indexOf(name), said = name !== "d", item = { last: name }; names.splice(index, 1); rows.parting = %s }
        const out = []; for (let i = 0; i <= names.length; i++) { out.push(...rows.parting.filter(p => p.at === i).map(p => p.device)); if (i < names.length) { out.push(names[i].toUpperCase()) } }
        return out"""
    assert run(program % ('["c", "a", "b"]', changes)) == ["a", "b", "c", "D"]
    assert run(program % ('["a", "b", "c"]', changes)) == ["a", "b", "c", "D"]
    assert run(program % ('["b", "d"]', changes)) == ["A", "b", "C"]


def test_a_player_that_lies_about_its_time_does_not_leave_the_line():
    """A player said 9:59 in a song of 3:20, a station on the internet has no length at all, and one said less than nothing."""
    held = re.search(r"function held\(time: real\): real \{ (.*) \}\n", text(MEDIA, "Position.qml"))[1]
    program = "const held = (time, length, known = length > 0) => {{ {} }}; return [[599, 200], [100, 200], [-5, 200], [4000, 0], [-5, 0]].map(x => held(...x))".format(held)
    assert run(program) == [200, 100, 0, 4000, 0]
    seeks = re.search(r"Timer \{ id: sending;.*", text(MEDIA, "Position.qml"))[0]
    assert "if (line.movable)" in seeks, "a player that can't go to another place is not asked to"


def test_a_player_is_only_asked_for_what_it_can_do_and_may_leave_at_any_time():
    """A player may quit while its panel is open: from then on there is none to ask, and a name without the question mark is an error for each of the panel's lines."""
    asks = re.findall(r"if \((?:\w+\) \{ if \()?([^{]*)\) \{ player\.(\w+)\(\)", text(MEDIA, "main.qml")) + re.findall(r"else if \(([^{]*)\) \{ player\.(\w+)\(\)", text(MEDIA, "main.qml"))
    can = {"Pause": "canPause", "Play": "canPlay", "Next": "canGoNext", "Previous": "canGoPrevious", "Stop": "canStop", "Raise": "canRaise"}
    assert {what for _, what in asks} == set(can) and all(can[what] in when for when, what in asks)
    for file in MEDIA.rglob("*.qml"):
        for line in file.read_text().splitlines():
            if not re.search(r"\bfunction |\bonClicked: |\bonTriggered: |^\s*//", line):         # what somebody presses is only there with a player
                assert not re.search(r"\bplayer\.", line), f"{file.name}: {line.strip()}"


def test_every_sign_is_drawn_here(icons):    # noqa: F811
    """One that is missing comes from Breeze, in another hand."""
    drawn = {p.stem.removesuffix("-symbolic") for p in (icons / "TGOS").rglob("*.svg")}
    asked = {n.removesuffix("-symbolic") for f in QMLS for n in re.findall(r'"(?!x-)([a-z0-9]+(?:-[a-z0-9]+)+)"', f.read_text())}
    assert len(asked) > 15 and asked - drawn == set()


def test_the_wheel_turns_the_volume_by_whole_steps():
    """A touchpad reports many small movements: each one was a whole step, and the volume was gone at once."""
    wheel = re.search(r"(?s)onWheel: wheel => \{(.*?)\n    \}", text(MEDIA, "Sign.qml"))[1]
    assert "turned / 120" in wheel and "turned -= steps * 120" in wheel and "global.volumeStep" in text(MEDIA, "main.qml")


def test_the_build_asks_about_both_parts():
    """check.py reads every file of the look: here only that these two are among them, with the programs of KDE that they need."""
    names, modules = check.used(QMLS)
    assert {"plasma.applet.org.kde.plasma.devicenotifier", "plasma.applet.org.kde.plasma.mediacontroller", "org.kde.plasma.private.mpris"} <= modules
    assert {"DeviceFilterControl", "unmountAllRemovables", "Mpris2Model", "GlobalConfig"} <= names
    assert {p.readlink().name for p in (LOOK / "files" / check.APPLETS).glob("org.tgos.*.so")} >= {"org.kde.plasma.devicenotifier.so", "org.kde.plasma.mediacontroller.so"}


def test_a_stick_that_is_in_use_again_is_not_called_safe():
    """KDE says "can be removed" of one part of a stick, and does not take it back when another part is opened."""
    rows = (DEVICES / "contents/ui/Rows.qml").read_text()
    assert "onMountedChanged: if (mounted) { rows.used(drive) }" in rows and "s.drive !== which && s.drive.safe) { s.drive.heard = true }" in rows


@pytest.mark.parametrize("file", [f for f in sorted((LOOK / "files").rglob("*.qml")) if "Binding {" in f.read_text()], ids=lambda f: f"{f.parts[-4].split('.')[-1]}-{f.stem}")
def test_a_binding_gives_nothing_back_to_a_thing_that_comes_and_goes(file):
    """A Binding whose target can change keeps the binding that the first target had, and Qt 6.12 writes it to that target when the next one comes, also when the first one is destroyed.
    The bar crashed that way when a media player came for the second time (KI-479)."""
    for one in blocks(file.read_text(), "Binding"):
        target = re.search(r"\btarget: ([^;\n}]+)", one)
        if target and not re.fullmatch(r"\w+", target[1].strip()):
            assert "restoreMode: Binding.RestoreNone" in one, f"{target[1]} can change: {one}"
