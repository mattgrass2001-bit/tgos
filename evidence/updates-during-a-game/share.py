#!/usr/bin/python3 -I
"""E-1126: what a stand-in for a game keeps of the processor beside a program that takes all it gets, with the share that the updates had (system.slice and user.slice: 100 to 100) and with that of
tgosbackground.slice, and with other small ones. As root, on a machine whose cpu controller is free: share.py SECONDS [--held | --cores]. Prints a table.

The game: one process for each core. A frame is done when each of them has used WORK ms of processor time, and the next one begins at once (no limit of frames) or after 1/60 s. So a frame takes as long
as the slowest core needs. The update: one process for each core that only computes checksums (sha256), as the updater does with each file of a version; or a single one.
It is not a game: no graphics card, no disk, no network, and nothing of a real update's waiting."""
import hashlib
import multiprocessing as mp
import os
import sys
import time
from pathlib import Path

CORES, WORK = os.cpu_count(), 0.006
V1, V2 = Path("/sys/fs/cgroup/cpu"), Path("/sys/fs/cgroup")


def group(name: str, weight: int) -> Path:
    """A control group with WEIGHT, where 100 is what every slice has by itself."""
    if (V1 / "cpu.shares").exists():
        g = V1 / name
        g.mkdir(exist_ok=True)
        (g / "cpu.shares").write_text(str(1024 * weight // 100))
        return g
    (V2 / "cgroup.subtree_control").write_text("+cpu")
    g = V2 / name
    g.mkdir(exist_ok=True)
    (g / "cpu.weight").write_text(str(weight))
    return g


def enter(g: Path, core: int) -> None:
    (g / "cgroup.procs").write_text(str(os.getpid()))
    os.sched_setaffinity(0, {core})


def update(g: Path, core: int) -> None:
    enter(g, core)
    block = b"x" * 65536
    while True:
        hashlib.sha256(block).digest()


def game(g: Path, core: int, barrier, until: float, pace: float, out) -> None:
    enter(g, core)
    frames, begun = [], time.monotonic()
    while True:
        if core == 0 and begun >= until.value:              # one of them says for all when it is over
            until.value = -1
        barrier.wait()
        if until.value < 0:
            break
        start, used = time.monotonic(), time.thread_time()
        while time.thread_time() - used < WORK:
            pass
        barrier.wait()
        now = time.monotonic()
        frames.append(now - start)
        begun = max(now, start + pace)
        while time.monotonic() < begun:
            time.sleep(max(0, begun - time.monotonic()))
    if core == 0:
        out.put(frames)


def run(seconds: float, pace: float, updaters: int, weight: int) -> list[float]:
    ours, theirs = group("tgos-test-game", 100), group("tgos-test-update", weight)
    load = [mp.Process(target=update, args=(theirs, c), daemon=True) for c in range(updaters)]
    barrier, out, until = mp.Barrier(CORES), mp.Queue(), mp.Value("d", 0)
    for p in load:
        p.start()
    time.sleep(0.5)
    until.value = time.monotonic() + seconds
    play = [mp.Process(target=game, args=(ours, c, barrier, until, pace, out), daemon=True) for c in range(CORES)]
    for p in play:
        p.start()
    try:
        return out.get(timeout=seconds * 3 + 10)
    finally:
        for p in load + play:
            p.kill()
            p.join()
        for g in (ours, theirs):
            g.rmdir()


def held(g: Path, until: float, work: float, out) -> None:
    """Work that others wait for, for example with a lock of the file system: WORK ms of processor time, then a pause of 10 ms. How long each takes."""
    (g / "cgroup.procs").write_text(str(os.getpid()))
    took = []
    while time.monotonic() < until:
        start, used = time.monotonic(), time.thread_time()
        while time.thread_time() - used < work:
            pass
        took.append(time.monotonic() - start)
        time.sleep(0.01)
    out.put(took)


def short_work(seconds: float, work: float, weight: int) -> list[float]:
    ours, theirs, out = group("tgos-test-game", 100), group("tgos-test-update", weight), mp.Queue()
    load = [mp.Process(target=update, args=(ours, c), daemon=True) for c in range(CORES)]                     # the game: takes each core for itself
    load.append(mp.Process(target=held, args=(theirs, time.monotonic() + seconds, work, out), daemon=True))         # free to move to another core, as the updater is
    for p in load:
        p.start()
    try:
        return out.get(timeout=seconds * 3 + 60)
    finally:
        for p in load:
            p.kill()
            p.join()
        for g in (ours, theirs):
            g.rmdir()


def alone(g: Path, core: int, seconds: float, out) -> None:
    enter(g, core)
    time.sleep(0.5)
    begun, end = time.thread_time(), time.monotonic() + seconds
    while time.monotonic() < end:
        pass
    out.put((g.name, core, time.thread_time() - begun))


def of_one_core(seconds: float, cores: int, weight: int) -> float:
    """One program in the background on the first core, and a game that keeps so many CORES busy, that one among them: what part of the core the program in the background gets."""
    ours, theirs, out = group("tgos-test-game", 100), group("tgos-test-update", weight), mp.Queue()
    all_of_them = [mp.Process(target=alone, args=(ours, c, seconds, out)) for c in range(cores)] + [mp.Process(target=alone, args=(theirs, 0, seconds, out))]
    for p in all_of_them:
        p.start()
    got = {(name, core): used for name, core, used in (out.get(timeout=seconds * 3 + 10) for _ in all_of_them)}
    for p in all_of_them:
        p.join()
    for g in (ours, theirs):
        g.rmdir()
    return got[theirs.name, 0] / (got[theirs.name, 0] + got[ours.name, 0])


def main() -> None:
    seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 10
    version = "1 (cpu.shares)" if (V1 / "cpu.shares").exists() else "2 (cpu.weight)"
    print(f"{CORES} cores, Linux {os.uname().release}, control groups of version {version}, {seconds:g} s each, {WORK * 1000:g} ms of work on each core in each frame")
    if "--cores" in sys.argv:
        print(f"{'cores that the game keeps busy':<34}{'share':<12}{'the program in the background gets of its core':>48}{'by the rule':>13}")
        for weight in (5, 100):
            for cores in (*range(1, CORES + 1), 8, 16):
                got = f"{100 * of_one_core(seconds, cores, weight):.0f} %" if cores <= CORES else "not measured"
                print(f"{cores:<34}{f'100 to {weight}':<12}{got:>48}{f'{100 * weight / (weight + 100 / cores):.0f} %':>13}", flush=True)
        return
    if "--held" not in sys.argv:
        print(f"{'the game':<28}{'beside it':<26}{'share':<12}{'frames/s':>9}{'mean ms':>9}{'99 % ms':>9}{'worst ms':>10}")
    if "--held" in sys.argv:
        print(f"{'beside a program on each core that takes all it gets':<56}{'share':<12}{'times':>7}{'mean ms':>9}{'99 % ms':>9}{'worst ms':>10}")
        for work in (0.001, 0.005):
            for weight in (100, 10, 5, 2):
                f = sorted(short_work(seconds, work, weight))
                print(f"{f'{work * 1000:g} ms of work in the background':<56}{f'100 to {weight}':<12}{len(f):>7}{sum(f) / len(f) * 1000:>9.1f}{f[int(len(f) * 0.99)] * 1000:>9.1f}{f[-1] * 1000:>10.1f}", flush=True)
        return
    for pace, what in ((0, "takes the whole processor"), (1 / 60, "60 frames a second, a third")):
        for updaters, weight in ((0, 100), *((n, w) for n in (CORES, 1) for w in (100, 10, 5, 2))):
            f = sorted(run(seconds, pace, updaters, weight))
            mean = sum(f) / len(f)
            print(f"{what:<28}{f'an update on {updaters} core(s)' if updaters else 'nothing':<26}{f'100 to {weight}' if updaters else '':<12}{len(f) / seconds:>9.1f}{mean * 1000:>9.1f}"
                  f"{f[int(len(f) * 0.99)] * 1000:>9.1f}{f[-1] * 1000:>10.1f}", flush=True)


if __name__ == "__main__":
    main()
