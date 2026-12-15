"""`tgos-dashboard --login-notice`: one notice at the login when this start does not meet the anti-cheat requirements (E-135, D-062).

A new player learns whether the PC meets the requirements only from the TGOS Security Dashboard, which nobody has told them
about. A PC with the IOMMU off in firmware, or Secure Boot off, is NOT MET, and the first sign is a game that does not start
(evidence/fixes/first-boot/README.md, row 7). So at the login (an XDG autostart entry, org.tgos.LoginNotice.desktop) this
reads the result that tgos-status.service wrote for this start, and shows one desktop notice if it is not met, with the
names of the failed checks and a button that opens the dashboard.

It measures nothing and changes nothing. It shows a result only from /run/tgos/status.json written by root for this very
start (sources.read_root_json, and meta.boot_id must be this boot's); anything else gives no notice. Nothing is shown when the
requirements are met, on a virtual TPM (a VM is never for play), or if the result does not come within WAIT seconds. One
notice per start and login: a mark in $XDG_RUNTIME_DIR, which the system removes when the user's last session ends."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from . import sources
from .model import _by_id, build_mode, check_rows

WAIT = 180            # seconds: tgos-status.service runs after the boot splash; a login can come before it is done
STEP = 5
SHOWN = 30 * 60       # how long the button of the notice can open the dashboard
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
        for cid in verdict.get(key) or []:
            if isinstance(cid, str) and cid not in names:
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
    """Send the notice over the desktop's notification service (org.freedesktop.Notifications) and open the dashboard if
    its button is pressed within `seconds`. False if there is no such service."""
    if gi_modules is None:
        import gi
        gi.require_version("Gio", "2.0")
        from gi.repository import Gio, GLib
    else:
        Gio, GLib = gi_modules
    name, path = "org.freedesktop.Notifications", "/org/freedesktop/Notifications"
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        hints = {"desktop-entry": GLib.Variant("s", "org.tgos.Dashboard"), "urgency": GLib.Variant("y", 1)}
        args = GLib.Variant("(susssasa{sv}i)", (APP, 0, ICON, notice.title, GLib.markup_escape_text(notice.body, -1),
                                                ["default", "Open the dashboard"], hints, 0))
        reply = bus.call_sync(name, path, name, "Notify", args, GLib.VariantType("(u)"), Gio.DBusCallFlags.NONE, 10000, None)
    except Exception as exc:  # noqa: BLE001 - no notification service: nothing to show, nothing to break
        print(f"tgos login notice: could not show the notice ({exc})", file=sys.stderr)
        return False
    nid = reply.unpack()[0]
    loop = GLib.MainLoop()

    def signal(_conn, _sender, _path, _iface, member, params, *_user):
        values = params.unpack()
        if not values or values[0] != nid:
            return
        if member == "ActionInvoked" and values[1] == "default":
            on_open()
        loop.quit()

    for member in ("ActionInvoked", "NotificationClosed"):
        bus.signal_subscribe(name, name, member, path, None, Gio.DBusSignalFlags.NONE, signal)
    GLib.timeout_add_seconds(seconds, lambda: (loop.quit(), False)[1])
    loop.run()
    return True


def main(env=os.environ) -> int:
    status = wait_for_status()
    if status is None:
        return 0
    notice = notice_for(status)
    if notice is None or not first_time(mark_path(sources.local_boot_id(), env)):
        return 0
    show(notice)
    return 0
