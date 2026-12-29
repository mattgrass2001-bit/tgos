"""`tgos-dashboard --login-notice`: one notice at the login when this start does not meet the anti-cheat requirements, or could not be checked (E-135, D-062).

A new player learns whether the PC meets the requirements only from TGOS Security, which nobody has told them
about. A PC with the IOMMU off in firmware, or Secure Boot off, is NOT MET, and the first sign is a game that does not start
(evidence/fixes/first-boot/README.md, row 7). So at the login (an XDG autostart entry, org.tgos.LoginNotice.desktop) this
reads the result that tgos-status.service wrote for this start, and shows one desktop notice if it is not met, with the
names of the failed checks; a click on it opens the dashboard.

It measures nothing and changes nothing. It shows a result only from /run/tgos/status.json written by root for this very
start (sources.read_root_json, and meta.boot_id must be this boot's). If none comes within WAIT seconds, or it holds no verdict, the
notice says that the check did not finish (E-760): silence would look like "all is well". Nothing is shown when the verdict is met or
met_on_virtual_tpm; a VM whose checks fail gets the notice like a PC. One notice per start and login: a mark in $XDG_RUNTIME_DIR, which
the system removes when the user's last session ends, made when the notice is on the screen.

`tgos-dashboard --update-notice` (org.tgos.UpdateNotice.desktop; E-222, D-110) is the same for an update: greenboot says only in
/etc/motd.d, which a terminal shows and the desktop does not, that it took a new version back after failed start-up checks, or that
GRUB started the previous version instead of the loaded one. tgos-failed-updates notes at every healthy start which of the two
happened, or that neither did (/run/tgos/update-notice.json, root's only, with this start's boot id), and this shows one notice
with both versions. The first start of a newer TGOS version is told too (E-311, D-156), and an update that could not be written into the boot
menu at the last shutdown (KI-250). A click opens the dashboard's Updates page.

`tgos-dashboard --crash-notice` (tgos-crash-notice.service; E-520, D-251) says that the whole PC crashed. It reads the reports that root saved
(tgos-crash-report, /var/lib/tgos/problems) and shows the newest that this user has not been told about, also some days and starts later: the start
right after a crash may see no login at all. It stays on the screen until it is closed. A click opens the page Problems.

While a program fills the screen, or "Do Not Disturb" is on, the desktop hides an ordinary notice and never shows it later. So `show` waits until that
is over, and only what was really on the screen counts as told (E-760, D-386). It also waits while a program fills the screen with the notices and the
person works on another one (tgos.dashboard.covered)."""
from __future__ import annotations

import contextlib
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .. import problems
from ..policy.checks import REMEDIATION
from . import covered, sources
from .model import _by_id, _id_list, build_mode, check_rows
from .updates import UNTIL_THEN

WAIT = 180            # seconds: tgos-status.service runs after the boot splash; a login can come before it is done
STEP = 5
UPDATE_WAIT = 600     # seconds: greenboot's checks can take minutes, and its note comes only after them
SHOWN = 30 * 60       # how long a click on the notice can open the dashboard
HELD = 6 * 60 * 60    # how long a notice waits for a program that fills the screen; tgos-game-check@.service has the time for it
LOOK = 2              # seconds between two looks at that
ANEW = 5               # seconds that a desktop which has just come back needs until it shows a notice
LATE = 10 * 60        # after so long nobody knows any more what "crashed" is about
SEEN = 10             # seconds on the screen after which a notice counts as seen: at the end of a session the full screen goes first, and the desktop a moment later
AWAY = "away"         # why a notice waits: the screen is locked, or another person's session is in front
away = [0.0]          # seconds that this program's notice has waited for that
TRIES = 7             # attempts to reach the desktop's notification service, STEP * 2 seconds apart
OPEN = ("default", "open")
CLOSED = 2                        # NotificationClosed: by the person. 1: its time was over, 3: a program took it back
APP = "TGOS"
ICON = "org.tgos.Dashboard"
WARNINGS = "org.tgos.Warnings"    # the name of the notices about lost data and danger in the desktop's settings: switching off the pop-ups of the dashboard doesn't switch them off (tgos-show-notice uses it too)
UPDATE_NOTE = sources.RUN_DIR / "update-notice.json"      # tgos-failed-updates record, under greenboot after a healthy start
UPDATE_FORMAT = "tgos-update-notice/1"
STAYS = -1                        # LoginNotice.on_screen: until it is closed
BODY = 345                        # characters of a body that the image's desktop shows, whatever the letters: eight lines (E-760)
CRASH = re.compile(r"system-crash-[0-9]{8}T[0-9]{6}Z")    # tgos-crash-report names its reports so
CRASH_DAYS = 7                    # an older crash is not news anymore; the page Problems still lists it
DISK_DAYS = 30                    # ... but a disk that stopped saving files is still the disk that everybody uses. Not for an account that is made months later
CRASH_WAIT = 12 * 60 * 60         # how long a click on that notice can open the dashboard
CRASH_ANSWER = Path("/run/tgos-crash/allow")              # tgos-crash-report's answer for this start: does a crash restart this PC?
KERNEL_PANIC = Path("/proc/sys/kernel/panic")              # seconds until the kernel restarts the PC after a crash; 0 means never
EARLY_PANIC = Path("/run/tgos-panic-restart")               # what TGOS set there in the initramfs; deleted when the health check has passed
CHECK_WAIT = 120                                           # seconds; the check waits up to 60 s for the network
CRASHES_IN_A_ROW = re.compile(r"no: [0-9]+ starts in a row ended without a shutdown\n?")
TOLD_KEPT = 100                   # ids of reports in a user's crash-told: many more than tgos-crash-report keeps, or an old crash would be told again
REPORTS_KEPT = 10                 # as many crashes tgos-crash-report keeps
DISK = "disk"                      # the reason in its report of a start in which the disk stopped saving files
FAULTS = {"too_hot": "This PC switched itself off because it got too hot", "machine_check": "This PC stopped because of a hardware error"}      # the titles of its reports
RESTARTED = {"watchdog": "This PC froze and restarted itself", "unread": "This PC stopped without being shut down"}      # nobody's hand was in it, and the PC knows it (E-760, D-389)


