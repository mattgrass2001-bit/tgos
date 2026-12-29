"""Console mode in the desktop's place (tgos.console.shell): one of the two is always there, whatever goes wrong. What systemd, KWin and Plasma make of it: evidence/console-mode, E-1140."""
import json
import os
import re
import socket
import subprocess
from pathlib import Path

import pytest

from tgos.console import app, shell, tray

ENDS = {"SERVICE_RESULT": "success", "EXIT_STATUS": "0"}
CONSOLE = Path(__file__).resolve().parents[1] / "packaging/console"


class Pc:
    """The person's systemd and session bus. `desktop`: what becomes of the desktop when it is started: "works", "fails", or "crashes" before its bar is there."""

    def __init__(self, monkeypatch, tmp_path, **states):
        self.units = {shell.UNIT: "active", shell.DESKTOP: "active", shell.SESSION: "active"} | states
        self.desktop, self.stops, self.ran, self.time, self.looks, self.splash = "works", True, [], 0.0, 0, True
        monkeypatch.setattr(shell, "run", self.run)
        monkeypatch.setattr(shell, "busy", lambda: False)
        monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
        monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))

    def wait(self, seconds):
        self.time += seconds

    def run(self, argv, seconds=10, keeps=()):
        self.ran.append(argv)
        if argv[0] == "systemctl":
            what, unit = argv[2], argv[-1]
            if what == "show":
                if unit == shell.DESKTOP and self.desktop == "crashes" and self.units[unit] == "active":
                    self.looks += 1
                    if self.looks > 3:
                        self.units[unit] = "failed"
                return 0, self.units.get(unit, "inactive")
            if what == "stop":
                if not self.stops:
                    return 1, "it doesn't stop"
                self.units[unit] = "inactive"
            if what == "start":
                self.units[unit] = "failed" if self.desktop == "fails" else "active"
                return (1, "Job failed") if self.desktop == "fails" else (0, "")
        if "setStage" in argv:
            return (0, "") if self.splash else (1, "nobody has this name")
        if "GetNameOwner" in argv:
            if self.units[shell.DESKTOP] != "active":
                return 1, "no such name"
            return 0, 's ":1.7"' if argv[-1] != shell.NOTICES or self.desktop == "works" else 's ":1.9"'
        return 0, ""

    def did(self, *words):
        return [argv for argv in self.ran if all(w in argv for w in words)]


@pytest.fixture
def pc(monkeypatch, tmp_path):
    return Pc(monkeypatch, tmp_path)


def test_the_desktop_ends_only_when_console_mode_runs_in_its_unit(pc):
    """Without the unit nobody would bring the desktop back."""
    pc.units[shell.UNIT] = "inactive"
    assert shell.take() == {"alone": False} and not pc.did("stop")
    pc.units[shell.UNIT] = "activating"
    shell.first().touch()
    shell.failed().parent.mkdir(parents=True)
    shell.failed().touch()
    assert shell.take() == {"alone": True} and pc.units[shell.DESKTOP] == "inactive"
    assert not shell.first().exists() and not shell.failed().exists()           # it has opened: a crash of long ago no longer counts


@pytest.mark.parametrize("there", [True, False])
def test_the_picture_of_the_sign_in_does_not_lie_over_console_mode(pc, there):
    """It goes by itself when it is told. One that isn't there yet hears nothing and would come later, for half a minute."""
    pc.splash, pc.units[shell.DESKTOP] = there, "inactive"
    assert shell.take() == {"alone": True} and bool(pc.did("stop", shell.SPLASH)) is not there


def test_a_crash_in_the_moment_in_which_the_desktop_ends(pc, tmp_path):
    """The service that ends the desktop may end itself in the middle of it. What it has started still has the lock, so the desktop isn't brought back before it has ended."""
    fd = shell.turn(1)
    try:
        pc.units[shell.DESKTOP] = "inactive"
        assert shell.after({"SERVICE_RESULT": "signal"} | dict(os.environ), lambda: pc.time, pc.wait) == 0 and pc.time >= 30           # waits, and not forever
    finally:
        os.close(fd)
    before = pc.time
    assert shell.after(ENDS | dict(os.environ), lambda: pc.time, pc.wait) == 0 and pc.time == before
    pc.units[shell.UNIT] = "deactivating"
    assert shell.take() == {"alone": False} and pc.units[shell.DESKTOP] == "active"


def test_a_desktop_that_copies_something_or_does_not_stop_is_left(pc, monkeypatch):
    monkeypatch.setattr(shell, "busy", lambda: True)
    assert shell.take() == {"alone": False, "busy": True} and not pc.did("stop")
    monkeypatch.setattr(shell, "busy", lambda: False)
    pc.stops = False
    assert shell.take() == {"error": "it doesn't stop"}


