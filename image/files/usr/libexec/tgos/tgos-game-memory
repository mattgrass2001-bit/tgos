#!/usr/bin/python3 -I
"""While a game runs, nothing of its memory goes into the swap, and no other app takes the memory that it uses (KI-325, D-280).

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
a program: the picture stands still then too. So when less than a tenth of the swap is free, this program looks at the apps that are growing, and among them at the one that has grown most since the
swap was half full. If it has grown by more in about ten seconds than what is left, it may take what is left and no more. What is left is the free swap, for what it holds packed, and the memory
that can be had without the files that are mapped into the memory of the game and of KDE, as their code is. The limit follows when more or less is left for another reason. An app that stops before
that lives on; one that goes on is ended by the kernel at this limit, while the game still has most of its files. The limit goes away after a minute, when there is room again, and with the game.

Before the PC sleeps the graphics driver moves the card's memory into the main memory, so everything may go into the swap then: /usr/lib/systemd/system-sleep/tgos-game-memory.

Not covered: games that Steam did not start through systemd (other launchers, Steam as a Flatpak), and a Flatpak program that was added to Steam, which moves into a group of its own. A game's
files are not covered as long as the swap has room: they are read again from the disk when the kernel needed their place. A game that was left open but goes on working counts as played. What takes
memory outside of the person's apps (a virtual machine of the system's, a container, a service) gets no limit. A game that this program does not know is an app like the others: while a game of
Steam's is played beside it, it can get a limit too.

To switch it off for one user, in this order: `systemctl --user stop tgos-game-memory.service`, then `systemctl --user mask tgos-game-memory.service`. (`mask --now` hides the unit's last
command first, so a running game would keep the setting, and an app its limit.) To switch it on again: `unmask`. It starts with the next game. Whoever sets MemorySwapMax=0 for a game himself has to do this too:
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
LAST = 10                # seconds back that an app's growth is looked at when the swap is nearly full
FADES = 0.5 ** (EVERY / TIMES / 360)      # from one look to the next: half of a number is gone after six minutes
MINUTE = 60              # seconds that a limit lasts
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


def in_use(group: Path) -> int:
    """The files that are mapped into these programs' memory, as their own code is: when one of them is taken, the program stops until it has been read again. The kernel's "active" files are not
    these: in a shortage it calls most of them inactive although they were read a second ago (E-561)."""
    stat = numbers(group / "memory.stat")
    return min(stat.get("file_mapped", 0), stat.get("active_file", 0) + stat.get("inactive_file", 0))                       # the first one also counts shared memory, which is no file


def others(apps: Path) -> list[Path]:
    return [group for group in apps.iterdir() if group.is_dir() and not GAME.fullmatch(group.name)]


def uncap(app: Path) -> None:
    """Take away a limit from here. Another value in these files is newer: systemd's, or one that the person has set meanwhile."""
    try:
        for name, value in zip(("memory.max", "memory.swap.max"), os.getxattr(app, CAPPED).decode().split()):
            if read(app / name) == value:
                (app / name).write_text("max")
        os.removexattr(app, CAPPED)
    except OSError:
        pass                                                                                                                # no limit from here, or the group has just ended