@dataclass
class LoginNotice:
    title: str
    body: str
    page: str = "overview"            # the dashboard's page that a click opens
    on_screen: int = 60               # seconds on the screen (the desktop's own 5 are too short to read it), or STAYS
    late: Callable[[], str] | None = None      # what it says in place of `body` if it had to wait for more than LATE seconds: then it names the time
    urgent: bool = False              # also over a program that fills the screen, where Plasma keeps every other notice back. Such a notice has no time of its own there
    warning: bool = False             # tells of lost data or a danger, so it's under WARNINGS in the desktop's settings. An urgent one always is


NO_RESULT = LoginNotice("This PC's security check didn't finish",
                        "Open TGOS Security and press \"Check now\". If that doesn't work either, restart the PC.")


GENERAL = LoginNotice("This PC is in General (developer) mode",
                      "Games that check your PC's security may refuse to start in it. To play them, restart the PC: that takes you back to Protected Gaming Mode.")
# Starts of this version ended early, as far as the PC can tell, and since then none in Protected Gaming Mode has passed (tgos-failed-updates, only_general): a restart may stop again.
ONLY_GENERAL = LoginNotice("This PC is in General (developer) mode",
                           "Games that check your PC's security may refuse to start in it. To play them, restart the PC. If Protected Gaming Mode doesn't start, open the Updates page of the TGOS "
                           "Security Dashboard: it says whether this PC can go back to the version before.", page="updates")


def notice_for(status: dict) -> LoginNotice | None:
    """What to say about this `tgos status --json` result, or None (met, or met on a virtual TPM)."""
    verdict = status.get("verdict")
    state = verdict.get("state") if isinstance(verdict, dict) else None
    if state in ("met", "met_on_virtual_tpm"):
        return None
    if state != "not_met":                                 # the check stopped with an error (helper.build_snapshot)
        return NO_RESULT
    rows = check_rows(status.get("checks"), "local")
    by = _by_id(rows)
    names = []
    for key in ("failing", "unverified", "not_evaluated"):
        for cid in _id_list(verdict.get(key)) or []:      # a list of another shape names nothing; the notice still comes (KI-69)
            if cid not in names:
                names.append(cid)
    if REMEDIATION["tpm_silent"] in (by["TPM-1"].remediation if "TPM-1" in by else ""):     # why the PC restarted at its last start (KI-535); a restart would not end General mode
        return LoginNotice("No answer from the security chip (TPM)",
                           "The BIOS says this PC has one. Protected Gaming Mode can't start without it, so TGOS uses General mode until the chip answers. Games that check your PC's "
                           "security may refuse to start. TGOS Security says what to do.")
    if build_mode(by).current == "general" and isinstance(meta := status.get("meta"), dict) and meta.get("last_protected_start_not_recorded") is True:       # the chip is there and refused (D-460)
        return LoginNotice("The security chip (TPM) didn't record the last start",
                           "Protected Gaming Mode can't start without that, so this PC runs in General mode. Games that check your PC's security may refuse to start. To try again, shut the PC down "
                           "completely, then switch it on. If it happens each time, see the help page: the dashboard's page Updates leads to it.")
    if build_mode(by).current == "general":
        return GENERAL
    from ..whygame import OLD_LOADER_SHORT, OWN, SHORT, old_loader, read_checks, words          # here: whygame reads the logs of games, which most logins do not need
    unproven = read_checks(status).unproven                # only because another check failed: with the TPM off, Secure Boot is not "not met" (E-760)
    names = [cid for cid in names if cid not in unproven] or names
    called = [OLD_LOADER_SHORT if old_loader(cid, by[cid].remediation if cid in by else "") else SHORT.get(cid, cid) for cid in names]
    what = f"Not met: {words(called[:4] + (['more'] if len(called) > 4 else []))}. " if called else ""
    if called and all(cid in OWN or name == OLD_LOADER_SHORT for cid, name in zip(names, called)):
        return LoginNotice("This PC doesn't meet the security requirements",
                           f"{what}Only TGOS asks for this, so it may not matter to your games. TGOS Security says what to do.")
    return LoginNotice("This PC doesn't meet the anti-cheat requirements",
                       f"{what}Games with Easy Anti-Cheat for Linux may not start. TGOS Security says what to do.")


