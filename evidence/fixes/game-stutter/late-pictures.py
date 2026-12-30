#!/usr/bin/env python3
"""Which pictures of a game reach the screen late, and was KWin drawing them again at that moment?

    python3 -I late-pictures.py RECORDING.trace.gz ...

Reads recordings of `bench/screenpace.py watch`. Says how evenly the game finished its pictures and how evenly they reached the screen, how long KWin's own drawing waited, and, second by second, how many pictures came late
(on the screen for more than 1.5 times the median) and how often KWin drew. It only reads. The game is the client that fills the graphics queue.
"""
import collections
import gzip
import re
import sys

LINE = re.compile(r"^\s*(.+)-\d+\s+\[\d+\].*?(\d+\.\d+): (\w+): (.*)")


def at(values, share):
    values = sorted(values)
    return values[min(len(values) - 1, int(len(values) * share))]


def read(path):
    shown, asked, started, done, by = [], {}, {}, {}, {}
    with gzip.open(path, "rt", errors="replace") as lines:
        for line in lines:
            m = LINE.search(line)
            if not m:
                continue
            program, t, event, rest = m[1], float(m[2]), m[3], m[4]
            if event == "drm_vblank_event_delivered":
                shown.append(t)
                continue
            k = re.search(r"fence=(\d+):(\d+)", rest)
            if not k:
                continue
            k = (int(k[1]), int(k[2]))
            if event == "drm_sched_job_queue":
                if "ring=gfx" in rest:
                    asked[k] = t
                    by.setdefault(k[0], collections.Counter())[program] += 1
            elif event == "drm_sched_job_run":
                started[k] = t
            elif event == "drm_sched_job_done":
                done[k] = t
    return shown, asked, started, done, by


def report(path):
    shown, asked, started, done, by = read(path)
    whole = [k for k in asked if k in started and k in done]
    kwin = {c for c, names in by.items() if names.most_common(1)[0][0].startswith("kwin")}
    busy = collections.Counter()
    for k in whole:
        if k[0] not in kwin:
            busy[k[0]] += min(done[k] - started[k], .5)
    game = busy.most_common(1)[0][0]
    ends, before = [], 0.
    for a, b in sorted((started[k], done[k]) for k in whole if k[0] == game):
        if b - max(a, before) > .002:                       # the big piece of a picture, without the time behind the piece before it
            ends.append(b)
        before = max(before, b)
    steps = [b - a for a, b in zip(ends, ends[1:]) if b - a > .005]
    stay = [b - a for a, b in zip(shown, shown[1:])]
    middle = at(stay, .5)
    wait = [done[k] - asked[k] for k in whole if k[0] in kwin]
    print(f"pictures on the screen: {len(stay)}, middle {middle * 1000:.1f} ms, late {sum(s > middle * 1.5 for s in stay)}")
    print(f"pictures the game finished: middle {at(steps, .5) * 1000:.1f} ms, more than 1.5 times that: {sum(s > at(steps, .5) * 1.5 for s in steps)}")
    print(f"KWin's drawings: {len(wait)}, from asked for to done: middle {at(wait, .5) * 1000:.1f} ms, longest {max(wait) * 1000:.1f} ms")
    size = int(shown[-1] - shown[0]) + 1
    pictures, late, drawn = [0] * size, [0] * size, [0] * size
    for a, b in zip(shown, shown[1:]):
        pictures[int(b - shown[0])] += 1
        late[int(b - shown[0])] += b - a > middle * 1.5
    for k, t in asked.items():
        if k[0] in kwin and 0 <= t - shown[0] < size:
            drawn[int(t - shown[0])] += 1
    print("second:pictures/late/KWin's drawings")
    print("  ".join(f"{s}:{pictures[s]}/{late[s]}/{drawn[s]}" for s in range(size)))
    for name, those in (("KWin draws", [s for s in range(size) if drawn[s] >= 15]), ("KWin does not draw", [s for s in range(size) if drawn[s] < 15])):
        if those:
            print(f"{name}: {len(those)} seconds, {sum(pictures[s] for s in those)} pictures, {sum(late[s] for s in those)} late")


if __name__ == "__main__":
    for n, path in enumerate(sys.argv[1:], 1):
        print(f"== recording {n}")
        report(path)
