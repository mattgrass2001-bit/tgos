"""`tgos-dashboard --login-notice`: one notice at the login when this start does not meet the anti-cheat requirements (E-135, D-062).

A new player learns whether the PC meets the requirements only from the TGOS Security Dashboard, which nobody has told them
about. A PC with the IOMMU off in firmware, or Secure Boot off, is NOT MET, and the first sign is a game that does not start
(evidence/fixes/first-boot/README.md, row 7). So at the login (an XDG autostart entry, org.tgos.LoginNotice.desktop) this
reads the result that tgos-status.service wrote for this start, and shows one desktop notice if it is not met, with the
names of the failed checks; a click on it opens the dashboard.

It measures nothing and changes nothing. It shows a result only from /run/tgos/status.json written by root for this very
start (sources.read_root_json, and meta.boot_id must be this boot's); anything else gives no notice. Nothing is shown when the
verdict is met or met_on_virtual_tpm, or if the result does not come within WAIT seconds; a VM whose checks fail gets the
notice like a PC. One notice per start and login: a mark in $XDG_RUNTIME_DIR, which the system removes when the user's last
session ends, and which is taken back if the desktop's notification service never answered.

`tgos-dashboard --update-notice` (org.tgos.UpdateNotice.desktop; E-222, D-110) is the same for an update: greenboot says only in
/etc/motd.d, which a terminal shows and the desktop does not, that it took a new version back after failed start-up checks, or that
GRUB started the previous version instead of the loaded one. tgos-failed-updates notes at every healthy start which of the two
happened, or that neither did (/run/tgos/update-notice.json, root's only, with this start's boot id), and this shows one notice
with both versions. The first start of a newer TGOS version is told too (E-311, D-156), and an update that could not be written into the boot
menu at the last shutdown (KI-250). A click opens the dashboard's Updates page.

`tgos-dashboard --crash-notice` (tgos-crash-notice.service; E-520, D-251) says that the whole PC crashed. It reads the reports that root saved
(tgos-crash-report, /var/lib/tgos/problems) and shows the newest that this user has not been told about, also some days and starts later: the start
right after a crash may see no login at all. It stays on the screen until it is closed. A click opens the page Problems.

Seen only with stand-ins for the desktop's notification service and for greenboot (UNIT)."""
from __future__ import annotations

import contextlib
import datetime as dt
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from .. import problems
from . import sources
from .model import _by_id, _id_list, build_mode, check_rows
from .updates import UNTIL_THEN

WAIT = 180            # seconds: tgos-status.service runs after the boot splash; a login can come before it is done
STEP = 5
UPDATE_WAIT = 600     # seconds: greenboot's checks can take minutes, and its note comes only after them
SHOWN = 30 * 60       # how long a click on the notice can open the dashboard
TRIES = 7             # attempts to reach the desktop's notification service, STEP * 2 seconds apart
OPEN = ("default", "open")
APP = "TGOS"
ICON = "org.tgos.Dashboard"
UPDATE_NOTE = sources.RUN_DIR / "update-notice.json"      # tgos-failed-updates record, under greenboot after a healthy start
UPDATE_FORMAT = "tgos-update-notice/1"
STAYS = -1                        # LoginNotice.on_screen: until it is closed
CRASH = re.compile(r"system-crash-[0-9]{8}T[0-9]{6}Z")    # tgos-crash-report names its reports so
CRASH_DAYS = 7                    # an older crash is not news any more; the page Problems still lists it
CRASH_WAIT = 12 * 60 * 60         # how long a click on that notice can open the dashboard
CRASH_ANSWER = Path("/run/tgos-crash/allow")              # tgos-crash-report's answer for this start: does a crash restart this PC?
KERNEL_PANIC = Path("/proc/sys/kernel/panic")              # seconds until the kernel restarts the PC after a crash; 0 means never
EARLY_PANIC = Path("/run/tgos-panic-restart")               # what TGOS set there in the initramfs; deleted when the health check has passed
CHECK_WAIT = 120                                           # seconds; the check waits up to 60 s for the network
CRASHES_IN_A_ROW = re.compile(r"no: [0-9]+ starts in a row ended without a shutdown\n?")
TOLD_KEPT = 20                    # ids of reports in a user's crash-told
REPORTS_KEPT = 10                 # as many crashes tgos-crash-report keeps
FAULTS = {"too_hot": "This PC switched itself off because it got too hot", "machine_check": "This PC stopped because of a hardware error"}      # the titles of its reports