def _version(value, most: int = 64) -> str:
    """A version from the note, as plain text: rpm-ostree's version of an image, shortened to TGOS's number by tgos-failed-updates."""
    return value if isinstance(value, str) and 0 < len(value) <= most and value.isprintable() else ""


def _few(what: str, most: int = 60) -> str:
    """The first of a list of changes; the Updates page has room for all of them."""
    if len(what) <= most:
        return what
    whole = what[:most].rpartition(", ")[0]
    return f"{whole} and more" if whole else f"{what[:most]}..."


def _fit(*sentences: str) -> str:
    """As many of the sentences as the desktop shows. The least important one is the last."""
    body = sentences[0]
    for s in filter(None, sentences[1:]):
        if len(body) + 1 + len(s) > BODY:
            break
        body += f" {s}"
    return body


def update_notice_for(note: dict) -> LoginNotice | None:
    """What to say about the note of tgos-failed-updates for this start, or None (nothing happened, or not a note of this format)."""
    if note.get("format") != UPDATE_FORMAT:
        return None
    left, now = _version(note.get("left")), _version(note.get("now"))
    kind = note.get("kind")
    page = "the Updates page of TGOS Security"          # a click opens it; its link "Help page" leads to docs/when-something-goes-wrong.md
    trouble = _version(note.get("trouble"), 300).replace("`", '"')                # a notice shows no command in letters of its own
    lost = _few(_version(note.get("lost"), 300))            # packages and the like that went with what did not start (KI-416)
    missing = f"What you changed with rpm-ostree since then is gone too: {lost}. Make the change again if you need it." if lost else ""
    what, end = f"The update {left or 'that was loaded'}", f"so this PC runs {now or 'the previous version'} again."
    if lost and not left:                                   # no update: the running version with that change
        what, end, missing = f"The start with what you changed with rpm-ostree ({lost})", f"so this PC runs {now or 'this version'} without that change.", ""
    skip = f"Updates skip {left or 'that version'}; you'll get the next version as usual."
    again = f"Updates can load {left} again. To skip it, open {page}." if left else ""
    if kind == "updated":                                   # the first healthy start of a newer version (E-311)
        return LoginNotice(f"TGOS was updated{f' to {now}' if now else ''}",
                           f"This PC ran {left or 'an older version'} before. If something stopped working since then, open {page}. "
                           "It says whether this PC can go back, and lets you do it.", page="updates")
    if kind == "older_offered":                             # the address named a version with a lower number (KI-350)
        return LoginNotice("TGOS didn't install an older version",
                           _fit(f"An update offered {left or 'an older version'}, but this PC runs {now or 'a newer one'}. Older versions don't have the newer one's fixes, so TGOS skipped it.",
                                f"That's fine, unless {now or 'the newer one'} was withdrawn: TGOS's releases page says so then.", f"{page[0].upper()}{page[1:]} says whether this PC can go back."), page="updates")
    if kind == "no_updates":                                # no daily update has worked for two weeks or more; at most once a week (D-387)
        weeks = note.get("weeks")
        return LoginNotice(f"The daily update hasn't worked for {weeks if type(weeks) is int and 2 <= weeks < 1000 else 'some'} weeks",
                           _fit(f"This PC still runs {now or 'the version it had'}.", trouble or f"{page[0].upper()}{page[1:]} says what to do."), page="updates")
    if kind == "check_failed":                              # greenboot's check failed for good, and the PC runs on (KI-227, E-760)
        return LoginNotice("This start of TGOS didn't pass its checks", _fit(trouble or f"{page[0].upper()}{page[1:]} says what to do."), page="updates")
    if kind == "change_not_started":                        # the running version with a package or the like that was added on this PC: no update (E-760)
        return LoginNotice("TGOS started without your last change to it",
                           _fit(f"This start runs {now or 'this version'} without {f'what you changed with rpm-ostree: {lost}' if lost else 'that change (a kernel setting, for example)'}.",
                                "Either the start with it didn't work, or the other line was picked in the boot menu.", "If you still need the change, make it again."), page="updates")
    if kind == "not_written":                               # ostree could not write it at the shutdown, a full /boot for example (KI-250)
        why = _version(note.get("why"), 300)
        do = "Free some space." if why == "the disk was full" else f"The help page on {page} says what to do."
        return LoginNotice("TGOS couldn't install the last update",
                           _fit(f"This PC still runs {now or 'the version before'}. The update couldn't be saved at {'an earlier' if note.get('kept') else 'the last'} shutdown{f': {textwrap.shorten(why, 90, placeholder='...')}' if why else ''}.", do,
                                "The daily update tries again, if it's on.", "A change that you made yourself has to be made again."), page="updates")
    if kind in ("went_back", "went_back_unlisted", "count_ended", "count_ended_unlisted"):
        # greenboot took it back after failed checks, or GRUB started the previous version when the count of starts ended (D-112). "unlisted": it could not be put on the list of versions that updates skip.
        how = "didn't pass its checks at the start" if kind.startswith("went_back") else "didn't finish starting, several times in a row"
        then = [again] if kind.endswith("_unlisted") else [skip, UNTIL_THEN.format(leave=left or "that version")]
        return LoginNotice("TGOS went back to the previous version", _fit(f"{what} {how}, {end}", missing, *then), page="updates")
    if kind == "start_count_ended":                         # the count of the running version's next starts ended (KI-151, D-135)
        return LoginNotice("TGOS started the previous version",
                           _fit(f"{f'Version {left}' if left else 'The version that ran before'} didn't finish starting, or didn't pass its checks at the start, "
                                f"several times in a row, so this PC now runs {now or 'the previous version'}.", missing, f"Updates can load {left or 'that version'} again.",
                                f"If this happens again, the help page on {page} says what to do."), page="updates")
    if kind == "older_did_not_start":                       # after `back`: the older version was the next start, and its count ended
        return LoginNotice("TGOS started the newer version again",
                           _fit(f"{f'Version {left}' if left else 'The older version'} didn't finish starting, or didn't pass its checks at the start, several times in a row, "
                                f"so this PC now runs {now or 'the newer version'}.", missing, f"The help page on {page} says what to do if {now or 'this one'} has trouble too."), page="updates")
    if kind == "accounts":                                  # after going back: accounts of the newer version that could not be made here (KI-601)
        who = _few(_version(note.get("accounts"), 200))
        many = ", " in who or " and more" in who
        it, its = ("them", "their") if many else ("it", "its")
        held = _few(_version(note.get("held")))
        return LoginNotice(f"{'Accounts are' if many else 'An account is'} missing in this TGOS version",
                           _fit(f"{who or 'It'} {'were' if many else 'was'} made in {_version(note.get('since')) or 'the newer version'}, and {now or 'this version'} doesn't have {it}. The files are still "
                                f"there. " + (f"Until you make {it} again, {held} can open {'some of them' if many else 'them'}, because both have the same number." if held else
                                             f"Make {it} again before anybody makes another account: a new one could open {its} files."), f"The help page on {page} says how."), page="updates")
    if kind == "not_started":
        return LoginNotice("TGOS started the previous version",
                           _fit(f"This start runs {now or 'the previous version'} instead of the update {left or 'that was loaded'}.", missing,
                                f"If you didn't pick {now or 'that one'} in the boot menu, the update couldn't start.", again,
                                "If the screen said \"bad shim signature\", the help page on the Updates page says what to do."), page="updates")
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
    """True once per mark: it is created here (O_EXCL)."""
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


