"""`tgos-dashboard --login-notice` (src/tgos/dashboard/notice.py; E-135, D-062): one notice at the login when this start does not
meet the anti-cheat requirements, and nothing otherwise.

The desktop's notification service and PyGObject are not in the test container: `show` is driven with stand-ins for Gio and GLib
that record what it sends and deliver the signals that the service would send."""
from __future__ import annotations

import builtins
import configparser
import contextlib
import dataclasses
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from tgos import whygame
from tgos.dashboard import __main__ as dash_main
from tgos.dashboard import notice, sources

REPO = Path(__file__).resolve().parents[1]
FIX = Path(__file__).parent / "fixtures"
BOOT = "6d1a7c58-0b7e-4f5e-9a35-2f1c0e8b9d41"
REAL_SHOW = notice.show


@pytest.fixture(autouse=True)
def home(monkeypatch, tmp_path):
    """A notice about an update that nobody has seen yet is kept in the home folder. And the time that a notice waits here isn't added to the next test's."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr(notice, "away", [0.0])


def check(cid, status="pass", title=None, **extra):
    return {"id": cid, "title": title or f"title of {cid}", "status": status, "basis": "measured", "detail": "", "remediation": "",
            **extra}


def status(state, failing=(), unverified=(), mode="protected", boot_id=BOOT):
    pm1 = check("PM-1", "pass" if mode == "protected" else "warn", "Protected Gaming Mode boot entry",
                evidence={"mode": mode}, detail=f"Measured boot entry marker tgos.mode={mode}.")
    checks = [pm1, check("SB-1", "fail" if "SB-1" in failing else "pass", "UEFI Secure Boot enabled"),
              check("IO-1", "fail" if "IO-1" in failing else "pass", "IOMMU enabled and strict (DMA protection)")]
    return {"checks": checks, "verdict": {"state": state, "failing": list(failing), "unverified": list(unverified),
                                          "not_evaluated": []}, "meta": {"boot_id": boot_id}}


# --- what it says -------------------------------------------------------------------------------------------------------

def test_nothing_is_said_when_the_requirements_are_met_or_the_tpm_is_virtual():
    assert notice.notice_for(status("met")) is None
    assert notice.notice_for(status("met_on_virtual_tpm")) is None


def test_a_check_that_did_not_finish_is_told_and_not_left_to_silence(monkeypatch, tmp_path):
    """tgos-status.service failed, was ended by its time limit, or wrote only its error: the first sign was a game that doesn't start (E-760)."""
    from tgos.dashboard import helper, simple
    failed = helper.build_snapshot(lambda: 1 / 0, lambda rc, error: {"boot_id": BOOT, "error": error})
    for broken in (failed, {}, {"verdict": "not_met"}, {"verdict": {"state": None}}, {"verdict": {"state": "unknown"}}):
        assert notice.notice_for(broken) is notice.NO_RESULT
    n, shown = notice.NO_RESULT, []
    assert n.title == "This PC's security check didn't finish" and n.page == "overview" and f'press "{simple.AGAIN}"' in n.body and "restart the PC" in n.body
    monkeypatch.setattr(notice, "wait_for_status", lambda **_: None)
    monkeypatch.setattr(sources, "local_boot_id", lambda: BOOT)
    monkeypatch.setattr(notice, "show", lambda n, on_sent, **_: shown.append(n) or on_sent() or True)
    env = {"XDG_RUNTIME_DIR": str(tmp_path)}
    assert notice.main(env) == 0 and notice.main(env) == 0 and shown == [n]


def test_a_pc_whose_firmware_is_not_set_up_is_told_what_failed():
    n = notice.notice_for(status("not_met", ["SB-1", "IO-1"]))
    assert n.title == "This PC doesn't meet the anti-cheat requirements"
    assert n.body.startswith("Not met: Secure Boot and the memory protection (IOMMU). ")
    assert "Easy Anti-Cheat" in n.body and "TGOS Security" in n.body


def test_an_unverified_check_counts_and_a_long_list_is_cut():
    n = notice.notice_for(status("not_met", [], ["SB-1"]))
    assert n.body.startswith("Not met: Secure Boot. ")
    many = status("not_met", ["SB-1", "IO-1", "K-3", "X-9", "K-5", "MB-2"])
    n = notice.notice_for(many)
    assert n.body.startswith("Not met: Secure Boot, the memory protection (IOMMU), the system lockdown, X-9 and more. ")      # an id without words is named as it is
    assert "more" not in notice.notice_for(status("not_met", ["SB-1", "IO-1", "K-3", "K-4"])).body
    assert notice.notice_for(status("not_met", ["MB-2", "K-6"])).body.startswith("Not met: a complete record of the start and the start options. ")      # what is missing, not what is there
    assert notice.notice_for({"verdict": {"state": "not_met"}, "checks": "garbage"}).body.startswith("Games with")


def test_what_only_could_not_be_proven_is_not_called_not_met():
    """With the TPM off, the record of the start was "not met" too, and after a reset of the BIOS settings the IOMMU was hidden behind "and more" (E-760)."""
    import test_dashboard_simple as whole
    import test_why_game as games
    words = lambda *ids: whygame.words([whygame.SHORT[i] for i in ids])  # noqa: E731
    told = lambda st: re.match(r"(?:Not met: (.*?)[.] )?", notice.notice_for(st | {"meta": {"boot_id": BOOT}}).body)[1]  # noqa: E731
    off = dict(tpm_present=False, tpm_version=None)
    assert {what: told(st) for what, st in {
        "TPM off": games.status_by_tgos(**off), "Secure Boot off": whole.pc(secure_boot=False), "after a reset": games.status_by_tgos(secure_boot_efivar=0, **off, **whole.NO_IOMMU),
        "the TPM doesn't answer": whole.pc(context={"log_bound": False, "log_detail": "The TPM gave no PCR value at all"})}.items()} == {
        "TPM off": words("TPM-1"), "Secure Boot off": words("SB-1"), "after a reset": words("TPM-1", "SB-1", "IO-1"), "the TPM doesn't answer": words("MB-1")}
    for name, make in whole.CASES.items():
        st = make() | {"meta": {"boot_id": BOOT}}
        checks = whygame.read_checks(st)
        if st["verdict"]["state"] == "not_met" and "General" not in name:
            assert not {whygame.SHORT[i] for i in checks.unproven} & set(re.split(", | and ", told(st) or "")), name


def test_what_only_tgos_asks_for_is_not_told_as_a_demand_of_the_anti_cheats():
    """K-6, PM-2 and K-10 are TGOS's own, and so is K-1 when nothing but an old GRUB fails it (D-332). The notice named that "the signature of the system"."""
    from tgos.policy.checks import REMEDIATION
    old, unsigned = (status("not_met", ["K-1"]) for _ in range(2))
    old["checks"].append(check("K-1", "fail", remediation=f"Install it. {REMEDIATION['old_grub']}"))
    unsigned["checks"].append(check("K-1", "fail", remediation="Start the distribution's kernel."))
    for st, what in ((old, "the version of the boot program"), (status("not_met", ["K-6"], ["K-10"]), "the start options and the start files"),
                     (status("not_met", ["PM-2"]), "a part of Protected Gaming Mode")):             # the PC is in that mode when this is said
        n = notice.notice_for(st)
        assert n.title == "This PC doesn't meet the security requirements"
        assert n.body == f"Not met: {what}. Only TGOS asks for this, so it may not matter to your games. TGOS Security says what to do."
    for st, what in ((unsigned, "the signature of the system"), (status("not_met", ["SB-1", "K-6"]), "Secure Boot and the start options")):
        n = notice.notice_for(st)
        assert "anti-cheat requirements" in n.title and n.body.startswith(f"Not met: {what}. Games with Easy Anti-Cheat for Linux may not start.")


def test_general_mode_is_told_that_a_restart_brings_protected_gaming_mode_back():
    n = notice.notice_for(status("not_met", ["IO-1"], mode="general"))
    assert n.title == "This PC is in General (developer) mode" and "restart the PC" in n.body
    unmarked = json.loads((FIX / "status-fc45-generic-general.json").read_text())     # a Fedora without TGOS's marker
    assert notice.notice_for(unmarked).body.startswith("Not met: the system lockdown, ")


# --- whose result, and when -------------------------------------------------------------------------------------------

class Reader:
    def __init__(self, answers):
        self.answers, self.asked = list(answers), 0

    def __call__(self, path):
        assert path == sources.STATUS_SNAPSHOT
        self.asked += 1
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


class Slept(list):
    """A stand-in for time.sleep that counts, and stops a wait that would never end."""

    def append(self, seconds):
        if len(self) > 1000:
            raise AssertionError("the wait does not end")
        super().append(seconds)