@dataclass
class LoginNotice:
    title: str
    body: str
    page: str = "overview"            # the dashboard's page that a click opens
    on_screen: int = 0                # seconds on the screen; 0: the desktop's own time; STAYS: until it is closed
    urgent: bool = False              # also over a program that fills the screen, where Plasma keeps every other notice back. Such a notice has no time of its own there


def notice_for(status: dict) -> LoginNotice | None:
    """What to say about this `tgos status --json` result, or None (met, virtual TPM, or not readable as a result)."""
    verdict = status.get("verdict")
    if not isinstance(verdict, dict) or verdict.get("state") != "not_met":
        return None                                        # met, met_on_virtual_tpm, or nothing to go by
    rows = check_rows(status.get("checks"), "local")
    by = _by_id(rows)
    names = []
    for key in ("failing", "unverified", "not_evaluated"):
        for cid in _id_list(verdict.get(key)) or []:      # a list of another shape names nothing; the notice still comes (KI-69)
            if cid not in names:
                names.append(cid)
    if build_mode(by).current == "general":
        return LoginNotice("TGOS: General (developer) mode",
                      "This start doesn't have the protections that games with Easy Anti-Cheat for Linux ask for. "
                      "Restart the PC: the next start is Protected Gaming Mode.")
    from ..whygame import OLD_LOADER_SHORT, OWN, SHORT, old_loader, words          # here: whygame reads the logs of games, which most logins do not need
    called = [OLD_LOADER_SHORT if old_loader(cid, by[cid].remediation if cid in by else "") else SHORT.get(cid, cid) for cid in names]
    what = f"Not met: {words(called[:4] + (['more'] if len(called) > 4 else []))}. " if called else ""
    if called and all(cid in OWN or name == OLD_LOADER_SHORT for cid, name in zip(names, called)):
        return LoginNotice("TGOS: this PC doesn't meet the security requirements",
                      f"{what}Only TGOS asks for this, so it may not matter to your games. The TGOS Security Dashboard says what to do.")
    return LoginNotice("TGOS: this PC doesn't meet the anti-cheat requirements",
                  f"{what}Games with Easy Anti-Cheat for Linux may not start. The TGOS Security Dashboard says what to do.")


def _version(value, most: int = 64) -> str:
    """A version from the note, as plain text: rpm-ostree's version of an image, shortened to TGOS's number by tgos-failed-updates."""
    return value if isinstance(value, str) and 0 < len(value) <= most and value.isprintable() else ""