def cap(app: Path, memory: int, swap: int) -> list[int]:
    """The app may take so much more memory, and so much more of it may go into the swap. The mark comes first, so that a limit is never left behind."""
    values = [(int(read(app / f"memory.{name}current") or 0) + more) // 4096 * 4096 for name, more in (("", memory), ("swap.", swap))]
    try:
        os.setxattr(app, CAPPED, " ".join(map(str, values)).encode())
        (app / "memory.swap.max").write_text(str(values[1]))
        (app / "memory.max").write_text(str(values[0]))
        return values
    except OSError as e:
        uncap(app)
        if e.errno not in (errno.ENOENT, errno.ENODEV) and app.name not in told:
            told.add(app.name)
            print(f"{app.name} gets no limit: {e}", flush=True)
        return []


class Last:
    """The last tenth of the swap."""
    def __init__(self) -> None:
        self.half: dict[Path, int] | None = None                                                                            # the size of each app when half of the swap was used
        self.looks: list[tuple[float, float, dict[Path, int]]] = []                                                         # every two seconds for ten seconds: when, what was left, and the size of each app
        self.files: dict[Path, float] = {}                                                                                  # the files that each game and KDE use
        self.capped: dict[Path, tuple[float, int, list[int]]] = {}                                                          # the apps with a limit: since when, how much each had grown, and the limit

    def lift(self, app: Path, why: str) -> None:
        del self.capped[app]
        uncap(app)
        if app.exists():
            print(f"{app.name} has no limit any more: {why}", flush=True)

    def renew(self, app: Path, left: int, into_swap: int, much: int) -> None:
        """What is left changes: the kernel puts other programs into the swap, a program is closed, the game needs more of its files. The limit follows, but not what the app has taken itself."""
        since, grown, values = self.capped[app]
        now = [read(app / "memory.max"), read(app / "memory.swap.max")]
        if not all(x in ("max", str(value)) for x, value in zip(now, values)):
            return                                                                                                          # somebody has set another one
        may = values[0] - int(read(app / "memory.current") or 0) + min(values[1] - int(read(app / "memory.swap.current") or 0), into_swap)
        if "max" in now or not -much // 2 <= left - may <= much:
            uncap(app)
            if values := cap(app, left - into_swap, into_swap):
                self.capped[app] = since, grown, values

    def look(self, apps: Path, played: list[Path]) -> None:
        m, now = {name: size * 1024 for name, size in numbers(PROC / "meminfo").items()}, time.monotonic()
        free, swap, much = m["SwapFree"], m["SwapTotal"], m["MemTotal"] // 512
        if not played or free * 2 > swap:
            self.half, self.files = None, {}
            for app in list(self.capped):
                self.lift(app, "the swap has room again" if played else "no game is played")
            return
        packed = min(4096 * numbers(PROC / "vmstat").get("nr_zspages", 0) / max(swap - free, 1), 1)                         # the memory that a byte in zram takes
        memory = m["MemAvailable"] + m.get("GPUReclaim", 0) - free * packed
        rest = memory + free
        # Those that the kernel has just taken are missed, so they still count. (KDE's own programs are in session.slice.)
        self.files = {group: max(in_use(group), self.files.get(group, 0) * FADES) for group in (*played, apps.parent / "session.slice")}
        memory -= min(sum(self.files.values()), m["MemAvailable"])
        left = max(int(memory + free), much)
        into_swap = min(free, left - much)
        if self.half is None:
            self.half = {app: needs(app) for app in others(apps)}
        if free * 4 > swap:
            self.looks = []
        elif not self.looks or now - self.looks[-1][0] >= EVERY:
            self.looks = [x for x in self.looks if now - x[0] <= LAST] + [(now, rest, {app: needs(app) for app in others(apps)})]
        for app, (since, grown, _) in list(self.capped.items()):
            if why := "the swap has room again" if free * 8 > swap else "a minute is over" if now - since > MINUTE else "there is room again" if left > 2 * grown else "":
                self.lift(app, why)
            else:
                self.renew(app, left, into_swap, much)
        if not self.looks or free * 10 > swap or (taken := self.looks[0][1] - rest) < much // 4:                            # mostly this: nobody took much
            return
        (since, _, sizes), half = self.looks[0], self.half
        grew = {app: needs(app) - sizes.get(app, 0) for app in others(apps)}
        growing = [app for app in grew if grew[app] > taken / 8]
        most = max(growing, key=lambda app: sizes.get(app, 0) + grew[app] - half.get(app, 0), default=None)                 # the one that fills the memory, not one that takes a little beside it
        if most and grew[most] > max(memory + free, taken / 2) and read(most / "memory.max") == read(most / "memory.swap.max") == "max":
            if values := cap(most, left - into_swap, into_swap):
                self.capped[most] = now, grew[most], values
                print(f"{most.name} has grown by {grew[most] // MIB} MiB in {now - since:.0f} s, and {left // MIB} MiB are left: it may take that and no more", flush=True)


def on() -> int:
    apps, last, seen, swap = apps_slice(), time.monotonic(), {}, Last()
    for app in others(apps):
        uncap(app)
    print(f"a game runs: it stays out of the swap while it needs {room() // MIB} MiB at most", flush=True)
    while time.monotonic() - last < GRACE:
        held = look(apps, seen)
        played = [game for game in held if time.monotonic() - seen[game][2] < IDLE]                                         # not a small one that was left open
        for _ in range(TIMES):
            time.sleep(EVERY / TIMES)
            for game in held:
                let(game, "0")
            swap.look(apps, played)
        if a_game_runs(apps):
            last = time.monotonic()
    return 0


def off() -> int:
    apps = apps_slice()
    for game in games(apps):
        let(game, "max")
    for app in others(apps):
        uncap(app)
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
