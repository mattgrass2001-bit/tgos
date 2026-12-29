#!/usr/bin/python3 -I
"""While a game runs, nothing of its memory goes into the swap, and no other app takes the memory that it uses (KI-325, D-280).

Why. When one program takes more and more memory, the kernel takes it back from all programs in turn. It does not ask which one is growing, so the running game goes into the
swap, and the picture stands still for seconds until the kernel ends a program. On 2026-12-22 seven eighths of a game lay there (E-560).

How. The unit tgos-game-memory.service runs `on` while a game of Steam's runs. It looks at the control groups of these games and says for each whether its memory may go into the swap
(memory.swap.max "max", the kernel's own value) or not ("0"). It may not while both of these hold:
- The games fit. What the kernel and the graphics driver hold is taken off the PC's memory, and a fifth of the memory, 2.5 GiB at least, stays for the desktop and the other programs. Without a
  way out the kernel would have to end a larger game instead. Two people can be logged in at once, so what the games need that are kept out of the swap for another account is taken off as well.
  Games that were let go come back when they need a 64th of the PC's memory less than the bound (D-479).
- The game is played. One that has used less than a fifth of one processor core for five minutes was only left open, and the programs in use need the memory more. A game with less than a tenth
  of the memory takes little from them and counts as played, because a card game needs no more of the processor than that.
The other programs give up memory first, and one that never stops is ended by the kernel sooner. So that it is not the game: the game's processes get the score 100 for that choice, where a
person's other programs have 200 (KDE's window manager and panel get 100 from their own units). `off` puts the setting for the swap back.

The end of a shortage. Once the swap is full the kernel can only take the files that the programs read, among them the game's, and for some seconds it takes them again and again before it ends
a program: the picture stands still then too. So when less than a tenth of the swap is free, this program looks for the app that fills the memory: one that is growing now and has grown since the swap
was half full. If it has grown by more in about ten seconds than what is left, it may take what is left and no more. What is left is the free swap, for what it holds packed, and the memory that can be
had without the files that are mapped into the memory of the game and of KDE, as their code is. The ones that the kernel has just taken from them count as well, or the limit would grow with each of
them. The limit follows when more or less is left for another reason. An app that stops before that lives on; one that goes on is ended by the kernel at this limit, while the game still has most of its
files. The limit goes away when there is room again, with the game, and after a minute unless nothing is left. If the memory runs out later, the app that fills it gets a new one.
All this goes on for a game that is played and does not fit, too. Two exceptions (D-479): a group in which the kernel would end Steam's client first gets no limit, because a game can need the client. And
when an app has ended and the files that it wrote to /tmp or /dev/shm still fill the memory, another one gets a limit only when it has taken 256 MiB since then.

Before the PC sleeps the graphics driver moves the card's memory into the main memory, so everything may go into the swap then: /usr/lib/systemd/system-sleep/tgos-game-memory.

Not covered: games that Steam did not start through systemd (other launchers, Steam as a Flatpak), and a Flatpak program that was added to Steam, which moves into a group of its own. A game's files
are not covered as long as the swap has room: they are read again from the disk when the kernel needed their place. Of a game with several processes that use different files only those of the largest
count. A game that was left open but goes on working counts as played. What takes memory outside of the person's apps (a virtual machine of the system's, a container, a service) gets no limit. Neither
does an app that takes less than about 0.4 MiB each second on a PC with 32 GiB (half of that with 16). What a program takes through the graphics driver belongs to no group: it is only said in the
journal. Two of Steam's apps at once that do not fit together may both go into the swap, and neither gets a limit, also when one of them is a tool that fills the memory: a game that has just been started
beside one that was left open looks the same, and it would get the limit (KI-566). When Steam's own group fills the memory and its client is the largest process there, the shortage goes on without a limit;
and the kernel can still end the client when it comes to a choice among all programs. A game that this program does not know is an app like the others: while a game of Steam's is
played beside it, it can get a limit too.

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
MISSED = 120             # seconds until half of the files that the kernel has taken from the game are forgotten
NEXT = 0.5               # seconds that the kernel takes files of the game although an app has a limit, until a second app gets one
MINUTE = 60              # seconds that a limit lasts, longer when nothing is left
SMALL = 256 * MIB        # what an app may take without a limit after files that an ended app has left behind have filled the memory
CAPPED = "user.tgos.capped"                                                                                                 # the mark of a group with a limit from here
GAME = re.compile(r"app-steam-app[^/]*\.scope")
told: set[str] = set()
# KI-566, tried and left out: when Steam's apps do not fit together, the one that grew most in the last looks is left out. The rest is held, and the one that is left out can get a limit
# if one of the others has a tenth of the memory. A game that is started beside one that was left open is the one that grows most (simulation/second.py).
need_at: list[tuple[float, dict[Path, int]]] = []
out: set[Path] = set()


def apps_slice() -> Path:
    """app.slice of this user's systemd: the folder that this unit's own group lies in."""
    own = re.search(r"^0::(/.*/app\.slice)/tgos-game-memory\.service$", (PROC / "self/cgroup").read_text(), re.M)
    if not own:
        raise SystemExit("tgos-game-memory: not started by its unit")
    return Path(f"{CGROUP}{own[1]}")


def read(path: Path) -> str:
    """A file of a control group or a process; empty when that is gone. The kernel cuts the name of a process after 15 bytes, which can be in the middle of a letter."""
    try:
        return path.read_text(errors="replace").strip()
    except OSError:
        return ""


def numbers(path: Path) -> dict[str, int]:
    """The lines "name number" or "name: number kB" of a file."""
    return {name: int(value) for name, value in re.findall(r"^(\w+):?[ \t]+(\d+)(?: kB)?$", read(path), re.M)}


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


def elsewhere(apps: Path, holding: bool) -> int:
    """What the games need that are kept out of the swap for other accounts, because the bound is that of the whole PC. When two accounts hold games that do not fit together, only the one whose folder
    sorts later gives way, or both would let go and come back in turns. An account that holds nothing yet waits for the other one in any case (KI-566)."""
    return sum(needs(game) for game in CGROUP.glob("user.slice/user-*.slice/user@*.service/app.slice/app-steam-app*.scope")
               if GAME.fullmatch(game.name) and game.parent != apps and (not holding or game.parent < apps) and read(game / "memory.swap.max") == "0")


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


def look(apps: Path, seen: dict[Path, tuple[int, float, float]], held: list[Path] | None) -> tuple[list[Path], list[Path]]:
    """One round; the answer is the games that stay out of the swap, and the games that are played: one that is too large is played as well. `seen` holds for each game its processor time at the last look,
    when that was, and when the game was last at work. `held` is what the last look has kept out of the swap, None at the first one."""
    now, need, total = time.monotonic(), {}, numbers(PROC / "meminfo")["MemTotal"] * 1024
    for game in games(apps):
        spare(game)
        used = numbers(game / "cpu.stat").get("usage_usec", 0)
        before, at, worked = seen.get(game, (used, now, now))
        if used - before > PLAYED * 1_000_000 * (now - at):
            worked = now
        seen[game] = used, now, worked
        size = needs(game)
        if now - worked < IDLE or size < total // 10:
            need[game] = size
        elif f"idle {game.name}" not in told:
            told.add(f"idle {game.name}")
            print(f"{game.name} is only left open: it may go into the swap while it does nothing", flush=True)
    most = room() - elsewhere(apps, bool(held)) - (total // 64 if held == [] else 0)                                        # games that were let go come back a little below the bound, or a need that swings around it would change the setting again and again
    need_at[:] = [x for x in need_at if now - x[0] <= LAST] + [(now, dict(need))]
    if sum(need.values()) <= most:
        out.clear()
    elif len(need) > 1:
        if not out & need.keys():
            out.clear(); out.add(max(need, key=lambda game: need[game] - min(x[1].get(game, 0) for x in need_at)))
        for game in out:
            need.pop(game, None)
        if max(need.values()) < total // 10:
            out.clear()
    fit = sum(need.values()) <= most
    if not fit and "large" not in told:
        told.add("large")
        print(f"the games need {sum(need.values()) // MIB} MiB, and only {most // MIB} MiB can stay out of the swap: they may go there", flush=True)
    for game in seen:
        let(game, "0" if fit and game in need else "max")
    return list(need) if fit else [], [game for game in need if now - seen[game][2] < IDLE]                                 # not a small one that was left open


def others(apps: Path) -> list[Path]:
    return [group for group in apps.iterdir() if group.is_dir() and (not GAME.fullmatch(group.name) or group in out)]


def mapped(group: Path) -> dict[str, tuple[int, int, int]]:
    """For each process of a group the files that are mapped into its memory now, its own and shared memory, and its address space. The group's own number of files is no help: a file counts for the group
    that read it first, and that can be Steam's or the one of an earlier start."""
    found = {}
    for pid in read(group / "cgroup.procs").split():
        size = numbers(PROC / pid / "status")
        if "RssFile" in size:
            found[pid] = size["RssFile"] * 1024, (size["RssAnon"] + size["RssShmem"]) * 1024, size["VmSize"] * 1024
    return found