def update_notice_for(note: dict) -> LoginNotice | None:
    """What to say about the note of tgos-failed-updates for this start, or None (nothing happened, or not a note of this format)."""
    if note.get("format") != UPDATE_FORMAT:
        return None
    left, now = _version(note.get("left")), _version(note.get("now"))
    kind = note.get("kind")
    lost = _version(note.get("lost"), 300)                  # packages and the like that went with what did not start (KI-416)
    missing = (f" {now or 'This version'} doesn't have what you changed with rpm-ostree since: {lost}. If you still need it, make the change again "
               "(sudo rpm-ostree install NAME for a package).") if lost else ""
    what, end = f"The update {left or 'that was loaded'}", f"so this PC runs {now or 'the previous version'} again.{missing}"
    if lost and not left:                                   # no update: the running version with that change
        what, end = f"The start with what you changed with rpm-ostree ({lost})", f"so this PC runs {now or 'this version'} without that change."
    went = f"{what} didn't pass its checks at the start, {end}"
    skip = f"Updates skip {left or 'that version'}; you'll get the next version as usual. {UNTIL_THEN.format(leave=left or 'that version')}"
    if kind == "updated":                                   # the first healthy start of a newer version (E-311)
        return LoginNotice(f"TGOS was updated{f' to {now}' if now else ''}",
                           f"This PC ran {left or 'an older version'} before. If something stopped working since then, open the Updates page "
                           "of the TGOS Security Dashboard. It says whether this PC can go back, and lets you do it.", page="updates")
    if kind == "older_offered":                             # the address named a version with a lower number (KI-350)
        return LoginNotice("TGOS didn't install an older version",
                           f"An update offered {left or 'an older version'}, but this PC runs {now or 'a newer one'}. TGOS skipped it: it doesn't install "
                           "older versions on its own, because they don't have the newer one's fixes. If the newer one was withdrawn, TGOS's releases page says "
                           "so. If an older version is still on this PC, you can go back to it on the Updates page of the TGOS Security Dashboard.", page="updates")
    if kind == "not_written":                               # ostree could not write it at the shutdown, a full /boot for example (KI-250)
        why = note.get("why")
        why = why if isinstance(why, str) and 0 < len(why) <= 300 and why.isprintable() else "the journal says why"
        return LoginNotice("TGOS couldn't install the last update",
                           f"This PC still runs {now or 'the version before'}, and the update that was loaded at the last shutdown didn't get into the boot "
                           f"menu: {why}. The daily update, if it's on, loads the next one; a change that you made yourself has to be made again. See section 7 "
                           "of TGOS's guide \"Installing, updating and recovering TGOS\".", page="updates")
    if kind == "went_back":                                 # the version left is on the list of versions that updates skip
        return LoginNotice("TGOS went back to the previous version",
                           f"{went} {skip}", page="updates")
    if kind == "went_back_unlisted":                        # greenboot went back, but nothing could be put on that list
        return LoginNotice("TGOS went back to the previous version", went, page="updates")
    ended = f"{what} didn't finish starting, several times in a row, {end}"
    if kind == "count_ended":                               # GRUB started the previous version when the count of starts ended (D-112)
        return LoginNotice("TGOS went back to the previous version",
                           f"{ended} {skip}", page="updates")
    if kind == "count_ended_unlisted":
        return LoginNotice("TGOS went back to the previous version", ended, page="updates")
    if kind == "start_count_ended":                         # the count of the running version's next starts ended (KI-151, D-135)
        return LoginNotice("TGOS started the previous version",
                           f"{f'Version {left}' if left else 'The version that ran before'} didn't finish starting, or didn't pass its "
                           f"checks at the start, several times in a row, so this PC now runs {now or 'the previous version'}.{missing} That happens, for example, when a start in Protected "
                           "Gaming Mode can't check or measure the system's files. Updates can load "
                           f"{left or 'that version'} again. If this happens again, see section 7 of TGOS's guide \"Installing, updating "
                           "and recovering TGOS\".", page="updates")
    if kind == "not_started":
        return LoginNotice("TGOS started the previous version",
                           f"This start runs {now or 'the previous version'} instead of the update {left or 'that was loaded'}.{missing} "
                           "Either the update couldn't start, or the previous version was chosen in the boot menu. The daily "
                           "update can load it again. If the screen said \"bad shim signature\" at the start, see section 7.2 of "
                           "TGOS's guide \"Installing, updating and recovering TGOS\". To keep the older of the two versions and "
                           "skip the newer one, open the Updates page of the TGOS Security Dashboard, or run: ujust tgos-updates back (both ask first)",
                           page="updates")
    return None


def _wait(path: Path, of_boot, read, boot_id, sleep, wait: float, step: float) -> dict | None:
    """The JSON object that root wrote at `path` for THIS start (`of_boot` names the start it was written in), or None if none comes
    within `wait` seconds or none can be trusted."""
    me = boot_id()
    if not me:
        return None
    waited = 0.0
    while True:
        data, _err, refused = read(path)
        if refused:
            print(f"tgos login notice: {refused}; no notice", file=sys.stderr)
            return None
        if isinstance(data, dict) and of_boot(data) == me:
            return data
        if waited >= wait:
            return None
        sleep(step)
        waited += step


def wait_for_status(read=sources.read_root_json, boot_id=sources.local_boot_id, sleep=time.sleep,
                    wait: float = WAIT, step: float = STEP) -> dict | None:
    """The result that root wrote for THIS start, or None if none comes within `wait` seconds (or none can be trusted)."""
    def of_boot(data):
        meta = data.get("meta")
        return meta.get("boot_id") if isinstance(meta, dict) else None
    return _wait(sources.STATUS_SNAPSHOT, of_boot, read, boot_id, sleep, wait, step)


def wait_for_update_note(read=sources.read_root_json, boot_id=sources.local_boot_id, sleep=time.sleep,
                         wait: float = UPDATE_WAIT, step: float = STEP) -> dict | None:
    """The note that tgos-failed-updates wrote for THIS start, or None if none comes within `wait` seconds (or none can be trusted)."""
    return _wait(UPDATE_NOTE, lambda data: data.get("boot_id"), read, boot_id, sleep, wait, step)


def mark_path(boot_id: str | None, env=os.environ, kind: str = "login-notice") -> Path | None:
    run = env.get("XDG_RUNTIME_DIR")
    if not run or not boot_id or not Path(run).is_absolute():
        return None
    return Path(run) / "tgos" / f"{kind}-{boot_id}"


