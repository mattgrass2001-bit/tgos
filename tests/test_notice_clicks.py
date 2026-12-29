"""What a press on a notice opens: org/tgos/notices/Ways.qml with its rules run in node, the program that finds what was plugged in, and the notices of TGOS itself. The windows that open are
seen in a real session (evidence/notice-clicks)."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from test_look import LOOK, SHARE, check, program

REPO = LOOK.parents[1]
FILES = LOOK / "files"
WAYS = (FILES / "usr/lib64/qt6/qml/org/tgos/notices/Ways.qml").read_text()
CARD, LIST = ((FILES / f"usr/lib64/qt6/qml/org/tgos/notices/{name}.qml").read_text() for name in ("Card", "List"))
POPUP = (SHARE / "plasma/plasmoids/org.kde.plasma.notifications/contents/ui/Popup.qml").read_text()
DRIVE = (SHARE / "plasma/plasmoids/org.kde.plasma.devicenotifier/contents/ui/Drive.qml").read_text()
usb = program(FILES / "usr/libexec/tgos/tgos-newest-usb")
JOB, STOPPED = 2, 2                     # Notices.Notifications.JobType and .JobStateStopped here
KDE = {"configurable": True, "desktopEntry": "org.kde.kded6"}


def ways(notes):
    """The rules of the page itself, without the types that node doesn't know."""
    parts = [re.search(rf"(?m)^    function {name}\(.*(?:\}}|\{{\n(?s:.*?)^    \}})$", WAYS)[0] for name in ("to", "program", "result", "shown")]
    parts += [re.search(rf"(?ms)^    readonly property var {name}: (.*?[)\]])$", WAYS)[0].replace("readonly property var", "var").replace(f"{name}:", f"{name} =", 1) for name in ("places", "windowless")]
    code = re.sub(r"(\w+): (?:var|string)\b", r"\1", re.sub(r"\): \w+ \{", ") {", "\n".join(parts)))
    script = f"const Notices = {{ Notifications: {{ JobType: {JOB}, JobStateStopped: {STOPPED} }} }};\n{code}\nconsole.log(JSON.stringify({json.dumps(notes)}.map(to)))"
    r = subprocess.run(["node", "-e", script], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def kde(part, kind="", icon="", **more):
    return {**KDE, "notifyRcName": part, "iconName": icon, "hints": {"x-kde-appname": part, "x-kde-eventId": kind}, **more}


def own(place, **more):
    return {"desktopEntry": "org.tgos.Warnings", "configurable": True, "hints": {"x-tgos-opens": place}, **more}


def job(state=STOPPED, error=0, **details):
    return {"type": JOB, "desktopEntry": "org.kde.dolphin", "jobState": state, "jobError": error, "jobDetails": {"totalFiles": 1, "descriptionUrl": "file:///a/b.zip", "destUrl": "file:///a/b.zip", "effectiveDestUrl": "file:///a/b.zip", **details}}


CASES = [
    # its own action wins over everything
    ({**own("disks"), "hasDefaultAction": True}, "default"),
    (kde("plasma_workspace", "deviceAdded", "drive-removable-media-usb"), "usb"), (kde("plasma_workspace", "deviceRemoved"), ""), (kde("plasma_workspace", "deviceAdded", "video-display-add"), "settings kcm_kscreen"),
    (kde("networkmanagement", "ConnectionActivated"), "settings kcm_networkmanagement"), (kde("networkmanagement", "CaptivePortal", actionNames=["1"]), "press 1"), (kde("networkmanagement", "CaptivePortal"), "settings kcm_networkmanagement"),
    (kde("powerdevil", "lowbattery"), "settings kcm_powerdevilprofilesconfig"), (kde("powerdevil", "lowperipheralbattery"), "about kcm_energyinfo"), (kde("spectacle", "newScreenshotSaved", desktopEntry="org.kde.spectacle"), ""),
    (kde("some_new_part", "event"), ""), ({**KDE, "desktopEntry": "org.kde.spectacle"}, ""),
    ({"desktopEntry": "steam", "configurable": True}, "program steam"), ({"desktopEntry": "nobody.knows", "configurable": False}, ""), ({"applicationName": "uupd"}, "page updates"), ({"applicationName": "Some program"}, ""),
    # one button of these only opens a page. Without that button nothing is pressed
    ({"applicationName": "TGOS", "actionNames": ["opt1", "opt2"]}, "press opt2"), ({"applicationName": "TGOS", "actionNames": ["opt1"]}, ""), ({"applicationName": "Announcements", "actionNames": ["dismiss", "see_more"]}, "press see_more"),
    (own("problems"), "page problems"), (own("disks"), "program org.gnome.DiskUtility"), (own("usb"), "about kcm_usb"),
    # what a program can write into the hint is a name of the list and nothing else
    (own("page updates"), "program org.tgos.Warnings"), (own("program org.kde.konsole"), "program org.tgos.Warnings"), (own("__proto__"), "program org.tgos.Warnings"), (own(7), "program org.tgos.Warnings"), (own(["disks", 1]), "program org.tgos.Warnings"),
    ({"applicationName": "constructor"}, ""), ({"applicationName": "x-tgos-opens/disks"}, "program org.gnome.DiskUtility"), ({}, ""), ({"hints": None}, ""),
    # a picture opens, and any other file is shown in its folder and never started
    ({"urls": ["file:///home/a%20b.PNG"], "desktopEntry": "org.kde.spectacle"}, "file file:///home/a%20b.PNG"), ({"urls": ["file:///a/setup.exe"]}, "item file:///a/setup.exe"), ({"urls": ["file:///a/x.desktop"]}, "item file:///a/x.desktop"),
    ({"urls": ["file:///a/picture.png.sh"]}, "item file:///a/picture.png.sh"),
    # an address that looks like a picture could start a program with it
    ({"urls": ["steam://uninstall/480#.png"], "desktopEntry": "steam", "configurable": True}, "program steam"), ({"urls": ["file:///a/evil.desktop#.png"]}, ""), ({"urls": ["file:///a/evil.sh?.png"]}, ""), ({"urls": ["https://a/b.png"]}, ""),
    (job(totalFiles=0, destUrl="steam://uninstall/481", effectiveDestUrl="steam://uninstall/481"), "program org.kde.dolphin"), (job(state=0, destUrl="https://a/b"), "program org.kde.dolphin"), (job(totalFiles=2, destUrl="smb://pc/a", effectiveDestUrl="smb://pc/a"), "folder smb://pc/a"),
    ({"desktopEntry": "waydroid-container-restart", "configurable": True}, ""),
    (job(), "item file:///a/b.zip"), (job(totalFiles=3, destUrl="file:///a", effectiveDestUrl="file:///a"), "folder file:///a"), (job(state=0), "item file:///a/b.zip"), (job(state=0, totalFiles=3, destUrl="file:///a"), "folder file:///a"),
    (job(error=150), "program org.kde.dolphin"), (job(destUrl="", effectiveDestUrl=""), "program org.kde.dolphin"), (job(destUrl="trash:/", effectiveDestUrl=""), "folder trash:/"), ({"type": JOB, "desktopEntry": "org.kde.dolphin"}, "program org.kde.dolphin"),
]


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_a_press_leads_to_what_the_notice_is_about():
    got = ways([note for note, _ in CASES])
    assert [(note, way) for (note, wanted), way in zip(CASES, got) if way != wanted] == []


def test_a_press_only_opens_something():
    """No command, no button that decides, no file that is started, and nothing out of a notice reaches a command line."""
    assert re.findall(r"runner\.connectSource\((.*)\);", WAYS) == ['"tgos-dashboard --page " + what', '"/usr/libexec/tgos/tgos-newest-usb"']
    pages = set(re.findall(r'"page (.*?)"', WAYS))
    simple = re.search(r"(?m)^SIMPLE_PAGES = \((.*?)\)", (REPO / "src/tgos/dashboard/__main__.py").read_text())[1]
    assert pages == set(re.findall(r'"(\w+)"', simple)) == {"overview", "games", "updates", "problems"}
    assert set(re.findall(r'"press (\S+?)"', WAYS)) == {"1", "see_more", "opt2"}
    assert WAYS.count("connectSource(") - WAYS.count("disconnectSource(") == 2 and not re.search(r"invokeAction|openUrlExternally\((?!what)", WAYS)
    assert "opt2" in WAYS and "opt1" not in WAYS


def test_a_notice_that_asks_something_stays_and_gets_no_answer():
    assert "property bool goesOn: answers.length > 0 || note.hasReplyAction === true || job && !ended" in CARD
    assert "if (!go() && !goesOn && !note.resident) { Store.list.close(at) }" in LIST
    assert re.search(r"if \(card\.goesOn\) \{\s*if \(putAway \|\| !job && stays > 0 && !model\.transient\) \{ leave\(\) \}.*\s*\} else if \(model\.resident\)", POPUP)


def test_a_notice_stays_when_nothing_could_be_opened():
    """A second look found it: a program that isn't installed, or one that Plasma doesn't find by its name, took the notice with it."""
    assert "return !Ways.go(way);" in CARD and 'case "program": return start(what);' in WAYS and "return best !== undefined;" in WAYS
    assert 'function open(): void { if (card.way === "" ? raise() : !card.go()) { opened() } }' in POPUP


def test_a_folder_goes_to_files_and_is_never_opened_by_its_kind():
    """What a program calls a folder can be a file, or an address that starts something: a second look started a program with one."""
    assert re.findall(r'.*openUrlExternally.*', WAYS) == ['        case "file": return Qt.openUrlExternally(what);']
    assert "if (place.model.hasDefaultAction) { place.open() } else if (place.raise()) { place.opened() }" in POPUP, "a file that is held over a notice waits for the window to drop it on"


def test_the_window_of_a_program_is_found_by_its_name():
    """Plasma's list of windows names a program without ".desktop". KDE's own notices compare with it, so no press ever raised a window."""
    for text in WAYS, POPUP:
        assert "AppId) ===" in text and not re.search(r'AppId\) === [\w.]+ \+ "\.desktop"', text)


def test_an_urgent_notice_that_can_wait_steps_aside_for_a_game():
    """It costs frames and covers the game. The window manager gives a window its place only when it comes: so it has to leave and come again."""
    assert 'property bool patient: critical && model.hints?.["x-tgos-steps-aside"] === true' in POPUP and "readonly property bool there: visible && !listed && !stepping.running" in POPUP
    assert "isCritical: !place.aside && (" in POPUP and "running: place.patient && place.there && !place.seen" in POPUP and "enabled: place.patient && place.seen && !place.aside" in POPUP
    helpers = REPO / "image/files/usr/libexec/tgos"
    waits = {f.name for f in helpers.iterdir() if f.is_file() and b"--hint=boolean:x-tgos-steps-aside:true" in f.read_bytes()}
    assert waits == {"tgos-twin-disk", "tgos-keyboard-notice"}, "one that tells of files in danger stays above everything"


def test_every_urgent_or_lasting_notice_of_tgos_says_where_a_press_leads():
    """The programs that send them have ended by then, and Plasma takes an action away with the program that offered it."""
    named = set(re.findall(r'"x-tgos-opens/(\w+)"', WAYS))
    for file in ("image/files/usr/libexec/tgos/tgos-twin-disk", "image/files/usr/libexec/tgos/tgos-keyboard-notice", "image/files/usr/libexec/tgos/tgos-disk-health", "image/files/usr/libexec/tgos/tgos-card-check", "packaging/look/files/usr/libexec/tgos/welcome"):
        text = (REPO / file).read_text()
        for call in re.findall(r"--urgency=(?:critical|normal|\{urgency\}).*", text):
            assert "x-tgos-opens:" in call or "{OPENS}" in call, (file, call[:90])
        assert set(re.findall(r"x-tgos-opens:(\w+)", text)) | set(re.findall(r"(?:\{OPENS\}|\bopens=)(\w+)", text)) <= named
    assert '"x-tgos-opens": GLib.Variant("s", notice.page)' in (notices := (REPO / "src/tgos/dashboard/notice.py").read_text())
    assert set(re.findall(r'\bpage(?:: str)? ?= ?"(\w+)"', notices)) <= named


def test_a_drive_that_is_pressed_too_early_opens_when_it_is_ready():
    over, press = DRIVE[DRIVE.index("const again"):], DRIVE[DRIVE.index("function open(): void"):]
    assert re.match(r"const again = wished && !failed;\s*opening = asked = wished = false;\s*if \(again\) \{ open\(\) \}", over)
    assert "wished = !asked && [Kde.StateInfo.Mounting, Kde.StateInfo.Checking].includes(stage);" in press


# --- what was plugged in last ----------------------------------------------------------------------------------------------------------------------------------

def plug(root, name, when, number, parts, device_class="00", extra=()):
    """One USB device as the kernel and udev show it: PARTS are (class, subclass, protocol)."""
    device = root / "sys/bus/usb/devices" / name
    device.mkdir(parents=True)
    (device / "bDeviceClass").write_text(device_class + "\n")
    (device / "dev").write_text(f"189:{number}\n")
    data = root / "run/udev/data"
    data.mkdir(parents=True, exist_ok=True)
    (data / f"c189:{number}").write_text(f"I:{when}\nE:ID_BUS=usb\n")
    for i, (a, b, c) in enumerate(parts):
        part = device / f"{name}:1.{i}"
        part.mkdir()
        for file, value in ("bInterfaceClass", a), ("bInterfaceSubClass", b), ("bInterfaceProtocol", c):
            (part / file).write_text(value + "\n")
    for path in extra:
        (device / path).mkdir(parents=True)


@pytest.mark.parametrize("parts, extra, wanted", [
    ([("08", "06", "50")], ["1-1:1.0/host6/target6:0:0/6:0:0:0/block/sdz/sdz1"], "files"), ([("08", "06", "50")], [], "files"), ([("06", "01", "01")], [], "files"),
    ([("ff", "5d", "01")], ["1-1:1.0/input/input9/js0"], "controller"), ([("01", "01", "00"), ("03", "00", "00")], [], "sound"), ([("02", "06", "00")], ["1-1:1.0/net/eth1"], "network"), ([("07", "01", "02")], [], "printer"),
    ([("e0", "01", "01")], [], "bluetooth"), ([("03", "01", "01")], [], "keyboard"), ([("03", "01", "02"), ("03", "01", "01")], [], "mouse"), ([("0e", "01", "00")], [], "other"), ([], [], "other")])
def test_the_newest_device_is_named(parts, extra, wanted, tmp_path, capsys):
    plug(tmp_path, "usb1", 90, 0, [("09", "00", "00")], "09")
    plug(tmp_path, "1-2", 100, 5, [("03", "01", "01")])
    plug(tmp_path, "1-1", 2000, 7, parts, extra=extra)
    plug(tmp_path, "1-3", 9000, 8, [("09", "00", "00")], "09")                       # the hub of a dock comes with its devices
    usb.main(tmp_path, tmp_path / "no-such-program")
    assert capsys.readouterr().out == wanted + "\n"


@pytest.mark.parametrize("code, said", [(0, ""), (1, "files\n")])
def test_a_drive_is_opened_by_the_program_for_drives(code, said, tmp_path, capsys):
    plug(tmp_path, "1-1", 5, 7, [("08", "06", "50")], extra=["1-1:1.0/host6/target6:0:0/6:0:0:0/block/sdz/sdz1"])
    drives = tmp_path / "tgos-drives"
    drives.write_text(f'#!/bin/sh\necho "$@" > {tmp_path}/asked\necho "words for nobody"\nexit {code}\n')
    drives.chmod(0o755)
    usb.main(tmp_path, drives)
    assert (tmp_path / "asked").read_text() == "open /dev/sdz\n" and capsys.readouterr().out == said


def test_nothing_plugged_in_or_pulled_out_again_is_no_fault(tmp_path, capsys):
    usb.main(tmp_path)
    plug(tmp_path, "1-1", 5, 7, [("08", "06", "50")])
    (tmp_path / "sys/bus/usb/devices/1-1/dev").unlink()
    usb.main(tmp_path)
    assert capsys.readouterr().out == "other\nfiles\n"
    assert (FILES / "usr/libexec/tgos/tgos-newest-usb").stat().st_mode & 0o111


# --- the base ----------------------------------------------------------------------------------------------------------------------------------------------------

def test_the_build_stops_when_a_page_or_a_program_is_gone(tmp_path):
    page = tmp_path / check.MODULES / "org/tgos/notices/Ways.qml"
    page.parent.mkdir(parents=True)
    page.write_text(WAYS)
    told = check.nowhere(tmp_path)
    assert {"the page kcm_kscreen, which a press on a notice opens", "the page kcm_usb, which a press on a notice opens", "the program org.kde.filelight, which a press on a notice opens", "the notice plasma_workspace/deviceAdded", "the notice kwin"} <= set(told)
    assert not any("heroic" in line or "uupd" in line or "x-tgos" in line for line in told)
    entries, parts = tmp_path / "usr/share/applications", tmp_path / "usr/share/knotifications6"
    entries.mkdir(parents=True), parts.mkdir(parents=True)
    for line in told:
        name = line.split()[2].rstrip(",")
        if line.startswith("the program"):
            (entries / f"{name}.desktop").write_text("[Desktop Entry]\n")
        elif line.startswith("the page"):
            for kind in "kinfocenter", "systemsettings":
                file = tmp_path / f"usr/lib64/qt6/plugins/plasma/kcms/{kind}/{name}.so"
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text("")
        else:
            part, _, kind = name.partition("/")
            with open(parts / f"{part}.notifyrc", "a") as f:
                f.write(f"[Event/{kind}]\n")
    assert check.nowhere(tmp_path) == []
    (entries / "org.kde.klipper.desktop").write_text("[Desktop Entry]\nExec=klipper\n")
    assert check.nowhere(tmp_path) == ["org.kde.klipper without a window of its own: a press on its notice could open it now"]
