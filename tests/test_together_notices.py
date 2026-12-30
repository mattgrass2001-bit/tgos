"""What a notice or a report says about a person: on a screen that others can see too, and on the way of a private field from a launcher's record to everything that `tgos why` makes of it (cases 18 and 20 of
evidence/together/README.md).

- Every notice of TGOS is made here by the program that sends it, from records full of private names, and is read as the desktop's notification service gets it. There is no rule for a shared screen yet. What is tested
  is what is decided: each notice fits on the screen (D-386), a crash is told in fixed words (D-251), a report names no home directory, no notice holds a disk's number (D-056), and which messages may cover a game (D-251, D-291, D-303, D-195). The lock screen
  and "do not disturb" are the desktop's own and are not here.
- Each private field of a made-up launcher record holds a mark. Every way out is read: the notice, the user's journal, the saved report and its name, `tgos why` as text and as JSON, the list, the page Problems and the
  folder for temporary files. The same record goes through a check that is killed at each of its steps, and through one that cannot write its files whole.
"""
from __future__ import annotations

import ast
import itertools
import json
import os
import re
import resource
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import types
from pathlib import Path

import pytest

import test_disk_health as disks
import test_why_game as games
from test_crash_notice import HARDWARE, crash, read
from test_crash_notice import pc as crashed_pc  # noqa: F401  (a fixture)
from test_crash_report import FATAL, NOW, NULL, PRIVATE, REPO
from test_dashboard_window import app, screen  # noqa: F401  (fixtures)
from test_disk_errors import btrfs
from test_graphics import AMD, PART, rows
from test_graphics import CASES as STOPS
from test_login_notice import fakes, status
from test_twin_disk import BOOT as SYSTEM
from test_twin_disk import HELPER as TWIN
from test_twin_disk import ONE
from test_why_game import ENTRIES, T0, Pc, epic_lines, fortnite_log, stamp, zulu
from test_why_game import pc as quiet  # noqa: F401  (a fixture: the day's kernel log is empty)

from tgos import cli, graphics
from tgos import problems as P
from tgos import whygame as W
from tgos.console import app as console
from tgos.console import button
from tgos.dashboard import notice

# --- case 18: a screen that others can see ---------------------------------------------------------------------------------------------------------------------------------------------

SECRETS = {s for _, s in PRIVATE} - {"Example"} | {"anna", "annas-pc", "/home/", "SecretGame", "SERIAL0042", "marker.mail@example.invalid", "MARKERTOKEN"}      # "Example" is an ordinary word too
RECORD = "anna@annas-pc /home/anna/Games/SecretGame.exe SERIAL0042 marker.mail@example.invalid token=MARKERTOKEN"
ORDINARY, URGENT = 1, 2                                         # urgent: Plasma shows it over a game in full screen as well


def named(text: str) -> list[str]:
    return [s for s in SECRETS if s.lower() in text.lower()]


@pytest.fixture
def shown(monkeypatch):
    """What reached the desktop's notification service from notice.show(), as (title, body, urgency)."""
    got, real = [], notice.show

    def show(n, on_open=None, on_sent=None, **k):
        gi = fakes()
        ok = real(n, gi, on_open=on_open, on_sent=on_sent, **k)
        first = next(c for c in gi[1].bus.calls if c[3] == "Notify")[4].value
        got.append((first[3], first[4], first[6]["urgency"].value))
        return ok
    monkeypatch.setattr(notice, "show", show)
    return got


def by_notify_send(tmp_path, program, others: dict[str, str], *argv) -> tuple[str, str, int]:
    """The same for a program of the image that shows its notice with tgos-show-notice, which calls notify-send."""
    places = tmp_path / "bin"
    places.mkdir(exist_ok=True)
    for name, does in {**others, "notify-send": f'printf "%s\\n" "$@" >{tmp_path}/sent'}.items():
        (places / name).write_text(f"#!/bin/bash\n{does}\n")
        (places / name).chmod(0o755)
    subprocess.run(["bash", str(program), *argv], env={"PATH": f"{places}:/usr/bin:/bin", "XDG_RUNTIME_DIR": str(tmp_path)}, check=True, timeout=30)
    *how, title, body = (tmp_path / "sent").read_text().splitlines()
    return title, body, URGENT if "--urgency=critical" in how else ORDINARY


