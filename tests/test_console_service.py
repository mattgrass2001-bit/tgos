"""What console mode asks of the PC, word for word, and what its service and its program do when a part is missing. A part of a command that goes away would be noticed by nobody: the answer stays right."""
import json
import os
import signal
import subprocess
import threading
import time

import pytest

from consolebus import Bus
from test_console import KSCREEN
from test_dashboard_simple import pc
from test_pad import ABS, ready
from tgos.console import app, facts as F, service

ITS_OWN = ["systemd-run", "--user", "--quiet", "--collect"]                      # the person's own systemd: nothing that is started is a child of ours (INV-22)


@pytest.fixture
def ran(monkeypatch):
    """The commands that were run. Nothing is."""
    ran = []
    monkeypatch.setattr(F, "run", lambda argv, seconds=10: ran.append(argv) or "")
    return ran


# --- the commands -------------------------------------------------------------------------------------------------------------------------------------------------------

def test_the_page_security_waits_for_the_new_measurement(monkeypatch, ran):
    """Without --wait the command is back at once, and the page shows the old measurement as if it were new."""
    from tgos.dashboard import actions, model, sources
    now = time.time()

    def gather(**_):
        measured = any("--wait" in argv for argv in ran)
        return model.Inputs(status=pc(secure_boot=measured) | {"meta": {"generated_at": now - (5 if measured else 3600), "boot_id": "b"}}, status_source="helper", now=now, local_boot_id="b")
    monkeypatch.setattr(sources, "gather", gather)
    monkeypatch.setattr(actions, "unit_startable", lambda unit: True)
    assert F.security()["title"] == "This PC meets the security requirements"
    assert ran == [[*ITS_OWN, "--wait", "--", actions.PKEXEC, actions.TRIGGER, "status"]]


def test_a_launcher_gets_a_unit_that_lives_as_long_as_it_does(monkeypatch, tmp_path, ran):
    """ExitType=cgroup: kstart ends at once, and a launcher that stayed in its unit would be ended with it. --slice: where programs belong."""
    (tmp_path / "applications").mkdir()
    (tmp_path / "applications/steam.desktop").write_text("[Desktop Entry]\n")
    monkeypatch.setattr(F, "data_folders", lambda: [tmp_path])
    monkeypatch.setattr(F, "LISTED", {"steam:400": F.library.Game("steam:400", "Portal", "Steam", "steam://rungameid/400")})
    assert F.answer("launch", {"id": "steam"}) == F.answer("play", {"id": "steam:400"}) == {}
    start = [*ITS_OWN, "--property=ExitType=cgroup", "--slice=app.slice", "--", "kstart", "--application", "steam", "--url"]
    assert ran == [[*start, "steam://open/bigpicture"], [*start, "steam://rungameid/400"]]


def test_a_program_answers_in_english_in_every_language(monkeypatch):
    """What is looked for in the answer are English words and numbers with a period: "enabled", "Automatic", "59.94"."""
    monkeypatch.setenv("LC_ALL", "de_DE.UTF-8")
    assert F.run(["sh", "-c", "echo $LC_ALL"]) == "C.UTF-8\n"


# --- the answers --------------------------------------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("says, on", [("Always", True), ("Automatic", True), ("Never", False), ("incapable", None)])
def test_the_variable_refresh_rate_that_kscreen_doctor_names(says, on):
    assert F.screens(KSCREEN.replace("Vrr: Automatic", f"Vrr: {says}"))[0]["vrr"] is on


