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
    assert n.title == "TGOS: this PC doesn't meet the anti-cheat requirements"
    assert n.body.startswith("Not met: Secure Boot and the memory protection (IOMMU). ")
    assert "Easy Anti-Cheat" in n.body and "TGOS Security Dashboard" in n.body


def test_an_unverified_check_counts_and_a_long_list_is_cut():
    n = notice.notice_for(status("not_met", [], ["SB-1"]))
    assert n.body.startswith("Not met: Secure Boot. ")
    many = status("not_met", ["SB-1", "IO-1", "K-3", "X-9", "K-5", "MB-2"])
    n = notice.notice_for(many)
    assert n.body.startswith("Not met: Secure Boot, the memory protection (IOMMU), the system lock, X-9 and more. ")      # an id without words is named as it is
    assert "more" not in notice.notice_for(status("not_met", ["SB-1", "IO-1", "K-3", "K-4"])).body
    assert notice.notice_for(status("not_met", ["MB-2", "K-6"])).body.startswith("Not met: a complete record of the start and the start options. ")      # what is missing, not what is there
    assert notice.notice_for({"verdict": {"state": "not_met"}, "checks": "garbage"}).body.startswith("Games with")


def test_what_only_tgos_asks_for_is_not_told_as_a_demand_of_the_anti_cheats():
    """K-6, PM-2 and K-10 are TGOS's own, and so is K-1 when nothing but an old GRUB fails it (D-332). The notice named that "the signature of the system"."""
    from tgos.policy.checks import REMEDIATION
    old, unsigned = (status("not_met", ["K-1"]) for _ in range(2))
    old["checks"].append(check("K-1", "fail", remediation=f"Install it. {REMEDIATION['old_grub']}"))
    unsigned["checks"].append(check("K-1", "fail", remediation="Start the distribution's kernel."))
    for st, what in ((old, "the version of the boot program"), (status("not_met", ["K-6"], ["K-10"]), "the start options and the start files"),
                     (status("not_met", ["PM-2"]), "a part of Protected Gaming Mode")):             # the PC is in that mode when this is said
        n = notice.notice_for(st)
        assert n.title == "TGOS: this PC doesn't meet the security requirements"
        assert n.body == f"Not met: {what}. Only TGOS asks for this, so it may not matter to your games. The TGOS Security Dashboard says what to do."
    for st, what in ((unsigned, "the signature of the system"), (status("not_met", ["SB-1", "K-6"]), "Secure Boot and the start options")):
        n = notice.notice_for(st)
        assert "anti-cheat requirements" in n.title and n.body.startswith(f"Not met: {what}. Games with Easy Anti-Cheat for Linux may not start.")


def test_general_mode_is_told_that_a_restart_brings_protected_gaming_mode_back():
    n = notice.notice_for(status("not_met", ["IO-1"], mode="general"))
    assert n.title == "TGOS: General (developer) mode" and "Restart the PC" in n.body
    unmarked = json.loads((FIX / "status-fc45-generic-general.json").read_text())     # a Fedora without TGOS's marker
    assert notice.notice_for(unmarked).body.startswith("Not met: the system lock, ")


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


@pytest.mark.parametrize("on_screen, sent", [(0, -1), (20, 20000), (notice.STAYS, 0)])
def test_how_long_a_notice_stays_and_that_its_sender_knows_it_arrived(on_screen, sent):
    """The service's own time, some seconds, or until somebody closes it (0, as the specification has it)."""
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


# --- the update notice (E-222, D-110) -------------------------------------------------------------------------------------
# tgos-failed-updates writes /run/tgos/update-notice.json at every healthy start under greenboot (tests/test_failed_updates.py,
# section "the note for the desktop"); `tgos-dashboard --update-notice` shows it once per start and login.

def note(kind, left="0.1.9", now="0.1.8", boot_id=BOOT):
    return {"format": "tgos-update-notice/1", "boot_id": boot_id, "kind": kind, "left": left, "now": now}


def test_an_update_that_greenboot_took_back_is_told_with_both_versions():
    n = notice.update_notice_for(note("went_back"))
    assert n.title == "TGOS went back to the previous version" and n.page == "updates"
    assert n.body == ("The update 0.1.9 didn't pass its checks at the start, so this PC runs 0.1.8 again. Updates skip 0.1.9; "
                      "you'll get the next version as usual. Until then this PC doesn't have the fixes in 0.1.9, and a game that asks for a "
                      "newer version may turn this PC away.")


def test_an_update_that_grub_did_not_start_is_told_with_both_causes():
    n = notice.update_notice_for(note("not_started"))
    assert n.title == "TGOS started the previous version" and n.page == "updates"
    assert n.body.startswith("This start runs 0.1.8 instead of the update 0.1.9. Either the update couldn't start, or the "
                             "previous version was chosen in the boot menu. The daily update can load it again.")
    assert '"bad shim signature"' in n.body and "section 7.2" in n.body
    assert n.body.endswith("To keep the older of the two versions and skip the newer one, open the Updates page of the TGOS Security Dashboard, "
                           "or run: ujust tgos-updates back (both ask first)")   # back keeps the older one, whichever runs (review F-5)
    assert "next restart" not in n.body                                  # greenboot made this version the next start (review F-3)


