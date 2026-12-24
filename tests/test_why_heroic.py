"""`tgos why` for the games of Heroic (E-800, D-400): src/tgos/gamelogs.py and src/tgos/whygame.py.

The logs are those that Heroic 2.22.4 wrote for stand-ins of games (evidence/why-game-quit/heroic.md), with other names and folders. The logs' times are set by the tests: Heroic writes no
date, so the times of its files count."""
from __future__ import annotations

import json
import os
import re
import shutil
import time
import types
from pathlib import Path

import pytest

import test_why_program as any_program
from test_why_game import ENTRIES, T0, journal, kernel_log, pc, steam_lines  # noqa: F401
from test_why_game import pc as quiet  # noqa: F401  (a fixture)
from test_why_program import LAST, NOW
from test_why_program import pc as any_pc  # noqa: F401  (a fixture)
from tgos import gamelogs as L
from tgos import problems as P
from tgos import whygame as W

LOGS = L.HEROIC_HOMES[0]
END = "============= End of log ============="
CRASH = './gamemoderun: line 46:   153 Segmentation fault         /usr/bin/gamemoderun "$@"'
MANGOHUD = ("Launch aborted: Mangohud is enabled, but `mangohud` executable could not be found on $PATH. Make sure to install Mangohud's flatpak package with runtime 26.08 and restart Heroic.")


def clock(at: float) -> str:
    """The time of day as Heroic writes it: without a date, and in this PC's zone."""
    return time.strftime("(%H:%M:%S)", time.localtime(at))


class Heroic:
    """Heroic's logs in a home directory."""

    def __init__(self, home, base=LOGS):
        self.home, self.logs = home, home / base
        (self.logs / "games").mkdir(parents=True)

    def says(self, *lines: str, at: float = T0) -> None:
        with (self.logs / "heroic.log").open("a") as f:
            f.writelines(f"{clock(at)} {x}\n" for x in lines)
        os.utime(self.logs / "heroic.log", (at, at))

    def opened_again(self, at: float) -> None:
        """Heroic was closed and opened again at that time."""
        self.says("[INFO]:    [Backend]:         Shutting down", at=at - 2)
        (self.logs / "heroic.log").replace(self.logs / "heroic.log.old")
        self.says("[INFO]:    [Backend]:         System Information:", at=at)

    def ran(self, app="Quail", runner="legendary", title="Game X", start=T0, lasted: float | None = 14, output=("game says hello",), prefix=True, quiet=False, folder=None, error="",
            before=(), prepared=0, managed=False, after=()):
        """One start of a game. LASTED None: it has not ended. BEFORE: what stands before Heroic's own words, PREPARED: how many seconds Heroic needed before it started the game, AFTER: what a script of the
        player's wrote when it was over."""
        d, folder = self.logs / f"games/{app}_{runner}", folder or self.home / "Games/Heroic" / app
        d.mkdir(exist_ok=True)
        folder.mkdir(parents=True, exist_ok=True)
        log, t = d / "launch.log", clock(start)
        if log.exists():
            log.replace(d / "launch.log.old")
        settings = {"preferSystemLibs": False, "enviromentOptions": [{"key": "TOKEN", "value": "SECRET"}], **({"winePrefix": str(self.prefix)} if prefix else {})}
        head = [f'{t} [INFO]:    Launching "{title}" ({runner})', f"{t} [INFO]:    Native? {str(not prefix).lower()}", f"{t} [INFO]:    Installed in: {folder} ", *([f"{t} [INFO]:    Managed by a third-party app: The EA App "] if managed else []), "",
                f"{t} [INFO]:    System Info: ", "GPUs:", "", f"{t} [INFO]:    Game Settings: {json.dumps(settings, indent=2)} ", f" Stored at: {self.home}/x.json ", ""]
        tool = [] if runner in ("sideload", "zoom") else [f"{clock(start + prepared)} [INFO]:    Game Output: "]
        if runner == "legendary" and not managed and not any(x.startswith(("[cli]", "Traceback")) for x in output):
            tool += [f"[cli] INFO: Launching {app}..."]
        body = [f"{t} [ERROR]:   {error}"] if error else [f"{t} [INFO]:    Launching {title}: TOKEN=SECRET /app/bin/legendary launch {app}", "", *tool, *output]
        if quiet:
            head, body = [f"{t} [WARNING]: IMPORTANT: Logs are disabled", f"{t} [WARNING]: Enable verbose logs in Game's settings > Advanced tab > 'Enable verbose logs' before reporting an issue."], []
        log.write_text("\n".join([*before, *head, *body, *([f"Running script after {title} (/x/after.sh)", *after] if after else []), *([END] if lasted is not None and not quiet else [])]) + "\n")
        os.utime(log, (start + (lasted or 0),) * 2)
        os.utime(d, (start, start))
        self.says(f"[INFO]:    [Backend]:         Launching {title} ({app})", f"[DEBUG]:   [Backend]:         Logging to file(s) {log}", at=start)
        return log

    @property
    def prefix(self):
        return self.home / "Games/Heroic/Prefixes/default/x"

    def stop(self, app="Quail", at=T0 + 12):
        """What Heroic writes when somebody presses its Stop button for a game that was added by hand."""
        self.says(f"[ERROR]:   [Backend]:         Aborting not possible. Could not find a matching abort controller for {app}", "[INFO]:    [Backend]:         Trying to kill game.exe", at=at)


@pytest.fixture
def heroic(pc):  # noqa: F811
    return Heroic(pc.home)


def why(home, run=None, checks=None):
    ended = W.sessions(home)
    f = W.gather(ended[-1], home, ENTRIES, checks or W.Checks(list(W.PLAIN)), run or journal())
    w = W.explain(f)
    return f, w, P.as_text(W.report(f, w)) if w.title else f"{f.name} closed{W.length(f)}. {W.in_a_line(f, w)}"


def crash(pid, signal, at, comm, exe=""):
    """systemd's record of a crash in Heroic's sandbox."""
    row = {"COREDUMP_PID": str(pid), "COREDUMP_SIGNAL": str(signal), "COREDUMP_USER_UNIT": "app-flatpak-com.heroicgameslauncher.hgl-4711.scope", "COREDUMP_COMM": comm, "COREDUMP_EXE": exe,
           "COREDUMP_TIMESTAMP": str(int(at * 1e6)), "__REALTIME_TIMESTAMP": str(int(at * 1e6))}
    quiet = journal()
    return lambda argv, **k: quiet(argv, **k) if "_TRANSPORT=kernel" in argv else types.SimpleNamespace(returncode=0, stdout=json.dumps(row) + "\n", stderr="")


# --- when a game started and ended ---------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("zone", ("UTC", "America/Chicago", "Asia/Kathmandu"))
def test_the_start_and_the_end_are_those_of_the_files(heroic, monkeypatch, zone):
    monkeypatch.setenv("TZ", zone)
    time.tzset()
    try:
        heroic.ran(lasted=5000)
        s, = W.sessions(heroic.home)
        assert (s.launcher, s.app, s.start, s.end) == ("heroic", "Quail_legendary", T0, T0 + 5000) and not s.clock_moved and s.flatpak
        assert s.heroic.title == "Game X" and s.heroic.store == "epic" and s.heroic.id == "Quail" and s.proton
    finally:
        monkeypatch.undo()
        time.tzset()


def test_another_log_beside_it_does_not_move_the_start(heroic, monkeypatch):
    """Heroic writes its log of an update or a repair into the same folder: then the time of day in the log counts."""
    log = heroic.ran(lasted=4000)
    (log.parent / "repair.log").write_text("x")
    for later in (900 * 77 + 300, 900 * 77):                     # ... also if the two happen to differ by a zone's quarters of an hour
        os.utime(log.parent / "repair.log", (T0 + later + 40,) * 2)
        os.utime(log.parent, (T0 + later,) * 2)
        s, = W.sessions(heroic.home)
        assert s.start == T0 and s.end == T0 + 4000 and not s.clock_moved


def test_the_time_of_day_is_of_the_day_before_over_a_change_of_the_clocks(heroic, monkeypatch):
    monkeypatch.setenv("TZ", "America/Chicago")
    time.tzset()
    try:
        began, end = time.mktime((2026, 10, 31, 23, 0, 0, 0, 0, -1)), time.mktime((2026, 11, 1, 4, 0, 0, 0, 0, -1))
        assert end - began == 6 * 3600
        assert L.started_at(23 * 3600, end + 70, end, True, True) == began
    finally:
        monkeypatch.undo()
        time.tzset()


def test_the_package_of_heroic_is_read_too(pc):  # noqa: F811
    h = Heroic(pc.home, L.HEROIC_HOMES[1])
    h.ran()
    f, w, text = why(pc.home)
    assert not f.session.flatpak and f.name == '"Game X"' and "closed after 14 seconds" in text


def test_a_clock_that_was_set_back_during_the_game_gives_no_length(heroic):
    log = heroic.ran(lasted=60)
    os.utime(log, (T0 - 5000,) * 2)
    f, w, text = why(heroic.home)
    assert f.session.clock_moved and not w.notify and "The PC's clock changed while it ran" in text


# --- how it ended ----------------------------------------------------------------------------------------------------------------------------

def test_a_normal_end_is_told_nobody(heroic):
    heroic.ran(lasted=4000)
    f, w, text = why(heroic.home)
    assert w.cause == "normal" and not w.save and not w.notify
    assert "Heroic doesn't note whether a game ended with an error. There's no crash report, so it looks like a normal end." in text


@pytest.mark.parametrize("app, runner, lines", (
    ("a1b2", "sideload", ("[ERROR]:   [Backend]:         Aborting not possible. Could not find a matching abort controller for a1b2", "[INFO]:    [Backend]:         Trying to kill game.exe")),
    ("Quail", "legendary", ("[INFO]:    [Backend]:         Trying to kill Quail",)),
    ("1207658924", "gog", ('[INFO]:    [Gog]:             Abort command "TOKEN=SECRET /app/bin/gogdl --auth-config-path /x launch /x/Game 1207658924 --platform windows"',)),
    ("amzn1.adg.product.0b-1c", "nile", ("[INFO]:    [Backend]:         Trying to kill amzn1.adg.product.0b-1c",)),
    ("Quail", "legendary", ("[INFO]:    [Backend]:         Trying to kill legendary",)),
))
def test_a_game_that_was_stopped_in_heroic_is_told_nobody(heroic, app, runner, lines):
    heroic.ran(app, runner, output=[CRASH.replace("Segmentation fault", "Terminated")])
    heroic.says(*lines, at=T0 + 13)
    f, w, text = why(heroic.home, crash(5, 11, T0 + 13, "Game.exe"))
    assert w.cause == "stopped" and not w.save and not w.notify
    assert "It was stopped in Heroic: with the Stop button, or because Heroic was closed." in text


def test_only_a_stop_of_this_start_counts(heroic):
    heroic.ran(start=T0 - 500)
    heroic.stop(at=T0 - 490)
    heroic.ran("Other", start=T0 - 5)
    heroic.ran()
    heroic.stop("Other")
    heroic.says('[INFO]:    [Legendary]:       Abort command "/app/bin/legendary install Quail"')
    f, w, _ = why(heroic.home)
    assert f.session.app == "Quail_legendary" and not f.session.heroic.stopped and w.cause == "unknown"


def test_only_a_stop_shortly_before_the_end_counts(heroic):
    """Closing Heroic during a download writes the same words as closing it during a game."""
    heroic.ran(lasted=900, prefix=False, output=[CRASH])
    for at, cause in ((T0 + 600, "crash"), (T0 + 4000, "crash"), (T0 + 86400 + 100, "crash"), (T0 + 895, "stopped")):
        heroic.says("[INFO]:    [Backend]:         Trying to kill legendary", at=at)
        assert why(heroic.home)[1].cause == cause, at - T0


@pytest.mark.parametrize("line, notice", (("[INFO]:    [Backend]:         Killing Quail", False), ("[INFO]:    [Zoom]:            Stop not fully implemented for Zoom: Quail", False), (None, False),
                                          ("[INFO]:    [Backend]:         Killing Other", True), ("[INFO]:    [Backend]:         Stopping Display Power Saver Blocker", True)))
def test_a_crash_at_a_stop_in_words_that_tgos_does_not_know_brings_no_notice(heroic, line, notice):
    """A new version of Heroic can word its Stop button anew, and some programs crash because they are ended."""
    heroic.ran(prefix=False, lasted=40, output=[CRASH])
    if line is None:
        (heroic.logs / "heroic.log").unlink()
    else:
        heroic.says(line, at=T0 + 39)
    f, w, text = why(heroic.home)
    assert w.cause == "crash" and w.save and w.notify == notice and ("on the way out. If not, start it again" in text) != notice


