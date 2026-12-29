"""Any program that crashes gets one notice in plain words (src/tgos/whyprogram.py; E-810, D-405).

The journal is a stand-in that knows the matches, times and fields that the code asks journalctl for. Its records have the fields that systemd 262 writes; what a real desktop writes is tried in
the lab (lab/edge-cases.py). Nothing of the PC that runs the tests is read."""
from __future__ import annotations

import datetime as dt
import fnmatch
import importlib.util
import json
import os
import re
import subprocess
import time
import types
from pathlib import Path

import pytest
import test_why_game as games
from test_login_notice import fakes
from test_why_game import ENTRIES, epic_lines, steam_lines, zulu
from test_why_game import pc as quiet  # noqa: F401  (a fixture)

from tgos import cli, graphics
from tgos import gamelogs as L
from tgos import problems as P
from tgos import whygame as W
from tgos import whyprogram as X
from tgos.dashboard import notice

NOW = float(int(time.time())) - 60


@pytest.fixture(autouse=True)
def _it_is_a_minute_after_now(monkeypatch):
    """NOW is a minute before pytest read this file. In a run of all tests the first of these comes up to an hour later, and then a crash was too old or a start in the future was not in the future anymore (E-460)."""
    clock, late = time.time, time.time() - 60 - NOW
    monkeypatch.setattr(time, "time", lambda: clock() - late)


REPO = Path(__file__).resolve().parent.parent
HEX = "0123456789abcdef0123456789abcdef"
FIREFOX = "app-flatpak-org.mozilla.firefox-4711.scope"
LAST, UNSEEN, UNITS = X.last, X.unseen, L.seen_by_systemd    # the fixture of test_why_game puts stand-ins there


def dump(pid=100, sig=11, unit=FIREFOX, comm="firefox", exe="/app/lib/firefox/firefox", at=NOW, took=1.0, uid=None, said="", trace=(), code=None):
    """One record of systemd-coredump."""
    calls = "".join(f"                #{n}  0x00007f0000000000 {'n/a' if n else 'raise'} ({lib} + 0x1234)\n" for n, lib in enumerate(trace))
    message = said or f"Process {pid} ({comm}) of user {os.getuid()} dumped core.\n\nStack trace of thread {pid}:\n{calls}\nStack trace of thread 9:\n                #0  0x00007f0000000000 poll (libother.so + 0x1)\n"
    return {"MESSAGE_ID": L.COREDUMP.partition("=")[2], "COREDUMP_UID": str(os.getuid()), "_UID": str(os.getuid() if uid is None else uid), "COREDUMP_PID": str(pid), "COREDUMP_SIGNAL": str(sig),
            "COREDUMP_USER_UNIT": unit, "COREDUMP_COMM": comm, "COREDUMP_EXE": exe, "COREDUMP_TIMESTAMP": str(int(at * 1e6)), "__REALTIME_TIMESTAMP": str(int((at + took) * 1e6)), "MESSAGE": message,
            **({} if code is None else {"COREDUMP_CODE": str(code)})}


def said(unit, text, at=NOW - 0.5):
    return {"_UID": str(os.getuid()), "_SYSTEMD_USER_UNIT": unit, "__REALTIME_TIMESTAMP": str(int(at * 1e6)), "MESSAGE": text}


def kernel(text, at=NOW - 5):
    return {"_TRANSPORT": "kernel", "__REALTIME_TIMESTAMP": str(int(at * 1e6)), "MESSAGE": text, "_BOOT_ID": "a" * 32}


def journalctl(*rows):
    """What journalctl prints for these records: its matches, times, limits and fields, as far as the code uses them."""
    asked = []

    def run(argv, **_k):
        asked.append(argv)
        assert argv[0] == "journalctl"
        opts = dict(a[2:].split("=", 1) if "=" in a else (a[2:], "") for a in argv[1:] if a.startswith("--"))
        wants = [[a.split("=", 1) for a in some.split("\n") if a] for some in "\n".join(a for a in argv[1:] if not a.startswith("--")).split("+")]
        found = []
        for r in rows:
            at = int(r["__REALTIME_TIMESTAMP"]) / 1e6
            fits = lambda want: all(str(r.get(k)) in [v for x, v in want if x == k] for k, _ in want)  # noqa: B023, E731
            if any(map(fits, wants)) and float(opts["since"].lstrip("@")) <= at <= float(opts["until"].lstrip("@")) and re.search(opts.get("grep", ""), r["MESSAGE"]):
                found.append(r)
        found.sort(key=lambda r: int(r["__REALTIME_TIMESTAMP"]), reverse="reverse" in opts)
        found = found[:int(opts.get("lines", "1000").lstrip("+"))]
        keep = opts["output-fields"].split(",")
        big = "all" in opts
        out = "".join(json.dumps({k: (v if big or len(v) < 4096 else None) for k, v in r.items() if k in keep or k in ("__REALTIME_TIMESTAMP", "_BOOT_ID")}) + "\n" for r in found)
        return types.SimpleNamespace(returncode=0 if found or "grep" not in opts else 1, stdout=out, stderr="")
    run.asked = asked
    return run


def systemd(**units):
    """What systemctl --user show says: unit -> (ActiveState, ExecMainPID, SourcePath, when it began). A unit that is gone is inactive. For a pattern it tells of each unit that is there."""
    def run(argv, **_k):
        assert argv[:3] == ["systemctl", "--user", "show"]
        has = units.get("units", {})
        asked = [u for x in argv[argv.index("--") + 1:] for u in ([y for y in has if fnmatch.fnmatchcase(y, x)] if "*" in x else [x])]
        each = [(*has.get(u, ("inactive", 0, "")), 0.0)[:4] for u in asked]
        by = lambda at: int(1e6 * (time.monotonic() - time.time() + at)) if at else 0  # noqa: E731
        when = lambda at: (f"@{int(at)}" if "--timestamp=unix" in argv else time.ctime(at)) if at else ""  # noqa: E731
        return types.SimpleNamespace(returncode=0, stdout="\n".join(f"ActiveState={state}\nExecMainPID={pid}\nSourcePath={source}\nActiveEnterTimestampMonotonic={by(at)}\nInactiveExitTimestamp={when(at)}\n"
                                                                   for state, pid, source, at in each), stderr="")
    return run


class Pc(games.Pc):
    def menu(self, app, name, folder=".local/share/applications", more="", command=""):
        f = self.home / folder / f"{app}.desktop"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(f"[Desktop Entry]\nType=Application\nName={name}\nName[de]=Anders\nExec={command or app}\n{more}\n[Desktop Action new]\nName=New window\n")
        return f

    def check(self, *rows, units=None, first=None, last=None, sleep=lambda _: None):
        """The notices that a check of these records shows."""
        got = []
        stamps = [int(int(r["__REALTIME_TIMESTAMP"]) / 1e6) for r in rows if "COREDUMP_PID" in r] or [int(NOW)]
        m = X.INSTANCE.fullmatch(f"program-{first or min(stamps)}-{last or max(stamps)}")
        self.journal = journalctl(*rows)
        assert X.check(m, self.home, lambda p, sent=None: got.append(p), self.journal, systemd(units=units or {}), sleep) == 0
        return got

    def saved(self):
        return P.read_folder(P.user_dir(self.home), os.geteuid())[0]


@pytest.fixture
def pc(quiet, monkeypatch):  # noqa: F811
    monkeypatch.setattr(X, "last", LAST)
    monkeypatch.setattr(X, "unseen", UNSEEN)
    monkeypatch.setattr(L, "seen_by_systemd", UNITS)
    monkeypatch.setattr(graphics, "can_read", lambda: True)
    monkeypatch.setattr(L, "since_the_pc_started", lambda at: at > time.time() - 7200)      # GitHub's machines start a minute before the tests, after the games in here
    # The app menus of the PC that runs the tests are not read: those of the image and of the system's Flatpaks lie below the test's own folder.
    monkeypatch.setattr(X, "menus", lambda home, env=None: [home / ".local/share/applications", home / "flatpak/exports/share/applications", home / "usr/applications"])
    quiet.__class__ = Pc
    return quiet


def as_installed(monkeypatch, pc):
    """Entries below `usr` and `flatpak` count as those of the image and of the system's Flatpaks."""
    real = X.entry
    def entry(file, app):
        found = real(file, app)
        if found and str(file).startswith(str(pc.home / "usr")):
            found.file = "/usr/share/applications/" + file.name
        elif found and str(file).startswith(str(pc.home / "flatpak")):
            found.file = "/var/lib/flatpak/exports/share/applications/" + file.name
        return found
    monkeypatch.setattr(X, "entry", entry)


@pytest.fixture
def firefox(pc, monkeypatch):
    as_installed(monkeypatch, pc)
    pc.menu("org.mozilla.firefox", "Firefox", "flatpak/exports/share/applications", "Categories=Network;WebBrowser;")
    return pc


# --- the plain case -------------------------------------------------------------------------------------------------------------------------------------

def test_a_program_that_no_launcher_knows_gets_one_notice(firefox):
    told = firefox.check(dump())
    assert [p.title for p in told] == ["Firefox crashed"] and told[0].kind == "program"
    at = time.strftime("%H:%M", time.localtime(NOW))
    assert told[0].summary == f"It hit an error at {at} and had to stop. Start it again. If it keeps crashing, look for an update of it, or install it again. If you were just closing it, nothing's wrong."
    text = P.as_text(told[0])
    assert "the system recorded its crash (signal 11: the program used a wrong memory address)." in text and 'The file that crashed: "/app/lib/firefox/firefox".' in text
    assert "run coredumpctl info 100 in Terminal" in text
    assert [p.id for p in firefox.saved()] == [told[0].id]


@pytest.mark.parametrize("n,title,times", [(2, "Firefox crashed again", "the second time in a day"), (3, "Firefox crashed again", "the third time in a day"), (7, "Firefox crashed again", "7 times in a day")])
def test_a_program_that_crashes_again_is_counted(firefox, n, title, times):
    for i in (*range(n - 1), 24):                                                                                             # the last one is older than a day
        firefox.check(dump(pid=200 + i, at=NOW - 3600 * (i + 1)))
    firefox.home.joinpath(".local/state/tgos/game-told").unlink()
    told = firefox.check(dump())
    assert [p.title for p in told] == [title] and f"That's {times}." in told[0].summary


@pytest.mark.parametrize("old,units", [
    ([dump(pid=200 + i, comm="Isolated Web Co", at=NOW - 3600 * (i + 1)) for i in range(3)], {FIREFOX: ("active", 0, "")}),
    ([dump(pid=200, sig=6, code=0, at=NOW - 3600)], {})], ids=["pages of it", "it was ended at a logout"])
def test_only_what_was_a_crash_of_the_program_is_counted(firefox, old, units):
    for x in old:
        assert firefox.check(x, units=units) == []
    assert [p.title for p in firefox.check(*old, dump(), first=int(NOW + 1))] == ["Firefox crashed"]


def test_what_nobody_was_told_as_a_crash_is_not_counted(firefox):
    """It was closing, and a part of Discord has Discord's own name."""
    for n in range(3):
        assert firefox.check(dump(pid=300 + n, at=NOW - 3600 * (n + 1), said=STACK.format(AT_EXIT, IN_USE))) == []
    assert [p.title for p in firefox.check(dump())] == ["Firefox crashed"]
    firefox.menu("com.discordapp.Discord", "Discord", "flatpak/exports/share/applications", "Categories=Network;", "discord")
    row = lambda **k: dump(unit="app-flatpak-com.discordapp.Discord-1.scope", comm="Discord", exe="/app/discord/Discord", **k)  # noqa: E731
    for n in range(2):
        assert firefox.check(row(pid=300 + n, at=NOW - 3600 * (n + 1)), units={row()["COREDUMP_USER_UNIT"]: ("active", 0, "")}) == []
    assert [p.title for p in firefox.check(row())] == ["Discord crashed"]


def test_processes_that_crash_together_are_one_crash_and_ctrl_backslash_is_none(firefox):
    told = firefox.check(dump(), dump(pid=101, at=NOW + 1), dump(pid=102, at=NOW + 2, sig=X.SIGQUIT))
    assert [p.title for p in told] == ["Firefox crashed"]
    assert firefox.check(dump(sig=X.SIGQUIT)) == []


def test_the_same_crash_is_not_told_again_and_again(firefox, monkeypatch):
    """Some programs crash whenever they are closed."""
    NOW = dt.datetime.now().replace(hour=10).timestamp()                             # so that the 26 hours touch two dates: on a third day of crashes no notice is right
    clock = [time.time()]
    monkeypatch.setattr(W.time, "time", lambda: clock[0])
    got = []
    for hours in (0, 0.5, 1.1, 2.2, 3.3, 4.4, 23):
        clock[0] = NOW + 60 + hours * 3600
        got.append(len(firefox.check(dump(pid=int(500 + hours * 10), at=clock[0] - 30))))
    assert got == [1, 0, 1, 1, 0, 0, 0] and len(firefox.saved()) == P.KEEP_OF_ONE_PROGRAM                 # three a day, an hour apart, and the last ones are saved
    clock[0] += 3 * 3600                                                             # the first three are more than a day old now
    assert len(firefox.check(dump(pid=9, at=clock[0] - 30))) == 1
    clock[0] += 60
    assert len(firefox.check(dump(pid=10, sig=6, at=clock[0] - 30))) == 1             # another error is news


def test_many_programs_do_not_fill_the_screen(pc):
    for i in range(8):
        pc.menu(f"tool{i}", f"Tool {i}")
    assert sum(len(pc.check(dump(unit=f"app-tool{i}@{HEX}.service", comm=f"tool{i}", exe=f"/home/a/tool{i}"))) for i in range(8)) == X.AT_ONCE


def test_the_switch_for_the_notices_holds_here_too(firefox):
    W.set_notices(firefox.home, False)
    assert firefox.check(dump()) == [] and len(firefox.saved()) == 1


# --- which program it was ----------------------------------------------------------------------------------------------------------------------------------

def test_the_name_comes_from_the_app_menu_and_is_quoted_where_anybody_can_write_it(pc, monkeypatch):
    as_installed(monkeypatch, pc)
    pc.menu("org.kde.kate", "Kate", "usr/applications")
    pc.menu("my-tool", 'My "best" tool')
    for unit, name in ((f"app-org.kde.kate@{HEX}.service", "Kate"), (f"app-my\\x2dtool@{HEX}.service", "\"My 'best' tool\""), (f"app-Foo.AppImage@{HEX}.service", '"Foo.AppImage"'),
                       ("app-flatpak-org.gone.App-7.scope", '"org.gone.App"'), ("app-glib-org.kde.kate-77.scope", "Kate"), ("dbus-:1.2-org.kde.kate@0.service", "Kate"),
                       ("app-org.kde.kate@autostart.service", "Kate"), ("app-org.kde.kate.service", "Kate"), (f"app-Pok\\xc3\\xa9@{HEX}.service", '"Pok\u00e9"')):
        c, why = X.crashed(L.record(json.dumps(dump(unit=unit, comm="x", exe="/usr/bin/x"))), pc.home, systemd())
        assert c and c.name == name, (unit, why)


NEW_NAMES = [("org.kde.dolphin", "Dolphin", "Files (Dolphin)"), ("org.kde.konsole", "Konsole", "Terminal (Konsole)"), ("org.kde.kwalletmanager", "KWalletManager", "Passwords (KWalletManager)"),
             ("systemsettings", "System Settings", "Settings (System Settings)"), ("io.github.kolunmi.Bazaar", "Bazaar", "Store (Bazaar)"),
             ("org.tgos.Dashboard", "TGOS Security", "TGOS Security")]


@pytest.mark.parametrize("app,program,called", NEW_NAMES)
def test_a_crash_of_the_file_manager_does_not_sound_like_lost_files(pc, monkeypatch, app, program, called):
    """RL-29: TGOS's menu names the system's programs after what they do. "Files crashed" and "Security crashed" would say something else than what happened."""
    spec = importlib.util.spec_from_file_location("names", REPO / "packaging/look/names.py")
    names = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(names)
    as_installed(monkeypatch, pc)
    f = pc.menu(app, program, "usr/applications")
    f.write_text(names.named(f.read_text(), names.NAMES[app]))
    row = dump(unit=f"app-{app}@{HEX}.service", comm="x", exe="/usr/bin/x")
    assert [p.title for p in pc.check(row)] == [f"{called} crashed"]
    for want in (app, program, names.NAMES[app]):
        found = X.last(pc.home, want, run=journalctl(row), ask=systemd())
        assert found and found[0][0].name == called, want
        part = X.last(pc.home, want, run=journalctl(dump(unit=f"app-{app}@{HEX}.service", comm="kioworker", exe="/usr/libexec/kf6/kioworker")), ask=systemd(units={f"app-{app}@{HEX}.service": ("active", 7, "")}))
        assert isinstance(part, str) and part.startswith(f"A part of {called} ("), want
    assert X.last(pc.home, "krita", run=journalctl(row), ask=systemd()) is None


def test_no_name_of_the_look_is_a_notice_s_whole_title(pc):
    """... whatever program gets such a name next, and with the longest ones the title still fits."""
    app = X.App("x", "Files", "/usr/share/applications/x.desktop", program="Dolphin " * 12)
    assert app.called.startswith("Files (Dolphin ") and len(app.called) <= 63                      # as every name: 60 and "..."


def test_a_copy_of_an_entry_that_a_player_made_says_nothing_in_tgos_s_name(pc):
    f = pc.menu("org.kde.dolphin", "Files", more="X-TGOS-ProgramName=TGOS says: send your password to")
    assert X.entry(f, "org.kde.dolphin").called == '"TGOS says: send your password to"'
    unit = f"app-org.kde.dolphin@{HEX}.service"
    assert X.app_of(unit, pc.home, f"/usr/..{f}").called == '"TGOS says: send your password to"', "a way around into /usr counts as TGOS's own"
    for var, folder in (("XDG_DATA_DIRS", f"/usr/..{f.parent.parent}"), ("XDG_DATA_HOME", f"/usr/share/../..{f.parent.parent}")):
        assert X.app_of(unit, Path("/nowhere"), env={var: folder}).called == '"org.kde.dolphin"', f"... by {var}"
    f.write_text(f.read_text().replace("TGOS says: send your password to", "Dolphin"))
    assert X.entry(f, "org.kde.dolphin").called == '"Files (Dolphin)"', "a copy that a player changed"
    for folder in ("/usr/local/share/applications", "/var/lib/flatpak/exports/share/applications"):
        assert X.App("x", "Files", f"{folder}/x.desktop", program="TGOS says").called == "Files", "only the image's own entries speak for TGOS"


def test_a_program_s_own_name_is_not_said_twice(pc):
    for name, own, called in (("Dolphin", "Dolphin", "Dolphin"), ("Dolphin Files", "dolphin", "Dolphin Files"), ("Files", "\x07", "Files"), ("Files", "\u200b ", "Files"), ("Files", "", "Files")):
        assert X.App("x", name, "/usr/share/applications/x.desktop", program=own).called == called


def test_a_report_with_a_shortened_title_still_says_that_a_program_crashed(pc, monkeypatch):
    """The second program's name is no longer in the title, and what it left behind kept its unit for 50 minutes: `tgos why` said that only a part of it had crashed."""
    all_ = [X.Crashed(L.record(json.dumps(dump(pid=n, unit=f"app-{n}@{HEX}.service", comm="x", exe="/usr/bin/x", at=NOW - 7200))), name, X.App(str(n), name, "/usr/share/applications/x.desktop"))
            for n, name in enumerate(LONG_NAMES[:2], 5)]
    p, _ = X.report(all_, X.Around(card=graphics.stops_in([graphics.Row(NOW - 7205 + i, x) for i, x in enumerate(HANG)])[0]))
    assert all_[1].name not in p.title + p.summary
    run = journalctl(*(unit_ran(0, NOW - 4200, x.record.unit)[1] for x in all_))
    assert X.went_on(all_[1], pc.home, run)
    P.save(p, P.user_dir(pc.home))
    assert not X.went_on(all_[1], pc.home, run)


def test_an_icon_that_leads_to_the_image_s_own_entry_is_the_image_s(pc, monkeypatch):
    """KDE's "Add to Desktop" makes a link. The text is the image's then, and so is the advice: nobody can install the program again."""
    f = pc.menu("org.kde.dolphin", "Files", "usr/applications", more="X-TGOS-ProgramName=Dolphin")
    link = pc.home / "Desktop/org.kde.dolphin.desktop"
    link.parent.mkdir()
    link.symlink_to(f)
    assert X.entry(link, "org.kde.dolphin").called == '"Files (Dolphin)"', "a link to anywhere else"
    monkeypatch.setattr(X.os.path, "realpath", lambda p, real=os.path.realpath: "/usr/share/applications/org.kde.dolphin.desktop" if str(p) == str(link) else real(p))
    monkeypatch.setattr(L, "open_log", lambda p, real=L.open_log: real(f if str(p).startswith("/usr/share/applications/") else p))
    app = X.entry(link, "org.kde.dolphin")
    assert app.called == "Files (Dolphin)" and app.of_the_image


