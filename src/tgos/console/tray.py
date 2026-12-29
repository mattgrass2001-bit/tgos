"""The programs that have no window at the moment and sit in the desktop's tray instead, such as a voice chat: without the desktop there is no tray, and nobody could get back to them.

They sign up with a part of KDE that has nothing to do with the desktop (org.kde.StatusNotifierWatcher, in kded). It is told that somebody shows them, as otherwise some take their icon back.
"""
from __future__ import annotations

import re

WATCHER, FACE = "org.kde.StatusNotifierWatcher", "org.kde.StatusNotifierItem"
MOST = 30


def call(name: str, path: str, face: str, method: str, given=None, wait: int = 1500):
    from gi.repository import Gio
    return Gio.bus_get_sync(Gio.BusType.SESSION, None).call_sync(name, path, face, method, given, None, Gio.DBusCallFlags.NO_AUTO_START, wait, None).unpack()


def shows(bus, pid: int) -> None:
    """Signs up as somebody who shows them. That ends with this process."""
    from gi.repository import Gio, GLib
    name = f"org.kde.StatusNotifierHost-{pid}"
    Gio.bus_own_name_on_connection(bus, name, Gio.BusNameOwnerFlags.NONE, None, lambda *_: None)
    Gio.bus_watch_name_on_connection(bus, WATCHER, Gio.BusNameWatcherFlags.NONE, lambda *_: bus.call(WATCHER, "/StatusNotifierWatcher", WATCHER, "RegisterStatusNotifierHost", GLib.Variant("(s)", (name,)), None, 0, -1, None, None), None)


def entry(unit: str, find=None) -> tuple[str, str, str]:
    """The start menu entry of the program in this unit of systemd: its file, name and icon. KDE names the unit "app-ENTRY@NUMBER.service", others "app-MAKER-ENTRY-NUMBER.scope"."""
    if not find:
        from gi.repository import Gio

        def find(file):
            try:
                return Gio.DesktopAppInfo.new(file)
            except TypeError:                   # there is none of this name
                return None
    m = re.fullmatch(r"app-(.+?)(?:@.*|-\d+)?\.(?:service|scope)", re.sub(r"\\x([0-9a-f]{2})", lambda x: chr(int(x[1], 16)), unit))
    for name in [m[1], m[1].partition("-")[2]] if m else []:
        if name and (found := find(name + ".desktop")):
            return name + ".desktop", found.get_display_name() or name, found.get_string("Icon") or ""
    return "", "", ""


def items(unit, ask=call, about=entry) -> list[dict]:
    """[{id, name, icon, pid, unit, file}]. Parts of the system stay out, and what says itself that it has nothing to show."""
    from gi.repository import GLib
    found = []
    try:
        [listed] = ask(WATCHER, "/StatusNotifierWatcher", "org.freedesktop.DBus.Properties", "Get", GLib.Variant("(ss)", (WATCHER, "RegisteredStatusNotifierItems")))
    except GLib.Error:
        return []
    for item in listed[:MOST]:
        name, slash, path = item.partition("/")
        try:
            [is_] = ask(name, slash + path, "org.freedesktop.DBus.Properties", "GetAll", GLib.Variant("(s)", (FACE,)))
            [pid] = ask("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "GetConnectionUnixProcessID", GLib.Variant("(s)", (name,)))
        except (GLib.Error, TypeError, ValueError):             # it has just ended, or hangs
            continue
        if is_.get("Status") == "Passive" or is_.get("Category") in ("SystemServices", "Hardware"):
            continue
        its = unit(pid)
        file, called, icon = about(its)
        tip = is_.get("ToolTip")
        called = called or (tip[2] if isinstance(tip, tuple) and len(tip) > 2 else "") or is_.get("Title") or is_.get("Id") or ""
        if called and not its.startswith(("plasma-", "tgos-")):
            found.append({"id": item, "name": str(called)[:80], "icon": icon or is_.get("IconName") or "", "pid": pid, "unit": its, "file": file})
    return sorted(found, key=lambda it: it["name"].lower())


def wakes(item: str, ask=call) -> bool:
    """Asks it for its window, as a click on its icon does. False: it has no answer to that, only a menu."""
    from gi.repository import GLib
    name, slash, path = item.partition("/")
    try:
        ask(name, slash + path, FACE, "Activate", GLib.Variant("(ii)", (0, 0)))
    except GLib.Error:
        return False
    return True
