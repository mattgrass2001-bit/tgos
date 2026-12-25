"""Does a program fill the screen on which the desktop shows its notices, although the person works on another screen?

Plasma holds an ordinary notice back (its property Inhibited) only while the window in front fills a screen. With two screens a game can fill the one with the taskbar while the person types in a
chat on the other: then nothing is held back, and the notice appears below the game, where nobody sees it before its time is over. So whoever shows an ordinary notice asks here too:
tgos.dashboard.notice, and the image's helper that shows the notices of programs without a window, which runs this file.

KWin knows the answer: it puts a window that fills a screen above the ordinary notices, unless another window of the same screen is in front of it (KWin 6.8.4: Window::belongsToLayer,
Window::isActiveFullScreen), and tells everybody the layer of each window. Only if there is such a window, Plasma is asked on which screen its notices appear. Both are only read, no script is loaded
into KWin. Measured with 13 windows open, the answers took KWin 2 ms, in pieces of half a millisecond at most, and Plasma 3 ms. A game may be running, so whoever is told "yes" asks again after
AGAIN seconds only.
This file loads nothing else of TGOS.
"""
from __future__ import annotations

import json
import sys

AGAIN = 15            # seconds
KWIN = "org.kde.KWin"
GET = "org.freedesktop.DBus.Properties", "Get"
NOTICES = 4           # KWin's layer for ordinary notices (src/effect/globals.h, NotificationLayer); a window that fills its screen is in the one above
# The screen of the taskbar that holds the notices, chosen as Plasma chooses it (applets/notifications/global/Globals.qml, ratePlasmoids), and what the person calls an activity.
WHERE = """const rank = {left: 1, right: 2, top: 3, bottom: 4};
let best = null, most = -1;
for (const p of panels()) {
  const n = (rank[p.location] || 0) + (p.screen === 0);
  if (n > most && p.screen >= 0 && p.widgets("org.kde.plasma.systemtray").concat(p.widgets("org.kde.plasma.notifications")).length) { most = n; best = screenGeometry(p.screen); }
}
print(JSON.stringify([best, currentActivity()]));"""


def covered(ask) -> bool:
    """ASK(service, path, interface, method, *texts) gives the first value of the answer, as asker() does. False also if nobody answers: another desktop than Plasma, or none yet."""
    try:
        windows = dict.fromkeys(m.partition("_")[2] for m in ask(KWIN, "/WindowsRunner", "org.kde.krunner1", "Match", ""))         # with no word to look for: all of them, and the desktops
        full = [w for w in (ask(KWIN, "/KWin", KWIN, "getWindowInfo", x) for x in windows if x.startswith("{")) if w.get("fullscreen") and not w["minimized"] and w["layer"] > NOTICES]
        if not full or ask(KWIN, "/KWin", *GET, KWIN, "showingDesktop"):          # "Peek at Desktop" has moved all windows away
            return False
        screen, activity = json.loads(ask("org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell", "evaluateScript", WHERE))
        desktop = ask(KWIN, "/VirtualDesktopManager", *GET, "org.kde.KWin.VirtualDesktopManager", "current")
        return any(screen["left"] <= w["x"] + w["width"] / 2 < screen["right"] and screen["top"] <= w["y"] + w["height"] / 2 < screen["bottom"]
                   and desktop in (w["desktops"] or [desktop]) and activity in (w.get("activities") or [activity]) for w in full)       # an empty list: on all of them
    except Exception as exc:  # noqa: BLE001 - nobody there, or an answer of another shape: a notice goes its way as if there were one screen, and the journal says so
        print(f"tgos: the desktop didn't say whether a program covers its notices: {type(exc).__name__}: {exc}", file=sys.stderr)
        return False


def asker(bus, Gio, GLib):
    def ask(service, path, interface, method, *texts):
        answer = bus.call_sync(service, path, interface, method, GLib.Variant(f"({'s' * len(texts)})", texts), None, Gio.DBusCallFlags.NONE, 10000, None).get_child_value(0)
        if method == "Match":                               # only the name of each match: the pictures in it take Python a tenth of a second
            return [answer.get_child_value(i).get_child_value(0).get_string() for i in range(answer.n_children())]
        return answer.unpack()
    return ask


def main() -> int:
    """0: yes. 1: no."""
    from gi.repository import Gio, GLib
    return 0 if covered(asker(Gio.bus_get_sync(Gio.BusType.SESSION, None), Gio, GLib)) else 1


if __name__ == "__main__":
    sys.exit(main())