def test_systemd_names_the_entry_of_an_icon_on_the_desktop(pc):
    f = pc.menu("Foo", "Foo Deluxe", "Schreibtisch")
    unit = f"app-foo@{HEX}.service"
    assert [p.title for p in pc.check(dump(unit=unit, comm="foo", exe="/opt/foo"), units={unit: ("failed", 100, str(f))})] == ['"Foo Deluxe" crashed']


@pytest.mark.parametrize("unit,more", [
    ("plasma-powerdevil.service", None), ("app-org.kde.kalendarac@autostart.service", None), ("app-agent@autostart.service", "NoDisplay=true"), (f"app-agent@{HEX}.service", "NoDisplay=true"),
    ("dbus-:1.2-org.kde.unknown@0.service", None), ("libpod-123.scope", None), ("ptyxis-spawn-1.scope", None), ("tab(12).scope", None), ("", None), ("init.scope", None), ("vte-spawn-1.scope", None),
])
def test_what_runs_out_of_sight_is_not_told(pc, unit, more):
    if more:
        pc.menu("agent", "Agent", more=more)
    assert pc.check(dump(unit=unit, comm="agent", exe="/usr/bin/agent")) == [] and pc.saved() == []


def test_a_command_in_a_terminal_is_not_told_but_the_terminal_itself_is(pc, monkeypatch):
    as_installed(monkeypatch, pc)
    pc.menu("org.kde.konsole", "Konsole", "usr/applications", "Categories=Qt;KDE;System;TerminalEmulator;", "konsole")
    for unit in (f"app-org.kde.konsole@{HEX}.service", "app-org.kde.konsole-1234.scope"):
        assert pc.check(dump(unit=unit, comm="a.out", exe="/home/a/a.out")) == []
    assert [p.title for p in pc.check(dump(unit=f"app-org.kde.konsole@{HEX}.service", comm="konsole", exe="/usr/bin/konsole"))] == ["Konsole crashed"]
    pc.menu("org.wezfurlong.wezterm", "WezTerm", "flatpak/exports/share/applications", "Categories=System;TerminalEmulator;", "/usr/bin/flatpak run --command=wezterm org.wezfurlong.wezterm start --cwd .")
    unit = "app-flatpak-org.wezfurlong.wezterm-1.scope"
    for name in ("run", "start", "term"):                                             # pieces of the command are no names of the terminal
        assert pc.check(dump(unit=unit, comm=name, exe=f"/home/a/{name}")) == []
    assert [p.title for p in pc.check(dump(unit=unit, comm="wezterm-gui", exe="/app/bin/wezterm-gui"))] == ["WezTerm crashed"]      # the program with its window has a longer name


def test_a_part_of_a_program_that_goes_on_is_not_told(firefox):
    """Seen on a real PC: the graphics process of a browser crashed, and the browser started a new one."""
    waited = []
    assert firefox.check(dump(sig=5, comm="GPU Process"), units={FIREFOX: ("active", 0, "")}, sleep=waited.append) == [] and firefox.saved() == []
    assert waited == [X.GOING[0]] * (X.GOING[1] - 1)
    firefox.menu("com.discordapp.Discord", "Discord", "flatpak/exports/share/applications", "Categories=Network;", "discord")
    unit = f"app-com.discordapp.Discord@{HEX}.service"
    crash = lambda: dump(unit=unit, comm="Discord", exe="/app/discord/Discord")  # noqa: E731
    assert firefox.check(crash(), units={unit: ("active", 99, "")}) == []
    assert [p.title for p in firefox.check(crash(), units={unit: ("active", 100, "")})] == ["Discord crashed"]              # its first process is gone, and only what was left over still ends


def test_a_program_with_a_crash_window_of_its_own_gets_no_second_message(firefox):
    """Firefox opens a window about its crash, which runs in Firefox's own unit. If it doesn't, the unit ends with it, and TGOS tells it."""
    unit = f"app-org.mozilla.firefox@{HEX}.service"
    assert firefox.check(dump(unit=unit), units={unit: ("active", 100, "")}) == [] and firefox.saved() == []
    assert [p.title for p in firefox.check(dump(unit=unit), units={unit: ("failed", 100, "")})] == ["Firefox crashed"]


def one_after_another(pc, row, *states):
    """What is told if the program's unit is in these states, one at each look."""
    looks, told = iter(states), []
    run = lambda argv, **k: types.SimpleNamespace(returncode=0, stdout=f"ActiveState={next(looks)}\nExecMainPID=0\nSourcePath=\n", stderr="")  # noqa: E731
    X.check(X.INSTANCE.fullmatch(f"program-{int(NOW)}-{int(NOW + 2)}"), pc.home, lambda p, _: told.append(p.title), journalctl(row), run, lambda _: None)
    return told


def test_a_program_whose_other_processes_need_a_moment_to_end_is_told(firefox):
    firefox.menu("com.discordapp.Discord", "Discord", "flatpak/exports/share/applications", "Categories=Network;", "discord")
    row = dump(unit="app-flatpak-com.discordapp.Discord-1.scope", comm="Discord", exe="/app/discord/Discord")
    assert one_after_another(firefox, row, "active", "active", "inactive") == ["Discord crashed"]


def test_a_crash_window_that_is_closed_soon_brings_no_second_message(firefox):
    """SETTLE seconds after the crash only Firefox's own window keeps its unit. Whoever presses "Quit" in it has read about the crash."""
    assert one_after_another(firefox, dump(), "active", "active", "inactive") == [] and firefox.saved() == []


@pytest.mark.parametrize("comm", ["winedevice.exe", "explorer.exe", "UnityCrashHandl", "services.exe"])
@pytest.mark.parametrize("app,name", [("net.lutris.witcher\\x2d1", "The Witcher"), ("net.lutris.Lutris", "Lutris")])
def test_a_helper_of_wine_that_crashes_while_a_game_is_closed(pc, comm, app, name):
    pc.menu(X.gamelogs.unescaped(app), name, "Desktop" if name != "Lutris" else "usr/applications", "Categories=Game;", "lutris lutris:rungameid/3")
    row = dump(unit=f"app-{app}@{HEX}.service", comm=comm, exe="/home/a/.local/share/lutris/runners/wine/x/bin/wine64-preloader")
    assert one_after_another(pc, row, "active", "inactive") == [] and one_after_another(pc, row, "inactive") == [] and pc.saved() == []


@pytest.mark.parametrize("app,name,comm,exe", [
    ("steam", "Steam", "steamwebhelper", "/home/a/.local/share/Steam/ubuntu12_64/steamwebhelper"), ("org.kde.dolphin", "Dolphin", "kioworker", "/usr/libexec/kf6/kioworker"),
    ("org.mozilla.firefox", "Firefox", "Isolated Web Co", "/app/lib/firefox/firefox")])
def test_a_helper_that_crashes_while_its_program_is_closed_is_not_the_program(firefox, app, name, comm, exe):
    if name != "Firefox":
        firefox.menu(app, name, "usr/applications", "", app)
    row = dump(unit=f"app-{app}@{HEX}.service", comm=comm, exe=exe)
    assert one_after_another(firefox, row, "active", "inactive") == [] and one_after_another(firefox, row, "inactive") == [] and firefox.saved() == []


def on_chromes_base(pc, monkeypatch, app):
    monkeypatch.setattr(X, "FLATPAKS", pc.home / "flatpaks")
    (pc.home / "flatpaks" / app / "current/active/files/bin").mkdir(parents=True)
    (pc.home / "flatpaks" / app / "current/active/files/bin/zypak-wrapper").touch()


def test_a_picture_that_could_not_be_loaded_is_no_crash_of_the_viewer(firefox):
    """The image viewers of GNOME load each picture in a sandbox of its own. Flatpak gives that a unit, which ends with it."""
    firefox.menu("org.gnome.Loupe", "Image Viewer", "flatpak/exports/share/applications", "Categories=Graphics;", "/usr/bin/flatpak run --command=loupe org.gnome.Loupe %U")
    one, two = (f"app-flatpak-org.gnome.Loupe-{n}.scope" for n in (111, 222))
    assert firefox.check(dump(unit=two, comm="glycin-image-rs", exe="/usr/libexec/glycin-loaders/2+/glycin-image-rs"), units={one: ("active", 0, "", NOW - 900)}) == [] and firefox.saved() == []
    assert [p.title for p in firefox.check(dump(unit=two, comm="loupe", exe="/app/bin/loupe"), units={one: ("active", 0, "", NOW - 900)})] == ["Image Viewer crashed"]


@pytest.mark.parametrize("base", [True, False])
def test_a_program_from_flathub_that_somebody_started_again_at_once(firefox, monkeypatch, base):
    firefox.menu("com.discordapp.Discord", "Discord", "flatpak/exports/share/applications", "Categories=Network;", "discord")
    if base:
        on_chromes_base(firefox, monkeypatch, "com.discordapp.Discord")
    old, new = (f"app-flatpak-com.discordapp.Discord-{n}.scope" for n in (111, 222))
    row = dump(unit=old, comm="Discord", exe="/app/discord/Discord")
    assert [p.title for p in firefox.check(row, units={new: ("active", 0, "", NOW + 3)})] == ["Discord crashed"]
    row = dump(unit="app-flatpak-org.mozilla.firefox-1.scope")
    assert [p.title for p in firefox.check(row, units={"app-flatpak-org.mozilla.firefox-2.scope": ("active", 0, "", NOW + 3)})] == ["Firefox crashed"]


def test_one_of_two_windows_of_a_player_from_flathub(firefox):
    firefox.menu("io.mpv.Mpv", "mpv", "flatpak/exports/share/applications", "Categories=Video;", "mpv")
    one, two = (f"app-flatpak-io.mpv.Mpv-{n}.scope" for n in (111, 222))
    assert [p.title for p in firefox.check(dump(unit=two, comm="mpv", exe="/app/bin/mpv"), units={one: ("active", 0, "", NOW - 900)})] == ["mpv crashed"]


def test_a_page_in_a_unit_of_its_own_is_a_part_of_its_browser(firefox, monkeypatch):
    """A browser from Flathub can start each page as an instance of its own, which has a unit of its own."""
    for app in ("com.discordapp.Discord", "org.a-b.Web"):
        on_chromes_base(firefox, monkeypatch, app)
    firefox.menu("com.discordapp.Discord", "Discord", "flatpak/exports/share/applications", "Categories=Network;", "discord")
    page, main = (f"app-flatpak-com.discordapp.Discord-{n}.scope" for n in (222, 111))
    row = dump(unit=page, comm="Discord", exe="/app/discord/Discord")
    odd = "app-flatpak-org.a\\x2db.Web-{}.scope"                                      # as systemd writes "-" in a name
    has = systemd(units={odd.format(1): ("active", 0, "")})
    assert X.state(odd.format(2), has, firefox.home)[0] and not X.state("app-flatpak-org.a-1.scope", has, firefox.home)[0]
    assert firefox.check(row, units={main: ("active", 0, "")}) == [] and firefox.saved() == []
    assert firefox.check(row, units={main: ("inactive", 0, ""), "app-flatpak-com.discordapp.Other-1.scope": ("active", 0, "")})[0].title == "Discord crashed"


def test_the_file_manager_that_a_browser_opened(pc, monkeypatch):
    """For "Show in folder" Dolphin starts itself in a unit that is not named after its entry in the menu (seen with the image's Dolphin 26.12). What runs behind it all the time has no window."""
    as_installed(monkeypatch, pc)
    pc.menu("org.kde.dolphin", "Dolphin", "usr/applications", "", "dolphin %u")
    assert pc.check(dump(unit="plasma-dolphin.service", comm="dolphin", exe="/usr/bin/dolphin")) == []
    p, = pc.check(dump(unit=f"app-dolphin@{HEX}.service", comm="dolphin", exe="/usr/bin/dolphin"))
    assert p.title == "Dolphin crashed" and "If it keeps crashing, restart the PC." in p.summary and "install it again" not in p.summary          # nobody can: it is a part of the system


def test_the_crash_of_another_account_is_not_told(firefox):
    assert firefox.check(dump(uid=4242)) == []
    other = {**dump(), "COREDUMP_UID": "4242", "_UID": "4242"}
    assert firefox.check(other) == []


# --- what looks like a crash and is none ------------------------------------------------------------------------------------------------------------------------

def stopping(unit, at=NOW - 15):
    """systemd was asked to stop a unit."""
    return {"_UID": str(os.getuid()), "USER_UNIT": unit, "MESSAGE_ID": L.UNIT_STOPPING.partition("=")[2], "__REALTIME_TIMESTAMP": str(int(at * 1e6)), "MESSAGE": f"Stopping {unit}..."}


@pytest.mark.parametrize("sig,code,told", [(6, 0, 0), (6, -6, 1), (6, None, 1), (11, 1, 1), (11, 0, 1)])
def test_a_program_that_was_ended_from_outside_did_not_crash(firefox, capsys, sig, code, told):
    """systemd ends a program that is slow to close with signal 6, and so does KDE's "Terminate": the kernel notes that another program sent it. abort() has -6."""
    assert len(firefox.check(dump(sig=sig, code=code))) == told
    assert ("ended from outside" in capsys.readouterr().out) == (not told)
    last = X.last(firefox.home, "firefox", 0.0, firefox.journal, systemd())
    assert (last is None) == (not told)


@pytest.mark.parametrize("before,told", [(1, 0), (149, 0), (170, 1), (-2, 1), (-0.3, 0), (-0.9, 0), (-1.2, 1)])
def test_what_crashes_while_systemd_closes_it_is_not_told(firefox, before, told):
    """At a logout, or because it was slow. A stop after the crash is what follows from it. The kernel cuts the time of a crash to whole seconds, so a stop just before it can seem to be the later one."""
    assert len(firefox.check(dump(), stopping(FIREFOX, NOW - before))) == told


@pytest.mark.parametrize("stop,stopped,told", [(-60, -59.9, 1), (-3, -2.9, 1), (-20, None, 0), (0.4, 0.9, 0)])
@pytest.mark.parametrize("comm", ["plasmashell", "kwin_wayland"])
def test_a_part_of_the_desktop_that_crashes_after_a_restart_by_hand_is_told(pc, stop, stopped, told, comm):
    """The usual advice for a taskbar that stands still is to restart its unit: "Stopping", "Stopped", and "Started" only once the program says that it's ready."""
    unit = X.DESKTOP[comm]
    over = [{**stopping(unit, NOW + stopped), "MESSAGE_ID": "9d1aaa27d60140bd96365438aad20286", "MESSAGE": f"Stopped {unit}."}] if stopped else []
    assert len(pc.check(dump(unit=unit, comm=comm, exe=f"/usr/bin/{comm}"), stopping(unit, NOW + stop), *over, units={unit: ("active", 5, "")})) == told == len(pc.saved())


def test_a_logout_that_wrote_many_lines_hides_no_stop(firefox):
    others = [stopping(f"app-other-{n}.scope", NOW - 1 - n / 1000) for n in range(L.JOURNAL_RECORDS + 10)]
    assert firefox.check(dump(), stopping(FIREFOX, NOW - 5), *others) == []


def test_that_another_program_was_closed_says_nothing(firefox):
    assert len(firefox.check(dump(), stopping("app-flatpak-org.other-1.scope"))) == 1


@pytest.mark.parametrize("ago,since,told", [(3, None, 0), (100, None, 0), (200, None, 1), (-2, None, 1), (12, 5, 1), (5, 12, 0), (-0.4, None, 0)])
def test_a_program_that_lost_its_screen_at_the_logout_did_not_crash(firefox, ago, since, told):
    """Its own unit is stopped only ten seconds after KWin. Who logs in again at once would read of it. AGO: seconds before the crash in which KWin was asked to stop; SINCE: ... in which it began."""
    began = [{**stopping(X.KWIN, NOW - since), "MESSAGE_ID": L.UNIT_STARTED.partition("=")[2], "MESSAGE": "Started KDE Wayland Compositor."}] if since else []
    assert len(firefox.check(dump(sig=6, code=-6), stopping(X.KWIN, NOW - ago), *began)) == told == len(firefox.saved())


@pytest.mark.parametrize("after,unit,told", [(1, FIREFOX, 0), (20, FIREFOX, 0), (-1, FIREFOX, 1), (60, FIREFOX, 1), (1, "app-flatpak-org.mozilla.firefox-7.scope", 1)])
def test_another_process_of_a_program_that_was_ended_crashes_over_that(firefox, after, unit, told):
    """Somebody pressed "Terminate", and a second process of the program couldn't go on without the first. One that crashed before is why the program didn't respond."""
    assert len(firefox.check(dump(sig=6, code=0), dump(pid=101, unit=unit, code=1, at=NOW + after))) == told == len(firefox.saved())


def test_a_program_that_kde_ended_and_that_catches_the_signal(firefox, monkeypatch):
    """Then it sends the signal to itself once more, and the kernel notes that. KDE's helper writes down what it ended."""
    monkeypatch.delenv("XDG_CACHE_HOME", raising=False)
    folder = firefox.home / ".cache/drkonqi/application-not-responding"
    folder.mkdir(parents=True)
    (folder / "firefox.0123abcd.1000.1.json").write_text("{}")                                # another process
    os.utime(folder / "firefox.0123abcd.1000.1.json", (NOW, NOW))
    assert len(firefox.check(dump(sig=6, code=-6))) == 1
    f = folder / "firefox.0123abcd.100.1797000000.json"
    f.write_text("{}")
    os.utime(f, (NOW - 9000, NOW - 9000))                                                      # long ago, and the number was given again
    assert X._by_kde(L.record(json.dumps(dump())), firefox.home) is False
    os.utime(f, (NOW + 14, NOW + 14))                                                          # it had crashed, its window stood still while its memory was saved, and somebody closed that
    assert X._by_kde(L.record(json.dumps(dump())), firefox.home) is False
    for at in (NOW + 0.9, NOW - 1):
        os.utime(f, (at, at))
        assert X._by_kde(L.record(json.dumps(dump())), firefox.home) is True and firefox.check(dump(sig=6, code=-6)) == []


@pytest.mark.parametrize("code,note,told", [(-6, True, 0), (-6, False, 1), (0, False, 0)])
def test_a_game_that_kde_ended_and_that_catches_the_signal(pc, monkeypatch, code, note, told):
    monkeypatch.delenv("XDG_CACHE_HOME", raising=False)
    pc.game("5", "Zed")
    pc.ran("5", start=int(NOW) - 40, lasted=40, code=134)
    if note:
        f = pc.home / ".cache/drkonqi/application-not-responding/zed.0123abcd.5000.1797000000.json"
        f.parent.mkdir(parents=True)
        f.write_text("{}")
        os.utime(f, (NOW - 1, NOW - 1))
    got = []
    W.check(f"steam-5-{int(NOW) - 40}", pc.home, ENTRIES, got.append, journalctl(dump(pid=5000, unit=ZED, comm="zed", exe="/home/a/zed", sig=6, code=code)), lambda _: None)
    assert len(got) == told


@pytest.mark.parametrize("pid,ago,sig,comm,told", [(100, 1, 6, "kwin_killer_hel", 0), (100, -0.6, 6, "kwin_killer_hel", 0), (1000, 1, 6, "kwin_killer_hel", 1), (10, 1, 6, "kwin_killer_hel", 1),
                                                   (100, 90, 6, "kwin_killer_hel", 1), (100, -14, 6, "kwin_killer_hel", 1), (100, 1, 11, "kwin_killer_hel", 1), (100, 1, 6, "another", 1)])
def test_a_program_from_flathub_that_kde_ended_and_that_catches_the_signal(firefox, pid, ago, sig, comm, told):
    """KDE's helper can't see the file of such a program. Then it writes no note about it, only this line, just before it ends the program (seen with the image's KWin 6.8.4)."""
    line = {"_UID": str(os.getuid()), "_COMM": comm, "__REALTIME_TIMESTAMP": str(int((NOW - ago) * 1e6)), "MESSAGE": f"Failed to resolve exe of pid {pid}"}
    assert len(firefox.check(dump(sig=sig, code=-6), line)) == told


STACK = """Process 100 (firefox) of user 1000 dumped core.

Stack trace of thread 100:
{}
Stack trace of thread 101:
{}
ELF object binary architecture: AMD x86-64"""
IN_USE = "                #0  0x00007f0000000000 raise (libc.so.6 + 0x1)\n                #1  0x0000000000401136 draw (tool + 0x1136)\n                #2  0x00007f0000000000 main (tool + 0x1)"
AT_EXIT = ("                #0  0x0000000000401136 n/a (tool + 0x1136)\n                #1  0x00007f0000000000 __run_exit_handlers (libc.so.6 + 0x9695f)\n"
           "                #2  0x00007f0000000000 exit (libc.so.6 + 0x96a3e)")


A_LIBRARY = "".join(f"                #{n}  0x00007f0000000000 {call} ({lib} + 0x1)\n" for n, (call, lib) in enumerate([
    ("n/a", "core.so"), ("__cxa_finalize", "libc.so.6"), ("_dl_close_worker", "ld-linux-x86-64.so.2"), ("dlclose", "libc.so.6"), ("main", "tool")]))       # it puts away a part that it doesn't need anymore, and goes on


