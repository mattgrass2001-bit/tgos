#!/usr/bin/python3
"""How much a flood of notices costs the desktop: python3 bench/noticeperf.py [--limit-wait MS] [--limit-each MS]

It sends notices with two buttons over the session bus, first single ones and then 10, 30 and 100 at once, and asks the desktop for an answer all the while. The longest wait is how long the
bar, the menu and every other notice stood still. The time of the processor is that of plasmashell. It ends with 1 when a limit is passed: the numbers of one PC say nothing about another one,
so the limits are wide, and a change is judged by two runs on the same PC. Needs only python3-gobject, which the image has. Nothing is changed; the notices are of a made-up program and stay
in the list until somebody clears it."""
import argparse
import os
import sys
import time

NAME, PATH = "org.freedesktop.Notifications", "/org/freedesktop/Notifications"
ROUNDS = 1, 1, 1, 10, 30, 100


def judge(rounds: list[dict], wait: float, each: float) -> list[str]:
    """What is above a limit. The first notice is no measure: Qt reads the files for it."""
    wrong = [f"{r['count']} notices: the desktop stood still for {r['wait']:.0f} ms, the limit is {wait:.0f}" for r in rounds[1:] if r["wait"] > wait]
    # what one notice takes is mostly its movement on the screen, which ten of them share
    alone = min((r["cpu"] for r in rounds[1:] if r["count"] == 1), default=0)
    more = [(r["count"], (r["cpu"] - alone) / r["count"]) for r in rounds if r["count"] >= 10]
    return wrong + [f"{count} notices: {cost:.0f} ms of the processor for each, the limit is {each:.0f}" for count, cost in more if cost > each]


def measure(rounds=ROUNDS) -> list[dict]:
    from gi.repository import Gio, GLib
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    pid = bus.call_sync("org.freedesktop.DBus", "/", "org.freedesktop.DBus", "GetConnectionUnixProcessID", GLib.Variant("(s)", (NAME,)), None, 0, 5000, None).unpack()[0]
    tick = 1000 / os.sysconf("SC_CLK_TCK")

    def cpu() -> float:
        with open(f"/proc/{pid}/stat") as f:
            return sum(map(int, f.read().rsplit(")", 1)[1].split()[11:13])) * tick

    def memory() -> int:
        with open(f"/proc/{pid}/status") as f:
            return int(next(line for line in f if line.startswith("VmRSS")).split()[1]) // 1024

    def answer() -> float:
        start = time.monotonic()
        bus.call_sync(NAME, PATH, NAME, "GetServerInformation", None, None, 0, 60000, None)
        return (time.monotonic() - start) * 1000

    def send(number: int) -> None:
        words = "The words of this notice are a little longer than one line of it."
        hints = {"desktop-entry": GLib.Variant("s", ("steam", "org.kde.dolphin", "org.kde.ark", "org.tgos.Dashboard")[number % 4])}
        what = GLib.Variant("(susssasa{sv}i)", (f"Program {number % 7}", 0, "input-gaming", f"Notice {number}", words, ["default", "Open", "a", "Show details", "b", "Later"], hints, 5000))
        bus.call_sync(NAME, PATH, NAME, "Notify", what, None, 0, 60000, None)

    done = []
    for count in rounds:
        before, start, wait = cpu(), time.monotonic(), 0.0
        for number in range(count):
            send(number)
        while time.monotonic() - start < 3 + count / 20:
            wait = max(wait, answer())
            time.sleep(0.02)
        done.append({"count": count, "cpu": cpu() - before, "wait": wait, "memory": memory()})
        print(f"{count:4} notices: {done[-1]['cpu']:5.0f} ms of the processor, longest wait {wait:4.0f} ms, memory {done[-1]['memory']} MB", flush=True)
    return done


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--limit-wait", type=float, default=250, metavar="MS", help="the longest that the desktop may stand still (default: 250)")
    p.add_argument("--limit-each", type=float, default=50, metavar="MS", help="the processor's time for each notice of a flood (default: 50)")
    a = p.parse_args()
    wrong = judge(measure(), a.limit_wait, a.limit_each)
    print("\n".join(wrong) or "within the limits")
    sys.exit(bool(wrong))
