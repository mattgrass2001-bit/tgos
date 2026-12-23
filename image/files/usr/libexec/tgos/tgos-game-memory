#!/usr/bin/python3 -I
"""While a game runs, nothing of its memory goes into the swap, and no program takes the last of it (KI-325, D-280).

Why. When one program takes more and more memory, the kernel takes it back from all programs in turn. It does not ask which one is growing, so the running game goes into the
swap, and the picture stands still for seconds until the kernel ends a program. On 2026-12-22 seven eighths of a game lay there (E-560).

How. The unit tgos-game-memory.service runs `on` while a game of Steam's runs. It looks at the control groups of these games and says for each whether its memory may go into the swap
(memory.swap.max "max", the kernel's own value) or not ("0"). It may not while both of these hold:
- The games fit. What the kernel and the graphics driver hold is taken off the PC's memory, and a fifth of the memory, 2.5 GiB at least, stays for the desktop and the other programs. Without a
  way out the kernel would have to end a larger game instead.
- The game is played. One that has used less than a fifth of one processor core for five minutes was only left open, and the programs in use need the memory more. A game with less than a tenth
  of the memory takes little from them and counts as played, because a card game needs no more of the processor than that.
The other programs give up memory first, and one that never stops is ended by the kernel sooner. So that it is not the game: the game's processes get the score 100 for that choice, where a
person's other programs have 200 (KDE's window manager and panel get 100 from their own units). `off` puts the setting for the swap back.

The end of a shortage. Once the swap is full the kernel can only take the files that the programs read, among them the game's, and for some seconds it takes them again and again before it ends
a program: the picture stands still then too. So when less than a tenth of the swap is free, this program looks at how much each app has grown in about the last ten seconds. An app that has grown by
more than what is left (the free swap, and the files that are not the game's) would have the rest within ten seconds. It may take a 128th of the PC's memory more and nothing after that. If it
goes on, the kernel ends it at this limit while the game still has its files. If it stops growing, it lives on. The limit goes away when the swap has room again, after a minute, and with the
game.

Before the PC sleeps the graphics driver moves the card's memory into the main memory, so everything may go into the swap then: /usr/lib/systemd/system-sleep/tgos-game-memory.

Not covered: games that Steam did not start through systemd (other launchers, Steam as a Flatpak), and a Flatpak program that was added to Steam, which moves into a group of its own. A game's
files are not covered either: they are read again from the disk when the kernel needed their place. A game that was left open but goes on working counts as played.

To switch it off for one user, in this order: `systemctl --user stop tgos-game-memory.service`, then `systemctl --user mask tgos-game-memory.service`. (`mask --now` hides the unit's last
command first, so a running game would keep the setting.) To switch it on again: `unmask`. It starts with the next game. Whoever sets MemorySwapMax=0 for a game himself has to do this too:
a 0 is taken for this program's. Any other amount stays.
"""
import errno
import os
import re
import sys
import time
from pathlib import Path

CGROUP = Path("/sys/fs/cgroup")
PROC = Path("/proc")
MIB = 1 << 20
EVERY = 2                # seconds between two looks
TIMES = 8                # how often the setting itself is looked at in this time: systemd writes "max" whenever it changes another setting of the game, such as its share of the processor
GRACE = 10               # seconds without a game before the program ends
PLAYED = 0.2             # of one processor core
IDLE = 300               # seconds with less than that: the game is only left open
LAST = 10                # seconds back that an app's growth is looked at when the swap is full
CAPPED = "user.tgos.capped"                                                                                                 # the mark of a group with a limit from here
GAME = re.compile(r"app-steam-app[^/]*\.scope")
told: set[str] = set()


def apps_slice() -> Path:
    """app.slice of this user's systemd: the folder that this unit's own group lies in."""
    own = re.search(r"^0::(/.*/app\.slice)/tgos-game-memory\.service$", (PROC / "self/cgroup").read_text(), re.M)
    if not own:
        raise SystemExit("tgos-game-memory: not started by its unit")
    return Path(f"{CGROUP}{own[1]}")