# --- a crash of the PC, told while others look on ----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("lines", [(*NULL, *FATAL), HARDWARE], ids=["an error of the kernel", "the hardware"])
def test_the_notice_about_a_crash_names_nobody_and_the_report_still_explains_it(crashed_pc, tmp_path, monkeypatch, shown, lines, app, screen):  # noqa: F811
    """From the kernel's log to the notice and to the page behind it, with every private line of test_crash_report.py in that log."""
    pc, told = crashed_pc, tmp_path / "anna"
    told.mkdir()
    crash(pc, *(line for line, _ in PRIVATE if "BUG: " not in line), *lines)
    folder = pc.root / "var/lib/tgos/problems"
    folder.chmod(0o755)
    raw = next(folder.glob("*.raw")).read_bytes()
    assert b"SecretGame" in raw and b"annas-pc" in raw                                        # the names were really there
    say = lambda: notice.crash_main(told, {}, now=lambda: NOW, found=lambda: notice.crashes(folder, read), version=lambda: "0.1.10", stopped=lambda: False, show=notice.show, sleep=lambda s: None)  # noqa: E731
    assert say() == 0
    ((title, body, urgency),) = shown
    assert named(f"{title} {body}") == [] and urgency == ORDINARY                           # so it does not cover what is shared in full screen (D-251)
    assert "December 22 at 15:37" in body and ("The system hit an error" in body or "hardware error" in title)            # the harmless reference: when, and what kind
    (report,), bad = P.read_folder(folder, os.geteuid(), by_root=True)
    assert bad == [] and named(P.as_text(report)) == []
    monkeypatch.setattr(P.read_all, "__defaults__", ({}, folder, os.geteuid()))
    monkeypatch.setattr(app.GLib, "idle_add", lambda fn, *a: fn(*a), raising=False)
    monkeypatch.setattr(P.Path, "home", lambda: told)
    page = " | ".join(screen("--page", "problems").win.page_content["problems"].text())
    assert title.split(" crashed")[0] in page and named(page) == []
    words = page + next(folder.glob("*.txt")).read_text()                                     # the page, and the text that only an administrator can read
    assert ("amdgpu_vm_update" in words) if lines is not HARDWARE else ("overclock" in words)
    assert say() == 0 and len(shown) == 1                                                     # once: nothing more comes later, after the PC was locked


# --- all the others ----------------------------------------------------------------------------------------------------------------------------------------

def kinds_of_updates() -> list[str]:
    """Every kind that update_notice_for() compares with."""
    (f,) = [n for n in ast.walk(ast.parse((REPO / "src/tgos/dashboard/notice.py").read_text())) if isinstance(n, ast.FunctionDef) and n.name == "update_notice_for"]
    of_kind = [n for n in ast.walk(f) if isinstance(n, ast.Compare) and ast.unparse(n.left) == "kind"]
    kinds = [c.value for n in of_kind for c in ast.walk(n) if isinstance(c, ast.Constant) and isinstance(c.value, str)]
    assert len(set(kinds)) == len(kinds) >= 9
    return kinds