def test_an_update_is_told_with_the_version_before_and_the_way_back():
    """The first start of a newer version (E-311, D-156): what changed under the player, and where to go back if a game stopped working."""
    n = notice.update_notice_for(note("updated", left="0.1.9", now="0.1.10"))
    assert n.title == "TGOS was updated to 0.1.10" and n.page == "updates"
    assert n.body == ("This PC ran 0.1.9 before. If something stopped working since then, open the Updates page of the TGOS Security "
                      "Dashboard. It says whether this PC can go back, and lets you do it.")      # no promise: some PCs cannot (review UP-3)
    n = notice.update_notice_for(note("updated", left="", now=""))
    assert n.title == "TGOS was updated" and n.body.startswith("This PC ran an older version before. ")


def test_a_way_back_that_is_not_on_the_list_is_told_without_saying_that_updates_skip_it():
    """greenboot went back, but tgos-failed-updates could not put the version on its list (review F-1, F-2)."""
    n = notice.update_notice_for(note("went_back_unlisted"))
    assert n.title == "TGOS went back to the previous version" and n.page == "updates"
    assert n.body == "The update 0.1.9 didn't pass its checks at the start, so this PC runs 0.1.8 again."
    n = notice.update_notice_for(note("went_back_unlisted", left=""))
    assert n.body == "The update that was loaded didn't pass its checks at the start, so this PC runs 0.1.8 again."


def test_an_update_that_did_not_finish_starting_is_told_as_such():
    """GRUB started the previous version because the count of starts ended (KI-10, D-112, E-224): the update never passed a check."""
    n = notice.update_notice_for(note("count_ended"))
    assert n.title == "TGOS went back to the previous version" and n.page == "updates"
    assert n.body == ("The update 0.1.9 didn't finish starting, several times in a row, so this PC runs 0.1.8 again. Updates skip "
                      "0.1.9; you'll get the next version as usual. Until then this PC doesn't have the fixes in 0.1.9, and a game that "
                      "asks for a newer version may turn this PC away.")
    n = notice.update_notice_for(note("count_ended_unlisted"))
    assert n.body == "The update 0.1.9 didn't finish starting, several times in a row, so this PC runs 0.1.8 again."
    n = notice.update_notice_for(note("count_ended", left="", now=""))
    assert n.body == ("The update that was loaded didn't finish starting, several times in a row, so this PC runs the previous version "
                      "again. Updates skip that version; you'll get the next version as usual. Until then this PC doesn't have the fixes in "
                      "that version, and a game that asks for a newer version may turn this PC away.")


def test_a_version_whose_next_starts_stopped_is_told_as_such_and_not_as_skipped():
    """GRUB started the previous version because the count of the running version's next starts ended (KI-151, D-135, E-273): the version
    is not on the list, so the notice must not say that updates skip it, and it names Protected Gaming Mode's stop as one cause only."""
    n = notice.update_notice_for(note("start_count_ended"))
    assert n.title == "TGOS started the previous version" and n.page == "updates"
    assert n.body == ("Version 0.1.9 didn't finish starting, or didn't pass its checks at the start, several times in a row, so this "
                      "PC now runs 0.1.8. That happens, for example, when a start in Protected Gaming Mode can't check or measure the "
                      "system's files. Updates can load 0.1.9 again. If this happens again, see section 7 of TGOS's guide \"Installing, "
                      "updating and recovering TGOS\".")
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
                      "that version, and a game that asks for a newer version may turn this PC away.")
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
    assert actions == ["default", "Open the dashboard", "open", "Open the dashboard"] and glib.timeouts == [notice.SHOWN]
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
    monkeypatch.setattr(notice, "show", lambda n: shown.append(n.title) or True)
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


def test_the_status_notice_and_the_update_notice_have_their_own_marks(monkeypatch, tmp_path):
    shown = []
    monkeypatch.setattr(notice, "wait_for_status", lambda: status("not_met", ["SB-1"]))
    monkeypatch.setattr(notice, "wait_for_update_note", lambda: note("not_started"))
    monkeypatch.setattr(sources, "local_boot_id", lambda: BOOT)
    monkeypatch.setattr(notice, "show", lambda n: shown.append(n.title) or True)
    env = {"XDG_RUNTIME_DIR": str(tmp_path)}
    assert notice.main(env) == 0 and notice.update_main(env) == 0 and notice.main(env) == 0 and notice.update_main(env) == 0
    assert shown == ["TGOS: this PC doesn't meet the anti-cheat requirements", "TGOS started the previous version"]


def test_a_desktop_that_never_answers_gets_the_update_notice_at_the_next_login(monkeypatch, tmp_path):
    monkeypatch.setattr(notice, "wait_for_update_note", lambda: note("went_back"))
    monkeypatch.setattr(sources, "local_boot_id", lambda: BOOT)
    monkeypatch.setattr(notice, "show", lambda n: False)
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
