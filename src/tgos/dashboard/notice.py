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
session ends, and which is taken back if the desktop's notification service never answered."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from . import sources
from .model import _by_id, _id_list, build_mode, check_rows

WAIT = 180            # seconds: tgos-status.service runs after the boot splash; a login can come before it is done
STEP = 5
SHOWN = 30 * 60       # how long a click on the notice can open the dashboard
TRIES = 7             # attempts to reach the desktop's notification service, STEP * 2 seconds apart
OPEN = ("default", "open")
APP = "TGOS"
ICON = "org.tgos.Dashboard"


@dataclass
class LoginNotice:
    title: str
    body: str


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
                      "This start does not have the protections that games with Easy Anti-Cheat for Linux ask for. "
                      "Restart the PC: the next start is Protected Gaming Mode.")
    listed = [f"{cid} ({by[cid].title})" if cid in by else cid for cid in names[:4]]
    more = f" and {len(names) - 4} more" if len(names) > 4 else ""
    what = (f"Not met: {', '.join(listed)}{more}. " if listed else "")
    return LoginNotice("TGOS: this PC does not meet the anti-cheat requirements",
                  f"{what}Games with Easy Anti-Cheat for Linux may not start. The TGOS Security Dashboard says what to do.")


def wait_for_status(read=sources.read_root_json, boot_id=sources.local_boot_id, sleep=time.sleep,
                    wait: float = WAIT, step: float = STEP) -> dict | None:
    """The result that root wrote for THIS start, or None if none comes within `wait` seconds (or none can be trusted)."""
    me = boot_id()
    if not me:
        return None
    waited = 0.0
    while True:
        data, _err, refused = read(sources.STATUS_SNAPSHOT)
        if refused:
            print(f"tgos login notice: {refused}; no notice", file=sys.stderr)
            return None
        meta = data.get("meta") if isinstance(data, dict) else None
        if isinstance(meta, dict) and meta.get("boot_id") == me:
            return data
        if waited >= wait:
            return None
        sleep(step)
        waited += step


def mark_path(boot_id: str | None, env=os.environ) -> Path | None:
    run = env.get("XDG_RUNTIME_DIR")
    if not run or not boot_id or not Path(run).is_absolute():
        return None
    return Path(run) / "tgos" / f"login-notice-{boot_id}"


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


def open_dashboard() -> None:
    exe = shutil.which("tgos-dashboard") or "/usr/bin/tgos-dashboard"
    subprocess.Popen([exe], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


def show(notice: LoginNotice, gi_modules=None, seconds: int = SHOWN, on_open=open_dashboard) -> bool:
    """Send the notice over the desktop's notification service (org.freedesktop.Notifications) and open the dashboard if it is
    clicked, or its button pressed, within `seconds`. False if the notice could not be sent (no PyGObject, no service yet)."""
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
        hints = {"desktop-entry": GLib.Variant("s", "org.tgos.Dashboard"), "urgency": GLib.Variant("y", 1)}
        # "default" is a click on the notice itself (KDE Plasma shows no button for it); "open" is a button where the service
        # shows buttons. -1: the service's own time on the screen, after which Plasma keeps the notice in its history.
        args = GLib.Variant("(susssasa{sv}i)", (APP, 0, ICON, notice.title, body,
                                                ["default", "Open the dashboard", "open", "Open the dashboard"], hints, -1))
        sent.append(bus.call_sync(name, path, name, "Notify", args, GLib.VariantType("(u)"), Gio.DBusCallFlags.NONE, 10000,
                                  None).unpack()[0])
    except Exception as exc:  # noqa: BLE001 - no PyGObject or no notification service: nothing to show, nothing to break
        print(f"tgos login notice: could not show the notice ({exc})", file=sys.stderr)
        return False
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
    mark = mark_path(sources.local_boot_id(), env)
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