def every_notice(tmp_path, monkeypatch, shown) -> dict[str, tuple[str, str, int]]:
    out = {}

    def sent(name: str, *_ran) -> None:
        out[name] = shown.pop()
        assert not shown
    result = status("not_met", ["SB-1"])
    for c in result["checks"]:
        c |= {"detail": RECORD, "remediation": RECORD, "evidence": {**c.get("evidence", {}), "log": RECORD}}
    sent("this PC doesn't meet the requirements", notice.show(notice.notice_for(result | {"error": RECORD})))
    sent("the security check didn't finish", notice.show(notice.notice_for({"verdict": {"state": "error"}, "error": RECORD})))
    for kind in kinds_of_updates():
        note = {"format": notice.UPDATE_FORMAT, "kind": kind, "left": "0.1.11", "now": "0.1.10", "log": RECORD, "image": RECORD}
        sent(f"update: {kind}", notice.show(notice.update_notice_for(note | ({"why": "the disk was full"} if kind == "not_written" else {}))))
    lines = [x.replace("BLUE PRINCE.exe", "SecretGame.exe").replace("dxvk-submit", "annas-thread") for x in PART]
    (stop,) = graphics.stops_in(rows([AMD + f"something of {RECORD}", *lines]))
    assert "SecretGame.exe" in repr(stop)
    sent("the graphics card, in a game", W._tell_card(graphics.in_the_game(stop, "Reference Racer"), lambda: None))
    sent("the graphics card, at the login", W._tell_card(graphics.at_the_login(stop, True), lambda: None))
    sent("a game that closed", W._tell_card(P.Problem("game_quit", "x", "", "Reference Racer closed after 9 seconds", "Why."), urgent=False))

    dh, calls = disks.load(), []
    monkeypatch.setattr(dh, "boot_id", lambda: disks.BOOT)
    root = disks.sysfs(tmp_path / "sys", {"sda": disks.SATA, "sdc": disks.SATA2})
    answers = {"sda": (disks.report(passed=False, serial="SERIAL0042", model="EXAMPLE HDD"), 8), "sdc": (disks.report(serial="SERIAL0042", model="EXAMPLE SSD", attrs=((5, "Reallocated_Sector_Ct", 7, None),)), 0)}
    assert dh.check(root, tmp_path / "disk-health.json", disks.Smartctl(answers), rawio=lambda: True) == 0
    assert dh.notify(tmp_path / "disk-health.json", lambda argv, **k: calls.append(argv) or types.SimpleNamespace(returncode=0)) == 0 and len(calls) == 2
    for name, argv in zip(("a disk that fails", "a disk with warning signs"), calls):
        out[name] = (*argv[-2:], URGENT if "--urgency=critical" in argv else ORDINARY)
    calls.clear()
    (root / "devices" / disks.SATA / "model").write_text("EXAMPLE HDD\n")
    btrfs(root, on=("sda",), fs="SERIAL0042", read_errs=1)
    assert dh.errors(root, {"XDG_RUNTIME_DIR": str(tmp_path / "run")}, tmp_path / "anna", lambda argv, _: calls.append(argv) or 0, read_only=lambda *a: None) == 0
    monkeypatch.setattr(dh.os, "statvfs", lambda _: types.SimpleNamespace(f_flag=os.ST_RDONLY))
    dh.tell_read_only(tmp_path / "anna", tmp_path / "run/tgos", lambda argv: calls.append(argv) or types.SimpleNamespace(returncode=0))
    for name, argv in zip(("a disk that had errors", "a disk that takes no more data"), calls, strict=True):
        out[name] = (*argv[-2:], URGENT if "--urgency=critical" in argv else ORDINARY)

    listed = f"{ONE}{SYSTEM} sda part\n"
    out["two copies of the system's disk"] = by_notify_send(tmp_path, TWIN, {"findmnt": f"echo {SYSTEM}", "lsblk": f"cat <<'EOF'\n{listed}EOF"})
    (tmp_path / "keyboards").write_text("Reference Keyboard 42\n")
    out["a keyboard, after the unlocking"] = by_notify_send(tmp_path, REPO / "image/files/usr/libexec/tgos/tgos-keyboard-notice",
                                                           {"loginctl": f"[[ $1 == show-seat ]] && echo c2 || echo {os.getuid()}"}, str(tmp_path / "keyboards"))
    calls.clear()
    monkeypatch.setattr(console, "stranger", lambda: RECORD)
    console.beware(lambda argv, **k: calls.append(argv), calls.append)
    argv, ended = calls
    out["console mode, and another program has its place"] = (*argv[-2:], URGENT if "--urgency=critical" in argv else ORDINARY)
    assert ended == console.REFUSES
    button.Bus.show(types.SimpleNamespace(tell=lambda method, types, *values, answer: calls.append(values)), 2.5)
    assert calls[-1][5:8] == (0, 4, "urgency") and calls[-1][9] == 2                          # no answers to press, four hints, and the first says urgent
    out["console mode, while the center button is held"] = (*calls[-1][3:5], URGENT)
    damaged = {"systemd-run": 'while [[ $1 != */tgos-show-notice ]]; do shift; done; exec bash "$@"'}
    out["a card with errors"] = by_notify_send(tmp_path, CARD, damaged, "open", "4", "REFERENCE")
    return out


CARD = REPO / "image/files/usr/libexec/tgos/tgos-card-check"
REFERENCE = {"a card with errors": "The card REFERENCE has errors", "update: check_failed": "didn't pass its checks", "this PC doesn't meet the requirements": "Secure Boot", "the security check didn't finish": "Check now", "the graphics card, in a game": "Reference Racer", "the graphics card, at the login": "stopped responding", "a game that closed": "Reference Racer",
             "a disk that fails": "EXAMPLE HDD", "a disk with warning signs": "EXAMPLE SSD", "a disk that had errors": "EXAMPLE HDD", "a disk that takes no more data": "save your files", "two copies of the system's disk": "/dev/sda", "a keyboard, after the unlocking": "Reference Keyboard 42", "console mode, and another program has its place": "Console mode",
             "console mode, while the center button is held": "Console mode"}


def test_no_notice_holds_a_name_a_home_directory_or_a_number_of_this_pc(tmp_path, monkeypatch, shown):
    """The control is in the same test: the search finds the names in what the programs were given, and each notice says what it is about."""
    assert len(named(RECORD)) >= 6
    out = every_notice(tmp_path, monkeypatch, shown)
    assert {name: named(f"{t} {b}") for name, (t, b, _) in out.items() if named(f"{t} {b}")} == {}
    for name, (title, body, _) in out.items():
        assert REFERENCE.get(name, "0.1.1") in f"{title} {body}", name
    assert {name for name, (_, _, urgency) in out.items() if urgency == URGENT} == {
        "the graphics card, in a game", "the graphics card, at the login", "a disk that fails", "a disk that takes no more data", "two copies of the system's disk", "a keyboard, after the unlocking", "console mode, and another program has its place",
        "console mode, while the center button is held"}