def test_it_waits_for_the_result_of_this_start_and_no_longer():
    slept = Slept()
    old, new = status("not_met", ["SB-1"], boot_id="an-earlier-start"), status("not_met", ["SB-1"])
    read = Reader([(None, "", ""), (old, "", ""), (new, "", "")])
    assert notice.wait_for_status(read, lambda: BOOT, slept.append) == new and slept == [notice.STEP, notice.STEP]
    slept.clear()
    assert notice.wait_for_status(Reader([(old, "", "")]), lambda: BOOT, slept.append) is None
    assert sum(slept) == notice.WAIT                                                 # then it gives up: no notice
    assert notice.wait_for_status(Reader([(new, "", "")]), lambda: None, slept.append) is None


def test_a_result_that_root_did_not_write_alone_gives_no_notice(tmp_path, monkeypatch, capsys):
    run = tmp_path / "run-tgos"
    run.mkdir(mode=0o755)
    snap = run / "status.json"
    snap.write_text(json.dumps(status("not_met", ["SB-1"])))
    os.chmod(snap, 0o666)                                                             # anybody could have written it
    monkeypatch.setattr(sources, "STATUS_SNAPSHOT", snap)
    slept = Slept()
    assert notice.wait_for_status(boot_id=lambda: BOOT, sleep=slept.append) is None and slept == []
    assert "no notice" in capsys.readouterr().err
    read = Reader([(None, "", f"{snap} is writable by others")])
    assert notice.wait_for_status(read, lambda: BOOT, slept.append) is None and read.asked == 1


def test_one_notice_per_start_and_login(tmp_path):
    env = {"XDG_RUNTIME_DIR": str(tmp_path)}
    mark = notice.mark_path(BOOT, env)
    assert mark == tmp_path / "tgos" / f"login-notice-{BOOT}"
    assert notice.first_time(mark) and not notice.first_time(mark)
    assert notice.first_time(notice.mark_path("another-start", env))
    assert notice.mark_path(BOOT, {}) is None and notice.mark_path(BOOT, {"XDG_RUNTIME_DIR": "relative"}) is None
    assert notice.first_time(None)                                                   # no place for a mark: say it


# --- the desktop's notification service ---------------------------------------------------------------------------------

class FakeVariant:
    def __init__(self, sig, value):
        self.sig, self.value = sig, value

    def unpack(self):
        return self.value

    def n_children(self):
        return len(self.value)

    def get_child_value(self, i):
        return FakeVariant("", self.value[i])

    def get_string(self):
        assert isinstance(self.value, str)
        return self.value


class FakeLoop:
    def __init__(self, glib):
        self.glib, self.quit_called = glib, False

    def run(self):
        for member, values in self.glib.signals:                                     # what the service sends while we wait
            self.glib.delivered += 1
            for cb in self.glib.bus.subscribed.get(member, []):
                cb(None, "org.freedesktop.Notifications", "/org/freedesktop/Notifications", "org.freedesktop.Notifications",
                   member, FakeVariant("", values))
            if self.quit_called:
                return
        self.glib.timed_out = True

    def quit(self):
        self.quit_called = True


class FakeBus:
    def __init__(self, nid=7, fail=None, caps=("actions", "body", "body-markup", "persistence")):
        self.nid, self.fail, self.caps, self.calls, self.subscribed = nid, fail, list(caps), [], {}
        self.full = []                                  # what the property Inhibited says at each look; then False
        self.console = RuntimeError("not running")      # what console mode says when it is asked whether it is in front
        self.locked, self.away = [], []                 # is the screen locked, and is another person's session in front, at each look; then no
        self.desk = None                                # what KWin and Plasma say about the windows (tests/test_covered.py); None: neither is there

    def call_sync(self, name, path, iface, method, *args):
        if self.fail:
            raise self.fail
        if name.startswith("org.kde."):
            if self.desk is None:
                raise RuntimeError("org.freedesktop.DBus.Error.ServiceUnknown")
            return FakeVariant("(v)", (self.desk(name, path, iface, method, *args[0].value),))
        if method == "GetActive":
            assert (name, path, iface, args[1]) == ("org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver", "org.freedesktop.ScreenSaver", "(b)")
            return FakeVariant("(b)", (bool(self.locked and self.locked.pop(0)),))
        if method == "Get" and name == "org.freedesktop.login1":
            assert path == f"/org/freedesktop/login1/user/_{os.getuid()}" and args[0].value == ("org.freedesktop.login1.User", "State")
            return FakeVariant("(v)", ("online" if self.away and self.away.pop(0) else "active",))
        if method == "Get":
            assert iface == "org.freedesktop.DBus.Properties"         # console mode is not started by the question. Plasma's own name is: its helper waits until the desktop is there
            assert (args[0].value, args[2]) == ((("org.tgos.Pad1", "Front"), "not started") if name == "org.tgos.ConsoleService" else (("org.freedesktop.Notifications", "Inhibited"), 0))
            now = self.console if name == "org.tgos.ConsoleService" else self.full.pop(0) if self.full else False
            if isinstance(now, Exception):
                raise now
            return FakeVariant("(v)", (now,))
        if method == "GetCapabilities":
            assert args[0] is None and args[1] == "(as)"
            return FakeVariant("(as)", (self.caps,))
        assert set(self.subscribed) in (set(), {"ActionInvoked", "NotificationClosed"}, {"ActionInvoked", "NotificationClosed", "NameOwnerChanged"})
        self.calls.append((name, path, iface, method, *args))
        return FakeVariant("(u)", (self.nid,))

    def signal_subscribe(self, sender, iface, member, path, arg0, flags, cb):
        assert (sender, iface, path) == (("org.freedesktop.DBus",) * 2 + ("/org/freedesktop/DBus",) if member == "NameOwnerChanged" else ("org.freedesktop.Notifications",) * 2 + ("/org/freedesktop/Notifications",))
        assert (arg0 == "org.freedesktop.Notifications") == (member == "NameOwnerChanged")
        self.subscribed.setdefault(member, []).append(cb)