@pytest.mark.parametrize("file, mode, is_", [("home/a.iso", "wb", True), ("home/a.iso", "rb", False), ("home/.config/plasmarc", "wb", False)])
def test_what_is_being_copied(tmp_path, monkeypatch, file, mode, is_):
    """Plasma's shell copies what somebody drops on the desktop by itself, and it would end in the middle of a file."""
    pid, target = tmp_path / "proc/812", Path("/home/player") / Path(file).relative_to("home")
    (pid / "fd").mkdir(parents=True)
    (pid / "fdinfo").mkdir()
    (pid / "fd/7").symlink_to(target)
    (pid / "fdinfo/7").write_text(f"pos:\t0\nflags:\t0{'100001' if mode == 'wb' else '100000'}\nmnt_id:\t30\n")
    assert shell.writes(812, tmp_path / "proc") is is_ and shell.writes(813, tmp_path / "proc") is False


def test_a_helper_of_the_shell_copies_too(monkeypatch, tmp_path):
    (tmp_path / "app.slice/desk.service").mkdir(parents=True)
    (tmp_path / "app.slice/desk.service/cgroup.procs").write_text("812\n900\n")
    looks = iter([False, False, False, True])                   # the helper, at the second look
    monkeypatch.setattr(shell, "run", lambda argv, seconds=10, keeps=(): (0, "/app.slice/desk.service"))
    monkeypatch.setattr(shell, "writes", lambda pid: next(looks))
    assert shell.busy(wait=lambda s: None, groups=tmp_path) is True
    monkeypatch.setattr(shell, "run", lambda argv, seconds=10, keeps=(): (0, ""))
    assert shell.busy(wait=lambda s: None, groups=tmp_path) is False


def test_the_desktop_comes_back_however_often(pc):
    pc.units[shell.DESKTOP] = "inactive"
    assert shell.give(lambda: pc.time, pc.wait) == {"desktop": True}
    verbs = [argv[2] for argv in pc.ran if argv[0] == "systemctl" and argv[2] != "show"]
    assert verbs == ["reset-failed", "start"]                   # systemd refuses the fourth start in a minute otherwise


@pytest.mark.parametrize("how", ["fails", "crashes"])
def test_a_desktop_that_does_not_come_is_not_there(pc, how):
    """It must not come up later either, over console mode, which has said that it isn't there."""
    pc.units[shell.DESKTOP], pc.desktop = "inactive", how
    assert shell.give(lambda: pc.time, pc.wait) == {"desktop": False}
    assert pc.units[shell.DESKTOP] == "inactive" and pc.time < 10


@pytest.mark.parametrize("env, says", [(ENDS, False), ({"SERVICE_RESULT": "signal", "EXIT_STATUS": "SEGV"}, True), ({"SERVICE_RESULT": "watchdog", "EXIT_STATUS": "KILL"}, True)])
def test_the_desktop_is_there_however_console_mode_ends(pc, env, says, tmp_path):
    pc.units[shell.DESKTOP] = "inactive"
    assert shell.after(env | dict(os.environ), lambda: pc.time, pc.wait) == 0
    assert pc.units[shell.DESKTOP] == "active" and shell.failed().exists() is says
    [notice] = pc.did("systemd-run") or [None]
    assert bool(notice) is says and (not says or "Console mode closed by itself" in notice)          # not a child: the unit would not end before the notice is gone


def test_no_desktop_when_the_session_ends(pc):
    pc.units[shell.DESKTOP] = "inactive"

    def ends(seconds):
        pc.time += seconds
        if pc.time > 3:
            pc.units[shell.SESSION] = "deactivating"
    env = dict(os.environ) | {"SERVICE_RESULT": "success", "EXIT_STATUS": str(shell.SESSION_ENDS)}
    assert shell.after(env, lambda: pc.time, ends) == 0 and not pc.did("start")
    pc.units[shell.SESSION], pc.time = "active", 0.0
    assert shell.after(env, lambda: pc.time, pc.wait) == 0 and pc.units[shell.DESKTOP] == "active" and pc.time >= 20           # somebody has called it off


@pytest.mark.parametrize("status, code", [("0", 1), (str(shell.SESSION_ENDS), 0), ("TERM", 0)])
def test_somebody_who_goes_to_the_desktop_right_after_signing_in_gets_it(pc, status, code):
    """The session isn't complete for a moment then, as when it ends. The unit fails, and its OnFailure= starts the desktop, unless the session does end."""
    pc.units[shell.DESKTOP], pc.units[shell.SESSION] = "inactive", "inactive"
    assert shell.after(dict(os.environ) | {"SERVICE_RESULT": "success", "EXIT_STATUS": status}, lambda: pc.time, pc.wait) == code and not pc.did("start")