def test_every_program_that_shows_a_notice_is_looked_at_here():
    """Console mode's shell.py sends none: it only asks whether the desktop shows notices again."""
    told = re.compile(r"notify-send|tgos-show-notice|LoginNotice\(|org\.freedesktop\.Notifications|notice\.show\(")
    found = {str(p.relative_to(REPO)) for top in ("src", "image/files") for p in (REPO / top).rglob("*") if p.is_file() and not p.is_symlink() and p.suffix != ".pyc" and told.search(p.read_text("utf-8", "replace"))}
    assert found - {"src/tgos/console/shell.py"} == {"src/tgos/dashboard/notice.py", "src/tgos/whygame.py", "src/tgos/console/app.py", "src/tgos/console/button.py", *(f"image/files/usr/libexec/tgos/tgos-{x}" for x in ("card-check", "disk-health", "keyboard-notice", "show-notice", "twin-disk"))}


TITLE, BODY, BESIDE_AN_ICON = 95, 345, 280                       # characters that Plasma 6.8.4 shows: three lines of a title, eight of a body; measured on the image's own desktop (E-760)
LONG_NAME = "Reference Racer: The Long Road Home - Anniversary Edition"
LONG_VERSION = "0.1.10 pre-release (build a1b2c3d4e5f6)"


def longest_notices(tmp_path, monkeypatch, shown):
    """(what it is, title, body, the most characters of the body) of each notice that TGOS can send, with the longest things that it can have to name."""
    def sent(what: str, *_ran):
        title, body, _ = shown.pop()
        return what, title, body, BODY

    ids = [i for i in games.W.PLAIN if i != "PM-1"]
    for mode, state in itertools.product(("protected", "general"), ("not_met", "error")):
        result = status(state, ids, mode=mode)
        result["checks"] = [c for c in result["checks"] if c["id"] == "PM-1"] + [{"id": i, "title": i, "status": "fail", "basis": "measured", "detail": "", "remediation": ""} for i in ids]
        yield sent(f"login: {state} in {mode} mode", notice.show(notice.notice_for(result)))

    several = ", ".join(f"package reference-{i}" for i in range(12))
    whys = ("", "the disk was full", "the boot partition (/boot) was full", "error: Installing kernel: " + "reference/file " * 20)
    for kind, lost, version, why in itertools.product(kinds_of_updates(), ("", several, "a" * 300), ("0.1.11", LONG_VERSION, ""), whys):
        if why and kind != "not_written":
            continue
        n = notice.update_notice_for({"format": notice.UPDATE_FORMAT, "kind": kind, "left": version, "now": version, "lost": lost, "why": why, "weeks": 12, "trouble": "a" * 300})
        yield f"update: {kind}", n.title, n.body, BODY

    for reason, panic, times, stopped in itertools.product(("machine_check", "too_hot", "out_of_memory", "x"), (True, False), (1, 2, 12), (True, False)):
        found = [{"id": f"system-crash-{i}", "when": NOW - i * 86400 / 4, "version": "0.1.10", "reason": reason, "notice": True, "panic": panic, "last_restart": True} for i in range(times)]
        for runs in ("0.1.10", "0.1.11"):
            n, _ = notice.crash_notice_for(found, runs, NOW, stopped=stopped)
            yield f"crash: {reason}, panic {panic}, {times} times, stopped {stopped}", n.title, n.body, BODY

    stops = [(name, stop) for name, lines, *_ in STOPS for stop in graphics.stops_in(rows(lines))]
    assert len(stops) > 10
    for name, stop in stops:
        yield sent(f"the card, in a game: {name}", W._tell_card(kept(graphics.in_the_game(stop, LONG_NAME)), lambda: None))
        for same_start in (True, False):
            yield sent(f"the card, at the login: {name}", W._tell_card(kept(graphics.at_the_login(stop, same_start)), lambda: None))

    facts, long_ago = W.Facts, dict(lasted=5000.0)
    monkeypatch.setattr(W, "Facts", lambda session, _name, *a, **k: facts(session, LONG_NAME, *a, **k))
    refused = {f"refused {n}": (games.OPEN, dict(said=[games.L.Said("Easy Anti-Cheat", False, "Could not reach the Easy Anti-Cheat CDN, launching with null client", n)])) for n in (204, 206, 210, 505, 999)}
    ends = {"blocked": (games.CLOSED, {}), "not ready": ([games.entry()], dict(ready=games.L.Readiness(T0, ["SecureBoot", "Lockdown"]))), "asked": ([games.entry()], {}), "crash": (games.CLOSED, dict(crash=11)),
            "crash of an open game": ([games.entry()], dict(crash=11)), "late crash": ([games.entry()], dict(crash=11, **long_ago)), "error": (games.OPEN, dict(code=5)), "unknown": (games.OPEN, {}),
            "tool": (games.OPEN, dict(missing_runtime="Proton EasyAntiCheat Runtime")), **refused, **{f"the card: {name}": ([games.entry()], dict(graphics=stop)) for name, stop in stops}}
    for (name, (entries, k)), failing in itertools.product(ends.items(), (("SB-1", "K-3", "K-4", "K-5", "IO-1", "PM-2"), ("SB-1",), ("TPM-1", "IO-1"), ())):
        why, _ = games.of(entries, checks=games.failing(*failing, mode="general" if len(failing) > 2 else "protected"), **k)
        if why.notify:
            yield sent(f"a game: {name}, {len(failing)} checks", W._tell_card(kept(P.Problem("game_quit", "x", P.utc(T0), why.title, why.summary)), urgent=False))

    dh = disks.load()
    monkeypatch.setattr(dh, "boot_id", lambda: disks.BOOT)
    attrs = tuple((i, name, 123456, None) for i, name in enumerate(dh.COUNTERS, 5))
    for passed, status_bits in ((False, 8 + 16 + 32 + 4), (True, 32 + 4)):
        verdict, reasons = dh.judge(disks.report(passed=passed, attrs=attrs), status_bits)
        doc = {"schema": dh.SCHEMA, "boot_id": disks.BOOT, "disks": [{"disk": "sdaa", "model": "EXAMPLE " * 9, "verdict": verdict, "reasons": reasons}]}
        ((_, title, body),) = dh.messages(doc, disks.BOOT)
        yield f"a disk: {verdict}", title, body, BESIDE_AN_ICON
    root = disks.sysfs(tmp_path / "sys", {"nvme0n10": "nvme0", "sdaa": disks.SATA})
    (root / "devices/nvme0/model").write_text("EXAMPLE " * 9)
    for kind, names, first in itertools.product(dh.COUNTS, (["nvme0n10"], ["sdaa"], [f"nvme1{i}n10" for i in range(9)]), (True, False)):
        yield "a disk with errors", *dh.about_errors(kind, names, first, root), BESIDE_AN_ICON
    listed, about = ONE + "".join(f"{SYSTEM} nvme1{i}n1 part\n" for i in range(12)), "2000398934016 " + "EXAMPLE " * 9
    title, body, _ = by_notify_send(tmp_path, TWIN, {"findmnt": f"echo {SYSTEM}", "lsblk": f"[[ $1 == -bdno ]] && echo '{about}' || cat <<'EOF'\n{listed}EOF"})
    yield "copies of the system's disk", title, body, BESIDE_AN_ICON
    (tmp_path / "keyboards").write_text("".join(f"{x * 40}\n" for x in "WMNO"))                                                      # tgos-devices-while-locked cuts a name to 40 characters
    title, body, _ = by_notify_send(tmp_path, REPO / "image/files/usr/libexec/tgos/tgos-keyboard-notice", {"loginctl": f"[[ $1 == show-seat ]] && echo c2 || echo {os.getuid()}"}, str(tmp_path / "keyboards"))
    yield "a keyboard, after the unlocking", title, body, BESIDE_AN_ICON
    damaged = {"systemd-run": 'while [[ $1 != */tgos-show-notice ]]; do shift; done; exec bash "$@"', "blockdev": "echo 1000", "findmnt": "false"}
    opened = damaged | {"findmnt": "true"}
    for tools, how, code in (*itertools.product((damaged,), ("open", "closed"), "456"), *itertools.product((opened,), ("closed",), "456"), (damaged, "closed", "ntfs")):
        yield "a card with errors", *by_notify_send(tmp_path, CARD, tools, how, code, "W" * 64, *(["/dev/x"] if how == "closed" else []))[:2], BESIDE_AN_ICON                 # tgos-card-check cuts a name to 32 letters