def test_a_stop_before_a_long_script_counts(heroic):
    """The log's end comes after the player's own script, and nobody knows how long that took."""
    for start, lasted, at in ((T0, 110, 40), (T0 + 3000, 1270, 1200)):
        heroic.ran(title="Rust", start=start, lasted=lasted, after=["Uploaded 12 files"])
        heroic.stop(at=start + at)
        f, w, _ = why(heroic.home)
        assert w.cause == "stopped" and not w.notify
    heroic.ran(start=T0 + 9000, prefix=False, lasted=1270, output=[CRASH], after=["x"])           # Stop did not end this one: it crashed later
    heroic.stop(at=T0 + 9000 + 200)
    assert why(heroic.home)[1].cause == "crash"


def test_a_second_press_of_stop_changes_nothing(heroic):
    heroic.ran(lasted=60)
    heroic.stop(at=T0 + 45)
    heroic.stop(at=T0 + 55)
    f, w, _ = why(heroic.home, crash(5, 11, T0 + 46, "Game.exe", str(heroic.home / "Games/Heroic/Quail/Game.exe")))
    assert w.cause == "stopped" and not w.notify


def test_an_earlier_crash_is_named_behind_the_stop(heroic):
    heroic.ran(title="Rust", lasted=900)
    heroic.stop(at=T0 + 899)
    early = crash(5, 11, T0 + 200, "Game.exe", str(heroic.home / "Games/Heroic/Quail/Game.exe"))
    f, w, text = why(heroic.home, crash(5, 11, T0 + 400, "Game.exe", str(heroic.home / "Games/Heroic/Quail/Game.exe")))
    assert w.save and not w.notify and "a part of it had crashed" in w.title and "What was left of it was closed after that." in text          # what stood on the screen can have been a window about the crash
    f, w, text = why(heroic.home, early)
    assert w.cause == "stopped" and not w.notify and f"It was stopped in Heroic: with the Stop button, or because Heroic was closed. One of its processes had crashed at {W.clock(T0 + 200)}." in text


def test_a_crash_before_the_stop_wins(heroic):
    """The game's program had crashed, something of it stayed open, and the player pressed Stop."""
    heroic.ran(lasted=900)
    heroic.stop(at=T0 + 899)
    exe = str(heroic.home / "Games/Heroic/Quail/Game.exe")
    assert why(heroic.home, crash(5, 11, T0 + 840, "Game.exe", exe))[1].cause == "crash"
    assert why(heroic.home, crash(5, 11, T0 + 899.5, "Game.exe", exe))[1].cause == "stopped"      # some programs crash because they are ended


def test_cyberpunk_with_mods_is_stopped_under_another_number(heroic):
    heroic.ran("1423049311", "gog", lasted=400)
    heroic.says('[INFO]:    [Gog]:             Abort command "gogdl launch /x/Cyberpunk 1597316373 --platform windows"', at=T0 + 399)
    assert why(heroic.home)[1].cause == "stopped"


def test_a_stop_is_found_after_heroic_was_started_again(heroic):
    heroic.ran()
    heroic.stop()
    (heroic.logs / "heroic.log").replace(heroic.logs / "heroic.log.old")
    heroic.says("[INFO]:    [Backend]:         System Information:")
    assert why(heroic.home)[1].cause == "stopped"


@pytest.mark.parametrize("words, signal", (("Segmentation fault", 11), ("Aborted", 6), ("Segmentation fault (core dumped)", 11)))
def test_a_crash_that_the_shell_wrote_down(heroic, words, signal):
    heroic.ran(prefix=False, output=["hello", CRASH.replace("Segmentation fault", words)])
    f, w, text = why(heroic.home)
    assert f.session.signal == signal and w.cause == "crash" and w.source == "recorded" and w.notify
    assert w.title == '"Game X" crashed after 14 seconds' and "Start it again. If it keeps crashing, check the game's files in Heroic." in text
    assert "pick Verify and Repair" in text


def test_a_helper_that_crashed_long_before_the_end_is_no_crash_of_the_game(heroic):
    heroic.ran(prefix=False, lasted=4000, output=[CRASH, *(f"frame {n}" for n in range(9))])
    assert why(heroic.home)[1].cause == "normal"


def test_a_crash_that_systemd_recorded_belongs_to_the_game_by_its_file(heroic):
    heroic.ran(prefix=False)
    folder = heroic.home / "Games/Heroic/Quail"
    (folder / "bin").mkdir()
    (folder / "bin/GameX-Linux-Shipping").write_text("")
    for comm, exe, cause in (("GameX-Linux-Sh", "", "unknown"), ("GameX-Linux-Shi", "", "crash"), ("GameThread", str(folder / "bin/GameX-Linux-Shipping"), "crash"),
                             ("heroic", "/app/bin/heroic/heroic", "unknown"), ("winedevice.exe", "/x/proton/files/bin/wine64-preloader", "unknown")):
        f, w, text = why(heroic.home, crash(5, 11, T0 + 14, comm, exe))
        assert w.cause == cause, (comm, exe)
    assert "It left no crash report." in text


def test_a_crash_outside_the_games_folder_is_not_the_games(heroic, tmp_path):
    folder = heroic.home / "Games/Heroic/Quail"
    inside = {"python3": folder / "python3", "winedevice.exe": folder / "pfx/drive_c/windows/winedevice.exe"}
    heroic.ran(prefix=False)
    for x in inside.values():
        x.parent.mkdir(parents=True, exist_ok=True)
        x.write_text("")
    (tmp_path / "link").symlink_to(folder)
    for comm, exe, at, cause in (("python3", "/usr/bin/python3", 14, "unknown"), ("python3", "/x/wine-preloader", 14, "crash"), ("python3", "", 14, "crash"), ("other", str(inside["python3"]), 14, "crash"),
                                 ("winedevice.exe", "/x/wine64-preloader", 14, "unknown"), ("python3", str(inside["python3"]), 14 + W.AFTER + 5, "unknown")):
        assert why(heroic.home, crash(5, 11, T0 + at, comm, exe))[1].cause == cause, (comm, exe, at)
    heroic.ran(prefix=False, folder=tmp_path / "link")            # a folder of games that is a link to another drive
    assert why(heroic.home, crash(5, 11, T0 + 14, "GameThread", str(inside["python3"])))[1].cause == "crash"
    s = why(heroic.home)[0].session                               # Heroic can have been opened from Steam: then its games run in Steam's unit too
    assert L.belongs(s, L.Record(5, 11, "app-steam-app5-9.scope", "python3", str(inside["python3"])))
    s.heroic.store, s.heroic.folder = "heroic", L.Path("/home/u/Downloads")
    its = {unit: L.belongs(s, L.Record(5, 11, unit, "game", "/home/u/Downloads/game")) for unit in ("app-steam-app5-9.scope", "app-converter@x.service", UNIT, "")}
    assert list(its.values()) == [False, False, True, True]       # Heroic's Flatpak runs its games in units of its own
    s.flatpak = False                                             # ... and its package in those of whatever started it: a terminal, for example
    assert L.belongs(s, L.Record(5, 11, "app-org.kde.konsole@x.service", "game", "/home/u/Downloads/game"))


def test_a_folder_that_holds_much_else_counts_only_itself(heroic):
    """A game that the player added by hand can lie in the Downloads. Heroic then names that folder as the game's."""
    for folder, much in (("/home/u", True), ("/var/home/u/Downloads", True), ("/home/u/Games", True), ("/home/u/games", True), ("/home/u/downloads", True), ("/home/u/.local", True), ("/home/u/Quail", False), ("/var/home/u/Quail", False), ("/run/media/u/Disk", True), ("/mnt/games", True), ("/opt/x/y", True), ("/usr/bin", True), ("/", True),
                         ("/home/u/Games/Quail", False), ("/run/media/u/Disk/Quail", False), ("/mnt/games/Quail", False), ("/app/x", False)):
        for store in ("heroic", "epic"):
            assert L.Heroic(store=store, folder=L.Path(folder)).much_else == (much and store == "heroic"), folder
    folder = heroic.home / "Downloads"
    (folder / "Other").mkdir(parents=True)
    for x in ("Game.x86_64", "Other/other"):
        (folder / x).write_text("")
    for name, much, found in (("Game.x86_64", True, True), ("other", True, False), ("other", False, True)):
        assert L.lies_in(folder, name, much_else=much) == found == L.lies_in(folder, "x", str(next(folder.rglob(name))), much_else=much)
    assert not L.lies_in(L.Path("/usr/bin"), "sh") and not L.lies_in(L.Path("/usr/bin"), "sh", "/usr/bin/sh")


def test_a_list_of_crashes_that_cannot_be_read_is_said_without_a_claim_about_errors(heroic):
    heroic.ran(lasted=4000)
    f, w, text = why(heroic.home, lambda argv, **k: types.SimpleNamespace(returncode=1, stdout="", stderr="no"))
    assert f.signal is None and "Heroic doesn't note whether a game ended with an error. TGOS couldn't read the system's list of crashes." in text


def test_a_start_that_heroic_refused_is_told_in_its_words(heroic):
    heroic.ran(lasted=0, error=MANGOHUD)
    f, w, text = why(heroic.home)
    assert w.cause == "not_started" and w.save and not w.notify                    # Heroic shows a window about it
    assert w.title == '"Game X" couldn\'t start' and "It wrote: \"Mangohud is enabled," in w.summary and "restart Heroic\". Fix that in Heroic" in w.summary
    assert "It ran from" not in text and "anti-cheat" not in w.title + w.summary


def test_what_the_tool_for_epics_games_says_is_told_too(heroic):
    heroic.ran(lasted=3, output=["[cli] INFO: Logging in...", "[cli] ERROR: Game is out of date, please update or launch with update check skipping!"])
    f, w, text = why(heroic.home)
    assert w.cause == "not_started" and w.notify and "Game is out of date" in w.summary


def test_a_line_of_the_game_that_looks_like_a_refusal_is_none_once_it_ran(heroic):
    for lasted in (30, 900):
        heroic.ran(lasted=lasted, output=["[cli] INFO: Launching Quail...", "[cli] ERROR: no such map"])
        assert why(heroic.home)[1].cause == ("unknown" if lasted == 30 else "normal")
        heroic.ran(lasted=lasted, runner="gog", output=["[cli] ERROR: no such map", "Launch aborted: by me", "(01:01:01) [ERROR]:   Launch aborted: by me", "more"])
        assert why(heroic.home)[1].cause == ("unknown" if lasted == 30 else "normal")
    heroic.ran(start=T0 + 1000, output=["[cli] ERROR: no such map"])
    assert why(heroic.home, crash(5, 11, T0 + 1014, "Game.exe", str(heroic.home / "Games/Heroic/Quail/Game.exe")))[1].cause == "crash"


TRACE = ["Traceback (most recent call last):", '  File "/x/legendary/cli.py", line 1, in main', "    raise ValueError('No saved credentials')"]


@pytest.mark.parametrize("k, words, notice", (
    (dict(lasted=200, output=["[cli] INFO: Logging in...", "[cli] ERROR: Login failed, cannot continue!"]), "Login failed, cannot continue!", True),
    (dict(lasted=2, output=[*TRACE, "ValueError: No saved credentials"]), "No saved credentials\". That means that you're signed out of Epic there. Sign in to Epic again in Heroic", False),
    (dict(lasted=2, output=[*TRACE, "requests.exceptions.HTTPError: 403 Client Error for url: https://x/?token=SECRET"]), "requests.exceptions.HTTPError", False),      # an address can hold a token
    (dict(lasted=200, runner="sideload", output=[], error=MANGOHUD), "Mangohud is enabled, but", False),
    (dict(lasted=200, runner="sideload", output=[], error=MANGOHUD, after=["bye"]), "Mangohud is enabled, but", False),
    (dict(lasted=1, runner="sideload", output=[], error="An exception occurred when launching the game:\n(01:01:01) [ERROR]:   Error: spawn TOKEN=SECRET ENOENT"),
     "An exception occurred when launching the game\". Its log of the game says more", True),
))
def test_the_order_of_the_lines_says_that_a_game_was_not_started(heroic, k, words, notice):
    heroic.ran(title="Rust", **k)                                 # a game that the list has as one that Linux isn't let into
    f, w, text = why(heroic.home)
    assert (w.cause, w.source, w.notify) == ("not_started", "said", notice) and words in w.summary, text
    assert "SECRET" not in text and "anti-cheat" not in w.title + w.summary and "support Linux" not in text


