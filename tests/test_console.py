"""The console mode's settings (tgos.console.facts), its service's answers, its program's rules (tgos.console.app), what its files are made of, and how they are installed."""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from tgos.console import app, facts as F, service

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

    def __init__(self, wait=60.0):
        self.told = []
        self.picture = F.Picture(ask=lambda: self.text, tell=self.tell, wait=wait)
        self.text = KSCREEN
        self.changed = threading.Event()

    def tell(self, *what):
        self.told.append(what[0])
        if m := re.search(r"\.mode\.(\d+)$", what[0]):
            self.text = re.sub(r"\*!?", "", KSCREEN.split("Output: \x1b[0;0m2")[0])
            self.text = re.sub(rf"( {m[1]}:\S+)", r"\1*", self.text, count=1)
        self.changed.set()


def test_a_new_picture_goes_back_by_itself_unless_somebody_sees_it():
    tv = Tv(wait=0.2)
    assert tv.picture.change({"name": "HDMI-A-1", "mode": "4"})["mode"] == "4"
    tv.changed.clear()
    assert tv.changed.wait(5) and tv.told == ["output.HDMI-A-1.mode.4", "output.HDMI-A-1.mode.1"]
    tv = Tv(wait=0.2)
    tv.picture.change({"mode": "4"})
    tv.picture.keep()
    tv.changed.clear()
    assert not tv.changed.wait(0.6) and tv.told == ["output.HDMI-A-1.mode.4"]


def test_a_second_change_before_the_first_is_kept_goes_back_to_what_was_seen_last():
    tv = Tv()
    tv.picture.change({"mode": "4"})
    tv.picture.change({"mode": "3"})
    tv.picture.restore()
    tv.picture.restore()                                                     # there is nothing left to take back
    assert tv.told == ["output.HDMI-A-1.mode.4", "output.HDMI-A-1.mode.3", "output.HDMI-A-1.mode.1"]


def test_only_what_the_tv_has_can_be_chosen():
    tv = Tv()
    for value in ({"mode": "9"}, {"mode": "1; rm"}, {"hdr": "yes"}, {"what": 1}):
        with pytest.raises(F.Failed):
            tv.picture.change({"name": "HDMI-A-1"} | value)
    assert tv.told == []
    tv.picture.change({"hdr": False})
    tv.picture.change({"vrr": False})
    assert tv.told == ["output.HDMI-A-1.hdrAndWcg.disable", "output.HDMI-A-1.vrrpolicy.never"]
    tv.text = ""
    with pytest.raises(F.Failed):
        tv.picture.screen("HDMI-A-1")


# --- launchers, and opening after signing in -------------------------------------------------------------------------------------------------------------------------

def entry(folder, name):
    (folder / "applications").mkdir(parents=True, exist_ok=True)
    (folder / "applications" / name).write_text("[Desktop Entry]\n")


def test_the_launchers_that_are_here(tmp_path):
    assert F.launchers([tmp_path]) == []
    entry(tmp_path / "a", "net.lutris.Lutris.desktop")
    entry(tmp_path / "b", "steam.desktop")
    entry(tmp_path / "b", "com.heroicgameslauncher.hgl.desktop")
    found = F.launchers([tmp_path / "a", tmp_path / "b"])
    assert [(x["name"], x["open"]) for x in found] == [("Steam", "steam://open/bigpicture"), ("Heroic", ""), ("Lutris", "")]
    assert all(x["windows"] and [w.lower() for w in x["windows"]] == x["windows"] for x in found)       # Windows.qml compares them in small letters


def test_a_launcher_is_started_by_the_persons_systemd_and_never_by_us(tmp_path, monkeypatch):
    entry(tmp_path, "net.lutris.Lutris.desktop")
    monkeypatch.setattr(F, "data_folders", lambda: [tmp_path])
    ran = []
    monkeypatch.setattr(F, "run", lambda argv, seconds=10: ran.append(argv) or "")
    assert F.answer("launch", {"id": "lutris"}) == {}
    assert ran[0][:2] == ["systemd-run", "--user"] and ran[0][-3:] == ["kstart", "--application", "net.lutris.Lutris"] and "--scope" not in ran[0]
    for value in ({"id": "steam"}, {"id": "/bin/sh"}, {}):
        assert "error" in F.answer("launch", value)
    assert len(ran) == 1


def test_opening_after_signing_in(tmp_path):
    file = tmp_path / "autostart/org.tgos.Console.desktop"
    assert F.start({}, file) == {"on": False}
    assert F.start({"on": True}, file) == {"on": True}
    text = file.read_text()
    assert "\nExec=tgos-console\n" in text and "\nTryExec=tgos-console\n" in text and [p.name for p in file.parent.iterdir()] == [file.name]      # TryExec: a version without console mode opens nothing
    assert F.start({"on": "no"}, file) == {"on": True}                      # only a clear answer changes it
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


def test_the_screens_ask_only_what_the_service_answers():
    asked = {m for f in QML for m in re.findall(r"""\bask\("(\w+)\"""", f.read_text())} | {"keep", "back"}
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


def test_a_text_for_qt():
    s, kept = app.string("Hé 🎮")
    assert s.length == 5 and kept.raw[:s.length * 2].decode("utf-16-le") == "Hé 🎮"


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
    for program in ("kscreen-doctor", "kde-open", "xdg-open", "kstart"):
        (tmp_path / "usr/bin" / program).write_text("")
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