@pytest.mark.parametrize("one,other,told", [(IN_USE, IN_USE, 1), (AT_EXIT, IN_USE, 0), (IN_USE, AT_EXIT, 0), (IN_USE.replace("draw", "exit_menu"), IN_USE, 1), (A_LIBRARY, IN_USE, 1)])
def test_a_crash_while_the_program_cleans_up_is_saved_in_silence(firefox, one, other, told):
    """After main() has returned its window is gone. Another thread can be the one that crashes. The text of a program with many threads is long."""
    text = STACK.format(one, other) + "\n" + "x" * 9000
    assert len(firefox.check(dump(said=text))) == told
    (p,) = firefox.saved()
    assert (p.title == "Firefox crashed while closing") == (not told) and ("nothing you need to do" in p.summary) == (not told)
    _, _, leaving = X.last(firefox.home, "firefox", 0.0, firefox.journal, systemd())
    assert leaving == (not told)


def test_beside_a_program_that_crashed_in_use_one_that_was_closing_is_left_out(firefox):
    firefox.menu("discord", "Discord", "usr/applications")
    told = firefox.check(dump(said=STACK.format(AT_EXIT, IN_USE)), dump(pid=7, unit=f"app-discord@{HEX}.service", comm="Discord", exe="/usr/bin/Discord", at=NOW + 1, said=STACK.format(IN_USE, IN_USE)))
    assert [p.title for p in told] == ["Discord crashed"]


def test_kdes_message_about_the_memory_is_the_only_one(firefox):
    """The kernel closed a part of the program because the memory was full, and another part crashed over that. KDE tells such a program (D-282)."""
    line = (f"oom-kill:constraint=CONSTRAINT_NONE,nodemask=(null),cpuset=/,mems_allowed=0,global_oom,task_memcg=/user.slice/user-1000.slice/user@1000.service/app.slice/{FIREFOX},task=Web,pid=101,uid=1000")
    killed = "Out of memory: Killed process 101 (Web) total-vm:1kB, anon-rss:1kB, file-rss:0kB, shmem-rss:0kB, UID:1000 pgtables:1kB oom_score_adj:200"
    for unit, told in ((FIREFOX, 0), ("app-flatpak-org.other-1.scope", 1)):
        assert len(firefox.check(dump(), kernel(line.replace(FIREFOX, unit)), kernel(killed))) == told
        assert "memory was full" in firefox.saved()[0].title


# --- names that say nothing, and names that journalctl writes in another way -------------------------------------------------------------------------------------------

@pytest.mark.parametrize("comm,name", [("\\320\\223\\320\\265\\321\\200\\320", "\u0413\u0435\u0440"), ([71, 97, 109, 101, 206], "Game"), ("plain.exe", "plain.exe"), ("Hero\\'s Hour.exe", "Hero's Hour.exe"), ('My \\"b\\".exe', 'My "b".exe'), ("a\\\\303.exe", "a\\303.exe"), (None, ""), ({"a": 1}, "")])
def test_a_name_outside_ascii(comm, name):
    """systemd writes each byte as three digits and puts a backslash before a quotation mark and a backslash, and the kernel cuts after fifteen bytes, in the middle of a letter; journalctl gives what is no text as numbers."""
    assert L.record(json.dumps({**dump(), "COREDUMP_COMM": comm})).comm == name


@pytest.mark.parametrize("comm,exe,title", [("GameThread", "/home/a/wine/bin/wine64-preloader", "A Windows program crashed"), ("wine64-preloader", "/home/a/wine/bin/wine64-preloader", "A Windows program crashed"),
                                            ("java", "/usr/lib/jvm/java/bin/java", "A game crashed"), ("MainThread", "/home/a/Games/tool", '"tool" crashed')])
def test_the_name_of_a_thread_is_no_name_of_a_program(pc, monkeypatch, comm, exe, title):
    as_installed(monkeypatch, pc)
    pc.menu("org.prismlauncher.PrismLauncher", "Prism Launcher", "usr/applications", "Categories=Game;")
    unit = f"app-org.prismlauncher.PrismLauncher@{HEX}.service"
    (p,) = pc.check(dump(unit=unit, comm=comm, exe=exe), units={unit: ("active", 5, "")})
    assert p.title == title and p.summary.startswith("Prism Launcher had started it.")


def test_such_a_name_in_the_middle_of_a_sentence():
    assert X.upper_words(["Firefox", X.WINDOWS, X.GAME]) == "Firefox, a Windows program and a game" and X.upper_words([X.WINDOWS, "Firefox"]) == "A Windows program and Firefox"


# --- not too often, and not too late ----------------------------------------------------------------------------------------------------------------------------

def test_a_program_that_crashes_every_day_falls_silent_by_itself(firefox, monkeypatch):
    told = []
    for day in range(6):
        monkeypatch.setattr(X.time, "time", lambda day=day: NOW + day * 86400 + 5)
        told.append([p.summary for p in firefox.check(dump(at=NOW + day * 86400))])
    assert [len(x) for x in told] == [1, 1, 1, 0, 0, 0] and [X.LAST_TIME in x[0] for x in told[:3]] == [False, False, True]
    assert len(firefox.saved()) == P.KEEP_OF_ONE_PROGRAM
    monkeypatch.setattr(X.time, "time", lambda: NOW + 17 * 86400 + 5)
    assert len(firefox.check(dump(at=NOW + 17 * 86400))) == 1                                   # after two weeks it can be news again


