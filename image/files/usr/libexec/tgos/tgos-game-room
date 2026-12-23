#!/usr/bin/python3 -I
"""While a game runs, no other app can take the memory that the game needs (KI-325, D-280).

Why. When one program takes more and more memory, the kernel takes it back from all programs in turn. It does not ask which one is growing, so the running game goes into the
swap, and the picture stands still until the kernel ends a program. On 2026-12-22 a script took 27 of 31.5 GiB during a match: seven eighths of the game lay in the swap (E-560).

How. The unit tgos-game-room.service runs `on` while a game of Steam's runs. An eighth of the memory (4 GiB at most) is a reserve that no other app may use up: each app gets the limit
"what it has, plus what is free beyond the reserve", every second again. An app that wants more is slowed down by the kernel (memory.high) and gives up memory of its own. Nothing is
ended. When the game needs more, the limits of large apps sink, by 1 GiB a second at most. An app keeps an eighth of the memory in any case, so most apps never notice.
Games, Steam and other launchers have no limit. When the last game has ended, or this program has, `off` takes all limits away.

Not covered: programs outside app.slice (the desktop itself, containers, system services, test machines of libvirt).

To switch it off for one user, in this order: `systemctl --user stop tgos-game-room.service`, then `systemctl --user mask tgos-game-room.service`. (`mask --now` hides the unit's
stop command first, so limits could stay until the next login.) To switch it on again: `unmask`. It starts with the next game.
"""
import os
import re
import sys
import time
from pathlib import Path

CGROUP = Path("/sys/fs/cgroup")
OWN = Path("/proc/self/cgroup")
MEMINFO = Path("/proc/meminfo")
MIB = 1 << 20
MOST_RESERVE = 4096 * MIB
STEP = 1024 * MIB        # a limit sinks by this much at a time: the write waits until the app has given the memory up
CLOSE = 32 * MIB         # a limit that is nearly right is not written again
GRACE = 10               # seconds without a game before the limits go
GAME = re.compile(r"app-steam-app[^/]*\.scope")
# Games run inside these, so they have no limit: Steam, the other launchers that TGOS knows (src/tgos/launchers.py), and programs that are a game or run one.
RUN_GAMES = ("steam", "com.valvesoftware.Steam", "heroic", "com.heroicgameslauncher.hgl", "net.lutris.Lutris", "com.usebottles.bottles", "com.epicgames.launcher", "io.itch.itch",
             "io.github.sharkwouter.Minigalaxy", "faugus-launcher", "io.github.Faugus.faugus-launcher", "org.prismlauncher.PrismLauncher", "net.rpcs3.RPCS3", "net.retrodeck.retrodeck",
             "org.libretro.RetroArch")
FREE = re.compile(r"app-(flatpak-)?(%s)[-@.].*" % "|".join(re.escape(x) for x in RUN_GAMES))


def fail(text: str) -> SystemExit:
    return SystemExit(f"tgos-game-room: {text}")


def apps_slice() -> Path:
    """app.slice of this user's systemd: the folder that this unit's own group lies in."""
    own = re.search(r"^0::(/.*/app\.slice)/tgos-game-room\.service$", OWN.read_text(), re.M)
    if not own:
        raise fail("not started by its unit")
    return Path(f"{CGROUP}{own[1]}")


def note() -> Path:
    """The groups that have had a limit. systemd makes this folder for the unit and removes it after `off`."""
    folder = os.environ.get("RUNTIME_DIRECTORY")
    if not folder:
        raise fail("not started by its unit (no RUNTIME_DIRECTORY)")
    return Path(folder) / "limited"


def number(path: Path) -> int | None:
    """A value of a control group; None for "max", and when the group is gone."""
    try:
        text = path.read_text().strip()
    except OSError:
        return None
    return int(text) if text.isdecimal() else None


def write(path: Path, value: int | str) -> None:
    try:
        path.write_text(str(value))
    except OSError:
        pass                                                                                                                # the app has just ended


def meminfo() -> dict:
    return {k: int(v.split()[0]) * 1024 for k, v in (line.split(":", 1) for line in MEMINFO.read_text().splitlines()) if v.split()[0].isdecimal()}


def a_game_runs(apps: Path) -> bool:
    """systemd can keep the empty group of a game that has ended, so a group without a process does not count."""
    for group in apps.iterdir():
        if GAME.fullmatch(group.name):
            try:
                if "populated 1" in (group / "cgroup.events").read_text().splitlines():
                    return True
            except OSError:
                pass
    return False


def limit(has: int, spare: int, least: int) -> int:
    """What an app may have: what it has and what is free beyond the reserve. A limit below what it has sinks step by step."""
    return max(least, has + spare, has - STEP)


class Room:
    def __init__(self, apps: Path, noted: Path):
        self.apps, self.noted = apps, noted
        m = meminfo()
        self.least = m["MemTotal"] // 8
        self.reserve = min(self.least, MOST_RESERVE)
        self.swap = m.get("SwapTotal", 0) // 2                                                                              # of one app at most: the rest stays for the others
        self.ours: set[str] = set()
        self.others: set[str] = set()                                                                                       # groups that somebody else has given a limit
        self.held: set[str] = set()

    def may_be_limited(self, group: Path) -> bool:
        name = group.name
        if name in self.ours:
            return True
        if name in self.others or name == "tgos-game-room.service" or not group.is_dir() or FREE.fullmatch(name.replace(r"\x2d", "-")):
            return False
        if number(group / "memory.high") is not None or number(group / "memory.swap.max") is not None:
            self.others.add(name)
            return False
        self.ours.add(name)
        with self.noted.open("a") as f:                                                                                     # first the note, then the limit: `off` must find it
            f.write(name + "\n")
        if self.swap:
            write(group / "memory.swap.max", self.swap)
        return True

    def look(self) -> bool:
        """One round. True when the memory is short, so that the next one should come soon."""
        has = {group: number(group / "memory.current") for group in list(self.apps.iterdir()) if self.may_be_limited(group)}
        self.ours &= {group.name for group, n in has.items() if n is not None}                                              # one that has ended; a new one of the same name is a new one
        spare = meminfo()["MemAvailable"] - self.reserve
        largest = max((n for n in has.values() if n is not None), default=0)
        for group, n in has.items():
            if n is None:
                continue
            may = limit(n, spare if n == largest else max(spare, 0), self.least)                                            # when the reserve is touched, the largest app gives it back
            now = number(group / "memory.high")
            if now is None or abs(may - now) >= CLOSE:
                write(group / "memory.high", may)
            if n > self.least and may < n + CLOSE and group.name not in self.held:
                self.held.add(group.name)
                print(f"{group.name} has {n // MIB} MiB and may not have more while a game runs", flush=True)
        return spare < 2 * self.reserve


def on() -> int:
    apps = apps_slice()
    room, last = Room(apps, note()), time.monotonic()
    print(f"a game runs: {room.reserve // MIB} MiB of the memory stay free of other apps", flush=True)
    while time.monotonic() - last < GRACE:
        time.sleep(1 if room.look() else 2)
        if a_game_runs(apps):
            last = time.monotonic()
    return 0


def off() -> int:
    apps = apps_slice()
    try:
        names = set(note().read_text().splitlines())
    except OSError:
        return 0
    for name in names:
        if (apps / name).is_dir():
            write(apps / name / "memory.high", "max"); write(apps / name / "memory.swap.max", "max")
    return 0


def main(argv: list[str]) -> int:
    if argv[1:] == ["on"]:
        return on()
    if argv[1:] == ["off"]:
        return off()
    print("usage: tgos-game-room on|off", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