def test_a_list_that_could_not_be_read_is_named(monkeypatch, tmp_path):
    """Otherwise the TV says "No games yet", and nobody looks again."""
    monkeypatch.setattr(F.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(F, "LISTED", {})
    assert F.answer("games", {}) == {"games": [], "left_out": []}
    apps = tmp_path / ".local/share/Steam/steamapps"
    apps.mkdir(parents=True)
    (apps / "libraryfolders.vdf").write_text(f'"libraryfolders"\n{{\n "0"\n {{\n  "path" "{apps.parent}"\n }}\n}}\n')
    (apps / "appmanifest_400.acf").write_bytes(b"\0\xff{{{")
    assert F.answer("games", {}) == {"games": [], "left_out": ["steam"]}


@pytest.mark.parametrize("its", ["tgos-console.service", "app-org.tgos.Dashboard@7.service", "plasma-plasmashell.service", "dbus-broker.service"])
def test_forcing_a_game_to_quit_never_ends_a_part_of_tgos_or_of_the_desktop(monkeypatch, ran, its):
    p = subprocess.Popen(["sleep", "60"])
    monkeypatch.setattr(F, "unit", lambda pid: its)
    try:
        assert F.stop({"pids": [p.pid]}, patience=0.2) == {"ended": 0} and p.poll() is None and ran == []
    finally:
        p.kill()
        p.wait()


def test_console_mode_after_signing_in_is_for_kdes_desktop_only(tmp_path):
    """OnlyShowIn: in another desktop there is no list of windows, so console mode could not tell when a game has closed."""
    file = tmp_path / "autostart/org.tgos.Console.desktop"
    F.start({"on": True}, file)
    assert dict(line.split("=", 1) for line in file.read_text().splitlines()[1:]) == {
        "Type": "Application", "Name": "Console mode", "Exec": "tgos-console", "TryExec": "tgos-console", "Icon": "org.tgos.Console", "OnlyShowIn": "KDE;", "X-systemd-skip": "true"}
    file.write_text(file.read_text().replace("X-systemd-skip=true\n", ""))       # from a version that opened on top of the desktop
    assert F.start({}, file) == {"on": True} and "X-systemd-skip=true" in file.read_text()
    file.write_text("[Desktop Entry]\nHidden=true\n")                            # switched off in KDE's settings
    assert F.start({}, file) == {"on": False} and file.read_text() == "[Desktop Entry]\nHidden=true\n"


# --- the password after sleep and breaks: KDE's own settings -----------------------------------------------------------------------------------------------------------------

@pytest.fixture
def lock(monkeypatch, tmp_path):
    """KDE's two programs for settings on a dictionary, and KWin, which may not answer."""
    has, ran, deaf = {}, [], []

    def run(argv, seconds=10):
        ran.append(argv)
        if argv[0] == "busctl" and deaf:
            raise F.Failed("nobody has this name")
        key = argv[argv.index("--key") + 1] if "--key" in argv else ""
        if argv[0] == "kwriteconfig6":
            has[key] = argv[-1]
        return has.get(key, argv[-1]) + "\n"
    monkeypatch.setattr(F, "run", run)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_CONFIG_DIRS", f"{tmp_path}/kdedefaults:{tmp_path}/xdg")
    has["ran"], has["deaf"] = ran, deaf
    return has


def test_the_pc_asks_for_the_password_until_somebody_says_otherwise(lock):
    """Both of KDE's settings, and KWin is told, or it would go on as before until the next sign-in."""
    assert F.answer("password", {}) == {"on": True, "fixed": False} and all(argv[0] == "kreadconfig6" for argv in lock["ran"])
    for on in (False, True):
        lock["ran"].clear()
        assert F.answer("password", {"on": on}) == {"on": on, "fixed": False}
        assert [argv for argv in lock["ran"] if argv[0] != "kreadconfig6"] == [
            *(["kwriteconfig6", "--file", "kscreenlockerrc", "--group", "Daemon", "--key", key, "--type", "bool", str(on).lower()] for key in ("Autolock", "LockOnResume")),
            ["busctl", "--user", "--auto-start=no", "--timeout=5", "call", "org.freedesktop.ScreenSaver", "/ScreenSaver", "org.kde.screensaver", "configure"]]


@pytest.mark.parametrize("idle, sleep, on", [("true", "false", True), ("false", "true", True), ("false", "false", False), ("0", "Off", False), ("yes", "0", True)])
def test_one_of_the_two_is_enough_to_read_as_on(lock, idle, sleep, on):
    """Whoever turns it on then has both."""
    lock.update(Autolock=idle, LockOnResume=sleep)
    assert F.answer("password", {})["on"] is on


def test_a_change_that_kwin_does_not_hear_is_taken_back(lock):
    """The switch would say that nobody is asked, and KWin would ask; or worse, the other way around."""
    lock.update(Autolock="false", LockOnResume="true")
    lock["deaf"].append(True)
    for on in (True, False):
        assert "nobody has this name" in F.answer("password", {"on": on})["error"] and (lock["Autolock"], lock["LockOnResume"]) == ("false", "true")


@pytest.mark.parametrize("text, is_", [("[Daemon]\nAutolock[$i]=true\n", True), ("[Daemon][$i]\nTimeout=5\n", True), ("[$i]\n[Greeter]\nTheme=x\n", True), ("[Daemon]\nLockOnResume[$ei]=true\n", True), ("[Daemon]\nTimeout[$i]=5\nAutolock=true\n", False),
                                       ("[Greeter][$i]\nAutolock[$i]=true\n", False), ("[Greeter]\nTheme=x\n[Daemon]\nAutolock=true\n", False), (None, False)])
def test_a_setting_that_is_locked_is_not_offered(lock, tmp_path, text, is_):
    """[$i]: KDE's way to say that nobody may change something."""
    if text is not None:
        (tmp_path / "xdg").mkdir()
        (tmp_path / "xdg/kscreenlockerrc").write_text(text)
    assert F.answer("password", {})["fixed"] is is_


# --- the service --------------------------------------------------------------------------------------------------------------------------------------------------------

class Ended(BaseException):
    pass


@pytest.fixture
def serving(monkeypatch):
    """service.main() on a made-up bus (consolebus.py). Call it with what happens: it runs until the service has ended."""
    def end(code):
        raise Ended(code)
    monkeypatch.setattr(service.os, "_exit", end)
    monkeypatch.setattr(service.pad, "serve", lambda bus, known, used: None)
    monkeypatch.setattr(F, "PICTURE", F.Picture(ask=lambda: "", tell=None))

    def main(plan):
        bus = Bus(monkeypatch)
        plan(bus)
        with pytest.raises(Ended, match="0"):
            service.main()
        return bus
    return main


def test_two_questions_that_take_long_do_not_hold_up_a_third(serving, monkeypatch):
    held, got = threading.Event(), []
    monkeypatch.setitem(F.ANSWERS, "slow", lambda v: held.wait(20) and {})
    monkeypatch.setitem(F.ANSWERS, "quick", lambda v: {"here": True})

    def plan(bus):
        for seconds, what in ((1, "slow"), (2, "slow"), (3, "quick")):
            bus.at(seconds, lambda what=what: got.append(bus.call(":1.7", service.PATH, "Ask", what, "{}")))
        bus.at(25, lambda: got.append([json.loads(said) for answer in got[2] for said in answer]))
        bus.at(26, bus.leaves, ":1.7")
    serving(plan)
    held.set()
    assert got[3] == [{"here": True}] and got[:2] == [[], []]


def test_when_the_service_ends_it_lets_go_of_the_controllers(serving, monkeypatch):
    """It ends without Python's own way out, so nothing else would close them in their proper way."""
    done = []
    monkeypatch.setattr(service.pad, "serve", lambda bus, known, used: lambda: done.append("closed"))
    serving(lambda bus: bus.at(1, bus.leaves, ":1.7") or bus.at(0.5, bus.call, ":1.7", service.PATH, "Ask", "quick", "{}"))
    assert done == ["closed"]


def test_without_controllers_the_service_still_answers(serving, monkeypatch, capsys):
    """There is still a keyboard, and the games and the settings are asked for here too."""
    def broken(bus, known, used):
        raise OSError("no such helper")
    got = []
    monkeypatch.setattr(service.pad, "serve", broken)
    monkeypatch.setitem(F.ANSWERS, "quick", lambda v: {"here": True})

    def plan(bus):
        bus.at(1, lambda: got.append(bus.call(":1.7", service.PATH, "Ask", "quick", "{}")))
        bus.at(20, bus.leaves, ":1.7")
    serving(plan)
    assert got == [[('{"here": true}',)]] and "no controllers: OSError: no such helper" in capsys.readouterr().err


def test_a_stick_that_is_pushed_when_our_screens_come_to_the_front_does_not_move_them():
    """The player still steers when the center button brings the menu: the choice would run away at once."""
    room = ready(mode="center")
    room.read_axes = lambda fd, ioctl: {0: [-32768, 32767, 32000, 1], 1: [-32768, 32767, 0, 1]}
    room.pads.listen("all")
    room.send(0, (ABS, 0, 31000))
    room.now = 9
    room.pads.held()
    assert [said for said in room.said if said[0] == "go"] == []
    room.send(0, (ABS, 0, 0), (ABS, 0, 32000))
    assert [said for said in room.said if said[0] == "go"] == [("go", 1, 0)]


# --- the program --------------------------------------------------------------------------------------------------------------------------------------------------------

@pytest.fixture
def qt(monkeypatch, tmp_path):
    """app.show() with a Qt that is made up. Call it with how many windows came up, and with what the ring said if there is one: it gives the code that the program ended with, and what was called."""
    def end(code):
        raise Ended(code)
    called, before = [], signal.getsignal(signal.SIGINT)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_CONFIG_DIRS", str(tmp_path / "none"))
    monkeypatch.setattr(app.os, "_exit", end)
    monkeypatch.setattr(app, "beware", lambda: None)

    def show(windows, ring=None):
        if ring is not None:
            (tmp_path / "dial.frag.qsb").write_text("")          # the image has it; a checkout that is tried as it is doesn't, and does without the ring
            said = [ring]

        def function(name):
            def call(*given):
                called.append(name)
                if name == "shown":
                    given[0]._obj.length = windows if ring is None else 1 if "load" not in called else 1 + windows
                return said.pop() if name == "exec" and ring is not None and said else 7
            return call
        monkeypatch.setattr(app, "functions", lambda: {name: function(name) for name in ("desktop file", "application", "engine", "load", "shown", "exec")})
        with pytest.raises(Ended) as ended:
            app.show(tmp_path / "Main.qml", [])
        return ended.value.args[0], called
    yield show
    signal.signal(signal.SIGINT, before)


def test_screens_that_do_not_open_end_the_program(qt, capsys):
    """Without a window nobody could close it, and it would keep the lock: console mode would not open again until somebody signs out."""
    code, called = qt(0)
    assert code == 1 and "exec" not in called and "can't be shown" in capsys.readouterr().err


def test_the_program_ends_with_qts_answer_and_at_ctrl_c(qt):
    code, called = qt(1)
    assert code == 7 and called[-1] == "exec" and signal.getsignal(signal.SIGINT) is signal.SIG_DFL       # Python's own answer to Ctrl+C would wait until Qt is done


def test_the_ring_is_there_before_the_screens_and_not_without_animations(qt, tmp_path):
    code, called = qt(1, app.MOVES)
    assert code == 7 and called[2:] == ["engine", "shown", "exec", "load", "shown", "exec"]
    (tmp_path / "config").mkdir()
    (tmp_path / "config/kdeglobals").write_text("[KDE]\nAnimationDurationFactor=0\n")
    called.clear()
    code, called = qt(1)
    assert code == 7 and called[2:] == ["engine", "shown", "exec"]


@pytest.mark.parametrize("windows, ring, ends, says", [(0, app.MOVES, 1, "can't be shown"), (1, 0, 0, ""), (1, 15, 15, "")], ids=["the screens don't open", "it is closed at once", "somebody ends it"])
def test_a_ring_with_nothing_behind_it_ends_the_program(qt, capsys, windows, ring, ends, says):
    code, called = qt(windows, ring)
    assert code == ends and called.count("exec") == 1 and says in capsys.readouterr().err


def test_no_program_that_console_mode_starts_keeps_its_lock(tmp_path):
    fd = app.only_one(str(tmp_path))
    try:
        assert not os.get_inheritable(fd)
    finally:
        os.close(fd)