def read(path: Path) -> str:
    """A file of a control group or a process; empty when that is gone."""
    try:
        return path.read_text().strip()
    except OSError:
        return ""


def numbers(path: Path) -> dict[str, int]:
    """The lines "name number" or "name: number kB" of a file."""
    return {name: int(value) for name, value in re.findall(r"^(\w+):? +(\d+)(?: kB)?$", read(path), re.M)}


def games(apps: Path) -> list[Path]:
    return sorted(group for group in apps.iterdir() if GAME.fullmatch(group.name))


def a_game_runs(apps: Path) -> bool:
    """systemd can keep the empty group of a game that has ended, so a group without a process does not count."""
    return any(numbers(game / "cgroup.events").get("populated") for game in games(apps))


def needs(game: Path) -> int:
    """The memory that a game cannot get back from the disk, wherever it lies now."""
    stat = numbers(game / "memory.stat")
    return stat.get("anon", 0) + stat.get("shmem", 0) + int(read(game / "memory.swap.current") or 0)


def room() -> int:
    """What the games may need and still stay out of the swap. The kernel's and the driver's part is the memory that is not free, not a program's, not a file, not zram's own store and not a page
    that the graphics driver keeps although it does not need it."""
    m = numbers(PROC / "meminfo")
    system = m["MemTotal"] - sum(m[x] for x in ("MemFree", "Buffers", "Cached", "AnonPages", "SReclaimable")) - 4 * numbers(PROC / "vmstat").get("nr_zspages", 0) - m.get("GPUReclaim", 0)
    return (m["MemTotal"] - max(system, 0) - max(m["MemTotal"] // 5, 2560 * 1024)) * 1024


def let(game: Path, value: str) -> None:
    """What may go into the swap: "max" or "0". Another value is somebody else's setting and stays."""
    file = game / "memory.swap.max"
    if read(file) == {"max": "0", "0": "max"}[value]:
        try:
            file.write_text(value)
        except OSError as e:
            if e.errno not in (errno.ENOENT, errno.ENODEV) and game.name not in told:                                       # those two: the game has just ended
                told.add(game.name)
                print(f"{game.name} is not kept out of the swap: {e}", flush=True)


def spare(game: Path) -> None:
    """The score 100 for processes with the 200 of a person's programs. Another score was given on purpose, and a process that does not allow it keeps its own."""
    for pid in read(game / "cgroup.procs").split():
        if read(PROC / pid / "oom_score_adj") == "200":
            try:
                (PROC / pid / "oom_score_adj").write_text("100")
            except OSError:
                pass


def look(apps: Path, seen: dict[Path, tuple[int, float, float]]) -> list[Path]:
    """One round; the answer is the games that stay out of the swap. `seen` holds for each game its processor time at the last look, when that was, and when the game was last at work."""
    now, need, little = time.monotonic(), {}, numbers(PROC / "meminfo")["MemTotal"] * 1024 // 10
    for game in games(apps):
        spare(game)
        used = numbers(game / "cpu.stat").get("usage_usec", 0)
        before, at, worked = seen.get(game, (used, now, now))
        if used - before > PLAYED * 1_000_000 * (now - at):
            worked = now
        seen[game] = used, now, worked
        size = needs(game)
        if now - worked < IDLE or size < little:
            need[game] = size
        elif f"idle {game.name}" not in told:
            told.add(f"idle {game.name}")
            print(f"{game.name} is only left open: it may go into the swap while it does nothing", flush=True)
    most = room()
    fit = sum(need.values()) <= most
    if not fit and "large" not in told:
        told.add("large")
        print(f"the games need {sum(need.values()) // MIB} MiB, and only {most // MIB} MiB can stay out of the swap: they may go there", flush=True)
    for game in seen:
        let(game, "0" if fit and game in need else "max")
    return list(need) if fit else []


def write(file: Path, value: str) -> None:
    try:
        file.write_text(value)
    except OSError:
        pass                                                                                                                # the group has just ended


def others(apps: Path) -> list[Path]:
    return [group for group in apps.iterdir() if group.is_dir() and not GAME.fullmatch(group.name)]


def uncap(apps: Path) -> None:
    for app in others(apps):
        try:
            os.getxattr(app, CAPPED)
            write(app / "memory.max", "max")
            write(app / "memory.swap.max", "max")
            os.removexattr(app, CAPPED)
        except OSError:
            pass                                                                                                            # nearly all of them: no limit from here


def cap(app: Path, more: int) -> None:
    """The app may take so much more memory, and nothing more of it goes into the swap."""
    try:
        os.setxattr(app, CAPPED, b"1")
    except OSError:
        return
    write(app / "memory.swap.max", read(app / "memory.swap.current"))
    write(app / "memory.max", str(int(read(app / "memory.current") or 0) + more))


class Last:
    """The last tenth of the swap."""
    def __init__(self) -> None:
        self.looks: list[tuple[float, int, dict[Path, int]]] = []                                                           # every two seconds for ten seconds: when, what was left, and the size of each app
        self.capped = 0.0                                                                                                   # when the last limit was set

    def look(self, apps: Path, held: list[Path]) -> None:
        m, now = {name: size * 1024 for name, size in numbers(PROC / "meminfo").items()}, time.monotonic()
        left, much = m["SwapFree"] + m["MemAvailable"], m["MemTotal"] // 512
        if not held or m["SwapFree"] * 4 > m["SwapTotal"]:
            self.looks = []
        elif not self.looks or now - self.looks[-1][0] >= EVERY:
            self.looks = [x for x in self.looks if now - x[0] <= LAST] + [(now, left, {app: needs(app) for app in others(apps)})]
        full = bool(self.looks) and m["SwapFree"] * 10 <= m["SwapTotal"]
        if self.capped and (not full or now - self.capped > 60):
            uncap(apps)
            self.capped = 0.0
        if not full or self.looks[0][1] - left < much:                                                                      # mostly this: nobody took much
            return
        since, _, before = self.looks[0]
        grown = {app: needs(app) - before.get(app, 0) for app in others(apps) if read(app / "memory.max") == read(app / "memory.swap.max") == "max"}
        most = max(grown, key=grown.get, default=None)
        left -= min(sum(numbers(game / "memory.stat").get("file", 0) for game in held), m["MemAvailable"])
        if most and grown[most] > max(left, much):
            cap(most, 4 * much)
            self.capped = now
            print(f"{most.name} has grown by {grown[most] // MIB} MiB in {now - since:.0f} s, and {left // MIB} MiB are left: it may take {4 * much // MIB} MiB more", flush=True)


def on() -> int:
    apps, last, seen, swap = apps_slice(), time.monotonic(), {}, Last()
    uncap(apps)
    print(f"a game runs: it stays out of the swap while it needs {room() // MIB} MiB at most", flush=True)
    while time.monotonic() - last < GRACE:
        held = look(apps, seen)
        for _ in range(TIMES):
            time.sleep(EVERY / TIMES)
            for game in held:
                let(game, "0")
            swap.look(apps, held)
        if a_game_runs(apps):
            last = time.monotonic()
    return 0


def off() -> int:
    apps = apps_slice()
    for game in games(apps):
        let(game, "max")
    uncap(apps)
    ended_by_itself = (os.environ.get("EXIT_CODE"), os.environ.get("EXIT_STATUS")) == ("exited", "0")
    return 1 if ended_by_itself and a_game_runs(apps) else 0                                                                # a game started in the last moment: a failure starts the unit again


def main(argv: list[str]) -> int:
    if argv[1:] == ["on"]:
        return on()
    if argv[1:] == ["off"]:
        return off()
    print("usage: tgos-game-memory on|off", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
