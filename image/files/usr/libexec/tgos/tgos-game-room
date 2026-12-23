#!/usr/bin/python3 -I
"""While a game runs, its memory stays where it is, and an app that starts to take all the memory pays for that itself (KI-325, D-280).

Why. When one program takes more and more memory, the kernel takes it back from all programs in turn. It does not ask which one is growing, so the running game goes into the
swap, and the picture stands still until the kernel ends a program. On 2026-12-22 a script took 27 of 31.5 GiB during a match: seven eighths of the game lay in the swap (E-560).

How. The unit tgos-game-room.service runs `on` while a game of Steam's runs. Every second or two it does this:
  1. Nothing of the game may go into the swap (memory.swap.max), as long as the games need 60 % of the memory at most. A larger game may go there as before: the kernel would have to end it.
  2. An eighth of the memory (4 GiB at most) is a reserve for the game. Every other app may have "what it has, plus what is free beyond the reserve" (memory.high). An app that wants more
     has to put memory of its own into the swap, and the kernel slows it down.
  3. When the reserve is touched, the app that has grown most since the game started gives memory back. What an app had when the game started stays, and so does an eighth of the memory.
  4. The person is told once about an app that is really slowed down.
Nothing is ended here. A program that never stops fills the swap too, and then the kernel ends it, as before.
Steam, other launchers and games have no limit. When the last game has ended, or this program has, `off` takes all limits away.

Not covered: games that Steam did not start through systemd (other launchers, Steam as a Flatpak), and what does not lie in this person's app.slice: the desktop itself, containers, system
services, test machines of libvirt, a login by SSH, another person's programs. A game that is only left open counts as a running game.

To switch it off for one user, in this order: `systemctl --user stop tgos-game-room.service`, then `systemctl --user mask tgos-game-room.service`. (`mask --now` hides the unit's
stop command first, so limits could stay until the next login.) To switch it on again: `unmask`. It starts with the next game.
"""
import errno
import os
import re
import subprocess
import sys
import time
from pathlib import Path

CGROUP = Path("/sys/fs/cgroup")
OWN = Path("/proc/self/cgroup")
MEMINFO = Path("/proc/meminfo")
MIB = 1 << 20
MOST_RESERVE = 4096 * MIB
STEP = 512 * MIB         # an app gives back this much at a time: the write waits until it has, and nothing else is looked at meanwhile
CLOSE = 32 * MIB         # a limit that is nearly right is not written again
SLOWED = 20              # per cent of the last ten seconds in which nothing of an app went on for lack of memory: then the person is told
GRACE = 10               # seconds without a game before the limits go
GAME = re.compile(r"app-steam-app[^/]*\.scope")
# Games run inside these, so they have no limit: Steam (also by Bazzite's entry for Big Picture), the other launchers that TGOS knows (src/tgos/launchers.py), and programs that are a game or
# run one. KDE names an app's group after its desktop file.
RUN_GAMES = ("steam", "bazzite-steam-bpm", "com.valvesoftware.Steam", "heroic", "com.heroicgameslauncher.hgl", "net.lutris", "com.usebottles.bottles", "com.epicgames.launcher", "io.itch.itch",
             "io.github.sharkwouter.Minigalaxy", "faugus-launcher", "io.github.Faugus.faugus-launcher", "org.prismlauncher.PrismLauncher", "com.mojang.Minecraft", "org.vinegarhq.Sober",
             "net.rpcs3.RPCS3", "net.retrodeck.retrodeck", "org.libretro.RetroArch", "org.DolphinEmu.dolphin-emu", "info.cemu.Cemu", "app.xemu.xemu", "net.pcsx2.PCSX2", "io.github.ryubing.Ryujinx",
             "net.shadps4.shadPS4", "io.github.stella_emu.Stella", "org.duckstation.DuckStation", "org.ppsspp.PPSSPP")
FREE = re.compile(r"app-(flatpak-)?(%s)[-@.].*" % "|".join(re.escape(x) for x in RUN_GAMES))
told: set[str] = set()


def fail(text: str) -> SystemExit:
    return SystemExit(f"tgos-game-room: {text}")


def apps_slice() -> Path:
    """app.slice of this user's systemd: the folder that this unit's own group lies in."""
    own = re.search(r"^0::(/.*/app\.slice)/tgos-game-room\.service$", OWN.read_text(), re.M)
    if not own:
        raise fail("not started by its unit")
    return Path(f"{CGROUP}{own[1]}")


def note() -> Path:
    """The groups that have had a limit. The unit keeps this folder until the person logs out; `off` removes the file when all limits are gone."""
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
    except OSError as e:
        if e.errno not in (errno.ENOENT, errno.ENODEV) and path.parent.name not in told:                                    # those two: the app has just ended
            told.add(path.parent.name)
            print(f"no limit for {path.parent.name}: {e}", flush=True)


def meminfo() -> dict:
    return {k: int(v.split()[0]) * 1024 for k, v in (line.split(":", 1) for line in MEMINFO.read_text().splitlines()) if v.split()[0].isdecimal()}


def stat(group: Path) -> dict:
    """memory.stat of a group; empty when it is gone."""
    try:
        return {k: int(v) for k, v in (line.split() for line in (group / "memory.stat").read_text().splitlines())}
    except OSError:
        return {}


def slowed(group: Path) -> bool:
    try:
        full = re.search(r"^full avg10=(\d+)", (group / "memory.pressure").read_text(), re.M)
    except OSError:
        return False
    return bool(full) and int(full[1]) >= SLOWED


def runs(game: Path) -> bool:
    """systemd can keep the empty group of a game that has ended, so a group without a process does not count."""
    try:
        return "populated 1" in (game / "cgroup.events").read_text().splitlines()
    except OSError:
        return False