@pytest.mark.parametrize("lines", (
    ["{t} [INFO]:    Anticheat Status: Denied", "{t} [INFO]:    Anticheats: Easy Anti-Cheat", "{end}", "{no}"], ["{end}", "{no}", "{t} [INFO]:    Anticheat Status: Denied", "", ""],
    ["Running script after Rust (/x/after.sh)", "{no}", "bye", "{end}"], ["{no}", "{t} [INFO]:    Anticheats: Easy Anti-Cheat", "{end}"]))
def test_heroics_reason_can_stand_behind_the_end(heroic, lines):
    """Heroic doesn't wait until it is written: with its own code for logs, that happened in 3 to 90 of 100 refused starts."""
    log = heroic.ran(title="Rust", lasted=1, output=[])
    head = log.read_text().split("(", 1)[0] + log.read_text().partition(" Stored at: ")[0]
    log.write_text(head + " Stored at: /x.json\n\n" + "\n".join(x.format(t=clock(T0), end=END, no=f"{clock(T0)} [ERROR]:   {MANGOHUD}") for x in lines) + "\n")
    os.utime(log, (T0 + 1, T0 + 1))
    f, w, _ = why(heroic.home)
    assert w.cause == "not_started" and "Mangohud is enabled" in w.summary and not w.notify


@pytest.mark.parametrize("k", (dict(managed=True, prepared=190, lasted=194, output=["[cli] INFO: Logging in...", "[cli] ERROR: Login failed, cannot continue!"]),
                               dict(managed=True, prepared=190, lasted=194, output=[*TRACE, "ValueError: No saved credentials"]),
                               dict(runner="gog", lasted=100, error="An exception occurred when launching the game:")))
def test_a_refusal_after_a_long_preparation_is_one_too(heroic, k):
    if "error" in k:
        k = k | {"output": []}
    heroic.ran(title="Rust", **k)
    if "error" in k:
        log = heroic.logs / "games/Quail_gog/launch.log"
        assert "Game Output" not in log.read_text()
    assert why(heroic.home)[1].cause == "not_started"


def test_an_error_of_heroics_after_the_games_start_is_no_refusal(heroic):
    heroic.ran(lasted=20, output=["hello", "(01:01:01) [ERROR]:   An exception occurred when launching the game:", "(01:01:01) [ERROR]:   Error: x"])
    assert why(heroic.home)[1].cause == "unknown"
    heroic.ran(lasted=100, runner="sideload", output=[], error="An exception occurred when launching the game:", start=T0 + 50)
    assert why(heroic.home)[1].cause != "not_started"


@pytest.mark.parametrize("managed, lasted, cause", ((True, 30, "not_started"), (True, 300, "normal"), (False, 300, "not_started")))
def test_a_game_of_the_ea_apps_has_no_line_that_says_it_starts(heroic, managed, lasted, cause):
    heroic.ran(lasted=lasted, managed=managed, output=["[cli] INFO: Logging in...", "[cli] ERROR: no such map"])
    assert why(heroic.home)[1].cause == cause


def test_no_repair_in_heroic_is_offered_for_a_game_of_the_ea_apps(heroic):
    for managed in (False, True):
        heroic.ran(managed=managed, output=["[cli] INFO: Logging in...", CRASH])
        f, w, text = why(heroic.home)
        assert w.cause == "crash" and ("Verify and Repair" in text) != managed and ("install the game again" in w.summary) == managed


@pytest.mark.parametrize("before", (
    ["Running script before Game X (/x/before.sh)", 'the script says: Installed in: /x', '"winePrefix": "/x",'],
    ["{t} [WARNING]: Offline Mode is on but the game does not allow offline mode explicitly."],
    ["{t} [WARNING]: Wine version Proton-9 is not valid, trying another one."],
))
def test_what_stands_before_heroics_first_line_hides_no_start(heroic, before):
    heroic.ran(before=[x.format(t=clock(T0)) for x in before], prefix=False, output=[CRASH])
    f, w, _ = why(heroic.home)
    assert w.cause == "crash" and f.session.start == T0 and f.session.heroic.folder == heroic.home / "Games/Heroic/Quail" and f.session.heroic.prefix is None


def test_the_length_is_the_games_own_without_what_heroic_prepared(heroic):
    heroic.ran(prefix=False, lasted=185, prepared=180, output=[CRASH])
    f, w, text = why(heroic.home)
    assert f.session.start == T0 and w.title.endswith(" crashed after 5 seconds") and w.notify
    assert f"It ran from {W.clock(T0 + 180)} to {W.clock(T0 + 185)}." in text
    for before in (60, 1000):                                    # a script of the player's ran first: its words have no time, and Heroic's own first line comes after it
        log = heroic.ran(prefix=False, lasted=before + 5, prepared=before + 2, output=[CRASH], before=["Running script before Game X (/x/before.sh)", "syncing"], start=T0 + 5000)
        log.write_text(log.read_text().replace(f"{clock(T0 + 5000)} ", f"{clock(T0 + 5000 + before)} "))
        os.utime(log, (T0 + 5000 + before + 5,) * 2)
        f, w, text = why(heroic.home)
        assert w.title.endswith(" crashed after 3 seconds") and w.notify and f"It ran from {W.clock(T0 + 5000 + before + 2)}" in text
    heroic.ran(runner="sideload", lasted=185, output=[CRASH], start=T0 + 7000)                      # Heroic doesn't say when it was ready
    assert f"It was started at {W.clock(T0 + 7000)} and ended at {W.clock(T0 + 7185)}. That includes the time that Heroic needed to get it ready." in why(heroic.home)[2]
    heroic.ran(prefix=False, lasted=185, prepared=300, output=[CRASH], start=T0 + 9000)      # a time of day that doesn't fit is none
    assert why(heroic.home)[1].title.endswith(" crashed after 3 minutes")


def test_what_the_game_prints_is_never_read_as_heroics_words(heroic):
    """D-400: folder and Windows folder come from Heroic's own part of the log."""
    heroic.ran(prefix=False, output=[f"{clock(T0)} [INFO]:    Installed in: /x/y ", '  "winePrefix": "/x/other",', '"winePrefix": "/x/\ty",', f"{clock(T0)} [INFO]:    Native? false"])
    s = why(heroic.home)[0].session
    assert s.heroic.prefix is None and not s.proton and s.heroic.folder == heroic.home / "Games/Heroic/Quail"


def test_the_last_words_of_a_game_can_stand_behind_the_end(heroic):
    """Two programs write into the log at once: seen in 1 to 2 of 100 ends with a stand-in for Heroic."""
    log = heroic.ran(prefix=False)
    with log.open("a") as f:
        f.write("\n".join([*(f"frame {n}" for n in range(30)), CRASH]) + "\n")
    os.utime(log, (T0 + 14, T0 + 14))
    f, w, _ = why(heroic.home)
    assert f.session.end == T0 + 14 and w.cause == "crash"


# What Heroic's Flatpak (freedesktop 26.08) wrote with other languages, for a program that was ended by signal 11 and by signal 9 (E-801).
ABROAD = (("./gamemoderun: Zeile 46:     4 Speicherzugriffsfehler     \"$@\"", "./gamemoderun: Zeile 46:     6 Getötet                   \"$@\""),
          ("./gamemoderun : ligne 46 :     4 Erreur de segmentation     \"$@\"", "./gamemoderun : ligne 46 :     6 Processus arrêté         \"$@\""),
          ("./gamemoderun: строка 46:     4 Ошибка сегментирования                \"$@\"", "./gamemoderun: строка 46:     6 Убито                 \"$@\""),
          ("./gamemoderun: línea 46:     4 Violación de segmento     \"$@\"", "./gamemoderun: línea 46:     6 Terminado (killed)         \"$@\""),
          ("./gamemoderun, linha 46:     4 Falha de segmentação     \"$@\"", "./gamemoderun, linha 46:     6 Morto                      \"$@\""),
          ("./gamemoderun: 第 46 行：    4 段错误                  \"$@\"", "./gamemoderun: 第 46 行：    6 已杀死                  \"$@\""))
WORDS = {"Speicherzugriffsfehler": 11, "Getötet": 9, "Erreur de segmentation": 11, "Processus arrêté": 9, "Ошибка сегментирования": 11, "Убито": 9, "Violación de segmento": 11, "Terminado (killed)": 9, "Terminado": 15,
         "Falha de segmentação": 11, "Morto": 9, "段错误": 11, "已杀死": 9}


@pytest.mark.parametrize("crashed, killed", ABROAD)
def test_the_shells_line_is_read_in_the_pcs_language(heroic, monkeypatch, crashed, killed):
    heroic.ran(prefix=False, output=[crashed])
    f, w, text = why(heroic.home)                                 # the words are not known: this PC has another language than the line
    assert w.cause == "unknown" and w.save and not w.notify and w.title.endswith(": it crashed, or something ended it") and "no crash report" not in text
    monkeypatch.setattr(L, "shell_words", lambda: sorted(WORDS.items(), key=lambda x: -len(x[0])))
    assert why(heroic.home)[1].cause == "crash"
    heroic.ran(prefix=False, output=[killed])
    assert why(heroic.home)[1].cause == "stopped"
    heroic.ran(prefix=False, lasted=4000, output=[killed.replace("./gamemoderun", "./start.sh")])
    assert why(heroic.home)[1].cause == "normal"


def test_the_names_of_the_signals_come_from_the_c_library(monkeypatch, tmp_path):
    class German:
        gettext = staticmethod(lambda x: {"Segmentation fault": "Speicherzugriffsfehler", "Terminated": "Beendet"}.get(x, x))
    def forget():
        L.in_this_language.cache_clear()
        L.shell_words.cache_clear()
    forget()
    monkeypatch.setattr(L.gettext, "translation", lambda name, where, fallback: German if (name, where, fallback) == ("libc", "/usr/share/locale", True) else None)
    try:
        words = dict(L.shell_words())
        assert words["Speicherzugriffsfehler"] == words["Segmentation fault"] == 11 and words["Beendet"] == 15
        forget()
        monkeypatch.setattr(L.gettext, "translation", lambda *a, **k: (_ for _ in ()).throw(ValueError("damaged")))
        assert dict(L.shell_words()) == L.SHELLS
        forget()
        French = types.SimpleNamespace(gettext=lambda x: {"Downloads": "Téléchargements"}.get(x, x))
        monkeypatch.setattr(L.gettext, "translation", lambda name, *a, **k: French)
        assert L.broad(L.Path("/home/u/Téléchargements")) and L.broad(L.Path("/home/u/Downloads")) and not L.broad(L.Path("/home/u/Quail"))
    finally:
        forget()


@pytest.mark.parametrize("line", ("main.cpp: line 12: warning: Aborted", "12:30:15 Killed 4 enemies", "level: 3, score: 77 points", "[12:30] player 5: 100 Terminated Company", "x: line 5: 100 Killedeer", "",
                                  "12:30:15 Aborted loading of the next level", "2026-12-24 12:30:15 Aborted async save", "12:30:15 Bus error", "18:22:07 Illegal instruction in script foo"))
def test_a_games_own_words_are_no_signal(line):
    assert L.shell_said(line) is None


@pytest.mark.parametrize("title", ("Rust", "Apex Legends"))
def test_a_signal_in_other_words_blames_no_anti_cheat(heroic, title):
    heroic.ran(title=title, lasted=40, output=["./gamemoderun: Zeile 46:     6 Xyz                   \"$@\""])
    f, w, text = why(heroic.home)
    assert w.title.endswith(": it crashed, or something ended it") and w.save and not w.notify and "likely why" not in text and "support Linux" in w.summary


def test_the_shells_line_is_read_in_a_folder_with_a_comma():
    for folder in ("Papers, Please", "Warhammer 40,000 Gladius"):
        assert L.shell_said(f"/x/Games/{folder}/start.sh: line 3:  4711 Segmentation fault         (core dumped) ./Game") == 11


