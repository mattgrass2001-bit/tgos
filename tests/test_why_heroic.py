"""`tgos why` for the games of Heroic (E-800, D-400): src/tgos/gamelogs.py and src/tgos/whygame.py.

The logs are those that Heroic 2.22.4 wrote for stand-ins of games (evidence/why-game-quit/heroic.md), with other names and folders. The logs' times are set by the tests: Heroic writes no
date, so the times of its files count."""
from __future__ import annotations

import json
import os
import time
import types

import pytest

from test_why_game import ENTRIES, T0, journal, pc, steam_lines  # noqa: F401
from tgos import gamelogs as L
from tgos import problems as P
from tgos import whygame as W

LOGS = L.HEROIC_HOMES[0]
END = "============= End of log ============="
CRASH = './gamemoderun: line 46:   153 Segmentation fault         /usr/bin/gamemoderun "$@"'
MANGOHUD = ("Launch aborted: Mangohud is enabled, but `mangohud` executable could not be found on $PATH. Make sure to install Mangohud's flatpak package with runtime 26.08 and restart Heroic.")


def clock(at: float) -> str:
    """The time of day as the Flatpak writes it: without a date, and in UTC."""
    return time.strftime("(%H:%M:%S)", time.gmtime(at))


class Heroic:
    """Heroic's logs in a home directory."""

    def __init__(self, home, base=LOGS):
        self.home, self.logs = home, home / base
        (self.logs / "games").mkdir(parents=True)

    def says(self, *lines: str, at: float = T0) -> None:
        with (self.logs / "heroic.log").open("a") as f:
            f.writelines(f"{clock(at)} {x}\n" for x in lines)

    def ran(self, app="Quail", runner="legendary", title="Game X", start=T0, lasted: float | None = 14, output=("game says hello",), prefix=True, quiet=False, folder=None, error=""):
        """One start of a game. LASTED None: it has not ended."""
        d, folder = self.logs / f"games/{app}_{runner}", folder or self.home / "Games/Heroic" / app
        d.mkdir(exist_ok=True)
        folder.mkdir(parents=True, exist_ok=True)
        log, t = d / "launch.log", clock(start)
        if log.exists():
            log.replace(d / "launch.log.old")
        settings = {"preferSystemLibs": False, "enviromentOptions": [{"key": "TOKEN", "value": "SECRET"}], **({"winePrefix": str(self.prefix)} if prefix else {})}
        head = [f'{t} [INFO]:    Launching "{title}" ({runner})', f"{t} [INFO]:    Native? {str(not prefix).lower()}", f"{t} [INFO]:    Installed in: {folder} ", "",
                f"{t} [INFO]:    System Info: ", "GPUs:", "", f"{t} [INFO]:    Game Settings: {json.dumps(settings, indent=2)} ", f" Stored at: {self.home}/x.json ", ""]
        body = [f"{t} [ERROR]:   {error}"] if error else [f"{t} [INFO]:    Launching {title}: TOKEN=SECRET /app/bin/legendary launch {app}", *output]
        if quiet:
            head, body = [f"{t} [WARNING]: IMPORTANT: Logs are disabled", f"{t} [WARNING]: Enable verbose logs in Game's settings > Advanced tab > 'Enable verbose logs' before reporting an issue."], []
        log.write_text("\n".join([*head, *body, *([END] if lasted is not None and not quiet else [])]) + "\n")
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
    """Heroic writes its log of an update or a repair into the same folder: then the time of day in the log counts, in this PC's zone or in UTC."""
    log = heroic.ran(lasted=4000)
    os.utime(log.parent, (T0 + 900.0 * 77 + 300,) * 2)
    s, = W.sessions(heroic.home)
    assert s.start == T0 and s.end == T0 + 4000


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
    heroic.ran(lasted=900, output=["[cli] ERROR: no such map"])
    assert why(heroic.home)[1].cause == "normal"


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
    for name, sure in (("GameX-Win64-Shi", True), ("firefox", False)):
        f, w, _ = why(heroic.home, journal(kernel=[(T0 + 895, line.format(name))]))
        assert w.cause == "memory" and w.notify == sure and f.memory.game == sure, name


# --- the watcher ---------------------------------------------------------------------------------------------------------------------------

@pytest.fixture
def watcher(heroic, monkeypatch):
    told = []
    w = W.Watcher(heroic.home, told.append)
    for x in ("SETTLE", "RELAUNCH", "QUIET"):
        monkeypatch.setattr(W, x, 0)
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