def test_with_neither_of_the_two_there_is_a_way_to_sign_out(pc):
    pc.units[shell.DESKTOP], pc.desktop = "inactive", "fails"
    assert shell.after({"SERVICE_RESULT": "signal"} | dict(os.environ), lambda: pc.time, pc.wait) == 1
    assert pc.did("org.kde.LogoutPrompt", "promptAll") and not pc.did("systemd-run")


# --- the units ------------------------------------------------------------------------------------------------------------------------------------------------------------

def unit(name):
    found = {}
    for line in (CONSOLE / name).read_text().splitlines():
        if "=" in line and not line.startswith("#"):
            key, _, value = line.partition("=")
            found.setdefault(key, []).append(value)
    return found


def test_systemd_brings_the_desktop_back_without_any_code_of_ours():
    mode, first, desktop = unit("tgos-console-mode.service"), unit("tgos-console-first.service"), unit("first.conf")
    assert mode["OnFailure"] == first["OnFailure"] == [shell.DESKTOP]
    assert mode["ExecStopPost"] == ["-/usr/bin/rm -f %t/tgos-console-first", "@LIBEXECDIR@/tgos/tgos-console-shell after"] and first["ExecStopPost"] == ["/usr/bin/rm -f %t/tgos-console-first"]
    assert first["ConditionPathExists"] == ["%t/tgos-console-first"] and desktop["ConditionPathExists"] == ["!%t/tgos-console-first"] and shell.first({"XDG_RUNTIME_DIR": "/run"}).name == "tgos-console-first"
    assert first["ExecStart"] == ["/usr/bin/systemctl --user start " + shell.UNIT] and int(first["TimeoutStartSec"][0]) > int(mode["TimeoutStartSec"][0])
    assert mode["Type"] == ["notify"] and int(mode["WatchdogSec"][0]) * 1000 > 3 * app.BEATS and mode["SuccessExitStatus"] == [str(shell.SESSION_ENDS)] and mode["StartLimitIntervalSec"] == ["0"]
    assert re.search(r"bye\(shell \? 3 : 0\)", (CONSOLE / "qml/Main.qml").read_text())


@pytest.mark.parametrize("entry, crashed, starts", [("Exec=tgos-console", False, True), ("Exec=tgos-console\nHidden=true", False, False), ("Exec=tgos-console", True, False), (None, False, False)])
def test_whether_a_sign_in_leads_to_console_mode(tmp_path, entry, crashed, starts):
    """After console mode has ended by itself the next sign-in leads to the desktop, once: from there it can be switched off."""
    env = {"HOME": str(tmp_path), "XDG_RUNTIME_DIR": str(tmp_path / "run"), "PATH": os.environ["PATH"]}
    (tmp_path / "run").mkdir()
    (tmp_path / ".config/autostart").mkdir(parents=True)
    if entry:
        (tmp_path / ".config/autostart/org.tgos.Console.desktop").write_text(f"[Desktop Entry]\n{entry}\n")
    if crashed:
        shell.failed({"XDG_STATE_HOME": str(tmp_path / ".local/state")}).parent.mkdir(parents=True)
        shell.failed({"XDG_STATE_HOME": str(tmp_path / ".local/state")}).touch()

    def sign_in():
        p = subprocess.run(["sh", "-euc", f". {CONSOLE}/sign-in.sh; set | grep ^tgos_ || true"], env=env, capture_output=True, text=True)
        assert (p.returncode, p.stdout, p.stderr) == (0, "", "")
        return shell.first(env).exists()
    assert sign_in() is starts
    assert sign_in() is (starts or crashed)


def test_a_folder_that_cannot_be_written_does_not_end_the_sign_in(tmp_path):
    """Plasma reads the file with the shell that also sets everything else for the session."""
    entry = tmp_path / "config/autostart/org.tgos.Console.desktop"
    entry.parent.mkdir(parents=True)
    entry.write_text("[Desktop Entry]\n")
    env = {"PATH": os.environ["PATH"], "HOME": str(tmp_path), "XDG_CONFIG_HOME": str(tmp_path / "config"), "XDG_STATE_HOME": str(tmp_path / "state"), "XDG_RUNTIME_DIR": str(tmp_path / "nowhere")}
    p = subprocess.run(["sh", "-c", f". {CONSOLE}/sign-in.sh; echo goes on"], env=env, capture_output=True, text=True)
    assert (p.returncode, p.stdout) == (0, "goes on\n")


# --- the program ----------------------------------------------------------------------------------------------------------------------------------------------------------