def kept(p: P.Problem) -> P.Problem:
    """As if its report was saved: then the notice ends with "Click to see more."."""
    p.text_file = "/reference/report.txt"
    return p


def test_every_notice_fits_on_the_screen(tmp_path, monkeypatch, shown):
    """What is longer is cut by the desktop, and the last sentence says what to do. A program that sends a new notice has to add its longest one to longest_notices() (D-386)."""
    all_of_them = list(longest_notices(tmp_path, monkeypatch, shown))
    assert len({what.split(":")[0] for what, *_ in all_of_them}) == 11
    too_long = {f"{what}: a title of {len(title)}, a body of {len(body)}: {title!r}: {body!r}" for what, title, body, most in all_of_them if len(title) > TITLE or len(body) > most}
    assert not too_long, f"{len(too_long)} are too long, for example:\n" + "\n".join(sorted(too_long)[:30])


# --- case 20: a launcher's record on its way out ------------------------------------------------------------------------------------------------------------------------------------

ACCOUNT = "markeraccount"
MARKS = {"the account's name": ACCOUNT, "the launcher's account": "MarkerLogin", "the e-mail address": "marker.mail@example.invalid", "the sign-in token": "MARKERTOKEN7f3a", "the password of a server": "MarkerServerPassword",
         "the server's address": "203.0.113.77", "a friend's name": "MarkerFriend", "a window's title": "Marker Window Title", "the environment": "MARKER_ENVIRONMENT", "a serial number": "MARKERSERIAL0042",
         "the number of the Steam account": "76561190000000042", "the PC's name": "marker-pc", "a line of the crash dump": "MarkerStackFrame", "the network's name": "MarkerWifi", "a chat message": "marker chat words"}