def boot_clock() -> float:
    """A clock that nobody can set, and that goes on while the PC sleeps."""
    return time.clock_gettime(time.CLOCK_BOOTTIME)


def wait_for_the_desktop(held, sleep=time.sleep, still=None, clock=boot_clock) -> bool | None:
    """Wait while `held()` is true: a program fills the screen, "Do Not Disturb" is on, or nobody sees this desktop (AWAY). False if it still is after HELD seconds, None if it's no news anymore by `still()`, asked once a
    minute."""
    why = held()
    if why is not True and why != AWAY:
        return True
    free, at = 0, clock()
    for n in range(1, HELD // LOOK + 1):
        sleep(LOOK)
        was, why, before, at = why, held(), at, clock()
        if AWAY in (was, why):
            away[0] += at - before                          # the PC can have slept meanwhile
        if still and n % (60 // LOOK) == 0 and not still():
            return None
        free = free + 1 if why is False else 0              # None: the desktop is starting anew
        if free == 2:                                       # not for the moment between a game and the launcher behind it
            return True
    return False


def show(notice: LoginNotice, gi_modules=None, seconds: int = SHOWN, on_open=None, on_sent=None, still=None, sleep=time.sleep, clock=boot_clock, since: float | None = None, on_seen=None) -> bool:
    """Send the notice over the desktop's notification service (org.freedesktop.Notifications) and open the dashboard if it is
    clicked, or its button pressed, within `seconds`, on the notice's page. False if it could not be sent (no PyGObject, no service yet).
    It first waits until the desktop shows it and somebody sees this desktop; an urgent one waits only for the second. Then `still()`, if given, says whether it is still news. `on_sent()` is called as soon as it
    is on the screen; not after a wait of HELD seconds in vain, for then it goes only into the desktop's list ("Do Not Disturb" may be on for good). If the service ends within
    SEEN seconds, the one that takes its place gets it once more: the desktop's taskbar, which shows it, had crashed. Later than that somebody has seen it, and only a notice that STAYS comes again.
    SINCE: when the wait began, by CLOCK, if this isn't the first try. `on_seen()` is called once somebody can have read it: after SEEN seconds, or when it's clicked or closed."""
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

        def ask(where, *what, start=True):
            with contextlib.suppress(Exception):            # no such property: another desktop than Plasma, or none yet
                return where().call_sync(*what, Gio.DBusCallFlags.NONE if start else Gio.DBusCallFlags.NO_AUTO_START, 10000, None).unpack()[0]

        def held() -> bool | None:
            get = "org.freedesktop.DBus.Properties", "Get"
            if ask(lambda: bus, "org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver", "org.freedesktop.ScreenSaver", "GetActive", None, GLib.VariantType("(b)")) is True:
                return AWAY                                 # the screen is locked
            if ask(lambda: Gio.bus_get_sync(Gio.BusType.SYSTEM, None), "org.freedesktop.login1", f"/org/freedesktop/login1/user/_{os.getuid()}", *get,
                   GLib.Variant("(ss)", ("org.freedesktop.login1.User", "State")), GLib.VariantType("(v)")) == "online":
                return AWAY                                 # another person's session is in front
            if notice.urgent:
                return False
            if ask(lambda: bus, "org.tgos.ConsoleService", "/org/tgos/Pad", *get, GLib.Variant("(ss)", ("org.tgos.Pad1", "Front")), GLib.VariantType("(v)"), start=False) is True:
                return False                                # the screens of console mode fill the screen too, but they show our notices themselves
            hides = ask(lambda: bus, name, path, *get, GLib.Variant("(ss)", (name, "Inhibited")), GLib.VariantType("(v)"))
            if hides is False:                              # that looks only at the window in front, on whichever screen it is
                if clock() >= covered_until[0] and covered.covered(covered.asker(bus, Gio, GLib)):
                    covered_until[0] = clock() + covered.AGAIN
                return clock() < covered_until[0]
            return hides
        covered_until = [0.0]
        began = clock() if since is None else since
        seen = wait_for_the_desktop(held, sleep, still, clock)
        if seen is None or still and not still():
            return True
        loop, sent = GLib.MainLoop(), []

        def was_seen() -> bool:
            nonlocal on_seen
            if on_seen and seen:
                on_seen()
            on_seen = None
            return False

        def signal(_conn, _sender, _path, _iface, member, params, *_user):
            values = params.unpack()
            if not sent or not values or values[0] != sent[0]:
                return                                      # another program's notice. The numbers begin anew with each start of the service: after its end this one has none
            if member == "ActionInvoked" or values[1] == CLOSED:
                was_seen()
            if member == "ActionInvoked" and values[1] in OPEN:
                on_open()
            loop.quit()

        # Subscribed before the notice exists, so that no answer to it can come first. GDBus delivers only signals from the
        # current owner of the service's name.
        for member in ("ActionInvoked", "NotificationClosed"):
            bus.signal_subscribe(name, name, member, path, None, Gio.DBusSignalFlags.NONE, signal)
        caps = bus.call_sync(name, path, name, "GetCapabilities", None, GLib.VariantType("(as)"), Gio.DBusCallFlags.NONE,
                             10000, None).unpack()[0]
        turn, read, again = 0, False, False

        def put(replaces: int, ms: int, urgent: bool) -> int:
            body = notice.late() if notice.late and clock() - began > (60 if turn else LATE) else notice.body          # what comes once more says earlier when it was
            hints = {"desktop-entry": GLib.Variant("s", WARNINGS if notice.urgent or notice.warning else "org.tgos.Dashboard"), "urgency": GLib.Variant("y", 2 if urgent else 1),
                     "x-tgos-opens": GLib.Variant("s", notice.page)}        # for a press after this program has ended: Plasma takes the actions away then (org/tgos/notices/Ways.qml)
            # "default" is a click on the notice itself (KDE Plasma shows no button for it); "open" is a button where the service
            # shows buttons. The last number: 0 is no end. After its time, Plasma keeps the notice in its history.
            args = GLib.Variant("(susssasa{sv}i)", (APP, replaces, ICON, notice.title, GLib.markup_escape_text(body, -1) if "body-markup" in caps else body,
                                                      ["default", "Open the dashboard", "open", "Open the dashboard"], hints, ms))
            return bus.call_sync(name, path, name, "Notify", args, GLib.VariantType("(u)"), Gio.DBusCallFlags.NONE, 10000, None).unpack()[0]

        def send() -> None:
            nonlocal turn, read
            sent[:] = [put(0, 0 if notice.on_screen == STAYS else notice.on_screen * 1000, notice.urgent)]
            turn, read = turn + 1, False

        def calm() -> bool:
            """Plasma 6.8.4 shows an urgent one until it is closed, whatever time was asked for (libnotificationmanager), and one that a program closes is gone from its history too. So the same notice takes its place as an
            ordinary one: that is hidden behind a full screen, leaves the screen by itself, and stays in the history, where its button still works."""
            with contextlib.suppress(Exception):
                put(sent[0], 1000, False)
            return False

        def looked_at() -> bool:                            # by a timer, which stands still while the PC sleeps
            nonlocal read
            read = True
            return was_seen()

        def times() -> None:
            """What happens after some seconds on the screen, if it's still there then."""
            mine = turn
            for after, what in ((SEEN, looked_at), (notice.on_screen, calm if notice.urgent and notice.on_screen > 0 else None), (seconds, loop.quit)):
                if what:
                    GLib.timeout_add_seconds(after, lambda what=what: bool(sent) and mine == turn and what())

        def once_more() -> bool:
            """Every ANEW seconds, until it's on a screen that somebody sees."""
            with contextlib.suppress(Exception):
                if not held():
                    send()
                    times()
                    return False
            return True

        def owner(_conn, _sender, _path, _iface, _member, params, *_user):
            """The service has ended (no new owner of its name), or another one is there. That a new one came can be heard late: then it may have the notice already."""
            nonlocal again
            _name, old, new = params.unpack()
            if sent and old:
                sent.clear()                                # it went with the service
                if read and notice.on_screen != STAYS:
                    loop.quit()                             # nothing is left that could be clicked
                    return
                GLib.timeout_add_seconds(HELD, lambda: not sent and loop.quit())           # as long as any notice waits
            if new and not again:
                again = True
                GLib.timeout_add_seconds(ANEW, once_more)
        send()
        with contextlib.suppress(Exception):
            bus.signal_subscribe("org.freedesktop.DBus", "org.freedesktop.DBus", "NameOwnerChanged", "/org/freedesktop/DBus", name, Gio.DBusSignalFlags.NONE, owner)
    except Exception as exc:  # noqa: BLE001 - no PyGObject or no notification service: nothing to show, nothing to break
        print(f"tgos login notice: couldn't show the notice ({exc})", file=sys.stderr)
        return False
    if on_sent and seen:
        on_sent()
    times()
    loop.run()
    return True


# --- the switch for the notice at the login --------------------------------------------------------------------------------------------------
# A desktop file in the person's own autostart folder goes before the system's of the same name (/etc/xdg/autostart), and Hidden=true in it means that there is none. Plasma's own page about
# autostart lists only what lies in that folder (kcms/autostart/autostartmodel.cpp in 6.8.4), so it has no switch for this one.

ENTRY = re.compile(r"^[ \t]*\[Desktop Entry\][ \t]*\n(.*?)(?=^[ \t]*\[|\Z)", re.M | re.S)             # systemd, which starts these files, passes over blanks before a key and a byte-order mark
HIDDEN = re.compile(r"^[ \t]*Hidden[ \t]*=[ \t]*(.*?)[ \t]*(?:\n|\Z)", re.M)
STARTS = re.compile(r"(?=.*^[ \t]*Exec[ \t]*=[ \t]*\S)(?=.*^[ \t]*Type[ \t]*=[ \t]*Application[ \t]*$)", re.M | re.S)


def _login_entry(home: Path, env) -> tuple[Path, str | None]:
    """The person's own file about the login notice, and what is in it. None: there is none."""
    config = env.get("XDG_CONFIG_HOME") or ""
    path = (Path(config) if config.startswith("/") else home / ".config") / "autostart/org.tgos.LoginNotice.desktop"
    try:
        return path, path.read_text("utf-8-sig", "surrogateescape") if path.is_file() else None        # systemd passes over what is no file, such as a link to /dev/null
    except FileNotFoundError:
        return path, None


def login_notice_on(home: Path, env=os.environ) -> bool:
    """Does the notice come at the login of this person? OSError: the file cannot be read."""
    _path, text = _login_entry(home, env)
    if text is None:
        return True
    entry = ENTRY.search(text)                              # a file that starts nothing hides the system's too
    hidden = HIDDEN.findall(entry[1])[-1:] if entry else []                              # the last one counts, and only a clear no is a no
    return bool(entry and STARTS.search(entry[1])) and all(x.lower() in ("false", "0", "no", "n", "f", "off") for x in hidden)


def set_login_notice(home: Path, on: bool, env=os.environ) -> None:
    """Switch it on or off, for the next login. What else is in the file stays; one that only hid the notice goes. OSError: it could not be written, and nothing has changed."""
    if on == login_notice_on(home, env):
        return
    path, text = _login_entry(home, env)
    entry = ENTRY.search(text or "")
    rest = HIDDEN.sub("", entry[1]) if entry else ""
    if on and not STARTS.search(rest):
        path.unlink()
        return
    new = "[Desktop Entry]\n" + ("" if on else "Hidden=true\n") + rest
    if entry:
        new = text[:entry.start()] + new + text[entry.end():]
    if text is not None:                                    # some people keep such files elsewhere and link to them. A link to no file, such as /dev/null, is replaced itself
        path = Path(os.path.realpath(path))
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.new")               # a full disk must not take the old file
    try:
        tmp.write_text(new, "utf-8", "surrogateescape")
        os.replace(tmp, path)
    except OSError:
        with contextlib.suppress(OSError):
            tmp.unlink()
        raise


def main(env=os.environ, sleep=time.sleep) -> int:
    def look(wait: float) -> LoginNotice | None:
        status = wait_for_status(wait=wait)
        say = notice_for(status) if status is not None else NO_RESULT
        return ONLY_GENERAL if say == GENERAL and (wait_for_update_note(wait=wait) or {}).get("only_general") is True else say
    say, mark = look(WAIT), mark_path(sources.local_boot_id(), env)

    def now() -> LoginNotice | None:                        # the notice can wait for hours, and somebody can have pressed "Check now" since
        return look(0)
    while say is not None:                                  # None: nothing to say, and no mark is used up
        tell(say, mark, sleep, still=lambda: now() == say)
        if told(mark) or now() == say:
            break
        say = now()
    return 0


def told(mark: Path | None) -> bool:
    return mark is not None and os.path.lexists(mark)


def tell(notice: LoginNotice, mark: Path | None, sleep=time.sleep, still=lambda: True, on_sent=lambda: None) -> int:
    """Once per mark. It is made when the notice is on the screen, so a session that ends before that leaves it to the next login of the same start. `still()`: is it news after the wait too?"""
    if told(mark):
        return 0
    for attempt in range(TRIES):                            # at an early login the desktop's notification service may not be there yet
        if show(notice, on_sent=lambda: (first_time(mark), on_sent()), still=lambda: not told(mark) and still()):      # another login of the same person can have told it meanwhile
            return 0
        if attempt + 1 < TRIES:
            sleep(STEP * 2)
    return 0


def update_main(env=os.environ, sleep=time.sleep, home: Path | None = None) -> int:
    """`tgos-dashboard --update-notice`: one notice per start and login if TGOS was updated, greenboot went back or GRUB started
    the previous version. One that a full-screen program kept away until the PC was switched off comes at the next start, if that has no news of its own."""
    note, mark = wait_for_update_note(), mark_path(sources.local_boot_id(), env, "update-notice")
    if note is None or told(mark):
        return 0
    waiting = problems.user_dir(home or Path.home(), env).parent / "update-notice.json"
    notice = update_notice_for(note)
    if notice is None:                                      # nothing happened
        note = _kept(waiting, note)
        notice = update_notice_for(note) if note else None
        if notice is None:
            return 0                                        # no mark is used up
    elif note.get("kind") in LASTS:
        with contextlib.suppress(OSError):
            waiting.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            waiting.write_text(json.dumps(note), "utf-8")
    return tell(notice, mark, sleep, on_sent=lambda: waiting.unlink(missing_ok=True) if note.get("kind") in LASTS else None)      # what is still unseen stays for the next start


LASTS = ("updated", "older_offered", "not_written", "went_back", "went_back_unlisted", "count_ended", "count_ended_unlisted", "start_count_ended", "older_did_not_start", "accounts")      # still true at the next start


def _kept(waiting: Path, note: dict) -> dict | None:
    """The note that nobody has seen, if this start runs the same version: else it is no longer true."""
    try:
        old = json.loads(waiting.read_text("utf-8"))
    except (OSError, ValueError):
        return None
    if isinstance(old, dict) and old.get("kind") in LASTS and str(old.get("now")).partition(" ")[0] == str(note.get("now")).partition(" ")[0] != "":
        return old | {"kept": True}
    with contextlib.suppress(OSError):
        waiting.unlink()
    return None


# --- the PC crashed ----------------------------------------------------------------------------------------------------------------------

def running_version(os_release: Path = Path("/etc/os-release")) -> str:
    try:
        m = re.search(r'^TGOS_VERSION="?([0-9][0-9A-Za-z.+-]{0,30})"?$', os_release.read_text("utf-8", "replace"), re.M)
    except OSError:
        return ""
    return m[1] if m else ""


def crashes(folder: Path = problems.SYSTEM_DIR, read=sources.read_root_json) -> list[dict]:
    """The facts that tgos-crash-report saved about crashes of this PC, newest first: {"id", "when", "notice", "panic", "reason", "version", "last_restart", "home", "saved"}.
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
            saved = crash.get("saved")
            found.append({"id": name, "when": when, "version": _version(crash.get("version")), "reason": str(crash.get("reason")), "saved": max(when, saved) if type(saved) is int else when,
                          **{k: crash.get(k) is True for k in ("notice", "panic", "last_restart", "home")}})
    return sorted(found, key=lambda c: c["when"], reverse=True)


def on_the_clock(when: float, day_only: bool = False, now: float | None = None) -> str:
    """`now`: with the year, if it is another one than today's. The PC can have been off for a year."""
    t = dt.datetime.fromtimestamp(when)
    year = "" if now is None or t.year == dt.datetime.fromtimestamp(now).year else f", {t.year}"
    return f"{MONTHS[t.month - 1]} {t.day}{year}" + ("" if day_only else f"{',' if year else ''} at {t:%H:%M}")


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


def _times(crashes: list[dict], more: bool) -> tuple[str, bool]:
    """How often the PC crashed, from the reports about it, newest first; and whether all of it was on one day. `more`: older reports can be deleted already."""
    first, n = on_the_clock(crashes[-1]["when"], day_only=True), len(crashes)
    one_day = first == on_the_clock(crashes[0]["when"], day_only=True)
    return f"{'crashed' if one_day else 'has crashed'} {'at least ' if more else ''}{n} times {'on' if one_day else 'since'} {first}", one_day


def crash_notice_for(found: list[dict], version: str, now: float, told: frozenset = frozenset(), stopped: bool = False) -> tuple[LoginNotice, str] | None:
    """What to say about the crashes that are not in `told`, and the id of the report that it is about, or None. A disk that stopped saving files goes first: only
    there can waiting cost files that are still good. Then a fault of the hardware goes before a later crash: an unstable PC crashes in many ways, and only one of them says so. `version`: the
    TGOS that runs now. `stopped`: another crash in this start would stop the PC (stays_stopped)."""
    news = [c for c in found if c["notice"] and c["id"] not in told and (now - c["saved"] <= DISK_DAYS * 86400 if c["reason"] == DISK else now - c["when"] <= CRASH_DAYS * 86400)]
    # A disk doesn't get well while the PC is off, so the time counts from the start that made the report. A report with a time ahead of now is news too: the clock was wrong.
    if not news:
        return None
    if disk := next((c for c in news if c["reason"] == DISK), None):
        each = [x for x in found if x["reason"] == DISK and 0 <= disk["when"] - x["when"] <= CRASH_DAYS * 86400]
        often = f"It's happened {len(each)} times since {on_the_clock(each[-1]['when'], day_only=True)}. " if len(each) > 1 else ""
        return LoginNotice(f"The disk stopped saving files{' again' if often else ''}",
                           f"Copy your important files from {'the disk with your home folder' if disk['home'] else 'the disk that TGOS is on'} to another one now: it or its cable may be failing. "
                           f"Something went wrong while saving on {on_the_clock(disk['when'], now=now).replace(' at ', ' at about ')}, so TGOS stopped writing to it to protect your files. What you did after that isn't saved. "
                           f"{often}Click to see what to do.", page="problems", on_screen=STAYS, urgent=True), disk["id"]
    last = news[0]
    c = next((c for c in news if c["reason"] in FAULTS), last)
    until_now, more = [x for x in found if x["notice"] and x["panic"] and x["when"] <= last["when"]], len(found) >= REPORTS_KEPT
    lately = [x for x in until_now if last["when"] - x["when"] <= CRASH_DAYS * 86400]
    of_version = [x for x in until_now if version and x["version"] == version]
    at, often, one_day = on_the_clock(c["when"]), "", False
    others = [x for x in lately if x["version"] != version]
    if last["panic"] and last["version"] == version and len(of_version) > 1:
        often, one_day = _times(lately if others else of_version, more)
    see = "Click to see what to do."
    if c["reason"] == "too_hot":                            # the PC noted that it happened, and not when
        title, say = FAULTS["too_hot"], ["Anything you hadn't saved is gone. Check that all fans turn, that no dust blocks the air and that the PC has room around it."]
    elif c["reason"] == "machine_check":
        title, when = FAULTS["machine_check"], f"It was on {at}." if c["panic"] else ""
        say = [f"It {often}, and the hardware reported an error." if often else when, "That's usually an overclock, a memory profile (XMP or EXPO), heat, the power supply or a failing part."]
    elif often:
        title, say = f"This PC {often}", [f"The last time was {'at ' + at.partition(' at ')[2] if one_day else 'on ' + at}."]
        if all(x["reason"] == "out_of_memory" for x in (lately if others else of_version)):
            say.append("Each time there was no memory left. Close big programs before you play, web browsers with many tabs first.")
        elif len(others) > 1:                               # going back is no way out
            say.append("It happened with another version of TGOS too, so it's probably not an update. Check for heat and overclocking.")
        else:
            say.append(f"If it began with the update to TGOS {version}, the Updates page says whether this PC can go back. If not, check for heat and overclocking.")
    else:
        see = "Click to see the report."
        title, say = "This PC stopped without being shut down", [f"The system hit an internal error on {at}, and after that the PC stopped. That error can be why."]
        if last["panic"]:
            title, say = "This PC crashed and had to restart", [f"The system hit an error on {at} and stopped."]
            if not stopped or len(lately) == 1:             # else there is no room for it, and after so many crashes nobody needs to read it
                say.append("Anything you hadn't saved is gone.")
            if version and last["version"] not in ("", version):
                say.append(f"This PC was running TGOS {last['version']}, and runs {version} now.")
            if len(lately) > 1:
                see = "Click to see what to do."
                say.append(f"The PC {_times(lately, more)[0]}.")
            elif any(x["notice"] and x is not last and abs(last["when"] - x["when"]) <= CRASH_DAYS * 86400 for x in found):       # it got too hot yesterday, for example
                see = "Click to see what to do."
            elif not stopped:
                say.append("If it was just this once, you don't need to do anything.")
        elif last["reason"] in RESTARTED:
            see = "Click to see what to do."
            title, say = RESTARTED[last["reason"]], ["Anything you hadn't saved is gone." if last["reason"] == "watchdog" else      # when it was, nobody noted
                                                     "The system hit an error, and the PC stopped. Anything you hadn't saved is gone."]
    if stopped and last["reason"] not in FAULTS:            # after a hardware error the kernel restarts the PC in any case; what comes next may be a crash of another kind
        say.append("If it crashes again, it won't restart by itself: hold the power button to turn it off. One normal restart sets that back.")
    return LoginNotice(title, " ".join(x for x in (*say, see) if x), page="problems", on_screen=STAYS, warning=True), c["id"]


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
            new = path.with_name(".crash-told.new")            # a full disk must not take the old list
            new.write_text("\n".join(ids[-TOLD_KEPT:]) + "\n", "ascii")
            os.replace(new, path)
        except OSError as exc:
            print(f"tgos crash notice: not noted, so the next login says it again ({exc})", file=sys.stderr)

    for attempt in range(TRIES):
        if show(notice, seconds=CRASH_WAIT, on_sent=note, on_open=open_problems):
            return 0
        if attempt + 1 < TRIES:
            sleep(STEP * 2)
    return 0