def test_the_length_is_without_the_script_that_ran_after_the_game(heroic, monkeypatch):
    monkeypatch.setattr(W.graphics, "can_read", lambda: True)
    folder = heroic.home / "Games/Heroic/Quail"
    for took in (50, 900):
        heroic.ran(prefix=False, lasted=40 + took, output=[CRASH], after=["saving", "1", "2", "3", "4", "saved"])
        (folder / "game.x86_64").write_text("")
        f, w, text = why(heroic.home, crash(5, 11, T0 + 40, "game.x86_64", str(folder / "game.x86_64")))
        assert w.cause == "crash" and w.title.endswith(" crashed after 40 seconds") and f"It ran from {W.clock(T0)} to {W.clock(T0 + 40)}." in text
    heroic.ran(prefix=False, lasted=90, output=[CRASH], after=["saved"])
    assert f"It was started at {W.clock(T0)} and ended at {W.clock(T0 + 90)}. That includes your script that ran after it." in why(heroic.home)[2]
    line = "Out of memory: Killed process 991 (game.x86_64) total-vm:20971520kB, anon-rss:12582912kB, file-rss:0kB, shmem-rss:0kB, UID:%d pgtables:30000kB oom_score_adj:200" % os.getuid()
    heroic.ran(prefix=False, lasted=40 + 8, after=["saved"])
    f, w, text = why(heroic.home, journal(kernel=[(T0 + 40, line)]))
    assert w.cause == "memory" and w.source == "recorded" and f.lasted == 40


@pytest.mark.parametrize("after", ((), ("saved",)))
def test_a_script_after_the_game_makes_no_helper_the_game(heroic, monkeypatch, after):
    """Nobody knows when the script began. A helper that crashed or was closed long before the log's end is one all the same, as without a script."""
    monkeypatch.setattr(W.graphics, "can_read", lambda: True)
    folder = heroic.home / "Games/Heroic/Quail"
    heroic.ran(title="Rust", lasted=101, after=after)
    helper = crash(5, 11, T0 + 5, "Helper", str(folder / "Helper"))
    f, w, text = why(heroic.home, helper)
    assert f.signal == 0 and f.crashed_before == T0 + 5 and f.lasted == 101 and w.cause != "crash"
    heroic.stop(at=T0 + 99)
    f, w, text = why(heroic.home, helper)
    assert w.cause != "crash" and not w.notify and "a part of it had crashed" in text
    heroic.ran(prefix=False, lasted=4001, after=after)
    (folder / "helper").write_text("")
    line = "Out of memory: Killed process 991 (helper) total-vm:20971520kB, anon-rss:12582912kB, file-rss:0kB, shmem-rss:0kB, UID:%d pgtables:30000kB oom_score_adj:200" % os.getuid()
    f, w, text = why(heroic.home, journal(kernel=[(T0 + 3850, line)]))
    assert w.cause == "memory" and w.source == "likely" and not w.notify and f.lasted == 4001


@pytest.mark.parametrize("after", ((), ("saved",)))
def test_a_stop_that_did_not_end_the_game_hides_no_later_crash(heroic, after):
    heroic.ran(prefix=False, lasted=7205, after=after)
    heroic.stop(at=T0 + 600)
    f, w, text = why(heroic.home, crash(5, 11, T0 + 7200, "Game.x86_64", str(heroic.home / "Games/Heroic/Quail/Game.x86_64")))
    assert w.cause == "crash" and w.title.endswith(" crashed after 2 hours")


def test_the_second_press_of_stop_can_have_ended_the_game(heroic):
    for after in ((), ("saved",)):
        heroic.ran(prefix=False, lasted=110, after=after)
        heroic.stop(at=T0 + 20)
        heroic.stop(at=T0 + 100)
        f, w, text = why(heroic.home, crash(5, 11, T0 + 101, "Game.x86_64", str(heroic.home / "Games/Heroic/Quail/Game.x86_64")))
        assert w.cause == "stopped" and not w.notify


@pytest.mark.parametrize("words", (["[cli] INFO: Logging in...", "[cli] ERROR: Login failed! Cannot continue."], ["Traceback (most recent call last):", "  File x", "FileNotFoundError: no such folder"]))
def test_what_a_script_after_the_game_prints_is_no_refusal(heroic, words):
    """legendary doesn't write that it starts a game of the EA app's, so there the game's own words end the search."""
    for output, after in ((["[cli] INFO: Logging in...", "the game's own words"], words), (["the game's own words", *words], ["saved"])):
        heroic.ran(title="Battlefield 6", managed=True, prepared=3, lasted=7200, output=output, after=after)
        f, w, text = why(heroic.home)
        assert w.cause == "normal" and not w.notify


def test_a_helpers_crash_is_not_the_one_that_the_shell_wrote_of(heroic):
    """The record of the game's own can come later: its memory is saved first."""
    for after in ((), ("saved",)):
        heroic.ran(prefix=False, lasted=7205, output=[CRASH], after=after)
        f, w, text = why(heroic.home, crash(5, 6, T0 + 5, "Helper", str(heroic.home / "Games/Heroic/Quail/Helper")))
        assert w.title.endswith(" crashed after 2 hours") and not w.notify


@pytest.mark.parametrize("size", (6400, 6535, 6540, 6544, 6560, 7000))
def test_the_shells_line_is_found_before_a_lot_of_a_scripts_words(heroic, size):
    heroic.ran(prefix=False, lasted=90, output=["x" * 100] * 700 + [CRASH], after=["y" * size] * 10)
    assert why(heroic.home)[1].cause == "crash"


def test_a_script_before_a_game_that_was_added_by_hand_is_no_playing_time(heroic):
    def ran(before, **more):                                      # Heroic runs that script before it writes its own first line
        log = heroic.ran("a1b2", "sideload", start=T0 + before, before=["Running script before Game X (/x/b.sh)", "syncing"], **more)
        os.utime(log.parent, (T0, T0))
        return why(heroic.home)
    f, w, text = ran(180, prefix=False, lasted=5, output=[CRASH])
    assert w.title.endswith(" crashed after 5 seconds") and w.notify and f"It ran from {W.clock(T0 + 180)} to {W.clock(T0 + 185)}." in text
    f, w, text = ran(180, lasted=5, output=[CRASH])
    assert w.title.endswith(" crashed after 5 seconds") and f"It was started at {W.clock(T0 + 180)} and ended at {W.clock(T0 + 185)}. That includes the time that Heroic needed" in text
    f, w, text = ran(100, title="Rust", lasted=1, output=[], error="An exception occurred when launching the game:")
    assert w.cause == "not_started"


def test_a_refused_start_before_a_long_script_is_one(heroic):
    heroic.ran(title="Battlefield 6", managed=True, prepared=5, lasted=99, output=["[cli] INFO: Logging in...", "[cli] ERROR: Login failed, cannot continue!"], after=["saved"])
    f, w, text = why(heroic.home)
    assert w.cause == "not_started" and "Login failed, cannot continue!" in text and "anti-cheat" not in text.lower()


@pytest.mark.parametrize("runner, store", (("humble-bundle", "humble"), ("itchio", "itch"), ("steam", "steam"), ("newstore", "newstore")))
def test_a_store_that_heroic_gets_later_counts_too(heroic, runner, store):
    heroic.ran("g1", runner, prefix=False, output=[CRASH])
    f, w, text = why(heroic.home)
    assert f.session.heroic.store == store and f.name == '"Game X"' and w.cause == "crash" and "Verify and Repair" not in text
    assert W.INSTANCE.fullmatch(W.instance(f.session))


def test_only_the_games_own_part_of_the_last_lines_counts(heroic):
    heroic.ran(prefix=False, lasted=900, after=["cleaning", CRASH])
    assert why(heroic.home)[1].cause == "normal"
    heroic.ran(prefix=False, lasted=900, start=T0 + 1000, output=[CRASH], after=["one", "two", "three", "four"])
    assert why(heroic.home)[1].cause == "crash"
    for line, cause in (("./start.sh: line 9:   153 Killed                  ./helper", "normal"), (CRASH.replace("Segmentation fault", "Killed"), "stopped")):
        heroic.ran(prefix=False, lasted=900, start=T0 + 2000, output=[line])
        assert why(heroic.home)[1].cause == cause, line


def test_a_game_whose_logs_are_switched_off_says_so(heroic, monkeypatch, capsys):
    heroic.ran(quiet=True)
    monkeypatch.setattr(W.os, "geteuid", lambda: 1000)
    from tgos import cli
    assert cli.main(["why", "--home", str(heroic.home)]) == 0
    said = capsys.readouterr().out
    assert "Its logs are switched off in Heroic" in said and "Enable verbose logs" in said and "running" not in said


# --- no anti-cheat is blamed without its own words ----------------------------------------------------------------------------------------------

def test_no_check_of_this_pc_is_made_the_reason(heroic):
    """Fortnite asks for Easy Anti-Cheat's requirements on Linux only from Epic's own launcher."""
    heroic.ran("Fortnite", title="Fortnite")
    bad = W.Checks([], list(W.PLAIN), [], {}, "protected")
    f, w, text = why(heroic.home, checks=bad)
    assert f.entries and f.name == "Fortnite" and w.cause == "unknown" and "Secure Boot" not in w.title + w.summary


def test_epics_own_launcher_is_named_for_fortnite(heroic, pc):  # noqa: F811
    """Epic starts Fortnite on Linux only from its own launcher (D-101). What Easy Anti-Cheat says elsewhere is nothing about the publisher."""
    heroic.ran("Fortnite", title="Fortnite", output=[CRASH])
    bad = W.Checks([], list(W.PLAIN), [], {}, "protected")
    f, w, text = why(heroic.home, checks=bad)
    assert w.cause == "crash" and "security check" not in w.summary
    heroic.ran("Fortnite", title="Fortnite", start=T0 + 500)
    pc.eac("x", prefix=heroic.prefix / "pfx", code=204, words="No anti-cheat module has been found for this game and platform.", opened=T0 + 503, written=T0 + 505)
    f, w, text = why(heroic.home)
    assert (w.cause, w.source) == ("refused", "said") and "Epic's own launcher is the way to play Fortnite on Linux." in w.summary and "publisher" not in text and "Windows" not in w.summary


def test_easy_anti_cheats_own_words_count(heroic, pc):  # noqa: F811
    heroic.ran()
    pc.eac("x", prefix=heroic.prefix / "pfx", code=206, words="Failed to load the anti-cheat module.")
    f, w, _ = why(heroic.home)
    assert w.cause == "refused" and w.source == "said" and w.notify and "Easy Anti-Cheat couldn't load" in w.title


def test_the_game_list_knows_a_game_by_its_stores_title(heroic):
    listed = next(e for e in ENTRIES if W.games.advice(e).kind == "windows" and not e.get("offline_play") and len(e["title"].split()) > 1)
    for runner in ("gog", "legendary", "sideload"):
        heroic.ran("77", runner, title=listed["title"])
        f, w, _ = why(heroic.home)
        assert f.name == listed["title"] and w.cause == "windows" and w.source == "known", runner


def test_nothing_of_the_command_that_heroic_ran_is_shown(heroic, tmp_path):
    heroic.ran(output=[CRASH])
    heroic.says('[INFO]:    [Legendary]:       Abort command "TOKEN=SECRET legendary launch Other"')
    f, w, text = why(heroic.home)
    assert "SECRET" not in text and "SECRET" not in repr(f)


# --- the memory and the graphics card ------------------------------------------------------------------------------------------------------

def test_the_system_closed_the_game_because_the_memory_was_full(heroic, monkeypatch):
    monkeypatch.setattr(W.graphics, "can_read", lambda: True)
    heroic.ran(lasted=900)
    (heroic.home / "Games/Heroic/Quail/GameX-Win64-Shipping.exe").write_text("")
    line = "Out of memory: Killed process 991 ({}) total-vm:20971520kB, anon-rss:12582912kB, file-rss:0kB, shmem-rss:0kB, UID:%d pgtables:30000kB oom_score_adj:200" % os.getuid()
    for name, sure in (("GameX-Win64-Shi", True), ("GameThread", True), ("firefox", False)):          # the second: what a game calls its first thread
        f, w, _ = why(heroic.home, journal(kernel=[(T0 + 895, line.format(name))]))
        assert w.cause == "memory" and w.notify == sure and f.memory.game == sure, name


@pytest.mark.parametrize("launcher, says, not_", (("heroic", "press Stop in Heroic, or say yes", "Steam"), ("epic", "If it doesn't close, say yes", "Steam"), ("steam", "press Stop in Steam, or say yes", "Heroic")))
def test_a_card_that_stopped_during_a_game_names_the_right_launcher(heroic, monkeypatch, launcher, says, not_):
    heroic.ran(lasted=None)
    s = W.read_logs(heroic.home)[1][0]
    s.launcher = launcher
    monkeypatch.setattr(W, "read_logs", lambda home: ([], [s]))
    stop = W.graphics.Stop(float(T0 + 50), float(T0 + 52), "amdgpu", "0000:03:00.0", state="recovered", all=True, words=["ring gfx timeout", "GPU reset succeeded"])
    monkeypatch.setattr(W.graphics, "stops", lambda *a, **k: [stop])
    shown = []
    assert W.check(f"graphics-now-{T0 + 50}-{launcher}-Quail_legendary-{T0}", heroic.home, ENTRIES, lambda p, done: shown.append(P.as_text(p))) == 0
    assert says in shown[0] and not_ not in shown[0]