GAME, WORDS = "Reference Racer", "Reference words of the anti-cheat."
LINE = " ".join(f"{k.replace(' ', '_')}={v}" for k, v in MARKS.items())          # a line that holds every mark
APP = "4711042"
FULL_CRASH = {"MESSAGE": LINE, "COREDUMP_CMDLINE": LINE, "COREDUMP_ENVIRON": LINE, "COREDUMP_CWD": f"/home/{ACCOUNT}", "COREDUMP_EXE": f"/home/{ACCOUNT}/game.exe", "COREDUMP_HOSTNAME": MARKS["the PC's name"],
              "COREDUMP_OPEN_FDS": LINE, "COREDUMP_STACKTRACE": LINE, "_HOSTNAME": MARKS["the PC's name"], "COREDUMP_FILENAME": f"/var/lib/systemd/coredump/core.{MARKS['a serial number']}.zst"}


def private(text: str) -> list[str]:
    """Which marks are in TEXT, whatever the case."""
    return [what for what, mark in MARKS.items() if mark.lower() in text.lower()]


@pytest.fixture
def pc(tmp_path, monkeypatch, quiet):  # noqa: F811
    """The PC of test_why_game.py, in a home directory with the account's name, and with a folder for temporary files that nothing else uses."""
    temp = tmp_path / "temp"
    temp.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temp))
    home = tmp_path / "home" / ACCOUNT
    home.mkdir(parents=True)
    p = Pc(home)
    p.temp = temp
    return p


def record(pc, kind: str) -> tuple[str, str, str]:
    """The made-up record of one start of KIND, with every mark in it: the start's name, the game's name, and what the report must quote."""
    (pc.home / f"steam-{APP}.log").write_text(LINE + "\n")                                             # what PROTON_LOG=1 leaves in the home directory
    (pc.root / "config").mkdir()
    (pc.root / "config/loginusers.vdf").write_text(f'"users"\n{{\n"{MARKS["the number of the Steam account"]}"\n{{\n"AccountName" "{MARKS["the launcher\'s account"]}"\n}}\n}}\n')
    if kind == "epic":
        logs = pc.epic / "logs"
        logs.mkdir(parents=True)
        lines = epic_lines(T0, 14, failing="IommuDisabled")
        lines[1] = lines[1].replace("exe=x ", f"exe=/home/{ACCOUNT}/x ") + f" {LINE}"
        around = [f"{zulu(T0 - 9)}  INFO launcher: {LINE}", *lines[:2], f"{zulu(T0 + 1)}  WARN launcher: {LINE}", lines[2] + f" {LINE}"]
        (logs / "EpicGamesLauncher_2026-12-16_05-00-00.log").write_text("\n".join(around) + "\n")
        says = "Sanction state updated: restriction active, 2 requirement(s), blocked from play: yes"
        fortnite_log(pc, f"{says} {LINE}")
        return f"epic-Fortnite-{T0}", "Fortnite", says.partition(": ")[2]
    folder = pc.game(APP, GAME)
    manifest = pc.root / f"steamapps/appmanifest_{APP}.acf"
    manifest.write_text(manifest.read_text().replace('"StateFlags"', f'"LastOwner" "{MARKS["the number of the Steam account"]}"\n"UserConfig" "{MARKS["the launcher\'s account"]}"\n"StateFlags"'))
    (folder / "crash.txt").write_text(LINE)
    pc.ran(APP, lasted=9)
    said = pc.log.read_text().replace("game.exe\"", f"game.exe\" -home /home/{ACCOUNT} {LINE}")
    assert LINE in said
    pc.log.write_text(f"[{stamp(T0 - 5)}] {LINE}\n{said}[{stamp(T0 + 10)}] {LINE}\n")
    if kind == "refused":
        log = pc.eac(APP, code=999, words=f"{WORDS} Z:\\home\\{ACCOUNT}\\game.exe")
        first, rest = log.read_text().split("\n", 1)
        log.write_text(f"{first}\n[06:09:19:920] [Windows] [EAC Bootstrapper] [Info] Command line: {LINE}\n{rest}[06:10:48:000] [Windows] [EAC Bootstrapper] [Info] {LINE}\n")
        os.utime(log, (T0 + 10, T0 + 10))
        return f"steam-{APP}-{T0}", GAME, WORDS
    return f"steam-{APP}-{T0}", GAME, "a wrong memory address"


def journalctl(kind: str):
    """A stand-in for journalctl that prints the whole record of a crash, also the fields that nobody asked for."""
    row = {"COREDUMP_PID": "5000", "COREDUMP_SIGNAL": "11", "COREDUMP_USER_UNIT": f"app-steam-app{APP}-9.scope", "COREDUMP_COMM": "game.exe", "__REALTIME_TIMESTAMP": str((T0 + 9) * 10**6), **FULL_CRASH}
    return lambda argv, **k: types.SimpleNamespace(returncode=0, stdout=json.dumps(row) + "\n" if kind == "crashed" else "", stderr="")