def a_game_runs(apps: Path) -> bool:
    return any(runs(group) for group in apps.iterdir() if GAME.fullmatch(group.name))


def tell(name: str) -> None:
    """One notification. Nothing here waits for long: the next look is due."""
    app = re.sub(r"^app-(flatpak-)?|[-@][^-@]*\.(scope|service|slice)$", "", name).replace(r"\x2d", "-").replace(r"\x20", " ")
    try:
        said = subprocess.run(["systemctl", "--user", "show", "--property=Description", "--value", "--", name], capture_output=True, text=True, timeout=2).stdout.strip()
        subprocess.Popen(["notify-send", "--app-name=TGOS", "--icon=applications-games", f"{said if said and said != name else app} is slowed down",
                          "It wants more memory than is left beside the running game. It goes on when the game ends. Close it if you do not need it."], stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f"no notification about {name}: {e}", flush=True)


class Room:
    def __init__(self, apps: Path, noted: Path):
        self.apps, self.noted = apps, noted
        self.total = meminfo()["MemTotal"]
        self.least = self.total // 8
        self.reserve = min(self.least, MOST_RESERVE)
        self.floor: dict[str, int] = {}                                                                                     # what an app keeps in any case
        self.ours: set[str] = set()
        self.others: set[str] = set()                                                                                       # groups that somebody else has given a limit
        self.held: set[str] = set()
        self.slow: set[str] = set()

    def is_ours(self, group: Path) -> bool:
        """Whether this program sets the group's limits. It is noted before the first limit, so that `off` finds it."""
        name = group.name
        if name in self.ours:
            return True
        if name in self.others:
            return False
        if number(group / "memory.high") is not None or number(group / "memory.swap.max") is not None:
            self.others.add(name)
            return False
        self.ours.add(name)
        with self.noted.open("ab") as f:
            f.write(os.fsencode(name) + b"\n")
        return True

    def keep(self, games: list[Path]) -> int:
        """The games stay out of the swap while they are not too large. Returns how much of their files they use."""
        of = {game: stat(game) for game in games}
        need = sum(s.get("anon", 0) + s.get("shmem", 0) + (number(game / "memory.swap.current") or 0) for game, s in of.items())
        for game in games:
            if self.is_ours(game):
                swap = None if need > self.total * 6 // 10 else 0
                if number(game / "memory.swap.max") != swap:                                                                # systemd writes "max" each time a unit's share of the processor changes
                    write(game / "memory.swap.max", "max" if swap is None else swap)
        return min(sum(s.get("active_file", 0) for s in of.values()), self.least)

    def hold(self, apps: list[Path], spare: int) -> bool:
        """The other apps' limits. True when an app had to give memory back."""
        has = {group: n for group in apps if self.is_ours(group) and (n := number(group / "memory.current")) is not None}
        self.floor = {group.name: self.floor.get(group.name, max(self.least, n)) for group, n in has.items()}
        most = max(has, key=lambda group: has[group] - self.floor[group.name], default=None)
        gives = spare < 0 and most is not None and has[most] > self.floor[most.name]
        for group, n in has.items():
            may = max(self.floor[group.name], n + (max(spare, -STEP) if gives and group == most else max(spare, 0)))
            now = number(group / "memory.high")
            if now is None or abs(may - now) >= CLOSE:
                write(group / "memory.high", may)
            if n > self.least and n + CLOSE > may:
                if group.name not in self.held:
                    self.held.add(group.name)
                    print(f"{group.name} has {n // MIB} MiB and may not have more while a game runs", flush=True)
                if group.name not in self.slow and slowed(group):
                    self.slow.add(group.name)
                    tell(group.name)
        return gives

    def look(self) -> float:
        """One round. Returns the seconds until the next one."""
        groups = [group for group in self.apps.iterdir() if group.is_dir() and group.name != "tgos-game-room.service"]
        self.ours &= {group.name for group in groups}                                                                       # one that has ended; a new one of the same name is a new one
        files = self.keep([group for group in groups if GAME.fullmatch(group.name)])
        spare = meminfo()["MemAvailable"] - files - self.reserve
        gave = self.hold([group for group in groups if not FREE.fullmatch(group.name.replace(r"\x2d", "-"))], spare)
        return 0.2 if gave else 1 if spare < 2 * self.reserve else 2


def on() -> int:
    apps = apps_slice()
    all_limits_go(apps)                                                                                                     # those of a run before this one whose `off` could not end
    room, last = Room(apps, note()), time.monotonic()
    print(f"a game runs: other apps leave it {room.reserve // MIB} MiB of free memory", flush=True)
    while time.monotonic() - last < GRACE:
        time.sleep(room.look())
        if a_game_runs(apps):
            last = time.monotonic()
    return 0


def all_limits_go(apps: Path) -> None:
    try:
        names = {os.fsdecode(name) for name in note().read_bytes().split(b"\n") if name}
    except FileNotFoundError:
        return
    for name in names:
        if (apps / name).is_dir():
            write(apps / name / "memory.high", "max"); write(apps / name / "memory.swap.max", "max")
    note().unlink()


def off() -> int:
    apps = apps_slice()
    all_limits_go(apps)
    ended_by_itself = (os.environ.get("EXIT_CODE"), os.environ.get("EXIT_STATUS")) == ("exited", "0")
    return 1 if ended_by_itself and a_game_runs(apps) else 0                                                                # a game started in the last moment: a failure starts the unit again


def main(argv: list[str]) -> int:
    if argv[1:] == ["on"]:
        return on()
    if argv[1:] == ["off"]:
        return off()
    print("usage: tgos-game-room on|off", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