def test_it_tells_systemd_from_the_loop_that_also_takes_the_presses(tmp_path, capsys):
    """A thread of its own would go on telling while everything else hangs."""
    planned = []

    class Loop:
        class g_timeout_add:
            def __new__(cls, ms, fn, _):
                planned.append((ms, fn))
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as systemd:
        systemd.bind(str(tmp_path / "notify"))
        kept = app.beat(lambda text: app.tell_systemd(text, str(tmp_path / "notify")), Loop)
        [(at_once, first), (later, again)] = planned
        assert (at_once, later) == (0, app.BEATS) and first(None) == 0 and again(None) == 1 and len(kept) == 2
        assert [systemd.recv(100) for _ in range(2)] == [b"READY=1\nWATCHDOG=1"] * 2
    (tmp_path / "notify").unlink()
    assert again(None) == 1 and "systemd doesn't hear us" in capsys.readouterr().err


@pytest.mark.parametrize("runs, works, asked", [(True, True, "Show"), (False, True, "start"), (False, False, "notice")])
def test_a_start_goes_through_systemd(monkeypatch, runs, works, asked):
    ran = []

    def run(argv, **_):
        ran.append(argv)
        return subprocess.CompletedProcess(argv, 0 if "is-active" in argv and runs or "start" in argv and works else 1)
    monkeypatch.setattr(app, "bring_forward", lambda: ran.append(["Show"]) or 0)
    assert app.start(run) == (0 if works else 1)
    assert asked in ran[-1] or asked == "notice" and ran[-1][0] == app.SHOW_NOTICE
    monkeypatch.setattr(app, "start", lambda: 7)
    monkeypatch.delenv("TGOS_CONSOLE_SCREENS", raising=False)
    assert app.main([]) == 7


# --- what sits in the tray --------------------------------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name, file", [("app-com.discordapp.Discord@abc.service", "com.discordapp.Discord.desktop"), ("app-flatpak-com.discordapp.Discord-812.scope", "com.discordapp.Discord.desktop"),
                                        (r"app-my\x2dchat@autostart.service", "my-chat.desktop"), ("app-steam@1.service", "steam.desktop"), ("tgos-x.service", ""), ("", ""), ("app-none-1.scope", "")])
def test_which_start_menu_entry_a_program_belongs_to(name, file):
    class Entry:
        def __init__(self, name):
            self.name = name

        def get_display_name(self):
            return self.name

        def get_string(self, _):
            return "icon"
    here = {f: Entry(f) for f in ("com.discordapp.Discord.desktop", "my-chat.desktop", "steam.desktop")}
    assert tray.entry(name, here.get) == ((file, file, "icon") if file else ("", "", ""))


def test_what_sits_in_the_tray(monkeypatch):
    from consolebus import Bus, Error
    Bus(monkeypatch)
    about = {":1.5": {"Title": "Voice", "Category": "Communications", "Status": "Active", "IconName": "voice"}, ":1.6": {"Id": "printer", "Category": "Hardware", "Status": "Active"},
             ":1.7": {"Id": "idle", "Category": "ApplicationStatus", "Status": "Passive"}, ":1.8": {"Title": "", "Id": "chrome_status_icon_1", "ToolTip": ("", [], "Chat", ""), "Category": "ApplicationStatus"}}

    def ask(name, path, face, method, given=None):
        if name == tray.WATCHER:
            return [[f"{n}/Item" for n in (*about, ":1.9")]]
        if method == "GetAll":
            if name not in about:
                raise Error                                     # it has just ended
            return [about[name]]
        return [int(given.unpack()[0][3:]) + 100]
    found = tray.items(lambda pid: f"app-x{pid}-1.scope", ask, lambda unit: ("", "", ""))
    assert [(f["name"], f["pid"], f["id"]) for f in found] == [("Chat", 108, ":1.8/Item"), ("Voice", 105, ":1.5/Item")]


@pytest.mark.parametrize("file, wakes, then", [("steam.desktop", True, ["steam.desktop", "steam://open/bigpicture"]), ("chat.desktop", True, None), ("chat.desktop", False, ["chat.desktop", ""]), ("", False, "error")])
def test_a_program_in_the_tray_is_asked_for_its_window(monkeypatch, file, wakes, then):
    """An icon that only has a menu can't be asked: a second start of its program shows the window."""
    from tgos.console import facts
    opened = []
    monkeypatch.setattr(facts.tray, "items", lambda unit: [{"id": ":1.5/Item", "file": file}])
    monkeypatch.setattr(facts.tray, "wakes", lambda item: wakes)
    monkeypatch.setattr(facts, "opens", lambda file, address="": opened.append([file, address]))
    said = facts.answer("wake", {"id": ":1.5/Item"})
    assert opened == ([then] if isinstance(then, list) else []) and ("error" in said) is (then == "error")
    assert "error" in facts.answer("wake", {"id": ":1.6/Item"}) and json.dumps(said)
