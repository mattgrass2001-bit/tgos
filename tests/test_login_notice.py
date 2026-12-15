"""`tgos-dashboard --login-notice` (src/tgos/dashboard/notice.py; E-135, D-062): one notice at the login when this start does not
meet the anti-cheat requirements, and nothing otherwise.

The desktop's notification service and PyGObject are not in the test container: `show` is driven with stand-ins for Gio and GLib
that record what it sends and deliver the signals that the service would send."""
from __future__ import annotations

import builtins
import configparser
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tgos.dashboard import __main__ as dash_main
from tgos.dashboard import notice, sources

REPO = Path(__file__).resolve().parents[1]
FIX = Path(__file__).parent / "fixtures"
BOOT = "6d1a7c58-0b7e-4f5e-9a35-2f1c0e8b9d41"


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
    for broken in ({}, {"verdict": "not_met"}, {"verdict": {"state": None}}, {"verdict": {"state": "unknown"}}):
        assert notice.notice_for(broken) is None


def test_a_pc_whose_firmware_is_not_set_up_is_told_what_failed():
    n = notice.notice_for(status("not_met", ["SB-1", "IO-1"]))
    assert n.title == "TGOS: this PC does not meet the anti-cheat requirements"
    assert n.body.startswith("Not met: SB-1 (UEFI Secure Boot enabled), IO-1 (IOMMU enabled and strict (DMA protection)). ")
    assert "Easy Anti-Cheat" in n.body and "TGOS Security Dashboard" in n.body


def test_an_unverified_check_counts_and_a_long_list_is_cut():
    n = notice.notice_for(status("not_met", [], ["SB-1"]))
    assert "SB-1 (UEFI Secure Boot enabled)" in n.body
    many = status("not_met", ["SB-1", "IO-1", "K-3", "K-4", "K-5", "MB-2"])
    n = notice.notice_for(many)
    assert "K-4" in n.body and "K-5" not in n.body and "and 2 more" in n.body      # ids without a check row are named bare
    assert notice.notice_for({"verdict": {"state": "not_met"}, "checks": "garbage"}).body.startswith("Games with")


def test_general_mode_is_told_that_a_restart_brings_protected_gaming_mode_back():
    n = notice.notice_for(status("not_met", ["IO-1"], mode="general"))
    assert n.title == "TGOS: General (developer) mode" and "Restart the PC" in n.body
    unmarked = json.loads((FIX / "status-fc45-generic-general.json").read_text())     # a Fedora without TGOS's marker
    assert notice.notice_for(unmarked).body.startswith("Not met: K-3 (")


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

    def call_sync(self, name, path, iface, method, *args):
        if self.fail:
            raise self.fail
        if method == "GetCapabilities":
            assert args[0] is None and args[1] == "(as)"
            return FakeVariant("(as)", (self.caps,))
        assert not self.subscribed or set(self.subscribed) == {"ActionInvoked", "NotificationClosed"}
        self.calls.append((name, path, iface, method, *args))
        return FakeVariant("(u)", (self.nid,))

    def signal_subscribe(self, sender, iface, member, path, arg0, flags, cb):
        assert (sender, iface, path) == ("org.freedesktop.Notifications",) * 2 + ("/org/freedesktop/Notifications",)
        self.subscribed.setdefault(member, []).append(cb)


def fakes(signals=(), nid=7, fail=None, caps=("actions", "body", "body-markup", "persistence")):
    class Gio:
        class BusType:
            SESSION = "session"

        class DBusCallFlags:
            NONE = 0

        class DBusSignalFlags:
            NONE = 0

        @staticmethod
        def bus_get_sync(kind, cancellable):
            assert kind == "session"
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
    assert (app, replaces, icon, title, expire) == ("TGOS", 0, "org.tgos.Dashboard", "TGOS: title", -1)
    assert actions == ["default", "Open the dashboard", "open", "Open the dashboard"]   # a click, and a button where shown
    assert body == "Not met: &lt;SB-1&gt; &amp; more"                                 # this service reads markup
    assert hints["desktop-entry"].value == "org.tgos.Dashboard" and hints["urgency"].value == 1
    assert opened == [1] and glib.timeouts == [60]
    gio, glib = fakes([("ActionInvoked", (7, "open"))], caps=("actions", "body"))
    assert notice.show(n, (gio, glib), on_open=lambda: opened.append(2)) and opened == [1, 2]
    assert glib.bus.calls[0][4].value[4] == "Not met: <SB-1> & more"                  # a service without markup gets plain text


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
    assert opened == [] and "could not show the notice" in capsys.readouterr().err
    real_import = builtins.__import__

    def no_gi(name, *a, **k):
        if name == "gi" or name.startswith("gi."):
            raise ImportError("No module named 'gi'")
        return real_import(name, *a, **k)
    monkeypatch.setattr(builtins, "__import__", no_gi)
    assert notice.show(notice.LoginNotice("t", "b")) is False                         # no PyGObject: no traceback either
    monkeypatch.undo()
    assert "could not show the notice" in capsys.readouterr().err


def test_the_login_entry_runs_it_once(monkeypatch, tmp_path):
    shown, results = [], [status("met"), status("not_met", ["SB-1"]), status("not_met", ["SB-1"])]
    monkeypatch.setattr(notice, "wait_for_status", lambda: results.pop(0))
    monkeypatch.setattr(sources, "local_boot_id", lambda: BOOT)
    monkeypatch.setattr(notice, "show", lambda n: shown.append(n.title) or True)
    env = {"XDG_RUNTIME_DIR": str(tmp_path)}
    assert notice.main(env) == 0 and shown == []                                      # met: nothing, and the mark is not used up
    assert notice.main(env) == 0 and notice.main(env) == 0 and len(shown) == 1
    called = []
    monkeypatch.setattr(notice, "main", lambda: called.append(1) or 0)
    assert dash_main.main(["--login-notice"]) == 0 and called == [1]


def test_a_desktop_that_is_not_ready_yet_is_asked_again_and_a_lost_notice_comes_at_the_next_login(monkeypatch, tmp_path):
    monkeypatch.setattr(notice, "wait_for_status", lambda: status("not_met", ["SB-1"]))
    monkeypatch.setattr(sources, "local_boot_id", lambda: BOOT)
    answers, slept = [False, False, True], []
    monkeypatch.setattr(notice, "show", lambda n: answers.pop(0))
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
    assert "Hidden" not in entry and "OnlyShowIn" not in entry and "NoDisplay" not in entry   # the desktop's autostart settings list it