def test_a_game_without_logs_may_still_run(heroic, monkeypatch):
    heroic.ran(quiet=True)
    s, = W.read_logs(heroic.home)[1]
    for before, says in ((False, "no telling whether it still runs or how it closed."), (True, "no telling how it closed.")):
        monkeypatch.setattr(W, "_started_before", lambda x: before)
        assert says in W.no_end(s, "Game X")


# --- the watcher ---------------------------------------------------------------------------------------------------------------------------

@pytest.fixture
def watcher(heroic, monkeypatch):
    told = []
    monkeypatch.setattr(time, "time", lambda: T0 - 1.0)           # it begins with the login
    w = W.Watcher(heroic.home, told.append)
    for x in ("SETTLE", "RELAUNCH", "QUIET"):
        monkeypatch.setattr(W, x, 0)
    monkeypatch.setattr(time, "time", lambda: T0 + 100.0)
    return w, told


def test_the_watcher_tells_each_end_once(heroic, watcher):
    w, told = watcher
    heroic.ran("Old")
    w.look()
    assert not told and w.runs() is None                                            # it had ended before the login
    log = heroic.ran(lasted=None)
    w.look()
    assert not told and w.runs().app == "Quail_legendary"
    first = w.runs()
    with log.open("a") as f:
        f.write("more of the game's words\n")
    os.utime(log.parent, (T0, T0))
    w.look()
    assert w.runs() is first and not told
    with log.open("a") as f:
        f.write(END + "\n")
    os.utime(log, (T0 + 50, T0 + 50))
    w.look()
    w.look()
    assert [(s.app, s.end) for s in told] == [("Quail_legendary", T0 + 50)] and w.runs() is None
    heroic.ran(start=T0 + 60)
    w.look()
    assert len(told) == 2


def test_a_watcher_that_was_started_again_tells_what_ended_meanwhile(heroic, monkeypatch):
    told = []
    monkeypatch.setattr(W, "SETTLE", 0)
    monkeypatch.setattr(W, "RELAUNCH", 0)
    monkeypatch.setattr(time, "time", lambda: T0 + 100.0)
    heroic.ran("Before", start=T0 - 500, lasted=20)
    heroic.ran(lasted=90)
    w = W.Watcher(heroic.home, lambda s: told.append(s.app))
    w.missed = T0 + 55.0                                          # so far back, for the time in which nobody listened (watch)
    w.look()
    w.look()
    assert told == ["Quail_legendary"]


def test_the_same_for_a_game_of_steams(heroic, pc, monkeypatch):  # noqa: F811
    told = []
    monkeypatch.setattr(W, "SETTLE", 0)
    monkeypatch.setattr(W, "RELAUNCH", 0)
    pc.ran("252490", T0, 90)
    for missed, seen in ((T0 + 95.0, []), (T0 + 55.0, ["252490"])):
        w = W.Watcher(pc.home, lambda s: told.append(s.app))
        w.missed = missed
        w.look()
        assert told == seen


def test_heroic_that_steam_started_is_not_the_game_that_runs(heroic, pc, watcher):  # noqa: F811
    w, told = watcher
    w.look()
    start = steam_lines("3123456789", T0 + 10, 4)[0].replace("/x/.local/share/Steam/ubuntu12_32/reaper", '"/x/reaper" SteamLaunch AppId=9 -- "/opt/Heroic/heroic"')
    pc.log.write_text(start + "\n")
    w.look()
    assert w.runs() is None and [s.is_heroic for _, log in w.steam.values() for s in log.running.values()] == [True]
    heroic.ran(lasted=None)
    w.look()
    assert w.runs().app == "Quail_legendary"


def test_a_copy_of_heroics_folder_that_is_put_back_is_no_news(heroic, watcher):
    w, told = watcher
    heroic.ran("Now", lasted=None)
    w.look()
    for n in range(4):
        heroic.ran(f"Old{n}", start=T0 - 86400 * (n + 1), prefix=False, output=[CRASH], lasted=None if n == 3 else 14)
    w.look()
    assert not told and w.runs().app == "Now_legendary"
    games = heroic.logs / "games"                                 # ... and the whole folder away for one look
    games.rename(heroic.logs / "away")
    w.look()
    (heroic.logs / "away").rename(games)
    w.look()
    assert not told
    heroic.ran("Now", lasted=90)
    w.look()
    assert [s.app for s in told] == ["Now_legendary"]


def test_words_behind_the_end_do_not_tell_it_twice(heroic, watcher, monkeypatch):
    w, told = watcher
    monkeypatch.setattr(W, "SETTLE", 1000)                        # the end still waits for what comes after it
    w.look()
    log = heroic.ran(prefix=False, lasted=60)
    w.look()
    with log.open("a") as f:
        f.write(CRASH + "\n")
    os.utime(log, (T0 + 61, T0 + 61))
    w.look()
    assert not told
    monkeypatch.setattr(W, "SETTLE", 0)
    w.look()
    w.look()
    assert [(s.app, s.signal) for s in told] == [("Quail_legendary", 11)]


def test_the_game_is_over_when_the_players_script_begins(heroic, watcher):
    """Heroic writes the end only after that script, and none at all if the script can't be started."""
    w, told = watcher
    w.look()
    log = heroic.ran(prefix=False, lasted=None)
    w.look()
    assert w.runs() is not None
    for at, lines in ((20, [CRASH, "Running script after Another game (/x)"]), (40, ["Running script after Game X (/x/after.sh)"]), (43, ["saving"]), (100, ["saved"]), (200, [END])):
        with log.open("a") as f:
            f.write("\n".join(lines) + "\n")
        os.utime(log, (T0 + at, T0 + at))
        w.look()
        w.look()
        assert [s.end for s in told] == [T0 + 40] * (at >= 40) and (w.runs() is None) == (at >= 40), at