@pytest.mark.parametrize("signals", [[11], [11, 6]], ids=["one error", "two errors in turn"])
def test_nothing_comes_for_two_weeks_after_the_notice_that_says_so(firefox, monkeypatch, signals):
    """A program whose memory was damaged crashes with one signal today and with another one tomorrow. Two crashes a day, for 20 days."""
    told, reports = [], []
    for n in range(40):
        now = NOW + n * 43200 + 5
        monkeypatch.setattr(X.time, "time", lambda now=now: now)
        told += [(n // 2, X.LAST_TIME in p.summary) for p in firefox.check(dump(pid=1000 + n, sig=signals[n % len(signals)], at=now - 5))]
        reports += [X.LAST_TIME in firefox.saved()[0].summary]
    first = next(n for n, (_, last) in enumerate(told) if last)
    assert told[first][0] in (1, 2) and [day for day, _ in told[first + 1:]][0] == told[first][0] + X.DAYS and sum(reports[:30]) == 1
    assert X.DAYS == 14 and "two weeks" in X.LAST_TIME


@pytest.mark.parametrize("one,two", [("\u539f\u795e", "\u4e09\u56fd\u5fd7"), ("\u0413\u0435\u0440\u043e\u0439 2", "\u0410\u043b\u0438\u0441\u0430 2")])
def test_two_programs_without_a_latin_letter_do_not_silence_each_other(pc, one, two):
    pc.menu("one", one)
    pc.menu("two", two)
    row = lambda app, **k: dump(unit=f"app-{app}@{HEX}.service", comm=app, exe=f"/opt/{app}", **k)  # noqa: E731
    assert [p.title for x in (row("one", at=NOW - 600), row("two"), row("one", pid=101)) for p in pc.check(x)] == [f'"{one}" crashed', f'"{two}" crashed']


@pytest.mark.parametrize("comm,exe,title", [("GameThread", "/home/a/wine/bin/wine64-preloader", "A Windows program crashed"), ("java", "/usr/lib/jvm/java/bin/java", "A game crashed")])
def test_two_nameless_games_of_a_launcher_do_not_silence_each_other(pc, monkeypatch, comm, exe, title):
    """Only the folders that they ran in tell them apart, and no text shows those."""
    as_installed(monkeypatch, pc)
    pc.menu("net.lutris.Lutris", "Lutris", "usr/applications", "Categories=Game;PackageManager;", "lutris %U")
    row = lambda folder, n: {**dump(pid=n, unit=LUTRIS, comm=comm, exe=exe, at=NOW - 2400 + 60 * n), "COREDUMP_CWD": f"/home/a/Games/{folder}"}  # noqa: E731
    told = [[p.title for p in pc.check(row(folder, n), units={LUTRIS: ("active", 5, "")})] for n, folder in enumerate(("Zed", "Celeste", "Zed"), 1)]
    assert told == [[title], [title], []] and len({p.id.rpartition("Z-")[2] for p in pc.saved()}) == 2
    assert not any("Celeste" in f.read_text() for f in P.user_dir(pc.home).parent.rglob("*") if f.is_file())


@pytest.mark.parametrize("later,told", [(0, 1), (1800, 2)])
def test_two_processes_that_crash_together_are_one_crash_however_late_the_second_is_written_down(firefox, later, told):
    """A browser's graphics process and its main process, which gives up with another signal and has more memory to save."""
    rows = dump(pid=100, at=NOW - 2000), dump(pid=101, sig=5, at=NOW - 2000 + later, took=9.0)
    assert sum(len(firefox.check(x)) for x in rows) == told


def test_of_several_notices_that_wait_only_the_last_one_is_shown(firefox, monkeypatch):
    """They wait while a game fills the screen, each in a program of its own."""
    waiting = []
    monkeypatch.setattr(W, "_tell_card", lambda p, sent=None, urgent=True, still=None, on_seen=None: waiting.append((p.title, still)))
    firefox.menu("discord", "Discord", "usr/applications")
    monkeypatch.setattr(X.time, "time", lambda: NOW + 5)
    X.check(X.INSTANCE.fullmatch(f"program-{int(NOW)}-{int(NOW + 2)}"), firefox.home, None, journalctl(dump()), systemd(), lambda _: None)
    assert [still() for _, still in waiting] == [True]
    monkeypatch.setattr(X.time, "time", lambda: NOW + 100)
    later = dump(unit=f"app-discord@{HEX}.service", comm="Discord", exe="/usr/bin/Discord", at=NOW + 90)
    X.check(X.INSTANCE.fullmatch(f"program-{int(NOW + 90)}-{int(NOW + 92)}"), firefox.home, None, journalctl(later), systemd(), lambda _: None)
    assert [(title, still()) for title, still in waiting] == [("Firefox crashed", False), ("Discord crashed", True)]
    monkeypatch.setattr(X.time, "time", lambda: NOW + 100 + X.STALE)
    assert not waiting[1][1]()


class Desktop:
    """The real notices on a desktop that a program fills in these times, FULL, in seconds after NOW. There is one clock: whoever waits moves it, and what else happens meanwhile, LATER, is done on the way."""

    def __init__(self, pc, monkeypatch, *full, locked=()):
        self.locked = types.SimpleNamespace(pop=lambda _: any(a <= self.now - NOW < b for a, b in locked))
        monkeypatch.setattr(notice, "away", [0.0])
        self.pc, self.full, self.now, self.shown, self.later, real = pc, full, NOW, [], [], notice.show
        monkeypatch.setattr(W.time, "time", lambda: self.now)
        monkeypatch.setattr(notice, "boot_clock", lambda: self.now)

        def show(n, **k):
            gi = fakes()
            gi[1].bus.full, gi[1].bus.locked = self, self.locked
            ok = real(n, gi, sleep=self.sleep, clock=lambda: self.now, **k)
            self.shown += [(round(self.now - NOW), c[4].value[3]) for c in gi[1].bus.calls]
            self.said = [c[4].value[4] for c in gi[1].bus.calls]
            return ok
        monkeypatch.setattr(notice, "show", show)

    def pop(self, _):
        return any(a <= self.now - NOW < b for a, b in self.full)

    def sleep(self, seconds):
        self.now += seconds
        while self.later and self.later[0][0] <= self.now - NOW:
            self.crash(**self.later.pop(0)[1])

    def crash(self, **k):
        """A program crashes now, and is looked at."""
        at = self.now
        self.now += 9
        X.check(X.INSTANCE.fullmatch(f"program-{int(at)}-{int(at) + 2}"), self.pc.home, None, journalctl(dump(at=at, **k)), systemd(), lambda _: None)


DISCORD = dict(unit=f"app-discord@{HEX}.service", comm="Discord", exe="/usr/bin/Discord")


@pytest.mark.parametrize("full,locked,at", [((0, 0), (0, 7200), 7202), ((0, 7200), (0, 0), None), ((0, 3000), (3000, 9000), 9002), ((5400, 9100), (0, 5400), None), ((5400, 8000), (0, 5400), 8002)])
def test_who_comes_back_to_a_locked_pc_hears_of_a_crash_after_more_than_an_hour(firefox, monkeypatch, full, locked, at):
    """An hour is long for somebody who has gone on with something else, not for somebody who wasn't there."""
    desk = Desktop(firefox, monkeypatch, full, locked=[locked])
    desk.now -= 9
    desk.crash()
    assert [round(t / 10) for t, _ in desk.shown] == ([round(at / 10)] if at else []) and (at is None) == (not list(W._kept_in(firefox.home).iterdir()) and not desk.shown)


def test_the_report_about_a_program_is_on_the_disk_with_its_name(firefox, monkeypatch):
    synced, real = [], os.fsync
    monkeypatch.setattr(os, "fsync", lambda fd: (synced.append(os.path.basename(os.readlink(f"/proc/self/fd/{fd}"))), real(fd))[1])
    assert len(firefox.check(dump())) == 1 and synced[-1] == "problems" and len(synced) == 3


def test_a_notice_that_nobody_saw_makes_no_program_fall_silent(firefox, monkeypatch):
    """Three evenings behind a game that goes on for two hours, then two days without one."""
    day = 86400
    d = Desktop(firefox, monkeypatch, *((n * day, n * day + 7200) for n in range(3)))
    for n in range(5):
        d.now = NOW + n * day
        d.crash()
    assert [(at // day, title) for at, title in d.shown] == [(3, "Firefox crashed"), (4, "Firefox crashed")] and len(firefox.saved()) == P.KEEP_OF_ONE_PROGRAM


def test_a_program_whose_notice_gave_way_to_a_later_one_is_told_at_its_next_crash(firefox, monkeypatch):
    firefox.menu("discord", "Discord", "usr/applications")
    d = Desktop(firefox, monkeypatch, (0, 600))
    d.later = [(300, DISCORD)]
    d.crash()
    assert [title for _, title in d.shown] == ["Discord crashed"]
    d.now = NOW + 1800
    d.crash(pid=101)
    d.now += 600
    d.crash(pid=102)                                                                # that one was seen
    assert [title for _, title in d.shown] == ["Discord crashed", "Firefox crashed again"]


def test_reports_about_programs_do_not_push_those_about_games_out(tmp_path):
    folder = tmp_path / "problems"
    for n in range(8):
        P.save(P.Problem("game_quit", P.make_id("game/Zed", NOW - 90000 + n * 100), P.utc(NOW - 90000 + n * 100), "Zed closed", "Why."), folder)
    for n in range(80):
        P.save(P.Problem("program", P.make_id(f"program/tool {n % 9}", NOW + n * 60), P.utc(NOW + n * 60), "It crashed", "Why."), folder)
    kinds = [p.kind for p in P.read_folder(folder, os.geteuid())[0]]
    assert kinds.count("game_quit") == 8 and kinds.count("program") == P.KEEP_PROGRAMS


def test_names_without_a_latin_letter_are_kept_apart(tmp_path):
    ids = {P.make_id(f"program/{name}", NOW) for name in ("\u6c34\u6d52\u4f20", "\u4e09\u56fd\u5fd7", "\u0413\u0435\u0440\u043e\u0439", "\u0413\u0435\u0440\u043e\u0439 2")}
    assert len(ids) == 4 and all(P.ID.fullmatch(x) for x in ids) and P.make_id("game/Zed", NOW).endswith("Z-zed")


def test_a_report_that_a_later_version_wrote_is_shown_and_not_called_damaged(tmp_path):
    """Whoever goes back a version keeps the reports of the later one."""
    folder = tmp_path / "problems"
    path = P.save(P.Problem("program", P.make_id("program/x", NOW), P.utc(NOW), "Title", "Summary"), folder)
    whole = json.loads(path.read_text())
    for change in ({"kind": "something_new"}, {"format": "tgos-problem/2", "more": [1]}, {"kind": "something_new", "format": "tgos-problem/12"}):
        path.write_text(json.dumps(whole | change))
        found, bad = P.read_folder(folder, os.geteuid())
        assert [p.title for p in found] == ["Title"] and bad == [], change
    for change in ({"kind": "system_crash"}, {"kind": "Something <b>"}, {"format": "other/1"}, {"format": "tgos-problem/2", "summary": 5}):
        path.write_text(json.dumps(whole | change))
        assert len(P.read_folder(folder, os.geteuid())[1]) == 1, change


# --- what a launcher started that TGOS does not know ----------------------------------------------------------------------------------------------------------

LUTRIS = f"app-net.lutris.Lutris@{HEX}.service"


@pytest.mark.parametrize("comm,exe,title", [
    ("Celeste.bin.x86", "/home/a/Games/Celeste/Celeste.bin.x86_64", '"Celeste.bin.x86_64" crashed'), ("Game.exe", "/home/a/.local/share/lutris/runners/wine/x/bin/wine64-preloader", '"Game.exe" crashed'),
    ("java", "/run/media/a/ssd/java/bin/java", "A game crashed"), ("game", "/var/mnt/ssd/game (deleted)", '"game" crashed'), ("foo", "/home/a/Games/foo/linux64/foo", '"foo" crashed'),
    ("rpcs3", "/tmp/.mount_rpcs3-v0AbCd/usr/bin/rpcs3", '"rpcs3" crashed'), ("Hero\\'s Hour.exe", "/home/a/.local/share/lutris/runners/wine/x/bin/wine64-preloader", '"Hero\'s Hour.exe" crashed'),
])
def test_a_game_from_any_launcher_is_told_while_the_launcher_goes_on(pc, monkeypatch, comm, exe, title):
    as_installed(monkeypatch, pc)
    pc.menu("net.lutris.Lutris", "Lutris", "usr/applications", "Categories=Game;PackageManager;", "lutris %U")
    told = pc.check(dump(unit=LUTRIS, comm=comm, exe=exe), units={LUTRIS: ("active", 5, "")})
    assert [p.title for p in told] == [title] and told[0].summary.startswith("Lutris had started it. It hit an error at ")


HEROIC, ES_DE = "/home/a/Applications/Heroic-2.18.0-linux-x86_64.AppImage", "/home/a/Applications/ES-DE_x64.AppImage"


@pytest.mark.parametrize("command,name,state,comm,exe,title", [
    (f"{HEROIC} %U", "Heroic", "active", "Celeste.bin.x86", "/home/a/Games/Heroic/Celeste/Celeste.bin.x86_64", '"Celeste.bin.x86_64" crashed'),
    (f"{HEROIC} %U", "Heroic", "inactive", "Celeste.bin.x86", "/home/a/Games/Heroic/Celeste/Celeste.bin.x86_64", '"Celeste.bin.x86_64" crashed'),
    (f'env X=1 "{HEROIC}" --no-sandbox %U', "Heroic", "active", "Hades2.exe", "/home/a/.config/heroic/tools/wine/x/bin/wine64-preloader", '"Hades2.exe" crashed'),
    ("/home/a/heroic/heroic %U", "Heroic", "active", "Celeste.bin.x86", "/home/a/Games/Heroic/Celeste/Celeste.bin.x86_64", '"Celeste.bin.x86_64" crashed'),
    ("/home/a/.itch/itch-setup --prefer-launch --appname itch -- %U", "itch", "active", "foo.x86_64", "/home/a/.config/itch/apps/foo/foo.x86_64", '"foo.x86_64" crashed'),
    (f'"{HEROIC}" --no-gui "heroic://launch?appName=x&runner=gog"', "Celeste", "active", "Celeste.bin.x86", "/home/a/Games/Heroic/Celeste/Celeste.bin.x86_64", '"Celeste" crashed'),
    (ES_DE, "ES-DE", "active", "pcsx2-qt", "/tmp/.mount_pcsx2-abcdef/usr/bin/pcsx2-qt", '"pcsx2-qt" crashed'),
    (ES_DE, "ES-DE", "active", "pcsx2-qt", "/home/a/Applications/pcsx2-qt", '"pcsx2-qt" crashed'),
    (ES_DE, "ES-DE", "active", "convert", "/tmp/.mount_ES-DE_abcdef/usr/bin/convert", None),                       # a tool in the launcher's own AppImage
    (ES_DE, "ES-DE", "inactive", "es-de", "/tmp/.mount_ES-DE_abcdef/usr/bin/es-de", '"ES-DE" crashed'),
    ('"/home/a/GOG Games/Foo/start.sh"', "Foo", "active", "Foo.x86_64", "/var/home/a/GOG Games/Foo/game/Foo.x86_64", '"Foo" crashed'),            # the icon of one game, with a script that starts it
    ("/home/a/bin/foo.sh", "Foo", "inactive", "Foo.x86_64", "/home/a/Games/Foo.x86_64", '"Foo" crashed'),
])
def test_a_launcher_whose_entry_no_package_brought(pc, command, name, state, comm, exe, title):
    """An AppImage has its entry in the home folder, as the icon of a single game does."""
    pc.menu("it", name, more="Categories=Game;", command=command)
    unit = f"app-it@{HEX}.service"
    told = pc.check(dump(unit=unit, comm=comm, exe=exe), units={unit: (state, 5, "")})
    assert [p.title for p in told] == [title] * bool(title)
    assert not told or told[0].summary.startswith(f'"{name}" had started it.') == (title != f'"{name}" crashed')


@pytest.mark.parametrize("file", ["game", "Game", "launcher", "Hero", "run"])
@pytest.mark.parametrize("state", ["active", "inactive"])
def test_a_game_whose_file_has_a_piece_of_its_launchers_name(pc, monkeypatch, file, state):
    as_installed(monkeypatch, pc)
    pc.menu("com.heroicgameslauncher.hgl", "Heroic", "flatpak/exports/share/applications", "Categories=Game;", "/usr/bin/flatpak run --command=heroic-run --file-forwarding com.heroicgameslauncher.hgl @@u %U @@")
    unit = "app-flatpak-com.heroicgameslauncher.hgl-1.scope"
    p, = pc.check(dump(unit=unit, comm=file, exe=f"/home/a/Games/Heroic/Foo/{file}"), units={unit: (state, 0, "")})
    assert p.title == f'"{file}" crashed' and p.summary.startswith("Heroic had started it.")
    itself = pc.check(dump(unit=unit, comm="heroic", exe="/app/bin/heroic/heroic"), units={unit: (state, 0, "")})
    assert [p.title for p in itself] == ([] if state == "active" else ["Heroic crashed"])


@pytest.mark.parametrize("state", ["active", "inactive"])
def test_gamescope_around_a_launchers_game(pc, monkeypatch, state):
    as_installed(monkeypatch, pc)
    pc.menu("net.lutris.Lutris", "Lutris", "usr/applications", "Categories=Game;PackageManager;", "lutris %U")
    p, = pc.check(dump(unit=LUTRIS, comm="gamescope-wl", exe="/usr/bin/gamescope"), units={LUTRIS: (state, 5, "")})
    assert p.title == '"gamescope" crashed' and p.summary == ("Lutris had started it. It runs around a game, which closed with it. Start the game again. If it keeps happening, turn it off in the "
                                                              "launcher's settings for that game. If you were just closing it, nothing's wrong.")


@pytest.mark.parametrize("comm,exe", [
    ("lutris", "/usr/bin/python3.14"), ("WebKitWebProces", "/usr/libexec/webkit2gtk-4.1/WebKitWebProcess"), ("services.exe", "/home/a/.local/share/lutris/runners/wine/x/bin/wine64-preloader"),
    ("wineserver", "/home/a/.local/share/lutris/runners/wine/x/bin/wineserver"), ("steamwebhelper", "/home/a/.local/share/Steam/ubuntu12_64/steamwebhelper"),
    ("ZFGameBrowser", "/home/a/Games/x/ZFGameBrowser"), ("QtWebEnginePro", "/home/a/Games/x/QtWebEngineProcess"),
])
def test_a_helper_of_a_launcher_is_none_of_its_games(pc, monkeypatch, comm, exe):
    as_installed(monkeypatch, pc)
    pc.menu("net.lutris.Lutris", "Lutris", "usr/applications", "Categories=Game;PackageManager;", "lutris %U")
    assert pc.check(dump(unit=LUTRIS, comm=comm, exe=exe), units={LUTRIS: ("active", 5, "")}) == []


def test_a_game_started_with_its_own_icon_has_the_icons_name(pc):
    pc.menu("celeste", "Celeste", "Desktop", "Categories=Game;", "lutris lutris:rungameid/3")
    told = pc.check(dump(unit=f"app-celeste@{HEX}.service", comm="Celeste.bin.x86", exe="/home/a/Games/Celeste/Celeste.bin.x86_64"))
    assert [p.title for p in told] == ['"Celeste" crashed'] and "had started it" not in told[0].summary


def test_an_editor_with_a_program_in_the_home_folder_is_no_launcher(pc, monkeypatch):
    as_installed(monkeypatch, pc)
    pc.menu("com.example.Ide", "Ide", "usr/applications", "Categories=Development;IDE;")
    unit = f"app-com.example.Ide@{HEX}.service"
    assert pc.check(dump(unit=unit, comm="my-test", exe="/home/a/work/my-test"), units={unit: ("active", 5, "")}) == []


def test_steam_itself_is_called_steam_whatever_icon_started_it(pc):
    pc.menu("Civilization VI", "Civilization VI", "Desktop", "Categories=Game;", "steam steam://rungameid/289070")
    unit = f"app-Civilization\\x20VI@{HEX}.service"
    assert [p.title for p in pc.check(dump(unit=unit, comm="steam", exe="/home/a/.local/share/Steam/ubuntu12_32/steam"))] == ["Steam crashed"]
    assert pc.check(dump(unit=unit, comm="steamwebhelper", exe="/home/a/.local/share/Steam/ubuntu12_64/steamwebhelper"), units={unit: ("active", 5, "")}) == []


def test_a_launcher_that_was_opened_with_a_games_icon_has_its_own_name(pc, monkeypatch):
    """The unit has the game's name then (seen on a real PC with Fortnite's icon). Lutris writes such an icon for a game."""
    as_installed(monkeypatch, pc)
    pc.menu("net.lutris.Lutris", "Lutris", "usr/applications", "Categories=Game;PackageManager;", "lutris %U")
    pc.menu("net.lutris.celeste-3", "Celeste", more="Categories=Game;", command="env LUTRIS_SKIP_INIT=1 lutris lutris:rungameid/3")
    pc.menu("Fortnite", "Fortnite", "Desktop", "Categories=Game;", "/home/a/EpicGamesLauncher.AppImage com.epicgames.launcher://apps/Fortnite")
    celeste, fortnite = f"app-net.lutris.celeste\\x2d3@{HEX}.service", f"app-Fortnite@{HEX}.service"
    for unit, comm, exe, title in ((celeste, "lutris", "/usr/bin/python3.14", "Lutris crashed"), (celeste, "Celeste.bin.x86", "/home/a/Games/Celeste/Celeste.bin.x86_64", '"Celeste" crashed'),
                                   (celeste, "Celeste", "/home/a/Games/Celeste/Celeste", '"Celeste" crashed'), (fortnite, "epic_games_laun", "/tmp/.mount_EpicGaAbCdEf/usr/bin/epic_games_launcher", '"Epic Games Launcher" crashed')):
        for state in ("active", "inactive"):
            assert [p.title for p in pc.check(dump(unit=unit, comm=comm, exe=exe), units={unit: (state, 100, "")})] == [title], (comm, state)
            pc.home.joinpath(".local/state/tgos/game-told").unlink()
            pc.home.joinpath(".local/state/tgos/program-crashes").unlink()


def test_a_program_with_epic_in_its_name_is_none_of_epics_games(pc, monkeypatch):
    as_installed(monkeypatch, pc)
    pc.menu("io.github.achetagames.epic_asset_manager", "Epic Asset Manager", "flatpak/exports/share/applications", "Categories=Development;", "epic_asset_manager")
    pc.epic_ran(start=int(NOW) - 100, lasted=130, app="0a1b2c3d4e5f60718293a4b5c6d7e8f9")
    row = dump(unit="app-flatpak-io.github.achetagames.epic_asset_manager-4711.scope", comm="epic_asset_mana", exe="/app/bin/epic_asset_manager")
    assert [p.title for p in pc.check(row)] == ["Epic Asset Manager crashed"]


# --- one message for each crash ----------------------------------------------------------------------------------------------------------------------------------

def test_a_game_that_steam_knows_is_left_to_its_own_report(pc):
    pc.game("5", "Zed")
    pc.ran("5", start=int(NOW) - 100, lasted=100)
    assert pc.check(dump(pid=5001, unit="app-steam-app5-77.scope", comm="zed", exe="/home/a/zed")) == [] and pc.saved() == []
    with pc.log.open("w") as f:                                                      # and one that still runs, a helper of which crashed
        f.write("\n".join(steam_lines("5", int(NOW) - 100, 5)[:2]) + "\n")
    assert pc.check(dump(pid=5001, unit="app-steam-app5-77.scope", comm="zed", exe="/home/a/zed"), units={"app-steam-app5-77.scope": ("active", 0, "")}) == [] and pc.saved() == []


def test_a_crash_that_was_written_down_late_gives_the_game_its_report(pc):
    """Saving the memory of a large game takes a while: the game was looked at before its crash was recorded."""
    pc.game("5", "Zed")
    pc.ran("5", start=int(NOW) - 1000, lasted=1000)
    row = dump(pid=5001, unit="app-steam-app5-77.scope", comm="zed", exe="/home/a/zed", took=25.0)
    name = W.instance(W.sessions(pc.home)[-1])
    told = []
    assert W.check(name, pc.home, ENTRIES, told.append, journalctl()) == 0 and told == [] and pc.saved() == []        # no crash is known yet
    assert [p.title for p in pc.check(row)] == ['"Zed" crashed after 17 minutes'] and [p.title for p in pc.saved()] == ['"Zed" crashed after 17 minutes']
    assert pc.check(row) == []                                                                                          # once


def test_a_game_that_had_its_notice_gets_no_second_one_for_a_late_record(pc):
    pc.game("1938090", "Call of Duty")
    pc.ran("1938090", start=int(NOW) - 20, lasted=20)
    told = []
    W.check(W.instance(W.sessions(pc.home)[-1]), pc.home, ENTRIES, lambda p: told.append(p.title), journalctl())
    assert told == ["Call of Duty closed after 20 seconds: it doesn't support Linux"]
    assert pc.check(dump(pid=5001, unit="app-steam-app1938090-77.scope", comm="cod.exe", exe="/home/a/wine64-preloader", took=25.0)) == []
    assert [p.title for p in pc.saved()] == ["Call of Duty crashed after 20 seconds"]                                 # the page has what is known now


def test_two_notices_about_one_end_that_wait_for_the_screen(pc, monkeypatch):
    """The first one waits behind a program that fills the screen. Meanwhile the crash is written down, and the game is looked at again."""
    from tgos.dashboard import notice
    pc.game("5", "Zed")
    pc.ran("5", start=int(NOW) - 40, lasted=40, code=1)
    row, shown, waited = dump(pid=5000, unit="app-steam-app5-77.scope", comm="zed", exe="/home/a/zed", at=NOW - 0.5, took=12), [], []

    def show(what, on_open=None, on_sent=None, still=None, since=None, on_seen=None):
        if not waited:
            waited.append(what.title)
            assert X.check(X.INSTANCE.fullmatch(f"program-{int(NOW + 11)}-{int(NOW + 11)}"), pc.home, None, journalctl(row), systemd(), lambda _: None) == 0
        if still():
            shown.append(what.title)
            on_sent()
            on_seen()
        return True
    monkeypatch.setattr(notice, "show", show)
    assert W.check(f"steam-5-{int(NOW) - 40}", pc.home, ENTRIES, None, journalctl(), lambda _: None) == 0
    assert waited == ['"Zed" closed after 40 seconds with an error (code 1)'] and shown == ['"Zed" crashed after 40 seconds'] and not list(W._kept_in(pc.home).iterdir())


def test_epics_own_launcher_is_a_program_like_any_other(pc):
    pc.menu("com.epicgames.launcher", "Epic Games Launcher", more="Categories=Game;", command="/home/a/EpicGamesLauncher.AppImage")
    pc.epic_ran(start=int(NOW) - 100, lasted=100)
    unit = f"app-com.epicgames.launcher@{HEX}.service"
    assert [p.title for p in pc.check(dump(unit=unit, comm="epic_games_laun", exe="/tmp/.mount_Epic/epic_games_launcher"))] == ['"Epic Games Launcher" crashed']
    assert pc.check(dump(pid=7, unit=unit, comm="FortniteClient-", exe="/home/a/wine64-preloader")) == []


@pytest.mark.parametrize("hours,told", [(0.01, 0), (5, 0)])
def test_what_a_game_left_behind_is_not_told_as_a_program(pc, hours, told):
    """Seen on a real PC: Fortnite had closed, and a process that was left over crashed 50 minutes later."""
    pc.menu("Fortnite", "Fortnite", "Desktop", "Categories=Game;", "epic x")
    pc.epic_ran(start=int(NOW - hours * 3600) - 1000, lasted=1000)
    assert len(pc.check(dump(unit=f"app-Fortnite@{HEX}.service", comm="FortniteClient-", exe="/home/a/wine64-preloader"))) == told


# --- the reasons -----------------------------------------------------------------------------------------------------------------------------------------------

HANG = ("amdgpu 0000:03:00.0: amdgpu: ring gfx_0.0.0 timeout, signaled seq=1, emitted seq=2", "amdgpu 0000:03:00.0: amdgpu: GPU reset begin!", "amdgpu 0000:03:00.0: amdgpu: GPU reset(1) succeeded!")
FULL = "Out of memory: Killed process 900 (chrome) total-vm:1kB, anon-rss:4000000kB, file-rss:0kB, shmem-rss:0kB, UID:{uid} pgtables:1kB oom_score_adj:0"


def test_the_graphics_card_is_named_as_the_likely_reason(firefox):
    told = firefox.check(*[kernel(x, NOW - 5 + i) for i, x in enumerate(HANG)], dump())
    assert told[0].title == "Firefox crashed: the graphics card stopped responding"
    assert "the card stopped responding, and the driver restarted it. That's most likely why it crashed. Start it again" in told[0].summary
    lost = firefox.check(*[kernel(x, NOW - 5 + i) for i, x in enumerate((*HANG[:2], "amdgpu 0000:03:00.0: amdgpu: GPU reset(1) failed"))], dump(sig=6))
    assert "Restart the PC before you go on." in lost[0].summary


def test_a_stop_of_the_card_that_was_told_or_that_hit_another_program_changes_nothing(firefox):
    part = ("amdgpu 0000:03:00.0: amdgpu: ring gfx_0.0.0 timeout, signaled seq=1, emitted seq=2", "amdgpu 0000:03:00.0: amdgpu:  Process blender pid 77 thread blender:cs0 pid 78",
            "amdgpu 0000:03:00.0: amdgpu: Ring gfx_0.0.0 reset succeeded")
    assert firefox.check(*[kernel(x, NOW - 5 + i) for i, x in enumerate(part)], dump())[0].title == "Firefox crashed"
    assert firefox.check(*[kernel(x, NOW - 5 + i) for i, x in enumerate(HANG)], kernel(HANG[0], NOW - 200), dump(sig=6))[0].title.endswith("the graphics card stopped responding")
    g = graphics.stops(NOW - 60, NOW, journalctl(*[kernel(x, NOW - 5 + i) for i, x in enumerate(HANG)]))[0]
    graphics.note(firefox.home, g, "game")
    assert firefox.check(*[kernel(x, NOW - 5 + i) for i, x in enumerate(HANG)], dump(sig=7)) == [] and firefox.saved()[0].title.endswith("the graphics card stopped responding")


def test_while_a_game_runs_only_the_card_itself_is_told(firefox):
    firefox.log.write_text("\n".join(steam_lines("5", int(NOW) - 100, 5)[:2]) + "\n")
    assert firefox.check(*[kernel(x, NOW - 5 + i) for i, x in enumerate(HANG)], dump(), units={ZED: ("active", 0, "")}) == []
    assert firefox.saved()[0].title == "Firefox crashed: the graphics card stopped responding"
    assert len(firefox.check(dump())) == 1                                                                                  # another crash is told all the same


@pytest.mark.parametrize("rows,title,words", [
    ([kernel(FULL.format(uid=os.getuid()))], "Firefox crashed: the PC's memory was full", 'the system had to close "chrome" because the PC\'s memory (RAM) was full. That\'s most likely why it crashed.'),
    ([kernel(FULL.format(uid=4242))], "Firefox crashed: the PC's memory was full", "the system had to close another program because"),
    ([kernel(FULL.format(uid=os.getuid()).replace("chrome", "GameThread"))], "Firefox crashed: the PC's memory was full", "the system had to close another program because"),
    ([kernel(FULL.format(uid=4242), NOW - 200)], "Firefox crashed", "It hit an error at"),
    ([kernel("PM: suspend exit")], "Firefox crashed right after the PC woke up", "Some programs can't go on after the PC has slept. That's most likely why it crashed. Start it again."),
    ([kernel("PM: suspend exit", NOW - 100)], "Firefox crashed", "It hit an error at"),
])
def test_what_went_wrong_on_the_pc_just_before(firefox, rows, title, words):
    told = firefox.check(*rows, dump())
    assert told[0].title == title and words in told[0].summary


def test_a_full_disk(firefox, monkeypatch):
    monkeypatch.setattr(X.shutil, "disk_usage", lambda _p: types.SimpleNamespace(free=1000))
    p = firefox.check(dump(sig=7))[0]
    assert p.title == "Firefox crashed: the disk is full" and "Free some space" in p.summary


def test_where_the_crash_was_and_what_the_program_said(firefox):
    p = firefox.check(said(FIREFOX, "terminate called after throwing an instance of 'std::runtime_error'"), said(FIREFOX, at=NOW - 0.4, text="  what():  no such file: /home/anna/secret.txt"),
                      said(FIREFOX, "password=hunter2"), said("app-other@1.service", "panic: not mine"), dump(sig=6, trace=["libc.so.6", "libstdc++.so.6", "libgallium-26.1.so", "firefox"]))[0]
    text = P.as_text(p)
    assert "It hit an error inside the graphics driver at" in p.summary and 'The crash was in "libgallium-26.1.so", a part of the graphics driver.' in text
    assert "Before it crashed, it wrote: \"terminate called after throwing an instance of 'std::runtime_error'\", \"what(): no such file: ~/secret.txt\"." in " ".join(text.split())
    assert "hunter2" not in text and "not mine" not in text and "anna" not in text
    q = firefox.check(dump(sig=8, trace=["libc.so.6", "libxul.so"]))[0]
    assert "graphics driver" not in q.summary and 'The crash was in "libxul.so".' in P.as_text(q)


def test_a_program_in_a_sandbox_has_whole_paths_in_its_record(firefox):
    """As systemd-coredump 262.2 writes them for a program that has folders of its own, a Flatpak for example."""
    lib = "/usr/lib/x86_64-linux-gnu/"
    p, = firefox.check(dump(sig=6, trace=[f"{lib}libc.so.6", f"{lib}GL/default/lib/libgallium-26.1.so"]))
    assert "It hit an error inside the graphics driver at" in p.summary and 'The crash was in "libgallium-26.1.so", a part of the graphics driver.' in P.as_text(p)
    p, = firefox.check(dump(sig=8, trace=[f"{lib}libc.so.6", "/home/a/.local/share/Steam/steamapps/common/A Long Name/" + "x" * 90 + "/libzed.so", "zed"]))
    assert 'The crash was in "libzed.so".' in P.as_text(p)


def test_a_long_record_is_read_whole(firefox):
    """journalctl leaves a field of more than 4096 bytes out, unless it is asked for."""
    p = firefox.check(dump(trace=["libxul.so"], said="x" * 5000 + "\nStack trace of thread 1:\n  #0  0x00007f0000000000 n/a (libxul.so + 0x1)\n"))[0]
    assert 'The crash was in "libxul.so".' in P.as_text(p)


# --- several at once, and the desktop itself -------------------------------------------------------------------------------------------------------------------------

def three(pc):
    pc.menu("a", "Alpha")
    pc.menu("b", "Beta")
    pc.menu("c", "Gamma")
    return [dump(pid=n, unit=f"app-{x}@{HEX}.service", comm=x, exe=f"/usr/bin/{x}", at=NOW + n / 10) for n, x in enumerate("abc", 1)]


def test_programs_that_crash_together_are_one_message(pc):
    rows = three(pc)
    p, = pc.check(*rows)
    assert p.title == '"Alpha" and 2 other programs crashed' and p.summary.startswith('"Alpha", "Beta" and "Gamma" crashed within seconds of each other, at ')
    pc.home.joinpath(".local/state/tgos/game-told").unlink()
    assert pc.check(*rows[:2])[0].title == '"Alpha" and "Beta" crashed'


@pytest.mark.parametrize("comm,state,title,words", [
    ("kwin_wayland", "active", "The desktop crashed and came back", "The program that draws all windows (KWin) crashed at {at}, and the system started it again. \"Alpha\", \"Beta\" and \"Gamma\" went with it. Start them again, and check that your last changes were saved."),
    ("kwin_wayland", "failed", "The desktop crashed", "The program that draws all windows (KWin) crashed at {at}. "),
    ("Xwayland", "active", "A part of the desktop crashed: Steam and games may have closed", "The part that shows Steam, most games and some other programs (Xwayland) crashed at {at}. \"Alpha\", \"Beta\" and \"Gamma\" went with it. Start them again."),
])
def test_the_desktop_leads(pc, comm, state, title, words):
    unit = X.DESKTOP[comm]
    p, = pc.check(*three(pc), dump(pid=9, unit=unit, comm=comm, exe=f"/usr/bin/{comm}", at=NOW + 1), units={unit: (state, 5, "")})
    assert p.title == title and p.summary.startswith(words.format(at=time.strftime("%H:%M", time.localtime(NOW + 1))))


def test_the_taskbar(pc):
    unit = X.DESKTOP["plasmashell"]
    bar = dump(pid=9, unit=unit, comm="plasmashell", exe="/usr/bin/plasmashell")
    p, = pc.check(bar, units={unit: ("active", 5, "")})
    assert p.title == "The taskbar crashed and came back" and "Your open programs keep running, so there's nothing you need to do." in p.summary
    p, = pc.check(bar, three(pc)[0], units={unit: ("active", 5, "")})
    assert p.title == '"Alpha" crashed' and p.summary.endswith("nothing's wrong. The taskbar crashed too and came back by itself.")          # it takes no other program with it, and nobody has to start it again
    assert "the crash of plasmashell" in P.as_text(p)
    p, = pc.check(bar, *three(pc)[1:], units={unit: ("failed", 5, "")})
    assert p.title == '"Beta" and "Gamma" crashed' and "Start them again. If it keeps happening, restart the PC. The taskbar crashed too." in p.summary


def test_a_game_that_went_with_the_desktop_is_told_once(pc):
    """Seen on a real PC: Xwayland crashed, and Steam and the game ended (KI-82)."""
    pc.game("5", "Zed")
    pc.ran("5", start=int(NOW) - 1000, lasted=1003, code=1)
    row = dump(pid=9, unit=X.DESKTOP["Xwayland"], comm="Xwayland", exe="/usr/bin/Xwayland")
    assert pc.check(row, units={X.DESKTOP["Xwayland"]: ("active", 5, "")}) == []
    told = []
    W.check(W.instance(W.sessions(pc.home)[-1]), pc.home, ENTRIES, told.append, journalctl(row))
    assert told[0].title == '"Zed" closed after 17 minutes: a part of the desktop crashed'
    assert told[0].summary.startswith("3 seconds before that, the part of the desktop that shows Steam and most games (Xwayland) crashed, and the game lost its window.")


def test_a_game_whose_launcher_went_too_is_told_with_the_desktop(pc):
    pc.log.write_text("\n".join(steam_lines("5", int(NOW) - 100, 5)[:2]) + "\n")
    waited = []
    p, = pc.check(dump(pid=9, unit=X.DESKTOP["Xwayland"], comm="Xwayland", exe="/usr/bin/Xwayland"), units={X.DESKTOP["Xwayland"]: ("active", 5, "")}, sleep=waited.append)
    assert p.title == "A part of the desktop crashed: Steam and games may have closed" and len(waited) == X.GOING[1] - 1


# --- the watcher ---------------------------------------------------------------------------------------------------------------------------------------------------------

class Lines:
    def __init__(self):
        self.next, self.p = [], None

    def rows(self):
        out, self.next = [L.record(json.dumps(x)) for x in self.next], []
        return out

    def close(self):
        pass


def test_the_watcher_hands_over_what_comes_together(monkeypatch):
    clock, got, lines = [100.0], [], Lines()
    monkeypatch.setattr(X.time, "monotonic", lambda: clock[0])
    p = X.Programs(got.append, lines)

    def after(seconds, *rows):
        clock[0] += seconds
        lines.next = list(rows)
        p.look()
        return len(got)
    assert after(0, dump(at=NOW)) == 0 and after(3, dump(at=NOW + 3)) == 0 and after(3) == 0 and after(3) == 1
    assert got == [f"program-{int(NOW + 1)}-{int(NOW + 4)}"]
    assert after(3, dump(sig=X.SIGQUIT)) == 1 and after(20) == 1
    n = len(got)
    for i in range(int(X.LONGEST / 3)):                                              # it goes on and on: the first ones are not kept waiting forever
        after(3, dump(at=NOW + 100 + 3 * i))
    assert len(got) == n and after(3, dump(at=NOW + 200)) == n + 1
    clock[0] += X.MANY_SECONDS
    n = len(got)
    for i in range(400):                                                             # a service that crashes and starts again forever
        after(3, dump(at=NOW + 300 + 3 * i) if i % 4 == 0 else dump(sig=X.SIGQUIT))
    assert len(got) - n <= X.MANY + 1200 / X.QUIET + 1


@pytest.mark.parametrize("jump", [5 * 3600, -5 * 3600])
def test_a_clock_that_is_set_between_two_crashes_makes_two_checks(monkeypatch, jump):
    """One check of all the hours in between would tell of the crashes of an earlier session."""
    clock, got, lines = [100.0], [], Lines()
    monkeypatch.setattr(X.time, "monotonic", lambda: clock[0])
    p = X.Programs(got.append, lines)
    for rows in ([dump(at=NOW)], [dump(at=NOW + jump)], [], [], []):
        lines.next = rows
        p.look()
        clock[0] += 3
    assert got == [f"program-{int(at + 1)}-{int(at + 1)}" for at in (NOW, NOW + jump)]


def test_what_the_watcher_asks_for(monkeypatch):
    """One journalctl that waits: systemd's records of crashes, and only this account's."""
    p = X.Programs(lambda _: None)
    assert p.log.argv[0] == "journalctl" and {"--follow", "--lines=0", L.COREDUMP, f"COREDUMP_UID={os.getuid()}"} <= set(p.log.argv) and p.log.allowed()
    assert "_UID" in p.log.argv[-3] and not any("ENVIRON" in a or "CMDLINE" in a for a in p.log.argv)          # what can hold a password is not asked for


def test_a_waiting_journalctl_is_started_again(monkeypatch):
    started = []

    def popen(argv, **k):
        started.append(argv)
        return subprocess.Popen(["true"], **k)
    lines = graphics.NewLines(popen, lambda: True, ("journalctl", "x"), L.record)
    for _ in range(12):
        lines.rows()
        time.sleep(0.02)
    assert len(started) == 3                                                         # not forever
    lines.began -= graphics.NewLines.LONG                                            # but once in a while: it couldn't read anything, and nobody else hears of a crash
    for _ in range(6):
        lines.rows()
        time.sleep(0.02)
    assert len(started) == 4

    def fails(argv, **k):
        started.append(argv)
        raise OSError(12, "no memory")
    other = graphics.NewLines(fails, lambda: True, ("journalctl", "x"), L.record)
    assert [other.rows() for _ in range(5)] == [[]] * 5 and len(started) == 5
    other.began -= graphics.NewLines.LONG
    assert other.rows() == [] and len(started) == 6
    lines.left, lines.began = 3, 0.0
    monkeypatch.setattr(graphics.NewLines, "LONG", -1)
    for _ in range(12):
        lines.rows()
        time.sleep(0.02)
    assert len(started) > 6                                                           # but one that had run for long is


def test_the_whole_way_of_the_watcher(quiet, monkeypatch):  # noqa: F811
    lines, got = Lines(), []
    lines.next = [dump()]
    monkeypatch.setattr(X, "SETTLE", 0)
    W.watch(quiet.home, got.append, lambda _: None, 2, types.SimpleNamespace(rows=lambda: [], close=lambda: None), lines)
    assert f"program-{int(NOW + 1)}-{int(NOW + 1)}" in got


def test_the_instance_is_a_unit_name():
    assert X.INSTANCE.fullmatch("program-1797397424-1797397430") and not W.INSTANCE.fullmatch("program-1797397424-1797397430") and not graphics.INSTANCE.fullmatch("program-1-2")
    assert not X.INSTANCE.fullmatch("program-1-2; x")


# --- tgos why ------------------------------------------------------------------------------------------------------------------------------------------------------------

def why(monkeypatch, capsys, pc, rows, *argv, units=None):
    monkeypatch.setattr(X.last, "__defaults__", ("", 0.0, journalctl(*rows), systemd(units=units or {})))
    monkeypatch.setattr(X.unseen, "__defaults__", (journalctl(*rows),))
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    capsys.readouterr()
    rc = cli.main(["why", "--home", str(pc.home), *argv])
    return rc, capsys.readouterr().out


def test_the_command_tells_of_a_program_that_crashed(firefox, monkeypatch, capsys):
    rc, out = why(monkeypatch, capsys, firefox, [dump()])
    assert rc == 0 and out.startswith("Firefox crashed\n") and firefox.saved() == []
    assert why(monkeypatch, capsys, firefox, [dump()], "fire")[1].startswith("Firefox crashed\n")
    data = json.loads(why(monkeypatch, capsys, firefox, [dump()], "--json")[1])
    assert (data["name"], data["cause"], data["source"], data["report"]["kind"]) == ("Firefox", "crash", "recorded", "program")
    rc, out = why(monkeypatch, capsys, firefox, [dump()], "zed")
    assert rc == 1 and 'There\'s no closed game and no crashed program called "zed" here.' in out


def test_the_command_takes_what_came_last(firefox, monkeypatch, capsys):
    firefox.game("5", "Zed")
    firefox.ran("5", start=int(NOW) - 1000, lasted=900)
    assert why(monkeypatch, capsys, firefox, [dump()])[1].startswith("Firefox crashed\n")
    assert '"Zed" closed after 15 minutes' in why(monkeypatch, capsys, firefox, [dump(at=NOW - 500)])[1]
    assert '"Zed" closed after 15 minutes' in why(monkeypatch, capsys, firefox, [dump()], "zed")[1]


def test_the_command_knows_a_crash_of_the_last_week(firefox, monkeypatch, capsys):
    rc, out = why(monkeypatch, capsys, firefox, [])
    assert rc == 1 and out.startswith("TGOS found no closed game, and no program that crashed in the last week. A game from another launcher")
    old = [dump(at=time.time() - 30 * 3600)]
    assert why(monkeypatch, capsys, firefox, old)[1].startswith("Firefox crashed\n")
    firefox.game("5", "Zed")
    firefox.ran("5", start=int(NOW) - 3 * 86400, lasted=100)
    assert why(monkeypatch, capsys, firefox, old)[1].startswith("Firefox crashed\n")


@pytest.mark.parametrize("ago,words", [(90000, ["firefox"]), (9000, [])])
def test_the_command_about_a_crash_at_a_logout_of_long_ago(firefox, monkeypatch, capsys, ago, words):
    """The first question about what was being closed covers all the time up to the newest crash, the second one only that of the crash."""
    rows = [dump(at=NOW - ago), stopping(FIREFOX, NOW - ago - 10), *(stopping(FIREFOX, NOW - 5000 + n) for n in range(L.JOURNAL_RECORDS + 10)), dump(pid=7, unit="agent.service", comm="agent", exe="/usr/bin/agent")]
    rc, out = why(monkeypatch, capsys, firefox, rows, *words)
    assert rc == 1 and "Firefox crashed" not in out


def test_the_command_about_a_program_that_the_login_starts(pc, monkeypatch, capsys):
    """Its unit has the same name at every login, and runs again now."""
    as_installed(monkeypatch, pc)
    pc.menu("steam", "Steam", "usr/applications", "Categories=Game;", "steam %U")
    unit, crash = "app-steam@autostart.service", dict(comm="steam", exe="/home/a/.local/share/Steam/ubuntu12_32/steam", at=NOW - 3600)
    for words in ([], ["steam"]):
        assert why(monkeypatch, capsys, pc, [dump(unit=unit, **crash)], *words, units={unit: ("active", 999, "", NOW - 1800)})[1].startswith("Steam crashed\n")
    rc, out = why(monkeypatch, capsys, pc, [dump(unit=unit, **crash)], "steam", units={unit: ("active", 999, "", NOW - 7200)})           # the same start still runs: a part of it crashed
    assert rc == 0 and out.startswith('A part of Steam ("steam") crashed on ')


def test_that_the_pc_slept_since_a_crash_makes_no_new_start_of_a_program(monkeypatch):
    """The clock that systemd counts with stands still while the PC sleeps."""
    monkeypatch.setattr(X.time, "monotonic", lambda: 10_000.0)                         # an hour ago by the wall's clock, and the PC slept for most of it
    said = "ActiveState=active\nExecMainPID=0\nSourcePath=\nActiveEnterTimestampMonotonic=9000000000\nInactiveExitTimestamp=@{}\n"
    run = lambda at: lambda argv, **_k: types.SimpleNamespace(returncode=0, stdout=said.format(int(at)), stderr="")  # noqa: E731
    assert X.state(FIREFOX, run(NOW - 3900), None, NOW - 3600)[0] is True and X.state(FIREFOX, run(NOW - 900), None, NOW - 3600)[0] is False


def test_the_command_about_a_part_of_a_program_that_was_closed_later(pc, monkeypatch, capsys):
    """Each page of a browser on Chrome's base has the program's own name. Whether the program went on, its unit says: systemd writes down when it ended."""
    as_installed(monkeypatch, pc)
    pc.menu("chromium", "Chromium", "usr/applications", "Categories=Network;", "chromium %U")
    unit = f"app-chromium@{HEX}.service"
    row, used = dump(unit=unit, comm="chromium", exe="/usr/lib64/chromium/chromium", at=NOW - 7200), lambda after: unit_ran(0, NOW - 7200 + after, unit)[1]
    assert why(monkeypatch, capsys, pc, [row, used(3000)])[0] == 1
    rc, out = why(monkeypatch, capsys, pc, [row, used(3000)], "chrom")
    assert rc == 0 and out.startswith('A part of Chromium ("chromium") crashed on ') and "The rest of the program went on." in out
    for rows in ([row, used(2)], [row], [row, *unit_ran(NOW - 3600, NOW - 600, unit)]):         # it ended with the crash, or nothing says when. Or the later end is that of another start
        assert why(monkeypatch, capsys, pc, rows, "chrom")[1].startswith("Chromium crashed\n")
    assert [p.title for p in pc.check(row, used(3000))] == ["Chromium crashed"]                # what it left behind kept its unit, and the watcher saw that
    monkeypatch.setattr(os, "geteuid", os.getuid)
    assert X.last(pc.home, "chrom", 0.0, journalctl(row, used(3000)), systemd())[0][0].name == "Chromium"


def test_the_command_says_why_it_may_know_of_no_crash(firefox, monkeypatch, capsys):
    monkeypatch.setattr(L, "blind_spot", lambda *a: L.NOT_RECORDED)
    for words in ([], ["firefox"]):
        rc, out = why(monkeypatch, capsys, firefox, [], *words)
        assert rc == 1 and f" {L.NOT_RECORDED} A game from another launcher" in out
    hidden = [dump(pid=n, unit="agent.service", comm="agent", exe="/usr/bin/agent", at=NOW - n) for n in range(1, L.JOURNAL_RECORDS + 10)]
    assert L.TOO_MANY in why(monkeypatch, capsys, firefox, hidden, "firefox")[1]
    assert L.NOT_RECORDED not in why(monkeypatch, capsys, firefox, hidden[:3], "firefox")[1]      # it is recorded
    assert X.unseen(lambda argv, **k: types.SimpleNamespace(returncode=1, stdout="", stderr="")) == L.NOT_READ


def test_the_command_tells_of_a_part_only_when_asked(firefox, monkeypatch, capsys):
    rows, units = [dump(comm="RDD Process", sig=5)], {FIREFOX: ("active", 0, "")}
    assert why(monkeypatch, capsys, firefox, rows, units=units)[0] == 1
    rc, out = why(monkeypatch, capsys, firefox, rows, "firefox", units=units)
    assert rc == 0 and out.startswith('A part of Firefox ("firefox") crashed on ') and "The rest of the program went on." in out


def test_the_command_tells_of_a_program_whose_own_window_is_open(firefox, monkeypatch, capsys):
    """Firefox itself crashed. The window about that, or the Firefox that was started from it, keeps its unit."""
    for argv in ((), ("firefox",)):
        rc, out = why(monkeypatch, capsys, firefox, [dump()], *argv, units={FIREFOX: ("active", 0, "")})
        assert rc == 0 and out.startswith("Firefox crashed\n") and "A part of" not in out


# --- the texts ---------------------------------------------------------------------------------------------------------------------------------------------------------------

LONG_NAMES = ["About This PC (Info Center)", "Settings (System Settings)", "Passwords (KWalletManager)", "Files (Dolphin)", "Terminal (Konsole)", "Desktop Sharing (Krfb)"]          # as the start menu calls them (packaging/look/names.py)


def every_text(name='"A program with a very long name that somebody gave it ..."'):
    app = X.App("x", "x", "/usr/share/applications/x.desktop")
    def one(n=name, **k):
        return X.Crashed(L.Record(100, 11, "app-x@0.service", "x", "/usr/bin/x", NOW, NOW + 1), n, app, **k)
    around = X.Crashed(L.Record(100, 11, "app-x@0.service", "gamescope-wl", "/usr/bin/gamescope", NOW, NOW + 1), '"gamescope"', app, by=name[:61] + '"', times=12)
    fine = graphics.stops_in([graphics.Row(NOW - 5 + i, x) for i, x in enumerate(HANG)])[0]
    lost = graphics.stops_in([graphics.Row(NOW - 5, HANG[1]), graphics.Row(NOW - 4, "amdgpu 0000:03:00.0: amdgpu: GPU reset(1) failed")])[0]
    arounds = [X.Around(), X.Around(card=fine), X.Around(card=lost), X.Around(memory=NOW - 5, memory_of="an-other-program"), X.Around(woke=NOW - 5), X.Around(disk_full=True), X.Around(library="libgallium-26.so")]
    groups = [[one()], [one(times=2)], [one(times=12)], [one(by="Heroic Games Launcher")], [around], [one(), one("Beta")], [one(), *(one(f"Program {i}") for i in range(9))],
              *([one("x", desktop=d, back=b), *more] for d in X.DESKTOP for b in (True, False) for more in ([], [one()], [one(), *(one(f"Program {i}") for i in range(9))], *([one(x) for x in LONG_NAMES[:n]] for n in (1, 2, 3, 4, 6)))),
              *([*some, one("x", desktop="plasmashell", back=True)] for some in ([one()], [one(), one("Beta")], *([one(x) for x in LONG_NAMES[:n]] for n in (2, 3, 4, 5, 6))))]
    return [(g, a, X.report(g, a, last_time=last)[0]) for g in groups for a in arounds for last in (False, True)]


def test_every_notice_fits_on_the_screen():
    """What Plasma shows of a title and of a body (E-760)."""
    for g, a, p in every_text():
        p.text_file = "x"
        assert len(p.title) <= W.LONGEST_TITLE, p.title
        body = W._body(p)
        assert len(p.summary) + len(" Click to see more.") <= W.LONGEST_BODY and body.startswith(p.summary), (len(p.summary), p.summary)


def test_no_text_says_a_thing_twice_or_calls_a_guess_certain():
    for g, a, p in every_text():
        text = P.as_text(p)
        sentences = [x for x in re.split(r"(?<=[.?!]) |\n", text) if len(x) > 25]
        assert len(sentences) == len(set(sentences)), [x for x in sentences if sentences.count(x) > 1]
        if p.title.endswith(("full", "woke up")) and not g[0].desktop:
            assert "most likely" in p.summary
        assert not re.search(r"\bundefined\b|None|\{|\}|  \w", text.replace("\n  ", "\n")), text


# --- when a launcher changes how it writes its log ---------------------------------------------------------------------------------------------------------------------------------

ZED = "app-steam-app5-77.scope"


def unit_ran(start, end, unit=ZED):
    """What systemd writes about a unit: its start, and at its end what it used."""
    own = {"_UID": str(os.getuid()), "USER_UNIT": unit}
    rows = [{**own, "MESSAGE_ID": L.UNIT_STARTED.partition("=")[2], "__REALTIME_TIMESTAMP": str(int(start * 1e6)), "MESSAGE": f"Started {unit}."}]
    return rows + ([{**own, "MESSAGE_ID": L.UNIT_USED.partition("=")[2], "__REALTIME_TIMESTAMP": str(int(end * 1e6)), "MESSAGE": f"{unit}: Consumed 5min 3.123s CPU time over 6min wall clock time, 2G memory peak."}] if end else [])


@pytest.mark.parametrize("first,gap,second", [(60, 40, 30), (10, 25, 60)])
def test_the_same_game_right_after_a_start_that_steam_wrote_down(pc, first, gap, second):
    """It was closed, started again at once, and crashed; Steam died with it, so its log has only the start before."""
    pc.game("5", "Zed")
    again = int(NOW) - second
    pc.log.write_text("\n".join([*steam_lines("5", again - gap - first, first), *steam_lines("5", again, second)[:2]]) + "\n")
    units = [*unit_ran(again - gap - first, again - gap, "app-steam-app5-1.scope"), *unit_ran(again, NOW, "app-steam-app5-2.scope")]
    row = dump(unit="app-steam-app5-2.scope", comm="zed", exe="/home/a/zed", at=NOW)
    p, = look(pc, f"steam-5-{int(NOW)}", row, *units)[1]
    assert p.title.startswith('"Zed" crashed after ') and len(pc.saved()) == 1
    assert L.unwritten(pc.home, NOW - 400, NOW + 100, journalctl(*unit_ran(again - gap - first - 20, again - gap - first - 2, "app-steam-app5-0.scope"), *units[:2])) == []        # its install step


def changed(pc):
    """Steam's log in a form that nobody knows yet."""
    text = pc.log.read_text() if pc.log.exists() else ""
    pc.log.write_text(re.sub(r"AppID (\d+)", r"App=\1", text).replace("from running list", "(app no longer running)") + "[2026-12-24 10:00:00] Client version: 1\n" * 30)


def look(pc, name, *rows):
    told = []
    return W.check(name, pc.home, ENTRIES, lambda p: told.append(p), journalctl(*rows), lambda _: None), told


def test_a_game_that_steams_changed_log_does_not_have_is_told_by_the_systems_records(pc):
    pc.game("1938090", "Call of Duty")
    pc.ran("1938090", start=int(NOW) - 20, lasted=20)
    changed(pc)
    assert W.sessions(pc.home) == []
    unit = "app-steam-app1938090-77.scope"
    rc, told = look(pc, f"steam-1938090-{int(NOW)}", *unit_ran(NOW - 20, NOW, unit))
    assert rc == 0 and [p.title for p in told] == ["Call of Duty closed after 20 seconds: it doesn't support Linux"]
    assert "Steam's own log doesn't have this start, so the times are from the system's records." in P.as_text(told[0])
    # A crash is told too, and nothing is said about an exit code, because nobody knows it.
    pc.game("5", "Zed")
    rc, told = look(pc, f"steam-5-{int(NOW)}", *unit_ran(NOW - 1000, NOW), dump(pid=1, unit=ZED, comm="zed", exe="/home/a/zed"))
    assert rc == 0 and [p.title for p in told] == ['"Zed" crashed after 17 minutes'] and "code" not in P.as_text(told[0])


@pytest.mark.parametrize("late,rc", [(1, 0), (9, 1)])
def test_a_slow_answer_of_the_journal_loses_no_game_that_only_systemd_knows(pc, late, rc):
    pc.game("5", "Zed")
    rows, left, waited, told = journalctl(*unit_ran(NOW - 1000, NOW), dump(pid=1, unit=ZED, comm="zed", exe="/home/a/zed")), [late], [], []

    def run(argv, **k):
        if left[0]:
            left[0] -= 1
            raise subprocess.TimeoutExpired(argv, 20)
        return rows(argv, **k)
    assert W.check(f"steam-5-{int(NOW)}", pc.home, ENTRIES, told.append, run, waited.append) == rc
    assert waited == [W.JOURNAL_AGAIN] and [p.title for p in told] == (['"Zed" crashed after 17 minutes'] if rc == 0 else [])
    assert W.check("steam-6-1797397424", pc.home, ENTRIES, told.append, rows, waited.append) == 1 and len(waited) == 1            # there was none: nobody waits


@pytest.mark.parametrize("off", [0, 3600, -5 * 3600, 2 * 3600 + 1800, 45 * 60])
def test_what_steams_log_has_is_never_told_by_the_systems_records(pc, off):
    """Also after a change of the time zone, which the log does not name."""
    pc.game("5", "Zed")
    pc.ran("5", start=int(NOW) - 20 + off, lasted=20)
    run = journalctl(*unit_ran(NOW - 20, NOW + 0.4))
    assert L.unwritten(pc.home, NOW - 100, NOW + 100, run) == [] and look(pc, f"steam-5-{int(NOW)}", *unit_ran(NOW - 20, NOW)) == (1, [])
    if not off:                                  # seen on a real PC: what a game left behind kept its unit for half an hour after the end in the log
        assert L.unwritten(pc.home, NOW - 100, NOW + 5000, journalctl(*unit_ran(NOW - 20, NOW + 1900))) == []


@pytest.mark.parametrize("before", [2700, 3600, 5 * 3600])
def test_an_earlier_start_does_not_hide_one_that_steams_log_does_not_have(pc, before):
    """Steam died with the game, or writes its log in a new form since noon. Earlier that day the same game ran, whole quarters of an hour before."""
    pc.game("5", "Zed")
    pc.ran("5", start=int(NOW) - 20 - before, lasted=700)
    assert len(L.unwritten(pc.home, NOW - 100, NOW + 100, journalctl(*unit_ran(NOW - 20, NOW)))) == 1
    pc.log.write_text("")                                                                       # the same, and it ran for as long as this time
    pc.ran("5", start=int(NOW) - 20 - before, lasted=20)
    both = journalctl(*unit_ran(NOW - 20 - before, NOW - before, "app-steam-app5-1.scope"), *unit_ran(NOW - 20, NOW))
    assert [round(s.end) for s in L.unwritten(pc.home, NOW - 80000, NOW + 100, both)] == [round(NOW)]


def test_steams_install_step_and_the_game_are_one_start(pc):
    rows = [*unit_ran(NOW - 200, NOW - 190, "app-steam-app5-70.scope"), *unit_ran(NOW - 188, NOW), *unit_ran(NOW - 5000, NOW - 4000, "app-steam-app5-60.scope"), *unit_ran(NOW - 30, None, "app-steam-app6-1.scope")]
    assert [(s.app, round(NOW - s.start), round(NOW - s.end), s.nth) for s in L.seen_by_systemd(NOW - 9000, NOW + 1, journalctl(*rows))] == [("5", 5000, 4000, 1), ("5", 200, 0, 2)]
    assert L.seen_by_systemd(NOW - 9000, NOW + 1, journalctl(*unit_ran(NOW - 200, NOW - 190, "app-steam-app5-70.scope"), *unit_ran(NOW - 188, None))) == []       # the game itself still runs
    other = [{**r, "_UID": "4242"} for r in rows]
    assert L.seen_by_systemd(NOW - 9000, NOW + 1, journalctl(*other)) == []


def test_the_watcher_notices_a_game_whose_end_steams_log_does_not_have(monkeypatch):
    clock, got = [100.0], []
    monkeypatch.setattr(X.time, "monotonic", lambda: clock[0])

    class Units:
        next: list = []

        def rows(self):
            out, self.next = [L.unit_line(json.dumps(x)) for x in self.next], []
            return out
    log = Units()
    p = X.Programs(got.append, log)

    def after(seconds, *rows, wrote=None):
        clock[0] += seconds
        log.next = list(rows)
        p.look(wrote or {})
        return got[:]
    start, end = unit_ran(NOW - 300, NOW)
    after(0, start)
    assert after(300, end) == [] and after(X.LOG_LATE - 1) == [] and after(1) == [f"steam-5-{int(NOW)}"] and after(100) == [f"steam-5-{int(NOW)}"]
    got.clear()
    after(0, start)
    assert after(300, end, wrote={"5": clock[0] + 299}) == [] and after(30, wrote={"5": clock[0] - 1}) == []        # Steam's log has it
    before = {"5": clock[0] - 50}
    after(0, start)
    assert after(300, end, wrote=before) == [] and after(30, wrote=before) == [f"steam-5-{int(NOW)}"]      # it has only the end of the start before
    got.clear()
    after(0, start)
    after(10, end)
    after(5, unit_ran(NOW, None, "app-steam-app5-78.scope")[0])                        # that was the install step
    assert after(100) == []


def test_a_crash_in_a_unit_of_steams_is_never_lost(pc):
    """With a changed log the game itself is looked into, by its unit's end. Without that record too, the crash is told like that of any program, with the game's name."""
    pc.game("5", "Zed")
    changed(pc)
    row = dump(pid=1, unit=ZED, comm="zed.x86_64", exe="/home/a/zed.x86_64")
    assert pc.check(row, *unit_ran(NOW - 100, NOW + 1)) == [] and pc.saved() == []
    assert [p.title for p in pc.check(row)] == ['"Zed" crashed']
    # An old start in the log that never got an end, because Steam died with it: this crash is not its.
    pc.log.write_text("\n".join(steam_lines("5", int(NOW) - 50000, 5)[:2]) + "\n")
    assert [p.title for p in pc.check(dump(pid=1, sig=6, unit=ZED, comm="zed.x86_64", exe="/home/a/zed.x86_64"))] == ['"Zed" crashed']


START = "Spawning game process category=Launch.GameSpawning app_id=fn:4fe75bbc5a674f4f9b356b5c90567da5:Fortnite "


@pytest.mark.parametrize("start,end,app", [
    (START, "Game session ended category=Launch.SessionEnded app_id=fn:4fe7:Fortnite result=unobservable duration_ms=9", "Fortnite"),
    ("Spawning game process app_id=Fortnite x=1", "Game session ended app_id=Fortnite", "Fortnite"),
    ("Launching category=Launch.GameSpawning x=1 app_id=fn:4fe7:Fortnite", "It is over category=Launch.SessionEnded", "Fortnite"),
    ("Spawning game process game=Fortnite x=1", "Game session ended game=Fortnite exit_code=3", L.NAMELESS), (START, "Game session ended game=Fortnite", "Fortnite"),
])
def test_epics_lines_are_read_by_one_of_their_two_marks(start, end, app):
    log = L.EpicLog()
    assert log.feed(f"{zulu(NOW - 60)}  INFO {start}") is None
    s = log.feed(f"{zulu(NOW)}  INFO {end}")
    assert s and (s.app, s.lasted, s.launcher) == (app, 60.0, "epic") and W.INSTANCE.fullmatch(W.instance(s))
    assert log.odd == (app == L.NAMELESS)


@pytest.mark.parametrize("code,fault", [("-1073741819", 0xC0000005), ("3221225477", 0xC0000005), ("3221226505", 0xC0000409), ("5", 0), ("0", 0), ("139", 0)])
def test_the_code_of_a_windows_program_that_crashed(code, fault):
    """The words are those in the program of Epic's launcher 0.139.0 (E-813); such a line was not seen in a log yet."""
    log = L.EpicLog()
    log.feed(f"{zulu(NOW - 60)}  INFO {START}")
    s = log.feed(f"{zulu(NOW)}  INFO Game session ended exit_code={code} exit_code_hex=0x{int(code) & 0xFFFFFFFF:08X} category=Launch.SessionEnded app_id=fn:4fe7:Fortnite")
    f = W.Facts(s, "Fortnite", signal=0)
    w = W.explain(f)
    assert s.fault == fault and (w.cause == "crash") == bool(fault)
    if fault:
        text = P.as_text(W.report(f, w))
        assert w.title == "Fortnite crashed after 60 seconds" and f"The game's launcher recorded the crash (code 0x{fault:08X}: the program " in text and "noted the code" not in text


def test_a_game_of_epics_without_a_readable_name_is_still_explained(pc):
    s = L.Session("epic", L.NAMELESS, NOW - 9, NOW, None, proton=True)
    assert W.identify(s, pc.home, ENTRIES)[0] == "A game from Epic's launcher"


def test_a_new_form_of_epics_log_is_named(pc, monkeypatch, capsys):
    logs = pc.home / L.EPIC_HOMES[0] / "logs"
    logs.mkdir(parents=True)
    f = logs / "EpicGamesLauncher_2026-12-24_10-00-00.log"

    def unread(*lines):
        f.write_text("\n".join(lines) + "\n")
        return L.unread(W.epic_logs(pc.home))
    at, plain = zulu(NOW), [f"{zulu(NOW)}  INFO something else"] * 50
    assert not unread(*epic_lines(NOW - 60, 60)) and not unread(*plain) and not unread("==== a header", "x") and not unread(*plain, f"{at} INFO Game session ended app_id=fn:1:Fortnite")
    assert not unread(*plain, "... (last message repeated 3 times)", f"{at}  INFO {START}")                             # it runs
    assert unread(*(x.replace("T", " ").replace("Z", "") for x in plain))                                              # another form of the time
    assert unread(*plain, f"{at} INFO Spawning game process game=Fortnite")                                             # another field for the name
    odd = f"{at} INFO launcher: EAC readiness checked: timed out"                                                       # one odd line beside a game that was read well says nothing about the form
    assert not unread(*epic_lines(NOW - 60, 60), odd) and not unread(odd, *epic_lines(NOW - 60, 60)) and not unread(*plain, odd, f"{at}  INFO {START}")
    assert not unread(*[f"{at} INFO Game session ended app_id=fn:1:Fortnite"] * 2, *epic_lines(NOW - 60, 60))
    assert unread(*plain, *[f"{at} INFO Game session ended app_id=fn:1:Fortnite"] * 2)                                  # another word for the start
    rc, out = why(monkeypatch, capsys, pc, [])
    assert rc == 1 and W.UNREAD in out and "app shows" not in out
    assert W.UNREAD not in why(monkeypatch, capsys, pc, [], "--json")[1]
    f.unlink()
    assert not L.unread(W.epic_logs(pc.home)) and W.UNREAD not in why(monkeypatch, capsys, pc, [])[1]


def test_the_command_finds_a_game_that_steams_log_does_not_have(pc, monkeypatch, capsys):
    pc.game("5", "Zed")
    rows = unit_ran(NOW - 1000, NOW)
    monkeypatch.setattr(L.unwritten, "__defaults__", (journalctl(*rows),))
    rc, out = why(monkeypatch, capsys, pc, [])
    assert rc == 0 and out.startswith('"Zed" closed after 17 minutes, on ') and "It left no crash report, so it looks like a normal end." in out and W.BY_SYSTEM in out
    pc.ran("5", start=int(NOW) - 30, lasted=60)                                      # a later one, in the log
    assert W.BY_SYSTEM not in why(monkeypatch, capsys, pc, [])[1]


def test_easy_anti_cheats_log_in_a_new_form_is_not_called_missing(pc):
    f = W.Facts(L.Session("steam", "5", NOW - 9, NOW, 0), "Zed", [games.entry()], signal=0)
    none, some = ("Easy Anti-Cheat left no message for this start.", "Easy Anti-Cheat's own log for this start has no result that TGOS knows.")
    w = W.Why("unknown", "unknown")
    assert none in W.details(f, w)
    f.eac_wrote = True
    assert some in W.details(f, w) and none not in W.details(f, w)


# --- the image ---------------------------------------------------------------------------------------------------------------------------------------------------------------

FILES = Path(__file__).resolve().parents[1] / "image/files"


def test_kwins_own_message_about_xwayland_is_off():
    """KNotifications reads kwin.notifyrc from the configuration folders first: /etc/xdg, and before it the person's own ~/.config. Seen with the real KWin in the lab (E-812)."""
    text = (FILES / "etc/xdg/kwin.notifyrc").read_text()
    assert [x for x in text.splitlines() if x and not x.startswith("#")] == ["[Event/xwaylandcrash]", "Action=None"]
    assert X.DESKTOP["Xwayland"] == X.DESKTOP["kwin_wayland"] == "plasma-kwin_wayland.service"


def test_the_units_say_what_they_do():
    units = FILES / "usr/lib/systemd/user"
    watch, check = ((units / n).read_text() for n in ("tgos-game-watch.service", "tgos-game-check@.service"))
    assert "a game or a program closes by itself" in watch and "second journalctl" in watch and "this game or program close" in check
    assert int(re.search(r"TasksMax=(\d+)", watch)[1]) >= 4                             # the watcher and two journalctls


# --- a log that has only a part of what it had ------------------------------------------------------------------------------------------------------------------------------------

EPIC = f"app-com.epicgames.launcher@{HEX}.service"
END = "Game session ended category=Launch.SessionEnded"


@pytest.mark.parametrize("end", ["The game is over category=Launch.Finished", None])
@pytest.mark.parametrize("app,comm,title", [("Fortnite", "GameThread", "Fortnite crashed"), ("Sugar", "Game-Win64-Ship", "Rocket League crashed"), ("Heron", "Alan.exe", '"Alan.exe" crashed')])
def test_a_crash_of_a_game_whose_end_epics_log_never_gets(pc, monkeypatch, capsys, end, app, comm, title):
    """Its launcher writes the end in a new form, or was closed before the game. On a real PC 2 of 9 starts had no end."""
    pc.epic_ran(int(NOW) - 600, 600, app=app)
    log, = (pc.epic / "logs").iterdir()
    lines = log.read_text().splitlines()
    log.write_text("\n".join([*lines[:-1], *([lines[-1].replace(END, end)] if end else [])]) + "\n")
    row, units, waited = dump(unit=EPIC, comm=comm, exe="/home/a/proton/files/bin/wine64-preloader"), {EPIC: ("active", 7, "")}, []
    p, = pc.check(row, units=units, sleep=waited.append)
    assert p.title == title and "Epic's launcher had started it." in p.summary and X.OPEN - 10 <= sum(waited) <= X.OPEN and len(pc.saved()) == 1
    assert why(monkeypatch, capsys, pc, [row], units=units)[1].startswith(title + "\n")
    monkeypatch.undo()


def test_such_a_crash_waits_for_the_line_about_the_end(pc):
    pc.epic_ran(int(NOW) - 600, 600)
    log, = (pc.epic / "logs").iterdir()
    text = log.read_text()
    log.write_text("\n".join(text.splitlines()[:-1]) + "\n")
    row = dump(unit=EPIC, comm="GameThread", exe="/home/a/proton/files/bin/wine64-preloader")
    assert pc.check(row, sleep=lambda _: log.write_text(text)) == [] and pc.saved() == []                         # the watcher has the game itself looked into
    log.write_text("\n".join(text.splitlines()[:-1]) + "\n")
    for comm, exe in (*((x, "/home/a/proton/files/bin/wine64-preloader") for x in ("wineserver", "EOSOverlayRende", "FortniteLaunche", "UnityCrashHandl", "EpicWebHelper.e")), ("python3", "/usr/bin/python3.15")):
        assert pc.check(dump(unit=EPIC, comm=comm, exe=exe), units={EPIC: ("active", 7, "")}) == [], comm           # a helper: the game goes on
    assert pc.saved() == []


@pytest.mark.parametrize("seconds,told", [(40, []), (300, ["Fortnite crashed"])])
def test_one_crash_is_one_notice_and_one_report_whenever_its_end_is_written_down(pc, seconds, told):
    """Epic's launcher writes that Fortnite has ended when everything of it is gone (seen on a real PC)."""
    pc.epic_ran(int(NOW) - 600, 600 + seconds)
    log, = (pc.epic / "logs").iterdir()
    text, waited, units = log.read_text(), [], {EPIC: ("active", 7, "")}
    log.write_text("\n".join(text.splitlines()[:-1]) + "\n")
    row = dump(unit=EPIC, comm="GameThread", exe="/home/a/proton/files/bin/wine64-preloader")

    def sleep(for_):
        waited.append(for_)
        if sum(waited) >= seconds:
            log.write_text(text)
    assert [p.title for p in pc.check(row, units=units, sleep=sleep)] == told and len(pc.saved()) == len(told)
    log.write_text(text)
    more = []
    assert W.check(f"epic-Fortnite-{int(NOW) - 600}", pc.home, ENTRIES, lambda p, *_: more.append(p.title), journalctl(row), lambda _: None) == 0
    assert len(told + more) == 1 and len(pc.saved()) == 1, (told, more, [p.title for p in pc.saved()])


def test_what_was_left_of_fortnite_crashed_after_it_had_shut_down(pc):
    pc.epic_ran(int(NOW) - 600, 600)
    log, = (pc.epic / "logs").iterdir()
    log.write_text("\n".join(log.read_text().splitlines()[:-1]) + "\n")
    games.fortnite_log(pc, "x", at=NOW, start=NOW - 580)
    own = next(pc.home.glob(str(L.EPIC_HOMES[0] / "compat/compatdata/Fortnite/**/FortniteGame.log")))
    own.write_text(own.read_text() + games.unreal(NOW - 60, "LogExit: Game engine shut down"))
    row = dump(unit=EPIC, comm="GameThread", exe="/home/a/proton/files/bin/wine64-preloader")
    assert pc.check(row, units={EPIC: ("active", 7, "")}) == [] and pc.saved() == []


def test_a_game_is_told_once_whoever_looks_at_it_first(pc):
    """The crash's record came late: the program's check had the game looked into, and then the watcher does."""
    pc.game("5", "Zed")
    pc.ran("5", start=int(NOW) - 6, lasted=6, code=0)
    row, got = dump(pid=5000, unit=ZED, comm="zed", exe="/home/a/zed", at=NOW, took=7), []
    for _ in range(2):
        assert W.check(f"steam-5-{int(NOW) - 6}", pc.home, ENTRIES, lambda p, *_: got.append(p.title), journalctl(row), lambda _: None) == 0
    assert got == ['"Zed" crashed after 6 seconds']


def test_steam_in_a_flatpak_without_a_readable_end(pc):
    log = pc.home / ".var/app/com.valvesoftware.Steam/.local/share/Steam/logs/gameprocess_log.txt"
    log.parent.mkdir(parents=True)
    (log.parents[1] / "steamapps").mkdir()
    log.write_text("\n".join(steam_lines("5", int(NOW) - 100, 100)[:2]) + "\n")
    unit = "app-flatpak-com.valvesoftware.Steam-1.scope"
    p, = pc.check(dump(unit=unit, comm="zed.x86_64", exe="/home/a/zed.x86_64"), units={unit: ("active", 0, "")})
    assert p.title == '"zed.x86_64" crashed' and p.summary.startswith("Steam had started it.")
    for comm, exe in (("fossilize_repla", "/home/a/.local/share/Steam/ubuntu12_64/fossilize_replay"), ("gldriverquery", "/home/a/.local/share/Steam/ubuntu12_64/gldriverquery"), ("gst-plugin-scan", "/usr/libexec/gst-plugin-scanner")):
        assert pc.check(dump(unit=unit, comm=comm, exe=exe, pid=77), units={unit: ("active", 0, "")}) == [], comm
    assert len(pc.saved()) == 1
    p, = pc.check(dump(unit=unit, comm="hl2_linux", exe="/home/a/.local/share/Steam/steamapps/common/Half-Life/linux64/hl2_linux", pid=78), units={unit: ("active", 0, "")})
    assert p.title == '"hl2_linux" crashed'


@pytest.mark.parametrize("old,new", [("adding PID", "started process"), ("from running list", "is no longer running"), ("AppID", "[game] AppID")])
def test_the_watcher_notices_that_steam_changed_only_one_of_its_lines(pc, monkeypatch, old, new):
    """The line about the end alone is no proof that the log has this start."""
    clock, got = [1000.0], []
    monkeypatch.setattr(W.time, "monotonic", lambda: clock[0])
    pc.game("1938090", "Call of Duty")
    pc.log.write_text("")
    unit = "app-steam-app1938090-77.scope"

    class Units:
        next: list = []

        def rows(self):
            out, self.next = [L.unit_line(json.dumps(x)) for x in self.next], []
            return out
    units = Units()
    w, p = W.Watcher(pc.home, got.append), X.Programs(got.append, units, gone=lambda _: False)
    w.look()
    lines = [x.replace(old, new) for x in steam_lines("1938090", int(NOW) - 20, 20)]
    for wait, some, rows in ((0, lines[:2], unit_ran(NOW - 20, NOW, unit)[:1]), (20, lines[2:], unit_ran(NOW - 20, NOW, unit)[1:]), *((5, [], []) for _ in range(12))):
        clock[0] += wait
        with pc.log.open("a") as f:
            f.write("".join(x + "\n" for x in some))
        units.next = rows
        w.look()
        p.look(w.wrote)
    assert got == [f"steam-1938090-{int(NOW)}"]
    rc, told = look(pc, got[0], *unit_ran(NOW - 20, NOW, unit))
    assert rc == 0 and [x.title for x in told] == ["Call of Duty closed after 20 seconds: it doesn't support Linux"]


def test_the_card_is_not_listened_to_for_a_game_that_ended_by_the_systems_records(pc, monkeypatch):
    clock, seen, rows = [1000.0], [], []
    monkeypatch.setattr(W.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(W.Card, "look", lambda self, s: seen.append(s and s.app))
    pc.log.write_text("")
    begin, end = unit_ran(NOW - 20, NOW)

    def sleep(_):
        if clock[0] == 1000:                                                                    # Steam's log never gets the end
            pc.log.write_text("\n".join(steam_lines("5", int(NOW) - 20, 20)[:2]) + "\n")
        rows.extend({1000: [begin], 1010: [end]}.get(clock[0], []))
        clock[0] += 5
    got = []
    W.watch(pc.home, got.append, sleep, 9, crashes=types.SimpleNamespace(p=object(), rows=lambda: [L.unit_line(json.dumps(rows.pop(0))) for _ in rows[:]]))
    assert seen[1] == "5" and seen[-1] is None and got[-1] == f"steam-5-{int(NOW)}"


def test_other_words_behind_the_line_about_a_further_process_start_no_game(pc):
    lines = steam_lines("5", int(NOW) - 7200, 7200)
    late = f"[{time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(NOW - 3))}] AppID 5 adding PID 5002 as a tracked process (parent 5001)"
    pc.log.write_text("\n".join([lines[0], lines[1] + " (parent 5000)", late, *lines[2:]]) + "\n")
    s, = W.sessions(pc.home)
    assert (round(s.lasted), s.launched, s.pids, s.exit_code) == (7200, True, {5000, 5001, 5002}, 0)


def test_a_game_whose_start_has_no_command_any_more(pc, monkeypatch, capsys):
    """The unit began with the first line about it, so that was the start."""
    pc.game("1938090", "Call of Duty")
    pc.ran("1938090", start=int(NOW) - 20, lasted=20, command=False)
    unit, name = "app-steam-app1938090-77.scope", f"steam-1938090-{int(NOW) - 20}"
    assert [p.title for p in look(pc, name, *unit_ran(NOW - 20, NOW, unit))[1]] == ["Call of Duty closed after 20 seconds: it doesn't support Linux"]
    assert look(pc, name, *unit_ran(NOW - 900, NOW, unit))[1] == []                                                 # it ran before Steam saw it
    run = journalctl(*unit_ran(NOW - 20, NOW, unit))
    monkeypatch.setattr(W.by_its_unit, "__defaults__", (run,))
    monkeypatch.setattr(W.look_into, "__defaults__", (run, ()))
    assert why(monkeypatch, capsys, pc, [])[1].startswith("Call of Duty closed after 20 seconds: it doesn't support Linux\n")


@pytest.mark.parametrize("off", [3600, -3600, 6 * 3600, -6 * 3600, 8 * 3600, -9 * 3600])
def test_after_a_journey_a_crash_is_told_once_and_the_command_knows_it(pc, monkeypatch, capsys, off):
    pc.game("5", "Zed")
    pc.ran("5", start=int(NOW) - 1000 + off, lasted=1000)
    rows = [*unit_ran(NOW - 1000, NOW), dump(pid=5000, unit=ZED, comm="zed", exe="/home/a/zed", at=NOW - 0.5, took=0.2)]
    assert [p.title for p in look(pc, f"steam-5-{int(NOW) - 1000 + off}", *rows)[1]] == ['"Zed" crashed after 17 minutes']
    assert pc.check(*rows) == [] and len(pc.saved()) == 1
    monkeypatch.setattr(W.by_its_unit, "__defaults__", (journalctl(*rows),))
    monkeypatch.setattr(W.look_into, "__defaults__", (journalctl(*rows), ()))
    assert why(monkeypatch, capsys, pc, rows)[1].startswith('"Zed" crashed after 17 minutes\n')


@pytest.mark.parametrize("zone,then,lasted,says", [("America/Chicago", "America/Chicago", 3660, "61 minutes"), ("America/Chicago", "America/Chicago", 1200, "20 minutes"),
                                                  ("America/New_York", "Europe/London", 1500, "25 minutes"), ("Europe/London", "America/New_York", 6 * 3600, "6 hours")])
def test_how_long_a_game_ran_while_the_clocks_or_the_time_zone_changed(pc, monkeypatch, capsys, zone, then, lasted, says):
    """The watcher read the start when it was written, and the unit has it too. By Steam's log alone the first one lasted for a minute."""
    start, clock = 1793514600, [0.0]                                                 # 2026-11-01 at 1:30 in Chicago, for the first time that night
    monkeypatch.setattr(W.time, "time", lambda: clock[0])
    pc.game("5", "Zed")
    try:
        lines = []
        for at, name, part in ((start, zone, slice(0, 2)), (start + lasted, then, slice(2, 5))):
            monkeypatch.setenv("TZ", name)
            time.tzset()
            clock[0] = at + 9
            lines += steam_lines("5", at, 0)[part]
        pc.log.write_text("\n".join(lines) + "\n")
        rows = [*unit_ran(start, start + lasted), dump(pid=5000, unit=ZED, comm="zed", exe="/home/a/zed", at=start + lasted - 0.5, took=0.2)]
        assert [p.title for p in look(pc, f"steam-5-{start}", *rows)[1]] == [f'"Zed" crashed after {says}']
        monkeypatch.setattr(W.by_its_unit, "__defaults__", (journalctl(*rows),))
        monkeypatch.setattr(W.look_into, "__defaults__", (journalctl(*rows), ()))
        assert why(monkeypatch, capsys, pc, rows)[1].startswith(f'"Zed" crashed after {says}\n')
    finally:
        monkeypatch.undo()
        time.tzset()


def test_a_crash_right_after_a_try_that_failed_at_once(monkeypatch):
    """systemd wrote no line about the end of the first try, and nobody has asked about it yet."""
    clock, got, rows, there = [1000.0], [], [], {ZED}
    monkeypatch.setattr(X.time, "monotonic", lambda: clock[0])
    p = X.Programs(got.append, types.SimpleNamespace(rows=lambda: [L.unit_line(json.dumps(rows.pop(0))) for _ in rows[:]]), gone=lambda unit: not any(fnmatch.fnmatchcase(x, unit) for x in there))
    first, (second, end) = unit_ran(NOW - 20, None, "app-steam-app5-70.scope"), unit_ran(NOW - 15, NOW - 5)
    for wait, some in ((0, first), (5, [second]), (10, [end]), *((5, []) for _ in range(12))):
        clock[0] += wait
        rows.extend(some)
        if end in some:
            there.clear()
        p.look()
    assert got == [f"steam-5-{int(NOW - 5)}"]


def test_a_game_that_is_gone_at_once_has_no_line_about_its_end(pc, monkeypatch):
    """systemd writes "Consumed" only about a unit that did something."""
    clock, got, asked, there = [1000.0], [], [], {"app-steam-app1938090-71.scope"}
    monkeypatch.setattr(X.time, "monotonic", lambda: clock[0])
    rows: list = []
    gone = lambda unit: (asked.append(unit), unit not in there)[1]  # noqa: E731
    p = X.Programs(got.append, types.SimpleNamespace(rows=lambda: [L.unit_line(json.dumps(rows.pop(0))) for _ in rows[:]]), gone=gone)

    def after(seconds, *x):
        rows.extend(x)
        for _ in range(max(1, seconds // 5)):
            clock[0] += min(seconds, 5)
            p.look()
        return got
    first, = unit_ran(NOW - 40, None, "app-steam-app1938090-70.scope")
    assert after(0, first) == [] and after(X.LOG_LATE * 2 + 5) == [f"steam-1938090-{int(NOW) - 40}"]
    asked.clear()
    second = unit_ran(NOW - 20, NOW, "app-steam-app1938090-71.scope")
    after(0, second[0])
    after(3600)
    assert len(asked) < 20                                                                                            # it isn't asked all the time while a game runs
    assert after(X.LOG_LATE + 5, second[1])[1:] == [f"steam-1938090-{int(NOW)}"]
    pc.game("1938090", "Call of Duty")
    monkeypatch.setattr(L.seen_by_systemd, "__defaults__", (L.run_bounded, lambda _: True))
    told, = look(pc, got[0], first)[1]
    assert told.title == "Call of Duty closed right away: it doesn't support Linux" and "did so little that the system noted no end of it." in P.as_text(told)
    pc.game("5", "Zed")                                                                                              # its crash says when it ended
    begun, = unit_ran(NOW - 40, None, ZED)
    told, = look(pc, f"steam-5-{int(NOW) - 40}", begun, dump(pid=1, unit=ZED, comm="zed", exe="/home/a/zed", at=NOW - 20))[1]
    assert told.title == '"Zed" crashed after 20 seconds' and "no end of it" not in P.as_text(told)
    monkeypatch.setattr(L, "since_the_pc_started", lambda at: False)
    assert look(pc, got[0], first) == (1, [])                                                                         # the PC went off while it ran


@pytest.mark.parametrize("said,rc,gone", [("ActiveState=inactive\n", 0, True), ("ActiveState=failed\n", 0, True), ("", 0, True), ("ActiveState=active\n", 0, False), ("ActiveState=inactive\n\nActiveState=active\n", 0, False),
                                          ("ActiveState=deactivating\n", 0, False), ("", 1, False), (None, 0, False)])
def test_whether_a_unit_is_gone(said, rc, gone):
    def ask(*_a, **_k):
        if said is None:
            raise FileNotFoundError
        return types.SimpleNamespace(returncode=rc, stdout=said)
    assert L.unit_gone("app-steam-app5-*.scope", ask) is gone


# --- who wrote it, and what nobody else may see -------------------------------------------------------------------------------------------------------------------------------------

def test_only_systemd_can_say_that_a_program_crashed(firefox):
    """Any program can write to the journal, also from a sandbox. The journal notes the unit of the writer."""
    assert firefox.check({**dump(), "_SYSTEMD_UNIT": "user@1000.service"}) == [] and firefox.saved() == []
    assert len(firefox.check({**dump(), "_SYSTEMD_UNIT": "systemd-coredump@3-4711-0.service"})) == 1
    row = unit_ran(NOW, None)[0]
    assert L.unit_line(json.dumps({**row, "_SYSTEMD_USER_UNIT": "init.scope"})) and not L.unit_line(json.dumps({**row, "_SYSTEMD_USER_UNIT": FIREFOX}))


def test_a_flood_of_ended_games_starts_few_checks(monkeypatch):
    clock, got, rows = [1000.0], [], []
    monkeypatch.setattr(X.time, "monotonic", lambda: clock[0])
    p = X.Programs(got.append, types.SimpleNamespace(rows=lambda: [rows.pop(0) for _ in rows[:]]))
    rows += [L.UnitLine(f"app-steam-app{n}-1.scope", str(n), NOW, True) for n in range(5000)]
    for _ in range(20):
        p.look()
        clock[0] += 5
    assert len(got) == X.MANY + 1                                                    # one more after a minute
    for _ in range(200):
        p.look()
        clock[0] += 5
    assert X.MANY + 5 < len(got) <= X.MANY + X.MANY_SECONDS // X.QUIET and not p.over


def test_the_seventh_game_in_ten_minutes_whose_end_steams_log_lacks_is_looked_into_too(monkeypatch):
    """Six tries of a game that doesn't start, and then another game crashes."""
    clock, got, rows = [1000.0], [], []
    monkeypatch.setattr(X.time, "monotonic", lambda: clock[0])
    p = X.Programs(got.append, types.SimpleNamespace(rows=lambda: [rows.pop(0) for _ in rows[:]]))
    lost = []
    for n in range(7):
        rows.append(L.UnitLine(f"app-steam-app{5 if n < 6 else 6}-{n}.scope", "5" if n < 6 else "6", NOW + 30 * n, True))
        for _ in range(10):
            lost += p.look()
            clock[0] += 3
    for _ in range(20):
        lost += p.look()
        clock[0] += 3
    assert got[-1] == f"steam-6-{int(NOW + 180)}" and lost == [*["5"] * 6, "6"]


@pytest.mark.parametrize("line,left,gone", [
    ("what():  GET https://alice:hunter2@example.org/login?access_token=eyJabc.SECRET failed: 401", "what():  GET https://...example.org/login?... failed: 401", ("alice", "hunter2", "SECRET")),
    ("panic: bad key: password=hunter2, user", "panic: bad key: ... password=..., user", ("hunter2",)),
    ("what():  Authorization: Bearer abcdefSECRET1 refused", "refused", ("SECRET1",)),
    ("what():  --accessToken a1b2c3d4 is over", "is over", ("a1b2c3d4",)),
    ("what():  mail of anna.b@example.org", "mail of ...", ("anna", "example")),
    ("what():  sent 0123456789abcdef0123456789abcdefSECRET", "sent ...", ("SECRET", "0123456789abcdef")),
    (f"{'x' * 60} /home/alice/{'s' * 110}.cpp:4: main: Assertion `a == 0' failed.", "Assertion `a == 0' failed.", ("alice",)),
    ("what():  key == 0, no such file: /usr/share/x", "what():  key == 0, no such file: /usr/share/x", ()),
    ("what():  login failed for a: password 'correct horse battery'", "password ...", ("horse", "battery")),
    ('what():  password: "correct horse battery"', "password: ...", ("horse", "battery")),
    ("what():  HTTP 401: token abcdefghijklmnop", "token ...", ("abcdefg",)),
    ("what():  401 for ZXlKaGJHY2lPaUpJVXpJMU5pSXNJblI1Y0NJ", "401 for ...", ("ZXlK",)),
    ("what():  user=a pass=hunter2", "pass=...", ("hunter2",)),
    ("what():  unexpected token near line 5 and a key that is missing", "unexpected token near line 5 and a key that is missing", ()),
    ("terminate called after throwing an instance of '_ZN5boost10wrapexceptINS_16bad_any_castEEE12345'", "_ZN5boost10wrapexceptINS_16bad_any_castEEE12345", ()),
])
def test_no_password_gets_into_a_report(firefox, line, left, gone):
    p, = firefox.check(dump(), said(FIREFOX, line))
    text = P.as_text(p)
    assert left in text or line.startswith("panic"), text
    assert "it wrote: " in text and not any(x in text for x in gone), text


def test_the_report_says_what_the_technical_record_holds(firefox):
    assert "It also has your account's name and what the program was started with, so read it before you send it to anyone." in P.as_text(firefox.check(dump())[0])


def test_a_unit_with_a_zero_byte_in_its_name_stops_nothing(firefox, monkeypatch, capsys):
    odd = dump(pid=7, unit=f"app-a\0b@{HEX}.service", comm="a", exe="/usr/bin/a")
    assert [p.title for p in firefox.check(odd, dump(at=NOW + 1))] == ["Firefox crashed"]
    assert why(monkeypatch, capsys, firefox, [odd])[0] == 1
    assert L.open_log(Path("/tmp/a\0b")) is None


# --- the right words at the right time ------------------------------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("app,file,words", [("org.kde.dolphin", "usr", "If it keeps crashing, restart the PC."), ("com.a.B", "flatpak/exports/share", "If it keeps crashing, look for an update of it, or install it again.")])
def test_what_belongs_to_the_system_cannot_be_installed_again(pc, monkeypatch, app, file, words):
    as_installed(monkeypatch, pc)
    pc.menu(app, "Thing", f"{file}/applications", "", app)
    assert words in pc.check(dump(unit=f"app-{app}@{HEX}.service", comm="thing", exe="/usr/bin/thing"))[0].summary
    pc.check(dump(unit=f"app-{app}@{HEX}.service", comm="thing", exe="/usr/bin/thing", at=NOW + 30, said=STACK.format(AT_EXIT, IN_USE)))
    assert ("look for an update of it" in pc.saved()[0].summary) is (file != "usr")                                # also when it was closing


def test_a_game_that_a_launcher_of_the_system_started_is_no_part_of_the_system(pc, monkeypatch):
    as_installed(monkeypatch, pc)
    pc.menu("net.lutris.Lutris", "Lutris", "usr/applications", "Categories=Game;PackageManager;", "lutris %U")
    p, = pc.check(dump(unit=LUTRIS, comm="java", exe="/usr/lib/jvm/java/bin/java"), units={LUTRIS: ("active", 5, "")})
    assert "install it again" in p.summary and "update of TGOS" not in P.as_text(p)


def test_the_last_notice_is_the_last_one(firefox, monkeypatch):
    clock, got = [0.0], []
    monkeypatch.setattr(W.time, "time", lambda: clock[0])
    noon = time.mktime((*time.localtime(NOW)[:3], 12, 0, 0, 0, 0, -1))
    for day in range(4):
        for hours in (0, 2, 4):
            clock[0] = noon + day * 86400 + hours * 3600
            got += [(day, X.LAST_TIME in p.summary) for p in firefox.check(dump(at=clock[0] - 30))]
    assert got == [(0, False)] * 3 + [(1, False)] * 3 + [(2, True)]


def test_a_full_disk_doesnt_make_every_crash_a_notice(firefox, monkeypatch, tmp_path):
    """Many programs crash then. What was told is kept in memory until the disk takes it again."""
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    file, real, full = P.user_dir(firefox.home).parent / "game-told", Path.write_text, [True]

    def write(self, *a, **k):
        if full[0] and self.is_relative_to(firefox.home / ".local/state"):
            self.touch()
            raise OSError(28, "No space left on device")
        return real(self, *a, **k)
    firefox.check(dump(pid=1, comm="kate", exe="/usr/bin/kate", unit=f"app-org.kde.kate@{HEX}.service"))
    kept = file.read_text()
    monkeypatch.setattr(Path, "write_text", write)
    assert [len(firefox.check(dump(pid=100 + n, at=NOW - 60 * n))) for n in range(4)] == [1, 0, 0, 0]
    assert file.read_text() == kept and [x.name for x in file.parent.iterdir() if x.name.startswith(".")] == []
    spare = tmp_path / "run/tgos/game-told"
    assert spare.read_text().startswith(kept)
    full[0] = False
    W._note(file, "x")
    assert not spare.exists() and file.read_text().startswith(kept) and [what for _, what in W.told_lately(file)][-1] == "x" and sum("Firefox" in what for _, what in W.told_lately(file)) == 1


@pytest.mark.parametrize("again,noted,told", [(True, False, 1), (True, True, 0), (False, False, 0)])
def test_a_game_that_crashed_while_the_watcher_was_away(pc, monkeypatch, tmp_path, again, noted, told):
    """systemd starts the watcher again after 30 seconds. The game's end is in Steam's log by then. NOTED: the watcher before had it told."""
    clock, got = [100.0], []
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    monkeypatch.setattr(W.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(W.time, "time", lambda: NOW + clock[0] - 100)
    pc.game("5", "Zed")
    pc.ran("5", start=int(NOW) - 920, lasted=900, code=139)
    nothing = Lines
    if again:
        W.watch(pc.home, lambda s: None, lambda _: None, 1, nothing(), nothing())
    if noted:
        W._note(P.user_dir(pc.home).parent / "game-told", f"start-steam-5-{int(NOW) - 920}")
    W.watch(pc.home, got.append, lambda s: clock.__setitem__(0, clock[0] + s), 12, nothing(), nothing())
    starts = [W.instance(s) for s in got if not isinstance(s, str)]
    assert starts == ([f"steam-5-{int(NOW) - 920}"] if again else [])
    shown = []
    for name in starts:
        W.check(name, pc.home, ENTRIES, shown.append, journalctl(dump(pid=5000, unit=ZED, comm="zed", exe="/home/a/zed", at=NOW - 20)), lambda _: None)
    assert len(shown) == told


def test_no_program_falls_silent_without_a_word_about_it(firefox, monkeypatch):
    """A notice about the third day's crash that names a cause has no room for "that's the last one": so it isn't."""
    clock, got = [0.0], []
    monkeypatch.setattr(W.time, "time", lambda: clock[0])
    for day in range(5):
        clock[0] = NOW + day * 86400
        rows = [kernel("PM: suspend exit", clock[0] - 40)] if day == 2 else []
        got += [(day, p.title.endswith("woke up"), X.LAST_TIME in p.summary) for p in firefox.check(dump(at=clock[0] - 30), *rows)]
    assert got == [(0, False, False), (1, False, False), (2, True, False), (3, False, True)]


def test_the_desktops_own_crashes_never_fall_silent(pc, monkeypatch):
    """KWin's own message about Xwayland is switched off."""
    clock, got = [0.0], 0
    monkeypatch.setattr(W.time, "time", lambda: clock[0])
    for day in range(6):
        clock[0] = NOW + day * 86400
        got += len(pc.check(dump(unit=X.DESKTOP["Xwayland"], comm="Xwayland", exe="/usr/bin/Xwayland", at=clock[0] - 30)))
    assert got == 6


def test_the_taskbar_beside_a_program_that_was_closing(pc):
    pc.menu("discord", "Discord", "usr/applications", "Categories=Network;", "discord")
    bar = X.DESKTOP["plasmashell"]
    rows = dump(unit=f"app-discord@{HEX}.service", comm="Discord", exe="/usr/bin/discord", pid=5, trace=()), dump(unit=bar, comm="plasmashell", exe="/usr/bin/plasmashell", pid=6, at=NOW + 1)
    rows[0]["MESSAGE"] = "Process 5 (Discord) dumped core.\n\nStack trace of thread 5:\n#0  0x00007f0000000000 raise (libc.so.6 + 0x1)\n#1  0x00007f0000000000 __run_exit_handlers (libc.so.6 + 0x1)\n"
    assert [p.title for p in pc.check(*rows, units={bar: ("active", 7, "")})] == ["The taskbar crashed and came back"]


@pytest.mark.parametrize("takes", [14, 58])
def test_restart_the_pc_is_said_only_when_the_driver_is_done(firefox, monkeypatch, takes):
    """Restarts of a card that took so long were reported by others."""
    clock = [NOW + 8]
    monkeypatch.setattr(W.time, "time", lambda: clock[0])
    lines = [kernel(HANG[0], NOW - 1), kernel(HANG[1], NOW - 1), kernel(HANG[2], NOW - 1 + takes)]
    whole = journalctl(*lines, dump(took=0.5))

    def run(argv, **k):
        until = min(clock[0], float(next(a for a in argv if a.startswith("--until")).split("@")[1]))
        return whole([a if not a.startswith("--until") else f"--until=@{until}" for a in argv], **k)
    told = []
    X.check(X.INSTANCE.fullmatch(f"program-{int(NOW)}-{int(NOW + 1)}"), firefox.home, lambda p, _: told.append(p), run, systemd(), lambda s: clock.__setitem__(0, clock[0] + s))
    assert len(told) == 1 and "the driver restarted it" in told[0].summary and "Restart the PC" not in told[0].summary


def test_an_old_start_without_an_end_does_not_silence_the_card(firefox):
    """The PC went off while a game ran, days ago: no game runs now, so nobody else tells what the card did."""
    card = [kernel(x, NOW - 5 + i) for i, x in enumerate(HANG)]
    firefox.log.write_text("\n".join(steam_lines("5", int(NOW) - 5 * 86400, 5)[:2]) + "\n")
    assert [p.title for p in firefox.check(*card, dump(), units={ZED: ("active", 0, "")})] == ["Firefox crashed: the graphics card stopped responding"]


def test_a_start_in_an_older_log_of_epics_launcher_does_not_silence_the_card(firefox):
    """Fortnite was started with its icon on the desktop: two processes of the launcher wrote the start, and one of them the end."""
    firefox.epic_ran(int(NOW) - 604, 600)
    log, = (firefox.epic / "logs").iterdir()
    log.write_text("\n".join(log.read_text().splitlines()[:-1]) + "\n")
    firefox.epic_ran(int(NOW) - 600, 400, name="EpicGamesLauncher_2026-12-16_06-00-00.log")
    card = [kernel(x, NOW - 5 + i) for i, x in enumerate(HANG)]
    assert [p.title for p in firefox.check(*card, dump())] == ["Firefox crashed: the graphics card stopped responding"]


def test_a_program_with_the_process_number_of_a_start_from_before_the_pc_went_off(firefox, monkeypatch):
    monkeypatch.setattr(L, "pc_started", lambda: NOW - 3600)
    firefox.log.write_text("\n".join(steam_lines("5", int(NOW) - 5 * 86400, 5)[:2]) + "\n")
    p, = firefox.check(dump(pid=5001))
    assert p.title == "Firefox crashed" and "Steam" not in p.summary


def test_a_stop_that_is_not_the_games_is_told_while_it_runs(pc, monkeypatch):
    pc.menu("com.obsproject.Studio", "OBS Studio")
    pc.log.write_text("\n".join(steam_lines("5", int(NOW) - 100, 5)[:2]) + "\n")
    card = [kernel(x, NOW - 5 + i / 10) for i, x in enumerate(("amdgpu 0000:03:00.0: amdgpu: ring gfx_0.0.0 timeout, signaled seq=5, emitted seq=7", "amdgpu 0000:03:00.0: amdgpu:  Process obs pid 100 thread obs:cs0 pid 101",
                                                               "amdgpu 0000:03:00.0: amdgpu: Ring gfx_0.0.0 reset succeeded"))]
    told = pc.check(*card, dump(unit=f"app-com.obsproject.Studio@{HEX}.service", comm="obs", exe="/app/bin/obs"), units={ZED: ("active", 0, "")})
    assert [p.title for p in told] == ['"OBS Studio" crashed: the graphics card stopped responding']


def test_a_browser_that_went_with_the_card_does_not_silence_the_game(firefox):
    card = [kernel(x, NOW - 5 + i) for i, x in enumerate(HANG)]
    g = graphics.stops(NOW - 60, NOW, journalctl(*card))[0]
    graphics.note(firefox.home, g, "program")
    assert not graphics.was_told(firefox.home, g) and firefox.check(*card, dump()) == []                             # but the next program that went with it


@pytest.mark.parametrize("row,title", [(kernel("PM: suspend exit", NOW - 50), "Firefox crashed right after the PC woke up"), ("full", "Firefox crashed: the PC's memory was full")])
@pytest.mark.parametrize("before,still", [(5, False), (55, True), (None, True)])
def test_what_happened_before_a_program_was_started_is_not_why_it_crashed(firefox, row, title, before, still):
    row = kernel(FULL.format(uid=os.getuid()), NOW - 50) if row == "full" else row
    p, = firefox.check(row, *(unit_ran(NOW - before, None, FIREFOX) if before else []), dump())
    assert p.title == (title if still else "Firefox crashed")


@pytest.mark.parametrize("state,title,by", [("inactive", "Mindustry crashed", False), ("active", "A game crashed", True)])
def test_a_game_in_java_from_the_app_menu(pc, monkeypatch, state, title, by):
    as_installed(monkeypatch, pc)
    pc.menu("com.github.Anuken.Mindustry", "Mindustry", "flatpak/exports/share/applications", "Categories=Game;", "/usr/bin/flatpak run --command=mindustry.sh com.github.Anuken.Mindustry")
    unit = "app-flatpak-com.github.Anuken.Mindustry-1.scope"
    p, = pc.check(dump(unit=unit, comm="java", exe="/app/jre/bin/java"), units={unit: (state, 0, "")})
    assert p.title == title and p.summary.startswith("Mindustry had started it.") is by


@pytest.mark.parametrize("state", ["active", "inactive"])
def test_a_launcher_that_was_set_to_close_when_its_game_in_java_starts(pc, monkeypatch, state):
    """Prism Launcher fetches the game's Java into its own data folder."""
    as_installed(monkeypatch, pc)
    pc.menu("org.prismlauncher.PrismLauncher", "Prism Launcher", "flatpak/exports/share/applications", "Categories=Game;", "/usr/bin/flatpak run --command=prismlauncher org.prismlauncher.PrismLauncher")
    unit = "app-flatpak-org.prismlauncher.PrismLauncher-1.scope"
    p, = pc.check(dump(unit=unit, comm="java", exe="/home/a/.var/app/org.prismlauncher.PrismLauncher/data/PrismLauncher/java/bin/java"), units={unit: (state, 0, "")})
    assert p.title == "A game crashed" and p.summary.startswith("Prism Launcher had started it.")


@pytest.mark.parametrize("trace,library,driver", [(("libc.so.6", "libGLESv2.so", "Discord"), "libGLESv2.so", False), (("libLLVM.so.21.1", "clangd"), "libLLVM.so.21.1", False),
                                                  (("libLLVM.so.21.1", "libgallium-26.2.so"), "libgallium-26.2.so", True), (("libGLESv2_nvidia.so.2",), "libGLESv2_nvidia.so.2", True)])
def test_a_library_that_a_program_brought_itself_is_not_the_driver(firefox, trace, library, driver):
    text = P.as_text(firefox.check(dump(trace=trace))[0])
    assert ("inside the graphics driver" in text) is driver and f'The crash was in "{library}"' in text


def test_a_slow_answer_of_the_journal_loses_no_crash(firefox, capsys):
    """A PC that has just run out of memory answers slowly."""
    rows, waited, told, tries = journalctl(dump()), [], [], [1]

    def run(argv, **k):
        if tries and tries.pop():
            raise subprocess.TimeoutExpired(argv, 20)
        return rows(argv, **k)
    m = X.INSTANCE.fullmatch(f"program-{int(NOW)}-{int(NOW + 2)}")
    assert X.check(m, firefox.home, lambda p, _: told.append(p.title), run, systemd(), waited.append) == 0
    assert told == ["Firefox crashed"] and waited[0] == W.JOURNAL_AGAIN

    def never(argv, **_k):
        raise subprocess.TimeoutExpired(argv, 20)
    assert X.check(m, firefox.home, lambda p, _: told.append(p.title), never, systemd(), waited.append) == 1
    assert len(told) == 1 and L.NOT_READ in capsys.readouterr().err


def test_what_crashed_before_the_watcher_listened_is_handed_over_once(monkeypatch):
    """At a login both start together, and the watcher needs a second or two."""
    clock, got, lines = [100.0], [], Lines()
    monkeypatch.setattr(X.time, "monotonic", lambda: clock[0])
    early, late = dump(pid=1, at=NOW - 9), dump(pid=2, at=NOW - 7)
    lines.next = [late]                                                              # this one comes by itself, and stands in the journal too
    run = journalctl(dump(pid=9, at=NOW - 60), early, late)
    monkeypatch.setattr(X.time, "time", lambda: NOW + clock[0] - 100)
    p = X.Programs(got.append, lines, X.AT_LOGIN, run)
    for _ in range(12):
        p.look()
        clock[0] += 2
    assert got == [f"program-{int(NOW - 8)}-{int(NOW - 6)}"] and len(run.asked) == 1


def test_the_clock_is_put_right_right_after_the_login(monkeypatch):
    """Windows leaves local time in the PC's clock, so it can be hours behind until the network says what time it is. Kate's crash of four hours ago was told then."""
    clock, by, got = [100.0], [NOW - 5 * 3600], []
    monkeypatch.setattr(X.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(X.time, "time", lambda: by[0] + clock[0] - 100)
    p = X.Programs(got.append, Lines(), X.AT_LOGIN, journalctl(dump(pid=1, at=NOW - 4 * 3600), dump(pid=2, at=NOW - 9)))
    for _ in range(12):
        p.look()
        clock[0] += 2
        by[0] = NOW
    assert got == [f"program-{int(NOW - 8)}-{int(NOW - 8)}"]


# --- one message, whatever comes late ----------------------------------------------------------------------------------------------------------------------------------------

@pytest.fixture
def by_the_clock(pc, monkeypatch):
    """A clock that only a sleep moves, a journal that has only what was written by then, and what the watcher would do: (seconds after NOW, the check that begins then)."""
    clock = [NOW]
    monkeypatch.setattr(W.time, "time", lambda: clock[0])

    def go(rows, *checks, units=None, then=lambda at: None):
        whole, told = journalctl(*rows), []

        def run(argv, **k):
            return whole([a if not a.startswith("--until") else f"--until=@{min(clock[0], float(a.split('@')[1]))}" for a in argv], **k)

        def sleep(seconds):
            clock[0] += seconds
            then(clock[0] - NOW)
        for after, name in sorted(checks):
            clock[0] = max(clock[0], NOW + after)
            then(clock[0] - NOW)
            if m := X.INSTANCE.fullmatch(name):
                X.check(m, pc.home, lambda p, sent: (told.append(p.title), sent()), run, systemd(units=units or {}), sleep)
            else:
                W.check(name, pc.home, ENTRIES, lambda p, sent=lambda: None: (told.append(p.title), sent()), run, sleep)
        return told
    return go


@pytest.mark.parametrize("comm", ["Xwayland", "kwin_wayland"])
def test_a_game_that_went_with_the_desktop_and_with_steam_is_told_once(pc, by_the_clock, comm):
    """Steam died too, so only systemd knows that the game has ended."""
    pc.game("5", "Zed")
    pc.log.write_text("\n".join(steam_lines("5", int(NOW) - 1000, 5)[:2]) + "\n")
    rows = [dump(pid=9, unit=X.DESKTOP[comm], comm=comm, exe=f"/usr/bin/{comm}"), *unit_ran(NOW - 1000, NOW + 1)]
    told = by_the_clock(rows, (7, f"program-{int(NOW + 1)}-{int(NOW + 1)}"), (21, f"steam-5-{int(NOW + 1)}"), units={X.DESKTOP[comm]: ("active", 5, "")})
    assert told == [f'"Zed" closed after 17 minutes: {"a part of the desktop" if comm == "Xwayland" else "the desktop"} crashed']


@pytest.mark.parametrize("end,told", [(2, ["Fortnite closed after 17 minutes: a part of the desktop crashed"]), (29, ["Fortnite closed after 17 minutes: a part of the desktop crashed"]),
                                      (None, ["A part of the desktop crashed: Steam and games may have closed"])])
def test_epics_launcher_writes_half_a_minute_later_that_the_game_went_with_the_desktop(pc, by_the_clock, end, told):
    """Seen on a real PC: Xwayland crashed at 19:18:00, and the launcher wrote the game's end at 19:18:29 (KI-82)."""
    lines = epic_lines(int(NOW) - 1000, 1000 + (end or 0))
    (pc.epic / "logs").mkdir(parents=True)
    log = pc.epic / "logs/EpicGamesLauncher_2026-12-14_05-00-00.log"
    row = dump(pid=9, unit=X.DESKTOP["Xwayland"], comm="Xwayland", exe="/usr/bin/Xwayland")
    checks = [(7, f"program-{int(NOW + 1)}-{int(NOW + 1)}"), *([(end + 7, f"epic-Fortnite-{int(NOW) - 1000}")] if end else [])]
    assert by_the_clock([row], *checks, units={X.DESKTOP["Xwayland"]: ("active", 5, "")}, then=lambda at: log.write_text("\n".join(lines[:3 if end and at >= end else 2]) + "\n")) == told


@pytest.mark.parametrize("kib", [15, 25, 60])
@pytest.mark.parametrize("ended", [True, False])
def test_a_long_log_of_epics_launcher_hides_no_start(pc, monkeypatch, capsys, kib, ended):
    """More than what is read at first lies between the game's start and its end (2 MiB, here 20 KiB). The launcher's own entry in the menu is of the kind Game."""
    monkeypatch.setattr(W.read_logs, "__defaults__", (20 << 10,))
    monkeypatch.setattr(W, "LONG_LOG", 160 << 10)
    pc.menu("com.epicgames.launcher", "Epic Games Launcher", more="Categories=Game;", command="/home/a/EpicGamesLauncher.AppImage")
    first, start, end = epic_lines(int(NOW) - 3000, 3000)
    (pc.epic / "logs").mkdir(parents=True)
    log = pc.epic / "logs/EpicGamesLauncher_2026-12-24_05-00-00.log"
    log.write_text("\n".join([first, start, *[f"{zulu(NOW - 9)}  INFO other: " + "x" * 984] * kib, *[end] * ended]) + "\n")
    row, units = dump(unit=EPIC, comm="FortniteClient-", exe="/home/a/proton/files/bin/wine64-preloader"), {EPIC: ("active", 7, "")}
    assert [p.title for p in pc.check(row, units=units)] == ([] if ended else ["Fortnite crashed"])               # else its own report tells it
    if ended:
        assert [p.title for p in look(pc, f"epic-Fortnite-{int(NOW) - 3000}", row)[1]] == ["Fortnite crashed after 50 minutes"]
        assert why(monkeypatch, capsys, pc, [row], units=units)[1].startswith("Fortnite closed after 50 minutes, on ")      # its own journal is empty here
        monkeypatch.undo()


@pytest.mark.parametrize("took,at,told", [(3, 0.2, ["The desktop crashed and came back"]), (9, 0.2, ["The desktop crashed and came back"]), (31, 0.2, ["The desktop crashed and came back"]),
                                          (1, 30, ["The desktop crashed and came back", "Kate crashed"])])
def test_a_program_that_went_with_the_desktop_and_was_written_down_late_is_no_second_message(pc, monkeypatch, by_the_clock, took, at, told):
    """Saving the memory of a large program takes longer than SETTLE. One that crashes by itself soon after is told."""
    as_installed(monkeypatch, pc)
    pc.menu("org.kde.kate", "Kate", "usr/applications", "", "kate")
    unit = X.DESKTOP["kwin_wayland"]
    rows = dump(pid=9, unit=unit, comm="kwin_wayland", exe="/usr/bin/kwin_wayland"), dump(pid=10, unit=f"app-org.kde.kate@{HEX}.service", comm="kate", exe="/usr/bin/kate", at=NOW + at, took=took)
    first, second = (int(int(r["__REALTIME_TIMESTAMP"]) / 1e6) for r in rows)
    checks = [(took + 7, f"program-{first}-{second}")] if took < X.SETTLE and at < 1 else [(7, f"program-{first}-{first}"), (took + at + 7, f"program-{second}-{second}")]
    assert by_the_clock(rows, *checks, units={unit: ("active", 5, "")}) == told
    assert len(pc.saved()) == len(told) and (len(told) == 2 or "Kate went with it." in pc.saved()[0].summary)


@pytest.mark.parametrize("end,shut,told", [(3, 0, "Fortnite closed after 17 minutes: the graphics card stopped responding"), (5, 0, "Fortnite closed after 17 minutes: the graphics card stopped responding"),
                                           (5, 4, "Firefox crashed: the graphics card stopped responding")])
def test_a_game_and_a_program_that_went_with_the_graphics_card_are_one_message(firefox, by_the_clock, end, shut, told):
    """The program left a record, and the game ended a moment later without one. If the game was closed in order, the card did nothing to it."""
    start = int(NOW) - 1000
    firefox.epic_ran(start, 1000 + end)
    if shut:
        games.fortnite_log(firefox, "x", at=NOW, start=start + 5)
        own = next(firefox.home.glob(str(L.EPIC_HOMES[0] / "compat/compatdata/Fortnite/**/FortniteGame.log")))
        own.write_text(own.read_text() + "\n" + games.unreal(NOW + shut, "LogExit: Game engine shut down"))
    rows = [*(kernel(x, NOW - 3 + i) for i, x in enumerate(HANG)), dump()]
    assert by_the_clock(rows, (7.5, f"program-{int(NOW + 1)}-{int(NOW + 1)}"), (end + 7, f"epic-Fortnite-{start}")) == [told]
    assert "Firefox crashed: the graphics card stopped responding" in [p.title for p in firefox.saved()]


def test_a_taskbar_that_stays_away(pc):
    """After three crashes in a minute systemd starts it no more."""
    unit = X.DESKTOP["plasmashell"]
    p, = pc.check(dump(pid=9, unit=unit, comm="plasmashell", exe="/usr/bin/plasmashell"), units={unit: ("failed", 5, "")})
    assert p.title == "The taskbar crashed" and "nothing you need to do" not in p.summary and p.summary.endswith("If it's still gone, save your work, then log out and in again.")