def of_the_desktop(session: Path) -> int:
    """The mapped files of KDE's own programs. They share most of them, so the group's number is the right one, but it contains shared memory, and there can be more of that than is mapped."""
    stat = numbers(session / "memory.stat")
    largest = max((size for unit in session.glob("*/") for size, _, _ in mapped(unit).values()), default=0)
    return max(stat.get("file_mapped", 0) - stat.get("shmem", 0), largest)


def ends_steam(app: Path, limit: int) -> bool:
    """Whether Steam's client is what the kernel would end first in this group at such a limit: the process with the most memory, where each point of its score counts as a thousandth of the limit. A game that
    needs the client goes on without its connection then, or not at all."""
    def weight(pid: str) -> int:
        has = numbers(PROC / pid / "status")
        return sum(has.get(x, 0) for x in ("VmRSS", "VmSwap", "VmPTE")) * 1024 + int(read(PROC / pid / "oom_score_adj") or 0) * (limit // 1000)
    names = {pid: read(PROC / pid / "comm") for pid in read(app / "cgroup.procs").split()}
    return "steam" in names.values() and names[max(names, key=weight)] == "steam"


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
        with open(os.open(app / "memory.max", os.O_WRONLY | os.O_TRUNC | os.O_NONBLOCK), "w") as file:                      # the kernel answers at once: when the app has grown past this meanwhile, the app waits and not this program
            file.write(str(values[0]))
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
        self.looks: list[tuple[float, float, dict[Path, int], int]] = []                                                    # every two seconds for ten seconds: when, what was left, the size of each app, and what the graphics driver has
        self.files: dict[str, tuple[int, int, int]] = {}                                                                    # what mapped() said at the last look, and KDE's files
        self.missing: dict[str, float] = {}                                                                                 # the files that the kernel has taken lately from each process of the games and from KDE
        self.missed = 0.0                                                                                                   # and all that counts of them
        self.at, self.stolen = 0.0, 0                                                                                       # when that was counted, and all that the kernel had taken by then
        self.enough = 0.0                                                                                                   # when the limits were last enough, or the newest one was set
        self.shared: tuple[int, dict[Path, int]] = 0, {}                                                                    # the shared memory of the whole PC and of each app with a limit, at the last look: files in /tmp and /dev/shm are part of it
        self.stays: tuple[int, dict[Path, int]] | None = None                                                               # files that an ended app has left there fill the memory, as long as there is more of it than this; the size of each app when that began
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
        may = max(values[0] - int(read(app / "memory.current") or 0) + min(values[1] - int(read(app / "memory.swap.current") or 0), into_swap), 0)
        if "max" in now or not -much // 2 <= left - may <= much:
            uncap(app)
            if values := cap(app, left - into_swap, into_swap):
                self.capped[app] = since, grown, values

    def use(self, apps: Path, played: list[Path], now: float) -> int:
        """The files that are mapped into the memory of the played games and of KDE, as their own code is: when one of them is taken, the program stops until it has been read again. One process stands for
        all of a game, the one with the most, because the others map the same files. What the kernel has just taken still counts, in `missed`: it does not take others first. The files that are needed come back
        when they can, and the rest is forgotten. A file that the game has given back itself can be had: its address space is smaller then, by more than what went of its own memory, or the kernel has taken less.
        A process that has ended misses nothing. The kernel's "active" files are not the ones in use: in a shortage it calls most of them inactive although they were read a second ago (E-561)."""
        groups = [{"KDE": (of_the_desktop(apps.parent / "session.slice"), 0, 0)}, *(found for game in played if (found := mapped(game)))]
        before, self.stolen = self.stolen, 4096 * numbers(PROC / "vmstat").get("pgsteal_file", 0)
        fades, lost, missing = 0.5 ** ((now - self.at) / MISSED), {}, {}
        for group in groups:
            gone = {name: [then - n for then, n in zip(self.files.get(name, now_has), now_has)] for name, now_has in group.items()}
            back = max(-gone[max(group, key=lambda name: group[name])][0], 0)                                               # what has come back to the process with the most files is there for all of its game
            for name, (files, own, space) in gone.items():
                lost[name] = max(files - max(space - max(own, 0), 0), 0)
                missing[name] = max(self.missing.get(name, 0) * fades - max(back, -files), 0)
        part = min((self.stolen - before) / max(sum(max(lost[name] for name in group) for group in groups), 1), 1)
        self.missing = {name: size + lost[name] * part for name, size in missing.items()}
        self.at, self.files = now, {name: has for group in groups for name, has in group.items()}
        most = [max(group, key=lambda name: self.files[name][0] + self.missing[name]) for group in groups]
        self.missed = sum(self.missing[name] for name in most)
        return sum(self.files[name][0] for name in most)

    def left_behind(self, apps: Path, shmem: int) -> None:
        """The files that a program has written to /tmp and /dev/shm stay in the memory when it ends. Then nothing is free again, and an app that needs a little is not what has filled the memory (KI-566)."""
        before, of = self.shared
        stay = sum(size for app, size in of.items() if app not in self.capped and not app.exists()) - max(before - shmem, 0)
        if self.stays and shmem < self.stays[0]:                                                                            # deleted
            self.stays = None
        if stay > SMALL:
            self.stays = shmem - stay // 2, {app: needs(app) for app in others(apps)}
            print(f"an app with a limit has ended, and {stay / (1 << 30):.1f} GiB of shared memory that it had are still in use: most likely files in /tmp or /dev/shm, which stay until somebody deletes them", flush=True)
        self.shared = shmem, {app: numbers(app / "memory.stat").get("shmem", 0) for app in self.capped}

    def look(self, apps: Path, played: list[Path]) -> None:
        self.capped = {app: limit for app, limit in self.capped.items() if app.exists()}                                    # one that was ended is not the first any more. Before the numbers: they are still those of the shortage when it ends now
        m, now = {name: size * 1024 for name, size in numbers(PROC / "meminfo").items()}, time.monotonic()
        free, swap, much = m["SwapFree"], m["SwapTotal"], m["MemTotal"] // 512
        self.left_behind(apps, m.get("Shmem", 0))
        if free * 2 > swap:
            self.half = None
        elif self.half is None:
            self.half = {app: needs(app) for app in others(apps)}
        if not played or free * 4 > swap:
            self.files, self.missing, self.missed = {}, {}, 0.0
            for app in list(self.capped):
                self.lift(app, "the swap has room again" if played else "no game is played")
            return
        packed = min(4096 * numbers(PROC / "vmstat").get("nr_zspages", 0) / max(swap - free, 1), 1)                         # the memory that a byte in zram takes
        rest = m["MemAvailable"] + m.get("GPUReclaim", 0) + free * (1 - packed)
        if due := not self.looks or now - self.looks[-1][0] >= EVERY:
            self.looks = [x for x in self.looks if now - x[0] <= LAST] + [(now, rest, {app: needs(app) for app in others(apps)}, m.get("GPUActive", 0))]
        taken = max(look[1] for look in self.looks) - rest
        if not due and not self.capped and taken < much // 4:                                                               # mostly this: nobody took much
            return
        exactly = rest - min(self.use(apps, played, now), m["MemAvailable"]) - self.missed
        if not self.capped or exactly >= -2 * much:
            self.enough = now
        left = max(int(exactly), much)                                                                                      # `much` when nothing is left
        into_swap = min(free, left - much)
        for app, (since, grown, limits) in list(self.capped.items()):
            if why := "the kernel would end Steam's client there" if ends_steam(app, sum(limits)) else "the swap has room again" if free * 8 > swap else "a minute is over" if now - since > MINUTE and left > much else "there is room again" if left > 2 * max(grown, much) else "":
                self.lift(app, why)
            else:
                self.renew(app, left, into_swap, much)
        if free * 10 > swap or taken < much // 4 and left > much:
            return
        driver = m.get("GPUActive", 0) - min(look[3] for look in self.looks)
        if driver > max(taken / 2, much) and "driver" not in told:
            told.add("driver")
            print(f"most of what went away in the last {now - self.looks[0][0]:.0f} s is memory that the graphics driver has taken: {driver // MIB} MiB. It belongs to no app's group, so no limit holds it", flush=True)
        sizes = {app: needs(app) for app in others(apps) if app not in self.capped}
        grew = {app: size - min(look[2].get(app, 0) for look in self.looks) for app, size in sizes.items()}
        # Who fills the memory: the app that grows now and has grown since half of the swap was used. As long as something is left it also has to be the one that takes most of it, and at the end a quarter.
        # A second app gets a limit when the first one has its own and the kernel goes on taking the files of the game: the first one may be ended at this moment, and then there is room, which these numbers do not know yet.
        end = left <= 2 * much
        most = max((app for app in grew if (not end or grew[app] > max(taken / 4, much / 16)) and (not self.stays or sizes[app] - self.stays[1].get(app, 0) > SMALL)), key=lambda app: grew[app] ** 2 * max(sizes[app] - self.half.get(app, 0), grew[app]), default=None)
        if most and grew[most] > exactly and (end or grew[most] > taken / 2) and (not self.capped or now - self.enough >= NEXT and all(app.exists() for app in self.capped)) and read(most / "memory.max") == read(most / "memory.swap.max") == "max" and not ends_steam(most, sizes[most] + left):
            if values := cap(most, left - into_swap, into_swap):
                self.capped[most], self.enough = (now, grew[most], values), now                                             # the next one waits until this one's limit has had its time, too
                print(f"{most.name} has grown by {grew[most] // MIB} MiB in {now - self.looks[0][0]:.0f} s, and {left // MIB} MiB are left: it may take that and no more", flush=True)


def on() -> int:
    apps, last, seen, held, swap = apps_slice(), time.monotonic(), {}, None, Last()
    for app in others(apps):
        uncap(app)
    print(f"a game runs: it stays out of the swap while it needs {room() // MIB} MiB at most", flush=True)
    while time.monotonic() - last < GRACE:
        held, played = look(apps, seen, held)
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