@pytest.mark.parametrize("size", (100_000, 3_000_000))
def test_a_script_that_writes_a_lot_does_not_start_the_game_again(heroic, watcher, size):
    """A script that copies saved games can list every file, and Heroic writes that into the game's log."""
    w, told = watcher
    w.look()
    log = heroic.ran(prefix=False, lasted=None)
    w.look()
    for at, text in ((40, CRASH + "\nRunning script after Game X (/x/after.sh)\n"), (50, "saves/slot-00001.sav\n" * (size // 21)), (60, "done\n"), (70, END + "\n")):
        with log.open("a") as f:
            f.write(text)
        os.utime(log, (T0 + at, T0 + at))
        w.look()
        w.look()
        assert [s.end for s in told] == [T0 + 40] and w.runs() is None, at
    s, = W.sessions(heroic.home)
    assert s.heroic.script is (size < L.MAX_TAIL) and s.signal == (11 if size < L.MAX_TAIL else None)


@pytest.mark.parametrize("script", ((), ("Running script after Game X (/x/after.sh)",)))
def test_a_game_that_was_started_twice_still_runs_after_the_first_end(heroic, watcher, script):
    """Heroic doesn't keep a player from pressing Play twice for a game that was added by hand, and both starts write into one log."""
    w, told = watcher
    w.look()
    log = heroic.ran("mygame", "sideload", lasted=None)

    def writes(at, *lines):
        with log.open("a") as f:
            f.write("\n".join(lines) + "\n")
        os.utime(log, (T0 + at, T0 + at))
        w.look()
        w.look()
        return [s.end and s.end - T0 for s in told], w.runs() is not None
    w.look()
    assert w.runs() is not None
    assert writes(5, "game 2: already running", *script, END) == ([5], False)
    told.clear()                                                  # the same object stands for the start
    assert writes(9, "game 2: bye") == ([], False)
    assert writes(60, "game 1: still goes on") == ([], True)
    assert writes(64, "game 1: still goes on") == ([], True)
    assert writes(70, *["game 1: still goes on"] * 5000) == ([], True)
    assert writes(90, CRASH, *script) == ([90] if script else [], not script) and (not script or told[0].signal == 11)
    assert writes(95, "saved", END) == ([90 if script else 95], False) and told[0].signal == 11


def test_a_game_that_outlived_heroic_is_not_the_running_one_for_ever(heroic, watcher):
    w, told = watcher
    heroic.ran(lasted=None)
    w.look()
    w.look()
    assert w.runs().app == "Quail_legendary"
    heroic.opened_again(T0 + 30)
    w.look()
    assert w.runs() is None and not told
    later = W.Watcher(heroic.home, print)                        # one that began only then
    later.look()
    assert later.runs() is None
    heroic.ran(start=T0 + 50, lasted=None)
    w.look()
    w.look()
    assert w.runs().start == T0 + 50


def test_heroic_that_was_opened_from_steam_does_not_end_the_game_that_runs(heroic, pc, watcher):  # noqa: F811
    w, told = watcher
    heroic.ran(lasted=None)
    pc.log.write_text("")
    w.look()
    pc.log.write_text("\n".join(x.replace("/x/.local/share/Steam/ubuntu12_32/reaper", '"/opt/Heroic/heroic"') for x in steam_lines("3123456789", T0 + 1, 4)) + "\n")
    w.look()
    assert not told and w.runs().app == "Quail_legendary"


def test_an_end_that_is_still_to_come_hides_no_other(heroic):
    """The PC's clock was ahead when that game ended."""
    soon = int(time.time()) + 5 * 3600
    heroic.ran("Ahead", start=soon)
    heroic.ran()
    assert [s.app for s in W.sessions(heroic.home)] == ["Ahead_legendary", "Quail_legendary"]


def test_the_check_of_a_start_and_of_one_that_is_followed_by_another(heroic, monkeypatch, capsys):
    monkeypatch.setattr(W, "game_entries", lambda explicit=None: ENTRIES)
    shown = []
    heroic.ran(prefix=False, output=[CRASH])
    s = W.sessions(heroic.home)[-1]
    name = W.instance(s)
    assert name == f"heroic-Quail_legendary-{T0}" and W.graphics.INSTANCE.fullmatch(f"graphics-now-5-{name}")
    assert W.check(name, heroic.home, ENTRIES, shown.append, journal()) == 0 and [p.title for p in shown] == ['"Game X" crashed after 14 seconds']
    heroic.ran(start=T0 + 30, lasted=None)
    assert W.check(name, heroic.home, ENTRIES, shown.append, journal()) == 0 and len(shown) == 1 and W.STARTED_AGAIN in capsys.readouterr().out


@pytest.mark.parametrize("command, itself", (
    ("/usr/bin/flatpak run com.heroicgameslauncher.hgl", True), ('"/usr/bin/flatpak" "run" "com.heroicgameslauncher.hgl" "heroic://launch"', True), ("/x/exports/bin/com.heroicgameslauncher.hgl", True),
    ("/opt/Heroic/heroic --no-sandbox", True), ('"/home/u/Apps/Heroic-2.22.4-linux-x86_64.AppImage"', True), ("/home/u/heroic.appimage --x", True), ("/usr/bin/xdg-open heroic://launch/x", True),
    ("/home/u/.var/app/com.heroicgameslauncher.hgl/data/tool", False), ('"/home/u/heroic games/x/game.sh"', False), ("/home/u/Games/Heroic/Quail/quail", False), ("/x/heroic-tales", False)))
def test_heroic_in_steam_is_told_from_a_folder_of_that_name(command, itself):
    assert bool(L.HEROIC_ITSELF.search(command)) == itself


@pytest.mark.parametrize("command", ('"/x/reaper" SteamLaunch AppId=9 -- "/usr/bin/flatpak" run com.heroicgameslauncher.hgl --no-gui "heroic://launch?appName=Quail&runner=legendary"',
                                     '"/x/reaper" SteamLaunch AppId=9 -- "/opt/Heroic/heroic"'))
def test_steams_record_of_heroic_itself_is_no_game(heroic, pc, monkeypatch, capsys, command):  # noqa: F811
    """Heroic can add a game to Steam: then Steam starts Heroic, and Heroic the game. If Heroic is open already, Steam's start of it ends within seconds, while the game runs."""
    app = "3123456789"
    pc.log.write_text("\n".join(x.replace("/x/.local/share/Steam/ubuntu12_32/reaper", command) for x in steam_lines(app, T0 + 1, 4)) + "\n")
    shown = []
    assert W.sessions(heroic.home)[-1].is_heroic
    assert W.check(f"steam-{app}-{T0 + 1}", heroic.home, ENTRIES, shown.append, journal()) == 0 and not shown and "That was Heroic, not a game." in capsys.readouterr().out
    heroic.ran()
    pc.ran(app, T0 + 30, 5)
    pc.log.write_text(pc.log.read_text().replace("/x/common/Game/game.exe", "/x/common/Heroic Tales/heroic.exe"))
    assert not W.sessions(heroic.home)[-1].is_heroic


def test_logs_that_are_no_logs_are_passed_over(heroic, tmp_path):
    games = heroic.logs / "games"
    for name, text in (("a_legendary", ""), ("b_gog", "\n\n"), ("c_gog", "(25:99:99) [INFO]:    Launching \"x\" (gog)\n" + END), ("d_unknown", "x"), ("e_gog", "\0" * 70000)):
        (games / name).mkdir()
        (games / name / "launch.log").write_text(text)
    (games / "f_gog").mkdir()
    os.mkfifo(games / "f_gog/launch.log")
    (games / "g_gog").symlink_to(games / "a_legendary")
    (games / "h_gog").mkdir()
    W.sessions(heroic.home)
    W.Watcher(heroic.home, print).look()


def test_a_log_in_another_form_is_known_as_one(heroic):
    """A new version of Heroic can write other lines. TGOS then has nothing to say about these games, and knows that (KI-445)."""
    known, other = heroic.ran(app="Known"), heroic.ran(app="Other")
    other.write_text('{"time": "2027-01-01T10:00:00Z", "event": "launch", "title": "Other"}\n{"event": "end"}\n')
    logs = L.HeroicLogs()
    assert [s.app for s in logs.look(heroic.home)] == ["Known_legendary"] and logs.unknown == {other}
    assert logs.look(heroic.home) == [] and logs.unknown == {other}
    begun = heroic.ran(app="Begun")
    begun.write_text("")                                         # Heroic has just made the file
    assert logs.look(heroic.home) == [] and logs.unknown == {other}
    heroic.ran(app="Other")
    assert [s.app for s in logs.look(heroic.home)] == ["Other_legendary"] and not logs.unknown and known.exists()


# --- a Windows game that crashes: only Wine writes of it --------------------------------------------------------------------------------------

LAB = Path(__file__).resolve().parents[1] / "evidence/why-game-quit/heroic"
GAMES = "S:\\Games\\Quail\\Quail.exe"
FAULT = "Unhandled page fault on write access to 0000000000000000 at address 0000000140001534"
QUOTED = f'Wine, which runs Windows games here, wrote about Quail.exe: "{FAULT}".'


def wine(program=GAMES, words=FAULT, thread="0160", others=(), modules=0):
    """What Wine writes when PROGRAM crashes while OTHERS run beside it; no list of programs if that is None."""
    says = f"wine: {words} (thread {thread}), starting debugger..."
    return (says,) if program is None else (
        says, "gamemodeauto: dlopen failed", "Unhandled exception: page fault on write access to 0x0000000000000000 in 64-bit code (0x00000140001534).", "Register dump:", " rip:0000000140001534", "Modules:",
        *["PE\t0000000140000000\tDeferred        x"] * modules, "Threads:", "process  tid      prio    name (all IDs are in hex)", "00000030 services.exe", "\t00000034    0     ", *(f"000000f0 {x}" for x in others),
        f"0000015c (D) {program}", f"\t0000{thread}    0 <== ", "\t000001c0    0     ", "0000016c conhost.exe", "System information:", "    Wine build: wine-11.0", "    Host version: 7.3.9")


@pytest.fixture
def quail(heroic):
    """A folder with a game's programs."""
    folder = heroic.home / "Games/Heroic/Quail"
    (folder / "bin").mkdir(parents=True)
    for x in ("bin/Quail.exe", "bin/Quail-Win64-Shipping.exe", "Quail_EAC.exe", "EADesktop.exe", "helper.exe", "Launcher.exe", "start_protected_game.exe", "EasyAntiCheat_EOS_Setup.exe", "CrashReportClient.exe", "rundll32.exe"):
        (folder / x).write_text("")
    return heroic


@pytest.mark.parametrize("name, cause", (("win-crash", "crash"), ("win-plain", "crash"), ("win-normal", "unknown"), ("win-abort", "unknown"), ("win-error", "unknown"), ("win-killed", "unknown"), ("win-stop", "stopped"),
                                         ("win-quit", None), ("lin-crash", "crash"), ("lin-normal", "unknown"), ("lin-script", "crash"), ("lin-refused", "not_started"), ("lin-stop", "stopped"), ("lin-quiet", None)))
def test_the_real_logs_of_the_lab(heroic, monkeypatch, name, cause):
    """What Heroic 2.22.4 wrote in a VM: evidence/why-game-quit/heroic.md. The crash of lin-plain stands only in systemd's list, so it isn't here."""
    monkeypatch.setenv("TZ", "America/Chicago")
    time.tzset()
    try:
        seen = (LAB / "what-the-lab-saw.txt").read_text().partition(f"--- the log of {name}\n")[2].partition("##### ")[0]
        made, ended = (time.mktime(time.strptime(re.search(rf"^{kind}.* (\d{{4}}-\S+ [\d:]+)\.\d+ .*{name}_sideload{rest}$", seen, re.M)[1], "%Y-%m-%d %H:%M:%S")) for kind, rest in (("d", ""), ("-", "/launch.log")))
        d, stand = heroic.logs / f"games/{name}_sideload", heroic.home / "Games/Heroic/Stand"
        for x in (d, stand):
            x.mkdir(parents=True)
        for x in ("standin-game", "standin-game.exe"):
            (stand / x).write_text("")
        (d / "launch.log").write_text((LAB / f"{name}.launch.log").read_text().replace("/var/home/tgos", str(heroic.home)))
        (heroic.logs / "heroic.log").write_text("".join(f"{x}\n" for x in seen.partition("--- heroic.log meanwhile")[2].partition("--- crash records")[0].splitlines() if x.startswith("(")))
        for x, at in ((d / "launch.log", ended), (d, made), (heroic.logs / "heroic.log", ended)):
            os.utime(x, (at, at))
        if cause is None:
            assert not W.sessions(heroic.home)
            return
        f, w, text = why(heroic.home)
        assert w.cause == cause and w.notify == (cause == "crash") and f.session.start == made and "SECRET" not in text and "standin-game.exe crash" not in text
        assert ("Wine, which runs Windows games here, wrote about standin-game.exe: \"Unhandled page fault on write access to 0000000000000000" in text) == (name in ("win-crash", "win-plain"))
    finally:
        monkeypatch.undo()
        time.tzset()


def test_a_crash_that_wine_wrote_of(quail):
    home = quail.home
    for output in (wine(), wine("S:\\Games\\Quail\\QUAIL.EXE"), (*wine(), *["gamemodeauto: dlopen failed"] * 9), (*wine("C:\\windows\\system32\\explorer.exe"), "x", *wine()),
                   (*wine(), *wine("C:\\windows\\system32\\winedbg.exe", thread="0190", words="Unhandled division by zero at address 0000000140001534", modules=100), "x"),
                   wine(others=["Quail_EAC.exe", "EADesktop.exe", "CrashReportClient.exe"]), wine("S:\\Quail\\Quail-Win64-Shipping.exe", others=["Quail.exe"]),
                   (*wine(None, words="Unhandled page fault on read access to 00000000DEADBEEF at address 00006FFFFD172A54"), *wine())):       # one of Wine's own crashed too, before it or after it
        quail.ran(lasted=40, output=output)
        f, w, text = why(home)
        assert w.cause == "crash" and w.notify and w.title.endswith(" crashed after 40 seconds") and FAULT in text and "DEADBEEF" not in text and "doesn't need" not in text and "launcher recorded" not in text and "debugger" not in text, output
    for lasted, long in ((200, "3 minutes"), (7200, "2 hours")):  # Wine's words have no time, so it isn't said that the crash was the end
        quail.ran(title="Rocket League", lasted=lasted, output=wine())
        f, w, text = why(home)
        assert w.cause == "crash" and w.save and not w.notify and w.title.endswith(f" closed after {long}: Quail.exe had crashed") and "If you were just closing it" in text and QUOTED in text
        assert "ordinary crash" not in text
    quail.ran(lasted=40, output=wine(), prefix=False)             # a game's Linux version has no Wine
    assert "Wine" not in why(home)[2]


@pytest.mark.parametrize("lasted, after", ((40, ()), (110, ("Uploaded 12 files",)), (400, ("Uploaded 12 files",))))
def test_the_stop_button_wins_over_a_crash_that_wine_wrote_of(quail, lasted, after):
    """Wine's words have no time, so nobody knows whether that was before it or because of it."""
    quail.ran(lasted=lasted, output=wine(), after=after)
    quail.stop(at=T0 + 39)
    f, w, text = why(quail.home)
    assert w.cause == "stopped" and not w.notify and QUOTED in text


@pytest.mark.parametrize("output", ((*wine("S:\\Quail\\helper.exe"), *["0150:fixme:win:something stub"] * 40), wine("S:\\Quail\\helper.exe", others=["Quail.exe"]),
                                    wine("S:\\Quail\\Quail-Win64-Shipping.exe", others=["Quail.exe", "Quail-Win64-Shipping.exe"]), (*wine(), END, *["another start of it"] * 5)))
def test_a_helper_that_crashed_is_not_the_games_end(quail, output):
    """The game went on, or it ran beside it, or that was another start in the same log."""
    quail.ran(title="Rocket League", lasted=100, output=output)
    f, w, text = why(quail.home)
    assert w.cause != "crash" and not w.notify and "crashed after" not in text
    other = END in output
    assert ("a part of it had crashed" in w.title) != other
    quail.ran(title="Rocket League", lasted=7200, output=output)
    f, w, text = why(quail.home)
    assert w.cause == "normal" and not w.save and ("One of its programs had crashed. Wine, which" in text) != other and ("looks like a normal end" in text) == other


def test_a_helper_that_crashed_and_the_pc_that_woke_up(quail, kernel_log):  # noqa: F811
    """Nobody knows when it crashed, so nothing says that the game did."""
    woke = journal(kernel=[(T0 + 7170.0, "PM: suspend exit")])
    quail.ran(lasted=7200, output=wine("S:\\Quail\\helper.exe"))
    f, w, text = why(quail.home, run=woke)
    assert w.cause == "wake" and w.title.endswith(" closed 30 seconds after the PC woke up")


@pytest.mark.parametrize("program", ("S:\\Quail\\start_protected_game.exe", "S:\\Quail\\Quail_EAC.exe", "S:\\Quail\\EADesktop.exe", "C:\\Program Files (x86)\\EasyAntiCheat_EOS\\EasyAntiCheat_EOS.exe", "S:\\Quail\\EasyAntiCheat_EOS_Setup.exe",
                                     "S:\\Quail\\CrashReportClient.exe", "C:\\windows\\system32\\rundll32.exe", "Z:\\proton\\xalia.exe"))
def test_a_crash_of_another_program_is_not_the_games(quail, program):
    """Of an anti-cheat's own program least of all: nobody says that this looks like an ordinary crash then."""
    quail.ran(title="Fortnite", lasted=30, output=wine(program))
    f, w, text = why(quail.home)
    name = program.rpartition("\\")[2]
    assert w.cause == "unknown" and not w.notify and "crash" not in w.title and "ordinary crash" not in text
    assert f'wrote about {name}: "{FAULT}". ' + ("TGOS didn't find that program in the game's folder." if name == "xalia.exe" else "That isn't the game itself.") in text
    assert name not in text.partition("Details")[0] and "no crash report" not in text
    for lasted in (100, 7200):
        quail.ran(title="Fortnite", lasted=lasted, output=wine(program))
        f, w, text = why(quail.home)
        assert w.cause == "normal" and not w.save and f'wrote about {name}: "' in text and "no crash report" not in text and "looks like" not in text


def test_a_game_that_was_removed_since(quail):
    for lasted in (40, 100):
        quail.ran(lasted=lasted, output=wine())
        shutil.rmtree(quail.home / "Games/Heroic/Quail")
        f, w, text = why(quail.home)
        assert not w.notify and "isn't the game" not in text and "no crash report" not in text and "TGOS didn't find that program in the game's folder." in text


def test_the_memory_was_full_and_wine_wrote_of_a_crash(quail, kernel_log):  # noqa: F811
    full = [(T0 + 7100.0, "oom-kill:constraint=CONSTRAINT_NONE,nodemask=(null)"), (T0 + 7100.0, f"Out of memory: Killed process 77 (firefox) total-vm:9000000kB, anon-rss:4000000kB, file-rss:0kB, shmem-rss:0kB, UID:{os.getuid()} pgtables:1kB oom_score_adj:0")]
    quail.ran(lasted=7200, output=wine())
    f, w, text = why(quail.home, run=journal(kernel=full))
    assert w.cause == "memory" and " closed after 2 hours: the PC's memory was full" in w.title and QUOTED in text
    f, w, text = why(quail.home, run=journal(kernel=[(T0 + 7195.0, "amdgpu 0000:03:00.0: [drm] *ERROR* Not enough memory for command submission!")]))
    assert w.cause == "vram" and " closed after 2 hours: the graphics card's memory was full" in w.title and QUOTED in text


def test_words_of_wines_from_before_the_game(quail):
    """A script of the player's that ran a Windows program before it."""
    quail.ran("a1b2", "sideload", before=["Running script before Game X (/x/b.sh)", *wine()], lasted=100, folder=quail.home / "Games/Heroic/Quail")
    f, w, text = why(quail.home)
    assert w.cause == "normal" and "Wine, which" not in text


def test_a_crash_that_two_wrote_down(quail):
    """No doubt is raised about Wine's words then."""
    quail.ran(lasted=40, output=(*wine(), CRASH))
    texts = [why(quail.home)[2]]
    quail.ran(lasted=40, output=wine())
    texts.append(why(quail.home, run=crash(5, 11, T0 + 39, "Quail.exe", "/x/wine64-preloader"))[2])
    assert all(re.search(r'recorded the crash( of "Quail.exe")? \(signal 11', x) and QUOTED in x and "doesn't need" not in x for x in texts)


def test_the_shells_words_are_the_reason_if_wines_are_about_something_else(quail):
    for output in (wine("S:\\Quail\\helper.exe"), wine(None)):
        quail.ran(lasted=40, output=(*output, *["x"] * 100, CRASH))
        f, w, text = why(quail.home)
        assert w.cause == "crash" and w.notify and f.session.signal == 11
        assert text.index("The game's launcher recorded the crash (signal 11") < text.index("Wine, which runs")


def test_a_script_after_the_game_and_two_records(quail):
    """systemd's list has a helper's crash at the start, with the same number that stands for Wine's words. It isn't the game's end."""
    quail.ran(lasted=7200, output=wine(), after=["x"])
    f, w, text = why(quail.home, run=crash(5, 11, T0 + 30, "helper.exe", "/x/wine64-preloader"))
    assert "after 30 seconds" not in w.title and not w.notify and "The system recorded" not in text


def test_wines_words_behind_the_end_and_cut_off(quail):
    log = quail.ran(lasted=40, output=["hello"])
    with log.open("a") as f:
        f.write("\n".join(wine()) + "\n")
    os.utime(log, (T0 + 41, T0 + 41))
    os.utime(log.parent, (T0, T0))
    assert why(quail.home)[1].cause == "crash"
    quail.ran(lasted=40, output=wine(modules=3000))               # so much between its two parts that only the second one is read
    f, w, text = why(quail.home)
    assert w.cause == "crash" and "Wine, which runs Windows games here, wrote that Quail.exe crashed." in text


@pytest.mark.parametrize("game_first", (True, False))
def test_two_programs_crash_at_the_same_moment(quail, game_first):
    """Both first lines stand before both lists: the thread's number tells which belong together."""
    other = "Unhandled page fault on read access to 00000000DEADBEEF at address 00006FFFFD172A54"
    lists = [wine()[1:], wine("Z:\\proton\\xalia.exe", thread="0150")[1:]]
    quail.ran(lasted=40, output=(*wine(None), *wine(None, words=other, thread="0150"), *lists[not game_first], *lists[game_first]))
    f, w, text = why(quail.home)
    assert w.cause == "crash" and QUOTED in text and "DEADBEEF" not in text


@pytest.mark.parametrize("words, shown", ((FAULT, FAULT), ("Unhandled exception 0xc0000005 at TOKEN=SECRET https://u:p@x.y/?t=1", None), ("\x1b[31mhello", None)))
def test_only_words_of_wines_own_form_are_quoted(quail, words, shown):
    """The same line can come from a game or a mod."""
    quail.ran(lasted=40, output=wine(None, words=words))
    f, w, text = why(quail.home)
    assert w.title.endswith(" closed after 40 seconds: a Windows program had crashed") and not w.notify and "SECRET" not in text and "hello" not in text
    assert (f'wrote: "{shown}".' if shown else "wrote that a Windows program crashed.") in text
    quail.ran(lasted=4000, output=wine(None, words=words))
    assert "A Windows program had crashed. Wine, which" in why(quail.home)[2]


def test_a_hostile_log_costs_no_time(quail):
    for line in ("wine: " + "a (thread " * 6000, "0000015c (D) x" + " " * 60000 + "x", "wine: U" + "n" * 60000):
        begun = time.perf_counter()
        assert L.wine_crashes(["Threads:", *[line[:L.MAX_LINE]] * 40]) is not None
        assert time.perf_counter() - begun < 2
    many = ["wine: Unhandled page fault (thread 0160), starting debugger...", "Threads:", "0000015c (D) Quail.exe"] * 3000
    begun = time.perf_counter()
    assert L.wine_said(many, L.Heroic(folder=quail.home / "Games/Heroic/Quail")).program == "Quail.exe"
    assert time.perf_counter() - begun < 2


# --- beside the notices for any other program (D-405) ---------------------------------------------------------------------------------------------

HGL = "com.heroicgameslauncher.hgl"
UNIT = f"app-flatpak-{HGL}-4711.scope"
RUNS = {UNIT: ("active", 0, "")}


@pytest.fixture
def both(monkeypatch, any_pc):  # noqa: F811
    """A PC with Heroic in its menu, a Linux game of its own that began 100 seconds ago, and what the system wrote down."""
    pc = any_pc
    monkeypatch.setattr(any_program.X, "OF_PLAYER", re.compile(re.escape(str(pc.home))))
    any_program.as_installed(monkeypatch, pc)
    pc.menu(HGL, "Heroic Games Launcher", "flatpak/exports/share/applications", "Categories=Game;", f"/usr/bin/flatpak run --command=heroic-run --file-forwarding {HGL} @@u %u @@")
    monkeypatch.setattr(L, "pc_started", lambda: NOW - 7200)
    pc.heroic, pc.began = Heroic(pc.home), NOW - 100
    pc.game = str(pc.home / "Games/Heroic/Quail/quail.x86_64")
    pc.crash = lambda at=NOW, **k: any_program.dump(**{"unit": UNIT, "comm": "quail.x86_64", "exe": pc.game, "at": at, **k})
    pc.ran = lambda lasted=100.0, **k: pc.heroic.ran(prefix=False, start=pc.began, lasted=lasted, **k)
    return pc


def told(pc, *rows, **k):
    return [p.title for p in pc.check(*rows, **k)]


def test_the_crash_of_a_game_of_heroics_is_told_once(both, capsys):
    both.ran()
    assert told(both, both.crash(), units=RUNS) == [] and "the game's own report says it" in capsys.readouterr().out
    got = []
    assert W.check(f"heroic-Quail_legendary-{int(both.began)}", both.home, ENTRIES, lambda p, *_: got.append(p.title), both.journal, lambda _: None) == 0
    assert got == ['"Game X" crashed after 100 seconds']
    assert told(both, both.crash(), units=RUNS) == [] and [p.title for p in both.saved()] == got


def test_a_crash_after_hours_of_play_is_told_too(both):
    """As for a game of Steam's: the system recorded it, and it was not while the game was closing."""
    both.began = NOW - 5000
    both.ran(5000.0)
    both.journal = any_program.journalctl(both.crash())
    f, w, _ = why(both.home, both.journal)
    assert w.cause == "crash" and w.notify and f.signal == 11
    f, w, _ = why(both.home, any_program.journalctl(both.crash(at=NOW + 20)))       # what the game left behind crashed only then
    assert w.cause == "normal" and f.signal == 0


def test_a_game_that_crashed_when_heroic_was_gone_too(both):
    """Then Heroic never writes the end into the game's log."""
    both.ran(None)
    said = both.check(both.crash())
    assert [p.title for p in said] == ['"Game X" crashed'] and "Heroic had started it." in said[0].summary


@pytest.mark.parametrize("words", ("[INFO]:    [Backend]:         Trying to kill Quail", "[INFO]:    [Backend]:         Trying to kill legendary", "[INFO]:    [Backend]:         Ending Quail"))
def test_a_game_that_crashed_because_heroic_was_closed_is_told_nobody(both, words):
    """Heroic ends the games that it has started, and some crash on that."""
    both.ran(None)
    both.heroic.says(words, at=NOW - 1)
    assert told(both, both.crash()) == []


def test_a_program_of_a_game_that_goes_on_is_told_nobody(both):
    """Heroic writes the end down as soon as the game has ended. As long as Heroic runs and there is none, the game goes on."""
    both.ran(None)
    slept = []
    assert told(both, both.crash(), units=RUNS, sleep=slept.append) == [] and 60 <= sum(slept) <= 150
    assert LAST(both.home, run=both.journal, ask=any_program.systemd(units=RUNS)) is None


def test_the_end_of_a_game_comes_into_its_log_a_moment_after_the_crash(both, capsys):
    both.ran(None)
    assert told(both, both.crash(), units=RUNS, sleep=lambda _: both.ran(101.0)) == [] and "the game's own report says it" in capsys.readouterr().out


@pytest.mark.parametrize("unit, title", ((UNIT, []), ("app-quail.x86_64@0123456789abcdef0123456789abcdef.service", ['"quail.x86_64" crashed'])))
def test_what_a_game_left_behind_is_told_nobody_but_a_start_without_heroic_is(both, unit, title):
    both.began = NOW - 4000
    both.ran(400.0)
    assert told(both, both.crash(unit=unit), units=RUNS) == title


def test_a_start_that_the_pc_did_not_survive_is_over(both):
    """Its log never gets an end. What crashes days later in the game's folder was started in another way."""
    both.began = NOW - 90000
    both.ran(None)
    assert told(both, both.crash(unit="app-quail.x86_64@0123456789abcdef0123456789abcdef.service")) == ['"quail.x86_64" crashed']


def test_a_log_in_a_new_form_leaves_the_systems_word(both, monkeypatch, capsys):
    """D-406: the crash is told as that of any other program, and `tgos why` says that Heroic's logs can't be read."""
    log = both.ran(None)
    assert not L.heroic_unread(both.home)
    log.write_text("2030-01-01 game=Quail started\nhello\n")
    said = both.check(both.crash(), units=RUNS)
    assert [p.title for p in said] == ['"quail.x86_64" crashed'] and "Heroic Games Launcher had started it." in said[0].summary
    assert L.heroic_unread(both.home) and W.UNREAD_HEROIC in any_program.games.why(monkeypatch, capsys, "--home", str(both.home))[1].out
    both.heroic.ran("Other", start=NOW)                          # the newest one counts: an old game's log can be from a version of Heroic that wrote it in yet another way
    os.utime(log, (NOW - 9000,) * 2)
    assert not L.heroic_unread(both.home)


@pytest.mark.parametrize("comm, summary", (("gamescope-wl", "switch everything there off"), ("wineserver", "pick another Wine Version")))
def test_a_program_around_a_game_of_heroics_took_it_with_it(both, comm, summary):
    both.ran()
    row = both.crash(comm=comm, exe=f"/usr/lib/extensions/vulkan/gamescope/bin/{comm}")
    assert told(both, row, units=RUNS) == []
    f, w, text = why(both.home, both.journal)
    assert f.around_it == comm and w.notify and f'"{comm}" crashed' in w.title and summary in w.summary and "Steam" not in w.summary + " ".join(w.todo)


# ... and what a review of the two parts together found

NUMBER = "3123456789"                                            # Steam's for Heroic, which the player added to it
IN_STEAM = f"app-steam-app{NUMBER}-5000.scope"
HOURS_AGO, MODS = NOW - 3000, "app-modmanager@0123456789abcdef0123456789abcdef.service"


def own_check(pc, *rows, game="Quail_legendary", began=None):
    """The notices of the check of a game's end."""
    got = []
    if rows:
        pc.journal = any_program.journalctl(*rows)
    W.check(f"heroic-{game}-{int(began or pc.began)}", pc.home, ENTRIES, lambda p, *_: got.append(p.title), pc.journal, lambda _: None)
    return got


def from_steam(pc, lasted=None, start=HOURS_AGO, code=0):
    """Steam's log of Heroic, which was opened from it. LASTED None: it runs."""
    lines = [x.replace("/x/.local/share/Steam/ubuntu12_32/reaper", '"/opt/Heroic/heroic"') for x in steam_lines(NUMBER, start, lasted or 0, code)]
    pc.log.write_text("\n".join(lines[:2] if lasted is None else lines) + "\n")
    return {IN_STEAM: ("active", 0, "")} if lasted is None else {}


@pytest.mark.parametrize("again, late", ((12, 25.0), (4, 1.0)))
def test_a_crash_before_the_game_was_started_again_is_not_told_as_a_programs(both, capsys, again, late):
    """Heroic begins a new log then, and the one of the start that crashed is the older one of the two."""
    both.began = NOW - 90
    both.ran(90.0, output=[CRASH])
    row = both.crash(took=late)
    if again == 12:
        assert own_check(both, row) == ['"Game X" crashed after 90 seconds']
    first, both.began = both.began, NOW + again
    log = both.ran(None)
    assert told(both, row, units=RUNS) == [] and own_check(both, began=first) == []
    log.write_text(log.read_text() + END + "\n")                 # that one is over too
    os.utime(log, (both.began + 5,) * 2)
    assert told(both, row, units=RUNS) == []
    assert told(both, both.crash(at=NOW - 200), units=RUNS) == ['"quail.x86_64" crashed']        # before both


def test_the_start_before_the_last_one_is_read_from_its_log(both):
    both.began = NOW - 5000
    log = both.ran(700.0, before=("a script's words",))
    both.began = NOW - 4000
    both.ran(None)
    s, = W.read_logs(both.home)[1]
    b = L.heroic_before(s)
    assert (b.app, b.start, b.end, b.heroic.title) == ("Quail_legendary", NOW - 5000, NOW - 4300, "Game X")
    older = log.with_name("launch.log.old")
    older.write_text(older.read_text().replace(END + "\n", ""))
    os.utime(older, (NOW - 4400,) * 2)
    assert L.heroic_before(s).end == NOW - 4400                  # Heroic was gone before that game
    both.ran(None, quiet=True)
    both.ran(None)
    assert L.heroic_before(s) is None
    older.unlink()
    assert L.heroic_before(s) is None


@pytest.mark.parametrize("flatpak", (True, False))
def test_a_tool_in_the_games_folder_is_not_the_game(both, monkeypatch, flatpak):
    """A manager for its mods, started from the file manager while the game runs. The game's own crash is still told later."""
    units = RUNS
    if not flatpak:
        (both.home / LOGS).rename(both.home / "gone")
        both.heroic = Heroic(both.home, L.HEROIC_HOMES[1])
        units = {"app-heroic@0123456789abcdef0123456789abcdef.service": ("active", 0, "")}
    both.ran(None)
    tool = both.crash(unit=MODS, comm="modmanager", exe=str(both.home / "Games/Heroic/Quail/modmanager"))
    slept = []
    assert told(both, tool, units=units, sleep=slept.append) == ['"modmanager" crashed'] and sum(slept) < 30
    assert [x.name for x in LAST(both.home, run=both.journal, ask=any_program.systemd(units=units))[0]] == ['"modmanager"']
    both.ran(100.0, output=[CRASH])
    assert own_check(both, both.crash(pid=900, unit=next(iter(units)))) == ['"Game X" crashed after 100 seconds']


def test_a_program_in_the_downloads_is_not_the_game_that_lies_there(both, monkeypatch):
    downloads = both.home / "Downloads"
    monkeypatch.setattr(L, "IN_A_HOME", re.compile(re.escape(str(both.home)) + "/([^/]+)"))
    both.ran(None, app="a1b2", runner="sideload", folder=downloads)
    both.heroic.says("[INFO]:    [Backend]:         Trying to kill game", at=NOW - 50)          # Heroic was closed during the game, so its log never gets an end
    assert told(both, both.crash(unit="app-converter@0123456789abcdef0123456789abcdef.service", comm="converter", exe=str(downloads / "converter"))) == ['"converter" crashed']


@pytest.mark.parametrize("unit", (UNIT, IN_STEAM))
@pytest.mark.parametrize("exe, output", (("/tmp/.mount_quail1Aq7Zk/usr/bin/quail", CRASH), ("{home}/Games/Quail/quail.x86_64", "quail.sh: line 3:   153 Segmentation fault         (core dumped) ./Quail/quail.x86_64")))
def test_a_game_that_does_not_lie_in_heroics_folder_is_told_once(both, monkeypatch, unit, exe, output):
    """An AppImage runs from a folder of its own, and a script can start a game that lies elsewhere: the shell's line at the end says that it crashed."""
    monkeypatch.setattr(L, "IN_A_HOME", re.compile(re.escape(str(both.home)) + "/([^/]+)"))
    units = RUNS if unit == UNIT else from_steam(both)
    both.began = NOW - 5000
    both.ran(5000.0, app="a1b2", runner="sideload", title="Quail", folder=both.home / "Games", output=[output])
    row = both.crash(unit=unit, comm="quail", exe=exe.format(home=both.home))
    assert told(both, row, units=units) == [] and own_check(both, game="a1b2_sideload") == ['"Quail" crashed after 83 minutes']
    before = both.crash(unit=unit, comm="helper", exe="/tmp/.mount_quail1Aq7Zk/usr/bin/helper", at=NOW - 1000)
    assert told(both, before, units={}) == ['"helper" crashed']          # not at the end
    assert told(both, both.crash(unit=unit, comm="other", exe="/tmp/.mount_x/other", sig=6), units={}) == ['"other" crashed']       # with another signal


@pytest.mark.parametrize("before", ("quiet", "from Steam", "opened again", "from Steam and over"))
def test_a_start_without_an_end_hides_no_stop_of_the_graphics_card(both, before):
    both.menu("org.mozilla.firefox", "Firefox", "flatpak/exports/share/applications", "Categories=Network;WebBrowser;")
    if before.startswith("from Steam"):
        from_steam(both, 3001 if "over" in before else None)
    else:
        both.heroic.ran(start=HOURS_AGO, lasted=None, quiet=before == "quiet", prefix=False)
    if before == "opened again":
        both.heroic.opened_again(NOW - 1000)
    w = W.Watcher(both.home, print)
    w.look()
    assert w.runs() is None                                      # so nobody else tells of the card
    assert told(both, any_program.dump(), *(any_program.kernel(x, NOW - 5 + n) for n, x in enumerate(any_program.HANG))) == ["Firefox crashed: the graphics card stopped responding"]


@pytest.mark.parametrize("shortcut", (False, True))
@pytest.mark.parametrize("runs", (False, True))
def test_heroic_from_steam_that_crashes_is_told_as_a_program(both, capsys, runs, shortcut):
    """No game's report tells that. SHORTCUT: Steam's log doesn't have Heroic, but its list of the programs that the player added does."""
    units = from_steam(both, None if runs else 3000, code=139)
    if shortcut:
        from test_why_game import shortcuts_of
        both.log.write_text("")
        file = shortcuts_of(both, ("Heroic", "/opt/Heroic/heroic"))
        number = next(n for n, _ in L.shortcuts(both.home))
        assert file.exists() and L.heroics_in_steam(both.home) == {str(number)}
        unit = f"app-steam-app{number}-5000.scope"
        units = {unit: ("active", 0, "")} if runs else {}
    else:
        unit = IN_STEAM
    said = both.check(both.crash(unit=unit, comm="heroic", exe="/opt/Heroic/heroic"), units=units)
    assert [p.title for p in said] == ([] if runs else ["Heroic crashed"])        # one of its own processes, and it goes on
    if not runs:
        assert [x.name for x in LAST(both.home, run=both.journal, ask=any_program.systemd())[0]] == ["Heroic"]


@pytest.mark.parametrize("runs", (False, True))
@pytest.mark.parametrize("log", ("quiet", "unknown", "in the downloads", "none"))
def test_a_game_in_steams_unit_for_heroic_that_no_log_tells_of(both, monkeypatch, runs, log):
    """D-401: a crash that Heroic's logs don't explain is told as that of any other program, wherever Heroic was opened."""
    units = from_steam(both, None if runs else 3000)
    if log == "in the downloads":
        monkeypatch.setattr(L, "IN_A_HOME", re.compile(re.escape(str(both.home)) + "/([^/]+)"))
        both.ran(100.0, app="a1b2", runner="sideload", folder=both.home / "Downloads")
        both.game = str(both.home / "Downloads/quail.x86_64")
        assert told(both, both.crash(unit=IN_STEAM), units=units) == [] and own_check(both, game="a1b2_sideload") == ['"Game X" crashed after 100 seconds']
        return
    if log != "none":
        file = both.ran(None, quiet=log == "quiet")
    if log == "unknown":
        file.write_text("2030-01-01 game=Quail started\nhello\n")
    said = both.check(both.crash(unit=IN_STEAM), units=units)
    assert [p.title for p in said] == ['"quail.x86_64" crashed'] and "Heroic had started it." in said[0].summary


def test_the_desktops_crash_is_told_when_only_heroic_ended_with_it(both):
    from_steam(both, 3001)
    title, = told(both, any_program.dump(unit="plasma-kwin_wayland.service", comm="Xwayland", exe="/usr/bin/Xwayland"))
    assert title.startswith("A part of the desktop crashed")


def test_heroic_that_outlived_steam_is_no_game_either(both, monkeypatch, capsys):
    """Then Steam's log has no end of it, and systemd's records stand in: they don't say that it was Heroic."""
    from_steam(both)
    both.ran(100.0, output=[CRASH])
    of_the_unit = [{"_UID": str(os.getuid()), "USER_UNIT": IN_STEAM, "MESSAGE": f"{IN_STEAM}: x", "MESSAGE_ID": kind.partition("=")[2], "__REALTIME_TIMESTAMP": str(int(at * 1e6))}
                   for kind, at in ((L.UNIT_STARTED, HOURS_AGO), (L.UNIT_USED, NOW + 2))]
    assert told(both, both.crash(unit=IN_STEAM), *of_the_unit) == [] and own_check(both) == ['"Game X" crashed after 100 seconds']
    s, = L.unwritten(both.home, NOW - 86400, NOW + 5, both.journal)
    assert s.is_heroic and s.by_system
    got = []
    assert W.check(f"steam-{NUMBER}-{int(NOW + 2)}", both.home, ENTRIES, lambda p, *_: got.append(p), both.journal, lambda _: None) == 0
    assert not got and "That was Heroic, not a game" in capsys.readouterr().out
    monkeypatch.setattr(L, "unwritten", lambda *_a, **_k: [s])
    assert "Game X" in any_program.games.why(monkeypatch, capsys, "--home", str(both.home))[1].out


def test_a_program_around_a_game_without_logs(both):
    both.ran(None, quiet=True)
    assert told(both, both.crash(comm="gamescope-wl", exe="/usr/lib/extensions/vulkan/gamescope/bin/gamescope-wl"), units=RUNS) == ['"gamescope-wl" crashed']


def test_a_game_that_outlived_its_log(both):
    """What Heroic had started was over after two seconds, and had left the game running."""
    both.began = HOURS_AGO
    both.ran(2.0)
    assert told(both, both.crash(), units=RUNS) == ['"quail.x86_64" crashed']


@pytest.mark.parametrize("comm, more, cause", (("quail.x86_64", None, "crash"), ("gamescope-wl", None, "crash"), ("wineserver", None, "crash"), ("quail.x86_64", "Not enough memory for command submission!", "vram"),
                                               ("quail.x86_64", "PM: suspend exit", "wake")))
def test_no_notice_of_any_crash_if_somebody_may_have_pressed_stop(both, comm, more, cause):
    both.ran()
    rows = both.crash(comm=comm, **({} if comm.startswith("quail") else {"exe": f"/usr/bin/{comm}"})), *([any_program.kernel(f"amdgpu: {more}" if "submission" in more else more, NOW - 3)] if more else [])
    both.journal = any_program.journalctl(*rows)
    assert why(both.home, both.journal)[1].notify
    both.heroic.says("[INFO]:    [Backend]:         Ending Quail", at=NOW - 1)
    f, w, _ = why(both.home, both.journal)
    assert w.cause == cause and f.session.heroic.perhaps and not w.notify and w.save


def test_heroic_that_ended_without_steams_word_does_not_hide_the_game_that_runs(heroic, pc, watcher):  # noqa: F811
    w, _ = watcher
    heroic.ran(lasted=None)
    pc.log.write_text("")
    w.look()
    from_steam(pc, start=T0 + 1)
    w.look()
    w.forget(NUMBER)
    assert w.runs().app == "Quail_legendary"