def tree(*folders: Path) -> dict[Path, bytes | None]:
    return {p: p.read_bytes() if p.is_file() else None for f in folders for p in f.rglob("*")}


def desktop(monkeypatch) -> list[tuple[str, str]]:
    """The desktop's notification service: what it was asked to show."""
    shown, real = [], notice.show

    def show(n, on_open=None, on_sent=None, **k):
        gi = fakes()
        ok = real(n, gi, on_open=on_open, on_sent=on_sent, on_seen=k.get("on_seen"))
        shown.extend(c[4].value[3:5] for c in gi[1].bus.calls if c[3] == "Notify")
        return ok
    monkeypatch.setattr(notice, "show", show)
    return shown


def command(monkeypatch, capsys, pc, kind, *argv) -> str:
    """`tgos why ...` as the player."""
    as_player = types.ModuleType("os")
    as_player.__dict__.update({**vars(os), "geteuid": lambda: 1000})
    with monkeypatch.context() as m:
        m.setattr(W, "os", as_player)
        m.setattr(W.gamelogs.crash_of, "__defaults__", (journalctl(kind),))
        m.setattr(W, "look_into", lambda s, home, entries, run=None, ended=None, real=W.look_into: real(s, home, entries, journalctl(kind), ended))
        capsys.readouterr()
        assert cli.main(["why", "--home", str(pc.home), "--games", str(Path(W.__file__).resolve().parents[2] / "data/games/games.yaml"), *argv]) == 0
    out = capsys.readouterr()
    return out.out + out.err


@pytest.mark.parametrize("kind", ["refused", "crashed", "epic"])
def test_no_private_field_of_a_launchers_record_comes_out_anywhere(pc, kind, monkeypatch, capsys, app, screen):  # noqa: F811
    """The control: the game's name and the anti-cheat's own words come out everywhere (the notice quotes them only where TGOS has no better ones), so an empty report does not pass, and the search finds every mark in the record."""
    assert private(LINE) == list(MARKS)
    start, game, quoted = record(pc, kind)
    before, shown = tree(pc.home, pc.temp), desktop(monkeypatch)
    assert W.check(start, pc.home, ENTRIES, run=journalctl(kind)) == 0
    said = capsys.readouterr()
    out = {"the user's journal": said.out + said.err, "the notice": "\n".join(f"{t}\n{b}" for t, b in shown)}
    made = {p: b for p, b in tree(pc.home, pc.temp).items() if p not in before}
    assert {p: b for p, b in tree(pc.home, pc.temp).items() if p in before} == before                        # the launcher's own files are as they were
    noted = [p for p in made if p.name == "game-told"]                                                        # which start was told, by its number in the launcher
    assert len(noted) == 1 and re.fullmatch(rb"\d+ start-(?:steam|epic)-[\w-]+\n(?:\d+ [\w.-]+\n)?", made[noted[0]])
    files = [p for p in made if p.is_file() and p not in noted]
    assert sorted(p.suffix for p in files) == [".json", ".txt"] and {p.parent for p in files} == {P.user_dir(pc.home, {})}      # and nothing in the folder for temporary files
    assert {stat.S_IMODE(p.stat().st_mode) for p in files} == {0o600} and stat.S_IMODE(files[0].parent.stat().st_mode) == 0o700
    out |= {f"the file {p.suffix}": made[p].decode() for p in files} | {"the files' names": "\n".join(str(p.relative_to(pc.home)) for p in made)}
    out |= {" ".join(["tgos why", *argv]): command(monkeypatch, capsys, pc, kind, *argv) for argv in ([], ["--json"], ["--list"], ["--list", "--json"])}
    monkeypatch.setattr(app.GLib, "idle_add", lambda fn, *a: fn(*a), raising=False)
    monkeypatch.setattr(Path, "home", lambda: pc.home)
    out["the page Problems"] = " | ".join(screen("--page", "problems").win.page_content["problems"].text())
    assert {where: private(text) for where, text in out.items() if private(text)} == {}
    assert all(game in text for where, text in out.items() if where != "the files' names"), out            # the harmless mark came out everywhere, so nothing here is empty
    for where in ({"the notice"} if kind == "refused" else set()) | {"the file .txt", "the file .json", "tgos why", "tgos why --json", "the page Problems"}:
        assert quoted in out[where], where
    assert P.make_id(f"game/{game}", T0).rpartition("-")[2] in out["the files' names"]


# --- the check ends in the middle --------------------------------------------------------------------------------------------------------------------------

STEPS = {"os.mkdir", "os.rename", "os.remove", "tempfile.mkstemp", "open"}