def fakes(signals=(), nid=7, fail=None, caps=("actions", "body", "body-markup", "persistence")):
    class Gio:
        class BusType:
            SESSION, SYSTEM = "session", "system"

        class DBusCallFlags:
            NONE = 0
            NO_AUTO_START = "not started"

        class DBusSignalFlags:
            NONE = 0

        @staticmethod
        def bus_get_sync(kind, cancellable):
            assert kind in ("session", "system")
            return glib.bus

    class GLib:
        Variant = FakeVariant
        VariantType = staticmethod(lambda sig: sig)
        markup_escape_text = staticmethod(lambda t, n: t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
        timeouts = []

        def MainLoop(self=None):
            return FakeLoop(glib)

        @staticmethod
        def timeout_add_seconds(seconds, fn):
            GLib.timeouts.append(seconds)
            if seconds in (notice.ANEW, notice.SEEN):
                fn()

    glib = GLib
    glib.bus, glib.signals, glib.timed_out, glib.delivered = FakeBus(nid, fail, caps), list(signals), False, 0
    return Gio, glib


def test_the_notice_goes_to_the_service_and_a_click_opens_the_dashboard():
    gio, glib = fakes([("ActionInvoked", (7, "default"))])
    opened = []
    n = notice.LoginNotice("TGOS: title", "Not met: <SB-1> & more")
    assert notice.show(n, (gio, glib), seconds=60, on_open=lambda: opened.append(1))
    (name, path, iface, method, args, reply, flags, timeout, _), = glib.bus.calls
    assert (name, path, iface, method, reply) == ("org.freedesktop.Notifications", "/org/freedesktop/Notifications",
                                                 "org.freedesktop.Notifications", "Notify", "(u)")
    assert args.sig == "(susssasa{sv}i)"
    app, replaces, icon, title, body, actions, hints, expire = args.value
    assert (app, replaces, icon, title, expire) == ("TGOS", 0, "org.tgos.Dashboard", "TGOS: title", 60000)     # long enough to read it: the desktop's own time is 5 seconds
    assert actions == ["default", "Open the dashboard", "open", "Open the dashboard"]   # a click, and a button where shown
    assert body == "Not met: &lt;SB-1&gt; &amp; more"                                 # this service reads markup
    assert hints["desktop-entry"].value == "org.tgos.Dashboard" and hints["urgency"].value == 1
    assert opened == [1] and glib.timeouts == [notice.SEEN, 60]
    gio, glib = fakes([("ActionInvoked", (7, "open"))], caps=("actions", "body"))
    assert notice.show(n, (gio, glib), on_open=lambda: opened.append(2)) and opened == [1, 2]
    assert glib.bus.calls[0][4].value[4] == "Not met: <SB-1> & more"                  # a service without markup gets plain text


@pytest.mark.parametrize("on_screen, sent", [(20, 20000), (notice.STAYS, 0)])
def test_how_long_a_notice_stays_and_that_its_sender_knows_it_arrived(on_screen, sent):
    """Some seconds, or until somebody closes it (0, as the specification has it)."""
    gio, glib = fakes()
    told = []
    assert notice.show(notice.LoginNotice("t", "b", on_screen=on_screen), (gio, glib), on_sent=lambda: told.append(len(glib.bus.calls)))
    assert glib.bus.calls[0][4].value[7] == sent and told == [1]
    gio, glib = fakes(fail=RuntimeError("no service"))
    assert not notice.show(notice.LoginNotice("t", "b"), (gio, glib), on_sent=lambda: told.append("no")) and told == [1]


def test_only_our_notice_and_only_its_own_action_open_the_dashboard():
    opened = []
    gio, glib = fakes([("ActionInvoked", (3, "default")), ("NotificationClosed", (3, 2))])    # another program's notice
    assert notice.show(notice.LoginNotice("t", "b"), (gio, glib), on_open=lambda: opened.append(1))
    assert opened == [] and glib.timed_out and glib.delivered == 2
    gio, glib = fakes([("ActionInvoked", (7, "inline-reply")), ("ActionInvoked", (7, "default"))])
    assert notice.show(notice.LoginNotice("t", "b"), (gio, glib), on_open=lambda: opened.append(1))
    assert opened == [] and glib.delivered == 1                                       # another action ends the wait, opens nothing


def test_a_closed_notice_opens_nothing_and_no_service_breaks_nothing(capsys, monkeypatch):
    opened = []
    gio, glib = fakes([("NotificationClosed", (7, 2)), ("ActionInvoked", (7, "default"))])
    assert notice.show(notice.LoginNotice("t", "b"), (gio, glib), on_open=lambda: opened.append(1)) and opened == []
    gio, glib = fakes([], fail=RuntimeError("org.freedesktop.DBus.Error.ServiceUnknown"))
    assert notice.show(notice.LoginNotice("t", "b"), (gio, glib), on_open=lambda: opened.append(1)) is False
    assert opened == [] and "couldn't show the notice" in capsys.readouterr().err
    real_import = builtins.__import__

    def no_gi(name, *a, **k):
        if name == "gi" or name.startswith("gi."):
            raise ImportError("No module named 'gi'")
        return real_import(name, *a, **k)
    monkeypatch.setattr(builtins, "__import__", no_gi)
    assert notice.show(notice.LoginNotice("t", "b")) is False                         # no PyGObject: no traceback either
    monkeypatch.undo()
    assert "couldn't show the notice" in capsys.readouterr().err


# --- a program that fills the screen, or "Do Not Disturb" (E-760, D-386) ----------------------------------------------------------------
# Plasma hides an ordinary notice then and never shows it later; the property Inhibited of its service says so (measured on the image's own desktop).

def held(*looks):
    """Stand-ins for a desktop that says at each look whether it hides notices, and the clock of `show`."""
    gi, slept = fakes(), Slept()
    gi[1].bus.full = list(looks)
    return gi, slept


def test_a_notice_waits_until_no_program_fills_the_screen_and_counts_as_told_only_then():
    gi, slept = held(*[True] * 1000)
    told = []
    n = notice.LoginNotice("t", "b", on_screen=notice.STAYS)
    assert notice.show(n, gi, on_sent=lambda: told.append(len(gi[1].bus.full)), sleep=slept.append)
    assert told == [0] and [c[3] for c in gi[1].bus.calls] == ["Notify"] and slept == [notice.LOOK] * 1001        # free at two looks, one after the other
    gi, slept = held(True)
    assert notice.show(dataclasses.replace(n, urgent=True), gi, on_sent=lambda: told.append("at once"), sleep=slept.append)
    assert told == [0, "at once"] and slept == [] and gi[1].bus.full == [True]                                    # an urgent one is shown over a game


@pytest.mark.parametrize("looks, waits", [([], 0), ([RuntimeError("no such property")], 0), ([True, False, True, True], 5), ([True, RuntimeError("the desktop starts anew"), RuntimeError("..."), False], 4)],
                         ids=["a free screen", "another desktop than Plasma", "the moment between a game and the launcher behind it", "the desktop crashed meanwhile"])
def test_when_a_notice_waits(looks, waits):
    gi, slept = held(*looks)
    assert notice.show(notice.LoginNotice("t", "b"), gi, sleep=slept.append) and len(slept) == waits and len(gi[1].bus.calls) == 1


@pytest.mark.parametrize("console, waits", [(True, 0), (False, 4)], ids=["in front", "behind a game"])
def test_the_screens_of_console_mode_show_a_notice_themselves(console, waits):
    """They fill the screen, so the desktop hides an ordinary notice. A person on the couch may not see the desktop for weeks."""
    gi, slept = held(True, True, True)
    gi[1].bus.console = console
    assert notice.show(notice.LoginNotice("t", "b"), gi, sleep=slept.append) and len(slept) == waits and len(gi[1].bus.calls) == 1


@pytest.mark.parametrize("which", ["locked", "away"])
@pytest.mark.parametrize("urgent", [False, True])
def test_a_notice_waits_while_nobody_sees_the_desktop(which, urgent):
    """The screen is locked, or somebody else's session is in front. A notice of a minute would run out there. An urgent one comes over a full screen, but a lock screen hides it too."""
    gi, slept = held()
    setattr(gi[1].bus, which, [True] * 30)
    told = []
    assert notice.show(notice.LoginNotice("t", "b", urgent=urgent), gi, on_sent=lambda: told.append(len(slept)), sleep=slept.append) and told == [31]


class Desk:
    """The taskbar over some minutes, with the seconds in which it's gone. Its notices are numbered from 1 after each start, as Plasma's are; `sent` has the second, the number and the time on the screen of each."""

    def __init__(self, gone=(), signals=(), first=1):
        self.gio, self.glib = fakes(nid=first)
        self.now, self.sent, self.opened, self.seen, self.first = 0.0, [], [], [], first
        self.todo = [(at, len(signals) + n, "NameOwnerChanged", ("org.freedesktop.Notifications", old, new)) for n, (left, back) in enumerate(gone)
                     for at, old, new in ((left, ":1.5", ""), (back, "" if left else ":1.5", f":1.{n}")) if at is not None]
        self.todo += [(at, n, member, values) for n, (at, member, *values) in enumerate(signals)]
        self.glib.timeout_add_seconds = lambda seconds, fn: self.todo.append((self.now + seconds, 1000 + len(self.todo), fn, seconds))
        self.glib.MainLoop = lambda: self
        self.glib.bus.call_sync = lambda *a, real=self.glib.bus.call_sync: self.answer(real(*a), *a)

    def answer(self, got, *a):
        if a[3] == "Notify":
            self.sent.append((self.now, self.glib.bus.nid, a[4].value[1], a[4].value[7]))
            self.body = a[4].value[4]
        return got

    def run(self):
        self.over = False
        while not self.over:
            self.todo.sort(key=lambda x: x[:2])
            at, _n, what, values = self.todo.pop(0)
            self.now = max(self.now, at)                    # later if a call held everything up
            if callable(what):
                if what():                                  # until it says no, as in GLib
                    self.glib.timeout_add_seconds(values, what)
                continue
            if what == "NameOwnerChanged":
                self.glib.bus.nid = self.first
            for cb in self.glib.bus.subscribed[what]:
                cb(None, "", "", "", what, FakeVariant("", values))

    def quit(self):
        self.over = True

    def shows(self, clock=None, **what):
        assert REAL_SHOW(notice.LoginNotice("t", "b", **what), (self.gio, self.glib), on_open=lambda: self.opened.append(self.now), on_seen=lambda: self.seen.append(self.now), clock=clock or (lambda: self.now))
        return [at for at, *_ in self.sent]


@pytest.mark.parametrize("gone, on_screen, sent, seen, ends", [
    ([(3, 6)], 60, [0, 11], [21], 11 + notice.SHOWN), ([(3, 6), (13, 16)], 60, [0, 11], [], 3 + notice.HELD), ([(3, 6), (30, 33)], 60, [0, 11], [21], 30), ([(3, None)], 60, [0], [], 3 + notice.HELD),
    ([(9, 40)], 60, [0, 45], [55], 45 + notice.SHOWN), ([(None, 4)], 60, [0, 9], [19], 9 + notice.SHOWN), ([(45, 48)], 60, [0], [10], 45), ([(300, 303)], 60, [0], [10], 300), ([(300, 303)], notice.STAYS, [0, 308], [10], 308 + notice.SHOWN)],
    ids=["the taskbar crashed", "it crashed twice", "and once more much later", "it doesn't come back", "it takes long to come back", "another one took its place", "after everybody has read it", "long after the notice", "a notice that stays"])
def test_a_notice_that_nobody_could_read_yet_comes_once_more_with_the_next_taskbar(gone, on_screen, sent, seen, ends):
    """The desktop's crash 45 seconds after another notice brought that one back, right beside the one about the desktop (E-819)."""
    desk = Desk(gone)
    assert (desk.shows(on_screen=on_screen), desk.seen, desk.now) == (sent, seen, ends)


@pytest.mark.parametrize("which, sent", [("full", [0, 26]), ("locked", [0, 26]), ("away", [0, 26])])
def test_the_next_taskbar_gets_it_only_when_somebody_sees_it(which, sent):
    """A simulated evening had the taskbar back three minutes later, behind a game: the notice went there unseen and counted as seen."""
    desk = Desk([(3, 6)])
    setattr(desk.glib.bus, which, [False, True, True, True])
    assert (desk.shows(), desk.seen) == (sent, [36])


@pytest.mark.parametrize("looks, sent, body", [(119, 606, "late"), (11, 66, "late"), (9, 56, "b")])
def test_a_notice_that_comes_once_more_much_later_says_when_it_was(looks, sent, body):
    desk = Desk([(3, 6)])
    desk.glib.bus.full = [False] + [True] * looks
    assert desk.shows(late=lambda: "late") == [0, sent] and desk.body == body


def test_a_taskbar_that_crashes_again_before_it_got_the_notice_gets_it_later():
    desk = Desk([(3, 6), (9, 18)])
    real = desk.answer

    def answer(got, *a):
        if a[3] == "Notify" and 9 <= desk.now < 18:
            raise OSError("no such service")
        return real(got, *a)
    desk.answer = answer
    assert (desk.shows(), desk.seen) == ([0, 21], [31])


def test_the_next_taskbar_is_heard_of_only_after_it_got_the_notice():
    """Sending waits until the service is there, and the signal that it came is read after that. The notice is still ours."""
    desk = Desk([(3, 6), (9, 12)], [(20, "ActionInvoked", 1, "default")])
    real = desk.answer

    def answer(got, *a):
        if a[3] == "Notify" and 9 <= desk.now < 12:
            desk.now = 12.5
            desk.glib.bus.nid = 1
        return real(got, *a)
    desk.answer = answer
    assert desk.shows() == [0, 12.5] and (desk.opened, desk.seen, desk.now) == ([20], [20], 20)


@pytest.mark.parametrize("looks, sent, ends", [(400, 2011, 2011 + notice.SHOWN), (6000, None, 3 + notice.HELD)])
def test_a_notice_that_comes_once_more_has_its_whole_time(looks, sent, ends):
    """The half hour in which a click opens the dashboard began with the first one, and a game of an hour took the second one with it."""
    desk = Desk([(3, 6)])
    desk.glib.bus.full = [False] + [True] * looks
    assert (desk.shows(), desk.seen, desk.now) == ([0, sent] if sent else [0], [sent + 10] if sent else [], ends)


def test_the_sleep_of_the_pc_is_no_time_in_which_somebody_read_it():
    desk = Desk([(3, 6)])
    assert desk.shows(clock=lambda: desk.now + 5000 * (desk.now >= 3)) == [0, 11] and desk.seen == [21]


def test_after_a_crash_of_the_taskbar_another_programs_notice_is_not_taken_for_ours():
    """The next taskbar numbers its notices from 1 again."""
    click = ("ActionInvoked", 1, "default")
    assert (desk := Desk([(3, 6)], [(8, *click), (12, *click)])).shows() == [0, 11] and desk.opened == [12]
    assert (desk := Desk([(45, 48)], [(50, *click)])).shows() == [0] and desk.opened == []


@pytest.mark.parametrize("gone, sent", [((), [(0, 60000), (60, 1000)]), ([(3, 6)], [(0, 60000), (11, 60000), (71, 1000)]), ([(9, 58)], [(0, 60000), (63, 60000), (123, 1000)]), ([(45, 48)], [(0, 60000)])],
                         ids=["no crash", "it crashed at once", "it's back as the minute ends", "it crashed later"])
def test_an_urgent_notice_never_stays_on_the_screen_for_good(gone, sent):
    """Plasma never takes an urgent one away. So after its minute an ordinary one takes the place of the last one that was sent, and only of that."""
    desk = Desk(gone, first=7)
    desk.shows(urgent=True, on_screen=60)
    assert [(at, ms) for at, _n, _of, ms in desk.sent] == sent and [of for *_, of, ms in desk.sent if ms == 1000] == [7] * (sent[-1][1] == 1000)


def test_do_not_disturb_that_stays_on_holds_a_notice_not_for_ever():
    """After six hours it goes into the desktop's list, where a person who has it on for good finds it. It was not on the screen, so it does not count as told, and the next login tries again."""
    looks = notice.HELD // notice.LOOK
    gi, _ = held(*[True] * (looks + 5))
    told, naps = [], []
    assert notice.show(notice.LoginNotice("t", "b"), gi, on_sent=lambda: told.append(1), sleep=naps.append)
    assert sum(naps) == notice.HELD == 6 * 60 * 60 and len(gi[1].bus.calls) == 1 and told == []


def test_a_notice_that_is_no_news_any_more_after_the_wait_is_not_shown():
    """A game that was started again since then, for example: its next end is told instead."""
    gi, slept = held(True)
    told = []
    assert notice.show(notice.LoginNotice("t", "b"), gi, on_sent=lambda: told.append(1), still=lambda: bool(gi[1].bus.full), sleep=slept.append)
    assert gi[1].bus.calls == [] and told == [] and slept


def test_whoever_waits_with_old_news_ends_soon():
    """Else each crash behind a game would leave a program that waits for hours."""
    gi, slept = held(*[True] * 1000)
    assert notice.show(notice.LoginNotice("t", "b"), gi, still=lambda: sum(slept) < 100, sleep=slept.append)
    assert gi[1].bus.calls == [] and 100 <= sum(slept) <= 160


@pytest.mark.parametrize("which", ["login", "update", "crash"])
def test_a_session_that_ends_while_a_notice_waits_has_not_told_it(monkeypatch, tmp_path, which):
    """The next login says it."""
    monkeypatch.setattr(notice, "wait_for_status", lambda **_: status("not_met", ["SB-1"]))
    monkeypatch.setattr(notice, "wait_for_update_note", lambda: note("went_back"))
    monkeypatch.setattr(sources, "local_boot_id", lambda: BOOT)
    env, real, titles = {"XDG_RUNTIME_DIR": str(tmp_path)}, notice.show, []
    crash = {"id": "system-crash-20261224T080000Z", "when": 1000.0, "notice": True, "panic": True, "reason": "x", "version": "0.1.10", "last_restart": True}

    def end(_seconds):
        raise SystemExit                                                             # systemd ends the program with the session

    def login(gi, sleep):
        show = lambda n, **k: real(n, gi, **k | {"sleep": sleep})  # noqa: E731
        monkeypatch.setattr(notice, "show", show)
        if which == "crash":
            return notice.crash_main(tmp_path, {}, now=lambda: 1600.0, found=lambda: [crash], version=lambda: "0.1.10", show=show, stopped=lambda: False)
        return (notice.main if which == "login" else notice.update_main)(env)
    gi, _ = held(True)
    with pytest.raises(SystemExit):
        login(gi, end)
    assert gi[1].bus.calls == []
    for _ in range(2):
        gi, slept = held(True)
        assert login(gi, slept.append) == 0
        titles += [c[4].value[3] for c in gi[1].bus.calls]
    assert len(titles) == 1                                                          # and then not again


def test_the_unit_of_a_closed_game_has_the_time_to_wait_and_holds_up_no_other_game():
    unit = (REPO / "image/files/usr/lib/systemd/user/tgos-game-check@.service").read_text()
    from tgos import gamelogs
    assert int(re.search(r"^RuntimeMaxSec=(\d+)min$", unit, re.M)[1]) * 60 > notice.HELD + notice.SHOWN + whygame.SETTLE + gamelogs.JOURNAL_SECONDS
    ran = []
    for start in (1797397424, 1797397500):                                          # the same game twice, the first notice still waits
        whygame.start_check(whygame.Session("steam", "5", start, start + 9, 0), lambda argv, **k: ran.append(argv))
    assert len({a[-1] for a in ran}) == 2 and all("--no-block" in a for a in ran) and "Type=simple" in unit       # an instance of its own for each start, and the watcher waits for none
    crash = (REPO / "image/files/usr/lib/systemd/user/tgos-crash-notice.service").read_text()
    assert "RuntimeMaxSec" not in crash and "Type=simple" in crash


def test_the_login_entry_runs_it_once(monkeypatch, tmp_path):
    shown, results = [], [status("met"), status("not_met", ["SB-1"]), status("not_met", ["SB-1"])]
    monkeypatch.setattr(notice, "wait_for_status", lambda **_: results.pop(0))
    monkeypatch.setattr(sources, "local_boot_id", lambda: BOOT)
    monkeypatch.setattr(notice, "show", lambda n, on_sent, **_: shown.append(n.title) or on_sent() or True)
    env = {"XDG_RUNTIME_DIR": str(tmp_path)}
    assert notice.main(env) == 0 and shown == []                                      # met: nothing, and the mark is not used up
    assert notice.main(env) == 0 and notice.main(env) == 0 and len(shown) == 1
    called = []
    monkeypatch.setattr(notice, "main", lambda: called.append(1) or 0)
    assert dash_main.main(["--login-notice"]) == 0 and called == [1]


def test_a_desktop_that_is_not_ready_yet_is_asked_again_and_a_lost_notice_comes_at_the_next_login(monkeypatch, tmp_path):
    monkeypatch.setattr(notice, "wait_for_status", lambda **_: status("not_met", ["SB-1"]))
    monkeypatch.setattr(sources, "local_boot_id", lambda: BOOT)
    answers, slept = [False, False, True], []
    monkeypatch.setattr(notice, "show", lambda n, on_sent, **_: (answers[0] and on_sent(), answers.pop(0))[1])
    env = {"XDG_RUNTIME_DIR": str(tmp_path)}
    assert notice.main(env, slept.append) == 0 and answers == [] and slept == [notice.STEP * 2] * 2
    assert notice.mark_path(BOOT, env).exists()
    answers, slept = [False] * notice.TRIES, []
    env = {"XDG_RUNTIME_DIR": str(tmp_path / "second")}
    assert notice.main(env, slept.append) == 0 and answers == [] and len(slept) == notice.TRIES - 1
    assert not notice.mark_path(BOOT, env).exists()                                   # never shown: the next login tries again


def test_the_autostart_entry_is_installed_and_starts_the_notice(tmp_path):
    env = dict(os.environ, TGOS_PYTHONPATH=str(REPO / "src"), TGOS_BIN="/usr/bin/tgos", PYTHON=sys.executable)
    out = subprocess.run(["bash", str(REPO / "packaging/dashboard/install.sh"), str(tmp_path)], capture_output=True, text=True,
                         env=env, timeout=60)
    assert out.returncode == 0, out.stderr
    path = tmp_path / "etc/xdg/autostart/org.tgos.LoginNotice.desktop"
    assert path.stat().st_mode & 0o777 == 0o644
    cp = configparser.ConfigParser(interpolation=None)
    cp.optionxform = str
    cp.read(path)
    entry = cp["Desktop Entry"]
    assert entry["Exec"] == "tgos-dashboard --login-notice" and entry["Type"] == "Application"
    assert "Hidden" not in entry and "OnlyShowIn" not in entry and "NoDisplay" not in entry


# --- the name in the desktop's settings ------------------------------------------------------------------------------------------------------

def entry_of(n, **how) -> set[str]:
    gi = fakes()
    assert notice.show(n, gi, **how)
    return {c[4].value[6]["desktop-entry"].value for c in gi[1].bus.calls}


def test_the_login_notice_and_what_tells_of_lost_data_or_a_danger_have_different_names_in_the_desktops_settings():
    """Whoever switches off the pop-ups of the login notice there still sees that the PC crashed, that it got too hot, or that the graphics card stopped."""
    assert entry_of(notice.NO_RESULT) == entry_of(notice.update_notice_for({"format": notice.UPDATE_FORMAT, "kind": "updated", "left": "0.1.9", "now": "0.1.10"})) == {"org.tgos.Dashboard"}
    crash = {"id": "system-crash-20261224T000000Z", "when": 1000.0, "version": "0.1.10", "notice": True, "panic": True, "last_restart": False}
    for reason in ("panic", "too_hot", "machine_check"):
        assert entry_of(notice.crash_notice_for([crash | {"reason": reason}], "0.1.10", 2000.0)[0]) == {notice.WARNINGS} != {"org.tgos.Dashboard"}
    assert entry_of(notice.LoginNotice("t", "b", urgent=True, on_screen=60)) == {notice.WARNINGS}


# --- the switch for it -----------------------------------------------------------------------------------------------------------------------

OWN = Path(".config/autostart/org.tgos.LoginNotice.desktop")
SAID = ("True", "y", "t", "1", "on", "yes", "false", "0", "No", "n", "f", "off", "", "true # off", "perhaps")
COPY = "[Desktop Entry]\nType=Application\nName=TGOS login notice\nExec=tgos-dashboard --login-notice\n"


def of_this_person(tmp_path, text=None):
    path = tmp_path / OWN
    if text is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return path


def test_the_login_notice_is_switched_off_and_on_again(tmp_path):
    path = of_this_person(tmp_path)
    notice.set_login_notice(tmp_path, True, {})
    assert notice.login_notice_on(tmp_path, {}) and list(tmp_path.iterdir()) == []                      # it is on without any file
    notice.set_login_notice(tmp_path, False, {})
    assert path.read_text() == "[Desktop Entry]\nHidden=true\n" and not notice.login_notice_on(tmp_path, {})       # as the line in the guide writes it
    assert "printf '[Desktop Entry]\\nHidden=true\\n' > ~/.config/autostart/org.tgos.LoginNotice.desktop" in (REPO / "docs/install-and-recovery.md").read_text()
    notice.set_login_notice(tmp_path, True, {})
    assert notice.login_notice_on(tmp_path, {}) and list(path.parent.iterdir()) == []


def test_the_switch_follows_the_settings_folder(tmp_path):
    env = {"XDG_CONFIG_HOME": str(tmp_path / "else")}
    notice.set_login_notice(tmp_path, False, env)
    assert not notice.login_notice_on(tmp_path, env) and notice.login_notice_on(tmp_path, {}) and (tmp_path / "else/autostart/org.tgos.LoginNotice.desktop").is_file()
    assert not notice.login_notice_on(tmp_path / "else/..", {"XDG_CONFIG_HOME": str(tmp_path / "else")}) and notice.login_notice_on(tmp_path, {"XDG_CONFIG_HOME": "else"})      # only a whole path counts


@pytest.mark.parametrize("text, on", [
    (COPY, True), (COPY + "Hidden=false\n", True), (COPY + "Hidden = True", False), (COPY + "\n[Desktop Action x]\nHidden=true\n", True), ("", False), ("[Desktop Entry]\nName=x\n", False),
    ("# mine\n[Desktop Entry]\nHidden=true\nExec=x\nType=Application\n", False), *((COPY + f"Hidden={x}\n", x.lower() in ("false", "0", "no", "n", "f", "off")) for x in SAID),
    (COPY + "Hidden=true\nHidden=false\n", True), (COPY + "Hidden=false\nHidden=true\n", False), (COPY.replace("Type=Application\n", ""), False), (COPY.replace("Exec=tgos-dashboard --login-notice", "Exec="), False)], ids=["a copy", "not hidden", "hidden, with spaces", "of another part of the file", "an empty file", "a file that starts nothing", "a comment before it",
         *(f"Hidden={x}" for x in SAID), "the last one counts", "also a yes", "no type", "nothing to run"])
def test_whether_the_login_notice_is_on_says_the_persons_own_file(tmp_path, text, on):
    """An empty file, or one that starts nothing, hides the system's too. Compared with what the base's own systemd-xdg-autostart-generator does with each of these files."""
    path = of_this_person(tmp_path, text)
    assert notice.login_notice_on(tmp_path, {}) is on
    notice.set_login_notice(tmp_path, on, {})
    assert path.read_text() == text                                                                     # nothing to change
    notice.set_login_notice(tmp_path, not on, {})
    assert notice.login_notice_on(tmp_path, {}) is not on


@pytest.mark.parametrize("text, on", [("\ufeff" + COPY, True), ("\ufeff" + COPY + "Hidden=true\n", False), (COPY + "  Hidden=true\n", False), (COPY + "\tHidden = yes\n", False), (" " + COPY.replace("\n", "\n "), True)],
                         ids=["a byte-order mark", "a byte-order mark, hidden", "blanks before the key", "a tab before the key", "blanks before each line"])
def test_the_switch_reads_the_file_as_systemd_does(tmp_path, text, on):
    """Some editors write such files. systemd passes over the mark and the blanks."""
    path = of_this_person(tmp_path, text)
    assert notice.login_notice_on(tmp_path, {}) is on
    for then in (not on, on):
        notice.set_login_notice(tmp_path, then, {})
        assert notice.login_notice_on(tmp_path, {}) is then, path.read_text()


def test_the_switch_leaves_the_rest_of_a_file_as_it_is(tmp_path):
    whole = "# mine \udcff\n" + COPY + "X-Mine=1\n\n[Desktop Action x]\nName=x\n"
    path = of_this_person(tmp_path)
    path.parent.mkdir(parents=True)
    path.write_text(whole, "utf-8", "surrogateescape")
    notice.set_login_notice(tmp_path, False, {})
    assert path.read_text("utf-8", "surrogateescape") == whole.replace("[Desktop Entry]\n", "[Desktop Entry]\nHidden=true\n")
    notice.set_login_notice(tmp_path, True, {})
    assert path.read_text("utf-8", "surrogateescape") == whole and [p.name for p in path.parent.iterdir()] == [path.name]


def test_the_switch_and_a_link(tmp_path):
    """Some people keep such files elsewhere and link to them. A link to /dev/null hides nothing: systemd's generator passes over it, and the notice comes."""
    path, kept = of_this_person(tmp_path), tmp_path / "dotfiles/x.desktop"
    path.parent.mkdir(parents=True)
    kept.parent.mkdir()
    kept.write_text(COPY)
    path.symlink_to(kept)
    notice.set_login_notice(tmp_path, False, {})
    assert path.is_symlink() and "Hidden=true" in kept.read_text() and not notice.login_notice_on(tmp_path, {})
    pipe = tmp_path / "pipe"                                                                # what is no file, as /dev/null isn't; root's own /dev/null stays out of a test
    os.mkfifo(pipe)
    path.unlink()
    path.symlink_to(pipe)
    assert notice.login_notice_on(tmp_path, {})
    notice.set_login_notice(tmp_path, False, {})
    assert not notice.login_notice_on(tmp_path, {}) and pipe.is_fifo() and not path.is_symlink()
    notice.set_login_notice(tmp_path, True, {})
    assert not os.path.lexists(path) and pipe.is_fifo()


def test_a_switch_that_cannot_be_written_changes_nothing_and_says_so(tmp_path, monkeypatch):
    path = of_this_person(tmp_path, COPY)

    def full(self, text, *a):
        with open(self, "w") as f:
            f.write(text[:5])
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(Path, "write_text", full)
    with pytest.raises(OSError):
        notice.set_login_notice(tmp_path, False, {})
    assert path.read_text() == COPY and [p.name for p in path.parent.iterdir()] == [path.name]


# --- the update notice (E-222, D-110) -------------------------------------------------------------------------------------
# tgos-failed-updates writes /run/tgos/update-notice.json at every healthy start under greenboot (tests/test_failed_updates.py,
# section "the note for the desktop"); `tgos-dashboard --update-notice` shows it once per start and login.

def note(kind, left="0.1.9", now="0.1.8", boot_id=BOOT, **more):
    return {"format": "tgos-update-notice/1", "boot_id": boot_id, "kind": kind, "left": left, "now": now, **more}


def test_an_update_that_greenboot_took_back_is_told_with_both_versions():
    n = notice.update_notice_for(note("went_back"))
    assert n.title == "TGOS went back to the previous version" and n.page == "updates"
    assert n.body == ("The update 0.1.9 didn't pass its checks at the start, so this PC runs 0.1.8 again. Updates skip 0.1.9; "
                      "you'll get the next version as usual. Until then this PC doesn't have the fixes in 0.1.9.")


def test_an_update_that_grub_did_not_start_is_told_with_both_causes():
    n = notice.update_notice_for(note("not_started"))
    assert n.title == "TGOS started the previous version" and n.page == "updates"
    assert n.body == ("This start runs 0.1.8 instead of the update 0.1.9. If you didn't pick 0.1.8 in the boot menu, the update couldn't start. "
                      "Updates can load 0.1.9 again. To skip it, open the Updates page of TGOS Security. "
                      "If the screen said \"bad shim signature\", the help page on the Updates page says what to do.")
    help_page = (REPO / "docs/when-something-goes-wrong.md").read_text()
    from tgos.dashboard import updates
    assert updates.HELP_URL.endswith("/docs/when-something-goes-wrong.md") and "bad shim signature" in help_page and "several times in a row" in help_page and '"the boot partition"' in help_page


def test_an_update_is_told_with_the_version_before_and_the_way_back():
    """The first start of a newer version (E-311, D-156): what changed under the player, and where to go back if a game stopped working."""
    n = notice.update_notice_for(note("updated", left="0.1.9", now="0.1.10"))
    assert n.title == "TGOS was updated to 0.1.10" and n.page == "updates"
    assert n.body == ("This PC ran 0.1.9 before. If something stopped working since then, open the Updates page of TGOS Security. "
                      "It says whether this PC can go back, and lets you do it.")      # no promise: some PCs cannot (review UP-3)
    n = notice.update_notice_for(note("updated", left="", now=""))
    assert n.title == "TGOS was updated" and n.body.startswith("This PC ran an older version before. ")


SKIP_IT = " Updates can load 0.1.9 again. To skip it, open the Updates page of TGOS Security."


def test_a_way_back_that_is_not_on_the_list_is_told_without_saying_that_updates_skip_it():
    """greenboot went back, but tgos-failed-updates could not put the version on its list (review F-1, F-2)."""
    n = notice.update_notice_for(note("went_back_unlisted"))
    assert n.title == "TGOS went back to the previous version" and n.page == "updates"
    assert n.body == "The update 0.1.9 didn't pass its checks at the start, so this PC runs 0.1.8 again." + SKIP_IT
    n = notice.update_notice_for(note("went_back_unlisted", left=""))
    assert n.body == "The update that was loaded didn't pass its checks at the start, so this PC runs 0.1.8 again."


def test_an_update_that_did_not_finish_starting_is_told_as_such():
    """GRUB started the previous version because the count of starts ended (KI-10, D-112, E-224): the update never passed a check."""
    n = notice.update_notice_for(note("count_ended"))
    assert n.title == "TGOS went back to the previous version" and n.page == "updates"
    assert n.body == ("The update 0.1.9 didn't finish starting, several times in a row, so this PC runs 0.1.8 again. Updates skip "
                      "0.1.9; you'll get the next version as usual. Until then this PC doesn't have the fixes in 0.1.9.")
    n = notice.update_notice_for(note("count_ended_unlisted"))
    assert n.body == "The update 0.1.9 didn't finish starting, several times in a row, so this PC runs 0.1.8 again." + SKIP_IT
    n = notice.update_notice_for(note("count_ended", left="", now=""))
    assert n.body == ("The update that was loaded didn't finish starting, several times in a row, so this PC runs the previous version "
                      "again. Updates skip that version; you'll get the next version as usual. Until then this PC doesn't have the fixes in "
                      "that version.")


def test_a_version_whose_next_starts_stopped_is_told_as_such_and_not_as_skipped():
    """GRUB started the previous version because the count of the running version's next starts ended (KI-151, D-135, E-273): the version
    is not on the list, so the notice must not say that updates skip it. It names no cause: a crash of that version can be told beside it (E-760)."""
    n = notice.update_notice_for(note("start_count_ended"))
    assert n.title == "TGOS started the previous version" and n.page == "updates"
    assert n.body == ("Version 0.1.9 didn't finish starting, or didn't pass its checks at the start, several times in a row, so this "
                      "PC now runs 0.1.8. Updates can load 0.1.9 again. If this happens again, the help page on the Updates page of "
                      "TGOS Security says what to do.")
    assert "skip" not in n.body
    n = notice.update_notice_for(note("start_count_ended", left="", now=""))
    assert n.body.startswith("The version that ran before didn't finish starting, or didn't pass its checks at the start, several "
                             "times in a row, so this PC now runs the previous version. ") and "Updates can load that version again." in n.body


def test_nothing_is_said_for_a_normal_start_or_a_note_of_another_kind():
    for doc in (note("none"), note("something-new"), note("went_back") | {"format": "tgos-update-notice/2"},
                {"kind": "went_back"}, {}):
        assert notice.update_notice_for(doc) is None


@pytest.mark.parametrize("bad", [None, 3, ["0.1.9"], "", "0.1.9\n<b>", "x" * 65])
def test_a_version_that_is_no_short_line_of_text_is_not_shown(bad):
    n = notice.update_notice_for(note("went_back", left=bad, now=bad))
    assert n.body == ("The update that was loaded didn't pass its checks at the start, so this PC runs the previous version "
                      "again. Updates skip that version; you'll get the next version as usual. Until then this PC doesn't have the fixes in "
                      "that version.")
    n = notice.update_notice_for(note("not_started", left=bad, now=bad))
    assert n.body.startswith("This start runs the previous version instead of the update that was loaded. ")


class NoteReader(Reader):
    def __call__(self, path):
        assert path == notice.UPDATE_NOTE == sources.RUN_DIR / "update-notice.json"
        self.asked += 1
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


def test_it_waits_for_the_note_of_this_start_longer_than_for_the_status():
    slept = Slept()
    old, new = note("went_back", boot_id="an-earlier-start"), note("went_back")
    read = NoteReader([(None, "", ""), (old, "", ""), (new, "", "")])
    assert notice.wait_for_update_note(read, lambda: BOOT, slept.append) == new and slept == [notice.STEP, notice.STEP]
    slept.clear()
    assert notice.wait_for_update_note(NoteReader([(old, "", "")]), lambda: BOOT, slept.append) is None
    assert sum(slept) == notice.UPDATE_WAIT == 600 > notice.WAIT                   # greenboot's checks can take minutes
    assert notice.wait_for_update_note(NoteReader([(new, "", "")]), lambda: None, slept.append) is None
    close = note("went_back", boot_id=BOOT[:-1] + "0")                         # differs only in its last character (review F-6)
    assert BOOT[-1] != "0" and notice.wait_for_update_note(NoteReader([(close, "", "")]), lambda: BOOT, Slept().append) is None
    assert notice.wait_for_status(Reader([(status("not_met", ["SB-1"], boot_id=BOOT[:-1] + "0"), "", "")]), lambda: BOOT,
                                  Slept().append) is None
    read = NoteReader([(None, "", "/run/tgos/update-notice.json is writable by others")])
    slept.clear()
    assert notice.wait_for_update_note(read, lambda: BOOT, slept.append) is None and read.asked == 1 and slept == []


def test_a_note_that_root_did_not_write_alone_gives_no_notice(tmp_path, monkeypatch, capsys):
    run = tmp_path / "run-tgos"
    run.mkdir(mode=0o755)
    path = run / "update-notice.json"
    path.write_text(json.dumps(note("went_back")))
    os.chmod(path, 0o666)                                                              # anybody could have written it
    monkeypatch.setattr(notice, "UPDATE_NOTE", path)
    assert notice.wait_for_update_note(boot_id=lambda: BOOT, sleep=Slept().append) is None
    assert "no notice" in capsys.readouterr().err
    os.chmod(path, 0o644)
    owner = path.stat().st_uid
    if owner == 0:                                                                     # CI runs as root: the file is root's
        assert notice.wait_for_update_note(boot_id=lambda: BOOT, sleep=Slept().append) == note("went_back")


@pytest.mark.parametrize("kind", ["updated", "went_back", "went_back_unlisted", "count_ended", "count_ended_unlisted", "start_count_ended",
                                  "not_started"])
def test_a_click_on_an_update_notice_opens_the_updates_page(monkeypatch, kind):
    """Going back needed a terminal, so these notices had no button (D-110). The Updates page can do it (E-310, D-155)."""
    gio, glib = fakes([("ActionInvoked", (7, "default"))])
    ran = []
    monkeypatch.setattr(notice.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(notice.subprocess, "Popen", lambda argv, **kw: ran.append((argv, kw["start_new_session"])))
    n = notice.update_notice_for(note(kind))
    assert notice.show(n, (gio, glib))
    (_name, _path, _iface, method, args, *_), = glib.bus.calls
    app, _replaces, icon, title, _body, actions, _hints, _expire = args.value
    assert method == "Notify" and (app, icon, title) == ("TGOS", "org.tgos.Dashboard", n.title)
    assert actions == ["default", "Open the dashboard", "open", "Open the dashboard"] and glib.timeouts == [notice.SEEN, notice.SHOWN]
    assert ran == [(["/usr/bin/tgos-dashboard", "--page", "updates"], True)]
    assert dash_main.parse_args(ran[0][0][1:]).page == "updates"          # a page that the dashboard has


def test_a_click_on_the_status_notice_opens_the_overview(monkeypatch):
    gio, glib = fakes([("ActionInvoked", (7, "open"))])
    ran = []
    monkeypatch.setattr(notice.shutil, "which", lambda name: None)
    monkeypatch.setattr(notice.subprocess, "Popen", lambda argv, **kw: ran.append(argv))
    assert notice.show(notice.notice_for(status("not_met", ["SB-1"])), (gio, glib))
    assert ran == [["/usr/bin/tgos-dashboard", "--page", "overview"]] and dash_main.parse_args(ran[0][1:]).page == "overview"


def test_the_update_entry_runs_it_once_per_start_and_login(monkeypatch, tmp_path):
    shown, notes = [], [note("none"), None, note("went_back"), note("went_back"), note("not_started")]
    monkeypatch.setattr(notice, "wait_for_update_note", lambda: notes.pop(0))
    monkeypatch.setattr(sources, "local_boot_id", lambda: BOOT)
    monkeypatch.setattr(notice, "show", lambda n, on_sent, **_: shown.append(n.title) or on_sent() or True)
    env = {"XDG_RUNTIME_DIR": str(tmp_path)}
    assert notice.update_main(env) == 0 and notice.update_main(env) == 0 and shown == []     # nothing to say: no mark used up
    assert not (tmp_path / "tgos").exists()
    assert notice.update_main(env) == 0 and notice.update_main(env) == 0 and notice.update_main(env) == 0
    assert shown == ["TGOS went back to the previous version"]
    assert notice.mark_path(BOOT, env, "update-notice") == tmp_path / "tgos" / f"update-notice-{BOOT}"
    assert notice.mark_path(BOOT, env, "update-notice").exists() and not notice.mark_path(BOOT, env).exists()
    called = []
    monkeypatch.setattr(notice, "update_main", lambda: called.append(1) or 0)
    monkeypatch.setattr(notice, "main", lambda: pytest.fail("--update-notice ran the status notice"))
    assert dash_main.main(["--update-notice"]) == 0 and called == [1]


def update_login(monkeypatch, tmp_path, boot, kind, full=(), sleep=lambda s: None, **more):
    """A login of the start BOOT with this note; the titles that the desktop got."""
    monkeypatch.setattr(sources, "local_boot_id", lambda: boot)
    monkeypatch.setattr(notice, "wait_for_update_note", lambda: note(kind, boot_id=boot, **more))
    gi, _ = held(*full)
    monkeypatch.setattr(notice, "show", lambda n, real=REAL_SHOW, **k: real(n, gi, **k | {"sleep": sleep}))
    with contextlib.suppress(SystemExit):
        notice.update_main({"XDG_RUNTIME_DIR": str(tmp_path / "run")})
    return [c[4].value[3] for c in gi[1].bus.calls]


def off(_seconds):
    raise SystemExit                                                                 # the PC is switched off out of the full-screen program


@pytest.mark.parametrize("kind", ["went_back", "went_back_unlisted", "count_ended", "start_count_ended", "older_offered", "not_written", "updated"])
def test_what_a_full_screen_kept_away_until_the_switching_off_comes_at_the_next_start(monkeypatch, tmp_path, kind):
    """A PC in the living room that opens Steam's Big Picture at the login and is switched off from there never said that TGOS went back."""
    assert update_login(monkeypatch, tmp_path, "a" * 36, kind, [True], off) == []
    assert len(update_login(monkeypatch, tmp_path, "b" * 36, "none", left="")) == 1
    assert update_login(monkeypatch, tmp_path, "c" * 36, "none", left="") == []         # once


@pytest.mark.parametrize("kind", ["not_started", "change_not_started", "check_failed", "no_updates"])
def test_what_is_only_about_one_start_is_not_kept_for_the_next(monkeypatch, tmp_path, kind):
    """The first three speak of "this start", and the last comes again by itself."""
    assert update_login(monkeypatch, tmp_path, "a" * 36, kind, [True], off, weeks=3) == []
    assert update_login(monkeypatch, tmp_path, "b" * 36, "none", left="") == []


def test_a_kept_notice_gives_way_to_news_and_to_another_version(monkeypatch, tmp_path):
    waiting = tmp_path / "home/.local/state/tgos/update-notice.json"
    update_login(monkeypatch, tmp_path, "a" * 36, "went_back", [True], off)
    assert waiting.exists() and update_login(monkeypatch, tmp_path, "b" * 36, "updated", left="0.1.7", now="0.1.9") == ["TGOS was updated to 0.1.9"] and not waiting.exists()
    update_login(monkeypatch, tmp_path, "c" * 36, "went_back", [True], off)
    assert update_login(monkeypatch, tmp_path, "d" * 36, "none", left="", now="0.1.9") == [] and not waiting.exists()       # it runs another version now
    for damaged in ("{", "[]", "{}", '{"kind": "updated"}', '{"kind": ["updated"], "now": 1}'):
        waiting.write_text(damaged)
        assert update_login(monkeypatch, tmp_path, "e" * 36, "none", left="") == []


@pytest.mark.parametrize("kind", ["not_started", "change_not_started", "check_failed", "no_updates"])
def test_a_kept_notice_waits_until_what_is_about_one_start_only_was_told(monkeypatch, tmp_path, kind):
    """"The daily update hasn't worked for 3 weeks", once seen, deleted the news that TGOS had gone back."""
    update_login(monkeypatch, tmp_path, "a" * 36, "went_back", [True], off)
    assert len(update_login(monkeypatch, tmp_path, "b" * 36, kind, weeks=3)) == 1
    assert update_login(monkeypatch, tmp_path, "c" * 36, "none", left="") == ["TGOS went back to the previous version"]
    assert update_login(monkeypatch, tmp_path, "d" * 36, "none", left="") == []


def test_a_notice_of_an_earlier_start_does_not_speak_of_the_last_shutdown(monkeypatch, tmp_path):
    said, real = [], notice.update_notice_for
    monkeypatch.setattr(notice, "update_notice_for", lambda note: said.append(real(note)) or said[-1])
    update_login(monkeypatch, tmp_path, "a" * 36, "not_written", [True], off, why="the disk was full")
    update_login(monkeypatch, tmp_path, "b" * 36, "none", left="")
    assert [re.search(r"couldn't be saved at (.*?):", n.body)[1] for n in said if n] == ["the last shutdown", "an earlier shutdown"]


@pytest.mark.parametrize("signals,seen", [((), 0), ((("ActionInvoked", (7, "default")),), 1), ((("NotificationClosed", (7, 2)),), 1), ((("NotificationClosed", (7, 1)),), 0), ((("NotificationClosed", (7, 3)),), 0),
                                          ((("NotificationClosed", (8, 2)),), 0)])
def test_when_a_notice_counts_as_seen(monkeypatch, signals, seen):
    """After some seconds on the screen, or at once if somebody clicked or closed it. Not if the desktop ended a moment later."""
    said, gi = [], fakes(signals)
    later = []
    monkeypatch.setattr(gi[1], "timeout_add_seconds", lambda seconds, fn: later.append((seconds, fn)))
    assert REAL_SHOW(notice.LoginNotice("t", "b", on_screen=60), gi, on_open=lambda: None, on_sent=lambda: said.append("sent"), on_seen=lambda: said.append("seen"))
    assert said == ["sent", "seen"][:1 + seen]
    for seconds, fn in later:
        if seconds == notice.SEEN:
            fn()
    assert said == ["sent", "seen"]


def test_a_notice_that_went_only_into_the_list_was_not_seen(monkeypatch):
    said, gi = [], held(*[True] * (notice.HELD // notice.LOOK + 2))[0]
    assert REAL_SHOW(notice.LoginNotice("t", "b"), gi, on_sent=lambda: said.append("sent"), on_seen=lambda: said.append("seen"), sleep=lambda _: None) and said == [] and len(gi[1].bus.calls) == 1


@pytest.mark.parametrize("why,slept,counts", [("locked", 0, 60), ("away", 0, 60), ("full", 0, 0), ("locked", 3600, 3660)])
def test_the_time_in_which_nobody_could_see_the_desktop_is_counted(monkeypatch, why, slept, counts):
    """Behind a locked screen or another person's session, also while the PC sleeps. A program that fills the screen is no such time."""
    now, gi = [0.0], fakes()
    getattr(gi[1].bus, why).extend([True] * 30)
    monkeypatch.setattr(notice, "away", [0.0])

    def sleep(seconds):
        now[0] += seconds + (slept if now[0] == 10 else 0)
    assert REAL_SHOW(notice.LoginNotice("t", "b"), gi, sleep=sleep, clock=lambda: now[0]) and notice.away == [counts] and len(gi[1].bus.calls) == 1


def test_two_logins_at_the_same_time_show_it_once(monkeypatch, tmp_path):
    env = {"XDG_RUNTIME_DIR": str(tmp_path / "run")}
    mark = notice.mark_path("a" * 36, env, "update-notice")
    assert update_login(monkeypatch, tmp_path, "a" * 36, "went_back", [True, False], lambda s: notice.first_time(mark)) == []


@pytest.mark.parametrize("later, title", [("met", None), ("not_met", "This PC doesn't meet the anti-cheat requirements"), (None, "This PC's security check didn't finish")])
def test_a_check_that_finished_while_the_notice_waited_is_not_told_as_unfinished(monkeypatch, tmp_path, later, title):
    """No result within three minutes, a program fills the screen, and somebody presses "Check now" before it is closed."""
    now = [None]
    monkeypatch.setattr(sources, "local_boot_id", lambda: BOOT)
    monkeypatch.setattr(notice, "wait_for_status", lambda **_: now[0])
    gi, _ = held(*[True] * 20)

    def sleep(_seconds):
        now[0] = later and status(later, ["SB-1"] if later == "not_met" else [])
    monkeypatch.setattr(notice, "show", lambda n, real=notice.show, **k: real(n, gi, **k | {"sleep": sleep}))
    assert notice.main({"XDG_RUNTIME_DIR": str(tmp_path)}) == 0
    assert [c[4].value[3] for c in gi[1].bus.calls] == ([title] if title else [])


def test_the_status_notice_and_the_update_notice_have_their_own_marks(monkeypatch, tmp_path):
    shown = []
    monkeypatch.setattr(notice, "wait_for_status", lambda **_: status("not_met", ["SB-1"]))
    monkeypatch.setattr(notice, "wait_for_update_note", lambda: note("not_started"))
    monkeypatch.setattr(sources, "local_boot_id", lambda: BOOT)
    monkeypatch.setattr(notice, "show", lambda n, on_sent, **_: shown.append(n.title) or on_sent() or True)
    env = {"XDG_RUNTIME_DIR": str(tmp_path)}
    assert notice.main(env) == 0 and notice.update_main(env) == 0 and notice.main(env) == 0 and notice.update_main(env) == 0
    assert shown == ["This PC doesn't meet the anti-cheat requirements", "TGOS started the previous version"]


@pytest.mark.parametrize("kind", ["updated", "older_offered", "not_written", "went_back", "went_back_unlisted", "count_ended", "count_ended_unlisted", "start_count_ended", "older_did_not_start", "accounts"])
def test_news_that_nobody_saw_comes_at_the_next_start(kind, monkeypatch, tmp_path):
    """The login goes straight into a full-screen game, and the PC is switched off after it."""
    news, shown = [note(kind, accounts="kid", weeks=3), note("none")], []
    monkeypatch.setattr(notice, "wait_for_update_note", lambda: news[0])
    monkeypatch.setattr(sources, "local_boot_id", lambda: BOOT)
    monkeypatch.setattr(notice, "show", lambda n, on_sent, **_: False if len(news) > 1 else shown.append(n) or on_sent() or True)
    for start in "12":
        assert notice.update_main({"XDG_RUNTIME_DIR": str(tmp_path / start)}, lambda _s: None, tmp_path) == 0
        news = news[-1:]
    assert [n.title for n in shown] == [notice.update_notice_for(note(kind, accounts="kid", weeks=3)).title]
    assert notice.update_main({"XDG_RUNTIME_DIR": str(tmp_path / "3")}, lambda _s: None, tmp_path) == 0 and len(shown) == 1


def test_a_desktop_that_never_answers_gets_the_update_notice_at_the_next_login(monkeypatch, tmp_path):
    monkeypatch.setattr(notice, "wait_for_update_note", lambda: note("went_back"))
    monkeypatch.setattr(sources, "local_boot_id", lambda: BOOT)
    monkeypatch.setattr(notice, "show", lambda n, on_sent, **_: False)
    env, slept = {"XDG_RUNTIME_DIR": str(tmp_path)}, []
    assert notice.update_main(env, slept.append) == 0 and len(slept) == notice.TRIES - 1
    assert not notice.mark_path(BOOT, env, "update-notice").exists()


def test_the_update_autostart_entry_is_installed_and_starts_the_notice(tmp_path):
    env = dict(os.environ, TGOS_PYTHONPATH=str(REPO / "src"), TGOS_BIN="/usr/bin/tgos", PYTHON=sys.executable)
    out = subprocess.run(["bash", str(REPO / "packaging/dashboard/install.sh"), str(tmp_path)], capture_output=True, text=True,
                         env=env, timeout=60)
    assert out.returncode == 0, out.stderr
    path = tmp_path / "etc/xdg/autostart/org.tgos.UpdateNotice.desktop"
    assert path.stat().st_mode & 0o777 == 0o644
    cp = configparser.ConfigParser(interpolation=None)
    cp.optionxform = str
    cp.read(path)
    entry = cp["Desktop Entry"]
    assert entry["Exec"] == "tgos-dashboard --update-notice" and entry["Type"] == "Application"
    assert "Hidden" not in entry and "OnlyShowIn" not in entry and "NoDisplay" not in entry