def first_time(mark: Path | None) -> bool:
    """True once per mark: it is created here (O_EXCL), so two logins at once give one notice."""
    if mark is None:
        return True
    try:
        mark.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.close(os.open(mark, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600))
        return True
    except FileExistsError:
        return False
    except OSError:
        return True                                         # no mark possible: the notice matters more than a second one


def open_dashboard(page: str = "overview") -> None:
    exe = shutil.which("tgos-dashboard") or "/usr/bin/tgos-dashboard"
    subprocess.Popen([exe, "--page", page], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


def show(notice: LoginNotice, gi_modules=None, seconds: int = SHOWN, on_open=None, on_sent=None) -> bool:
    """Send the notice over the desktop's notification service (org.freedesktop.Notifications) and open the dashboard if it is
    clicked, or its button pressed, within `seconds`, on the notice's page. `on_sent()` is called as soon as the service has taken it. False if
    the notice could not be sent (no PyGObject, no service yet)."""
    on_open = on_open or (lambda: open_dashboard(notice.page))
    name, path = "org.freedesktop.Notifications", "/org/freedesktop/Notifications"
    try:
        if gi_modules is None:
            import gi
            gi.require_version("Gio", "2.0")
            from gi.repository import Gio, GLib
        else:
            Gio, GLib = gi_modules
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        loop, sent = GLib.MainLoop(), []

        def signal(_conn, _sender, _path, _iface, member, params, *_user):
            values = params.unpack()
            if not sent or not values or values[0] != sent[0]:
                return                                      # another program's notice
            if member == "ActionInvoked" and values[1] in OPEN:
                on_open()
            loop.quit()

        # Subscribed before the notice exists, so that no answer to it can come first. GDBus delivers only signals from the
        # current owner of the service's name.
        for member in ("ActionInvoked", "NotificationClosed"):
            bus.signal_subscribe(name, name, member, path, None, Gio.DBusSignalFlags.NONE, signal)
        caps = bus.call_sync(name, path, name, "GetCapabilities", None, GLib.VariantType("(as)"), Gio.DBusCallFlags.NONE,
                             10000, None).unpack()[0]
        body = GLib.markup_escape_text(notice.body, -1) if "body-markup" in caps else notice.body
        hints = {"desktop-entry": GLib.Variant("s", "org.tgos.Dashboard"), "urgency": GLib.Variant("y", 2 if notice.urgent else 1)}
        # "default" is a click on the notice itself (KDE Plasma shows no button for it); "open" is a button where the service
        # shows buttons. The last number: -1 is the service's own time on the screen, 0 is no end. After its time, Plasma keeps the notice in its history.
        actions = ["default", "Open the dashboard", "open", "Open the dashboard"]
        args = GLib.Variant("(susssasa{sv}i)", (APP, 0, ICON, notice.title, body, actions, hints,
                                                  0 if notice.on_screen == STAYS else notice.on_screen * 1000 or -1))
        sent.append(bus.call_sync(name, path, name, "Notify", args, GLib.VariantType("(u)"), Gio.DBusCallFlags.NONE, 10000,
                                  None).unpack()[0])
    except Exception as exc:  # noqa: BLE001 - no PyGObject or no notification service: nothing to show, nothing to break
        print(f"tgos login notice: couldn't show the notice ({exc})", file=sys.stderr)
        return False
    if on_sent:
        on_sent()
    if notice.urgent and notice.on_screen > 0:
        # Plasma 6.8.4 shows an urgent one until it is closed, whatever time was asked for (libnotificationmanager), and one that a program closes is gone from its history too. So the same
        # notice takes its place as an ordinary one: that is hidden behind a full screen, leaves the screen by itself, and stays in the history, where its button still works.
        def calm():
            hints["urgency"] = GLib.Variant("y", 1)
            with contextlib.suppress(Exception):
                bus.call_sync(name, path, name, "Notify", GLib.Variant("(susssasa{sv}i)", (APP, sent[0], ICON, notice.title, body, actions, hints, 1000)), None, Gio.DBusCallFlags.NONE, 10000, None)
            return False
        GLib.timeout_add_seconds(notice.on_screen, calm)
    GLib.timeout_add_seconds(seconds, lambda: (loop.quit(), False)[1])
    loop.run()
    return True


def main(env=os.environ, sleep=time.sleep) -> int:
    status = wait_for_status()
    if status is None:
        return 0
    notice = notice_for(status)
    if notice is None:
        return 0                                            # nothing to say, and no mark is used up
    return tell(notice, mark_path(sources.local_boot_id(), env), sleep)


def tell(notice: LoginNotice, mark: Path | None, sleep=time.sleep) -> int:
    if not first_time(mark):
        return 0
    # At an early login the desktop's notification service may not be there yet: try again for a while. If it never comes, the
    # mark goes, so that the next login of this start says it.
    for attempt in range(TRIES):
        if show(notice):
            return 0
        if attempt + 1 < TRIES:
            sleep(STEP * 2)
    if mark is not None:
        mark.unlink(missing_ok=True)
    return 0


def update_main(env=os.environ, sleep=time.sleep) -> int:
    """`tgos-dashboard --update-notice`: one notice per start and login if TGOS was updated, greenboot went back or GRUB started
    the previous version."""
    note = wait_for_update_note()
    notice = update_notice_for(note) if note is not None else None
    if notice is None:
        return 0                                            # nothing happened, or no note: no mark is used up
    return tell(notice, mark_path(sources.local_boot_id(), env, "update-notice"), sleep)


# --- the PC crashed ----------------------------------------------------------------------------------------------------------------------

def running_version(os_release: Path = Path("/etc/os-release")) -> str:
    try:
        m = re.search(r'^TGOS_VERSION="?([0-9][0-9A-Za-z.+-]{0,30})"?$', os_release.read_text("utf-8", "replace"), re.M)
    except OSError:
        return ""
    return m[1] if m else ""


def crashes(folder: Path = problems.SYSTEM_DIR, read=sources.read_root_json) -> list[dict]:
    """The facts that tgos-crash-report saved about crashes of this PC, newest first: {"id", "when", "notice", "panic", "reason", "version", "last_restart"}.
    Only from files that nobody but root can write, and only if the page Problems would show them too."""
    try:
        names = sorted((n[:-5] for n in os.listdir(folder) if n.endswith(".json") and CRASH.fullmatch(n[:-5])), reverse=True)
    except OSError:
        return []
    found = []
    for name in names[:problems.MAX_FILES]:
        data, _err, refused = read(folder / f"{name}.json")
        if refused:
            print(f"tgos crash notice: {refused}; not used", file=sys.stderr)
        try:
            when = problems.seconds(problems.parse(data, name).time)
        except ValueError:
            continue
        crash = data.get("crash")
        if isinstance(crash, dict):
            found.append({"id": name, "when": when, "version": _version(crash.get("version")), "reason": str(crash.get("reason")),
                          **{k: crash.get(k) is True for k in ("notice", "panic", "last_restart")}})
    return sorted(found, key=lambda c: c["when"], reverse=True)


def on_the_clock(when: float, day_only: bool = False) -> str:
    t = dt.datetime.fromtimestamp(when)
    return f"{MONTHS[t.month - 1]} {t.day}" + ("" if day_only else f" at {t:%H:%M}")


MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


def stays_stopped(answer: Path = CRASH_ANSWER, setting: Path = KERNEL_PANIC, early: Path = EARLY_PANIC, sleep=time.sleep) -> bool:
    """Would a crash in this start stop the PC, because the starts before it ended one after the other without a shutdown? Not where this system's own
    setting restarts it. A login can come before the health check has passed: only when that is over, and `early` with it, is the setting known. Where the check
    fails, `early` stays and a crash restarts the PC."""
    try:
        if not CRASHES_IN_A_ROW.fullmatch(answer.read_text("ascii", "replace")):
            return False
        for _ in range(CHECK_WAIT):
            if not early.exists():
                break
            sleep(1)
        return setting.read_text("ascii", "replace").strip() == "0"
    except OSError:
        return False


def crash_notice_for(found: list[dict], version: str, now: float, told: frozenset = frozenset(), stopped: bool = False) -> tuple[LoginNotice, str] | None:
    """What to say about the crashes that are not in `told`, and the id of the report that it is about, or None. A fault of the hardware goes before a later crash: an unstable PC crashes in
    many ways, and only one of them says so. `version`: the TGOS that runs now. `stopped`: another crash in this start would stop the PC (stays_stopped)."""
    news = [c for c in found if c["notice"] and c["id"] not in told and now - c["when"] <= CRASH_DAYS * 86400]        # one with a time ahead of now is news too: the clock was wrong
    if not news:
        return None
    last = news[0]
    c = next((c for c in news if c["reason"] in FAULTS), last)
    of_version = [x for x in found if x["notice"] and x["panic"] and version and x["version"] == version and x["when"] <= last["when"]]
    at, times, often = on_the_clock(c["when"]), len(of_version), ""
    if last["panic"] and last["version"] == version and times > 1:
        first = on_the_clock(of_version[-1]["when"], day_only=True)
        one_day = first == on_the_clock(last["when"], day_only=True)
        often = f"{'crashed' if one_day else 'has crashed'} {'at least ' if times >= REPORTS_KEPT else ''}{times} times {'on' if one_day else 'since'} {first}"
    see = "Click to see what to do."
    if c["reason"] == "too_hot":                            # the PC noted that it happened, and not when
        title, say = FAULTS["too_hot"], ["Anything you hadn't saved is gone. Check that all fans turn, that no dust blocks the air and that the PC has room around it."]
    elif c["reason"] == "machine_check":
        title, when = FAULTS["machine_check"], f"It was on {at}." if c["panic"] else ""
        say = [f"It {often}, and the hardware reported an error." if often else when, "That's usually an overclock, a memory profile (XMP or EXPO), heat, the power supply or a failing part."]
    elif often:
        title, say = f"This PC {often}", [f"The last time was {'at ' + at.partition(' at ')[2] if one_day else 'on ' + at}."]
        if all(x["reason"] == "out_of_memory" for x in of_version):
            say.append("Each time there was no memory left. Close big programs before you play, web browsers with many tabs first.")
        else:
            say.append(f"If it began with the update to TGOS {version}, the Updates page says whether this PC can go back. If not, check for heat and overclocking.")
    else:
        see = "Click to see the report."
        title, say = "This PC stopped without being shut down", [f"The system hit an internal error on {at}, and after that the PC stopped. That error can be why."]
        if last["panic"]:
            title, say = "This PC crashed and had to restart", [f"The system hit an error on {at} and stopped. Anything you hadn't saved is gone."]
            if version and last["version"] not in ("", version):
                say.append(f"TGOS {last['version']} was running then, and this PC runs {version} now.")
            if not stopped:
                say.append("If it was just this once, you don't need to do anything.")
    if stopped and c["reason"] not in FAULTS:               # after a hardware error the kernel restarts the PC in any case
        say.append("If it crashes again, it won't restart by itself: hold the power button to turn it off. One normal restart sets that back.")
    return LoginNotice(title, " ".join(x for x in (*say, see) if x), page="problems", on_screen=STAYS), c["id"]


def told_path(home: Path, env=os.environ) -> Path:
    return problems.user_dir(home, env).parent / "crash-told"


def told_about(path: Path) -> list[str]:
    try:
        return [x for x in path.read_text("ascii", "replace").split() if CRASH.fullmatch(x)]
    except OSError:
        return []


def open_problems() -> None:
    """The dashboard as a unit of its own: this program is one too, and systemd ends whatever it started as soon as it ends."""
    from ..whygame import open_page
    open_page()


def crash_main(home: Path | None = None, env=os.environ, sleep=time.sleep, now=time.time, found=crashes, version=running_version, show=show, stopped=stays_stopped) -> int:
    """`tgos-dashboard --crash-notice`: one notice per crash and user."""
    path = told_path(home or Path.home(), env)
    told, reports = told_about(path), found()
    say = crash_notice_for(reports, version(), now(), frozenset(told))
    if say is None:
        return 0
    if stopped():                                           # asked only now: it can take as long as the health check
        say = crash_notice_for(reports, version(), now(), frozenset(told), True) or say
    notice, _report = say

    def note() -> None:                                     # as soon as it is on the screen: a session that ends without a click has seen it
        # All reports of now, not only this one: the notice is about the newest, and an older one is not news after it, whatever the clock said then.
        ids = [*told, *(c["id"] for c in reversed(reports) if c["id"] not in told)]
        try:
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            path.write_text("\n".join(ids[-TOLD_KEPT:]) + "\n", "ascii")
        except OSError as exc:
            print(f"tgos crash notice: not noted, so the next login says it again ({exc})", file=sys.stderr)

    for attempt in range(TRIES):
        if show(notice, seconds=CRASH_WAIT, on_sent=note, on_open=open_problems):
            return 0
        if attempt + 1 < TRIES:
            sleep(STEP * 2)
    return 0