def in_a_child(pc, start: str, kind: str, kill_at: int, log: Path) -> tuple[int, int]:
    """The check in a process of its own, which is killed (as by the kernel, without a chance to clear up) right before the file step number KILL_AT. How it ended, and how many steps it did."""
    read, write = os.pipe()
    child = os.fork()
    if child == 0:
        try:
            signal.alarm(60)
            for fd in (1, 2):
                os.dup2(os.open(log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), fd)
            sys.stdout = sys.stderr = os.fdopen(1, "w", closefd=False)
            done = [0]

            def step(event, args):
                if event not in STEPS or not isinstance(args[0], (str, os.PathLike)) or not str(args[0]).startswith((str(P.user_dir(pc.home, {})), str(pc.temp))) or (event == "open" and not (args[2] or 0) & os.O_ACCMODE):
                    return
                done[0] += 1
                os.write(write, b".")
                if done[0] == kill_at:
                    os.kill(os.getpid(), signal.SIGKILL)
            sys.addaudithook(step)
            rc = W.check(start, pc.home, ENTRIES, lambda p: None, journalctl(kind))
            sys.stdout.flush()
            os._exit(rc)
        finally:
            os._exit(99)
    os.close(write)
    with os.fdopen(read, "rb") as f:
        steps = len(f.read())
    return os.waitstatus_to_exitcode(os.waitpid(child, 0)[1]), steps


def test_a_check_that_is_killed_at_any_step_leaves_nothing_private_and_the_next_one_works(pc, tmp_path):
    start, game, quoted = record(pc, "refused")
    folder, before = P.user_dir(pc.home, {}), set(tree(pc.home))
    rc, steps = in_a_child(pc, start, "refused", 0, tmp_path / "log")                   # the control: not killed
    assert rc == 0 and steps >= 5 and [game in p.title for p in P.read_all(pc.home)[0]] == [True]
    half = 0
    for at in range(1, steps + 1):
        shutil.rmtree(pc.home / ".local/state")
        assert in_a_child(pc, start, "refused", at, tmp_path / "log") == (-signal.SIGKILL, at)
        left = [p for p in tree(pc.home) if p not in before and p.is_file()]
        assert list(pc.temp.iterdir()) == [] and all(p.parent == folder for p in left)
        assert all(stat.S_IMODE(p.stat().st_mode) == 0o600 and private(p.name + p.read_text()) == [] for p in left)
        assert not folder.exists() or stat.S_IMODE(folder.stat().st_mode) == 0o700
        half += bool(left)
        reports, bad = P.read_all(pc.home)
        assert bad == [] and all(quoted in P.as_text(p) for p in reports), at           # never half a report
        assert in_a_child(pc, start, "refused", 0, tmp_path / "log")[0] == 0            # the game ends the next time, or the check is started again
        (again,), bad = P.read_all(pc.home)
        assert bad == [] and quoted in again.summary and Path(again.text_file).read_text() == P.as_text(again)
    assert half >= 2                                                                    # it was really stopped between the files, not only before and after them
    assert private((tmp_path / "log").read_text()) == [] and game in (tmp_path / "log").read_text()


# --- a file that cannot be written whole -------------------------------------------------------------------------------------------------------------------------------------------

def after_a_save_that_failed(pc, start, quoted, shown, capsys, saved: bool) -> None:
    out = capsys.readouterr()
    folder = P.user_dir(pc.home, {})
    left = list(folder.iterdir()) if folder.exists() else []
    assert not any(p.name.startswith(".") for p in left), left                         # no temporary file
    assert all(p.stat().st_size and quoted in p.read_text() for p in left), left       # and no half a report
    assert private(out.out + out.err + repr(shown) + "".join(p.name + p.read_text() for p in left)) == [] and list(pc.temp.iterdir()) == []
    assert len(shown) == 1 and quoted in shown[0][1] and quoted in out.out             # the player is told all the same
    reports, bad = P.read_all(pc.home)
    assert bad == [] and len(reports) == saved and ("couldn't be saved" in out.err) != saved


def test_a_report_that_may_not_be_written_whole_leaves_no_half_file(pc, monkeypatch, capsys):
    """The kernel takes the first bytes of a file and refuses the rest, as a full disk does. With room again the same check saves."""
    start, _game, quoted = record(pc, "refused")
    shown = desktop(monkeypatch)
    soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
    for limit in (0, 1, 700, soft):
        shown.clear()
        P.user_dir(pc.home, {}).parent.joinpath("game-told").unlink(missing_ok=True)        # a start that was told is not told twice
        capsys.readouterr()
        resource.setrlimit(resource.RLIMIT_FSIZE, (limit, hard))
        try:
            assert W.check(start, pc.home, ENTRIES, run=journalctl("refused")) == 0
        finally:
            resource.setrlimit(resource.RLIMIT_FSIZE, (soft, hard))
        after_a_save_that_failed(pc, start, quoted, shown, capsys, limit == soft)
