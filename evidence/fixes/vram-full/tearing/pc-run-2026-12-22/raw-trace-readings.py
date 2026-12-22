#!/usr/bin/env python3
"""Readings of the raw kernel traces of the gentle tearing test (E-446), for raw-trace-readings.md. It only reads.

    python3 -I raw-trace-readings.py checks TRACE.txt.xz [TRACE.txt.xz ...]     every check of a picture, by where its buffer lay
    python3 -I raw-trace-readings.py moves  TRACE.txt.xz BEGIN END              moves of picture-sized buffers between two times
    python3 -I raw-trace-readings.py calls  TRACE.txt.xz BEGIN END              KWin's atomic calls between two times, one line each

How a check is tied to a buffer. A check names a framebuffer (fb id), a move names a buffer by its hashed address. Two steps join them:
  fb id -> address     the pin (amdgpu_bo_pin) inside a commit of the same fb id. The pin before and the pin after the check must name
                       the same address; if they do not, the pin of the same fb id with the same fence within 0.2 s decides.
  address -> hash      a move from GTT to the card inside that pin. Moves off the card inside a pin are other buffers and do not count.
Where a buffer lies follows from its moves; before its first move it lies where that move starts. A buffer that was pinned and never moved
lay on the card: a pin moves a buffer that does not lie there.
"""
import bisect, collections, lzma, re, sys

SIZE, PLANE = "33423360", "83"      # the bytes of one 3840x2160 picture of KWin, and the screen's plane
PLACE = {-1: "none", 1: "GTT", 2: "card"}
LINE = re.compile(r"(\d+\.\d+)\s+\|\s+\d+\)\s+(\S+)")


def name(task):
    return task if re.match(r"(kwin_wa|DP-5|python3|kworker)-", task) else "another program"


def events(path):
    """[(time, 'move', task, hash, from, to, address pinned around it or None) | (time, 'call', call)], by time"""
    open_calls, out = {}, []
    with lzma.open(path, "rt", errors="replace") as f:
        for line in f:
            m = LINE.match(line)
            if not m:
                continue
            t, task = float(m[1]), m[2]
            call = open_calls.get(task)
            if "amdgpu_bo_move:" in line:
                q = re.search(r"bo=(\w+), from=(-?\d+), to=(-?\d+), size=(\d+)", line)
                if q[4] == SIZE:
                    out.append((t, "move", task, q[1], int(q[2]), int(q[3]), call["pins"][-1][1] if call and call["pins"] else None))
            elif "drm_mode_atomic_ioctl(" in line:
                if line.rstrip().endswith("{"):
                    open_calls[task] = dict(begin=t, task=task, fb=None, fence=None, tearing=None, res=None, checked=None, pins=[])
            elif call is None:
                continue
            elif f"plane_atomic_check: plane_id={PLANE} " in line:
                q = re.search(r"fb\(id=(\d+).*?fence=(\w+)", line)
                call["fb"], call["fence"] = q[1], q[2]
            elif "crtc_atomic_check:" in line:
                call["tearing"] = int(re.search(r"async_flip=(\d)", line)[1])
            elif "atomic_check_finish:" in line:
                call["res"], call["checked"] = int(re.search(r" res=(-?\d+)", line)[1]), t
            elif "amdgpu_bo_pin" in line and "(bo=" in line:
                call["pins"].append((t, re.search(r"\(bo=(\w+)", line)[1]))
            elif "} /* drm_mode_atomic_ioctl" in line:
                q = re.search(r"ret=(-?\w+)", line)[1]
                call["end"], call["ret"] = t, 0 if q == "0x0" else q
                out.append((call["checked"] or call["begin"], "call", call))
                del open_calls[task]
    return sorted(out, key=lambda e: e[0])


def picture_calls(ev):
    return [(e[0], e[2]) for e in ev if e[1] == "call" and e[2]["fb"] not in (None, "0") and e[2]["res"] is not None]


def ties(all_events):
    tie = collections.defaultdict(collections.Counter)
    for ev in all_events:
        for e in ev:
            if e[1] == "move" and e[6] and (e[4], e[5]) == (1, 2):
                tie[e[6]][e[3]] += 1
    return tie


def checks(paths):
    traces = {p: events(p) for p in paths}
    tie = ties(traces.values())
    label = {a: "buffer " + "ABCDEFGH"[i] for i, a in enumerate(sorted(tie))}
    print("addresses and their hashed names (times seen):")
    for a in sorted(tie):
        print(f"  {label[a]}: {dict(tie[a])}")
    count, special, how = collections.Counter(), [], collections.Counter()
    for number, (path, ev) in enumerate(traces.items(), 1):
        pins, place, last, same = collections.defaultdict(list), {}, None, collections.Counter()
        for t, c in picture_calls(ev):
            if c["pins"]:
                pins[c["fb"]].append((t, c["pins"][0][1], c["fence"]))
        for e in ev:
            if e[1] == "move":
                place.setdefault(e[3], e[4])
        for e in ev:
            if e[1] == "move":
                place[e[3]] = e[5]
                continue
            c = e[2]
            if c["fb"] in (None, "0") or c["res"] is None:
                continue
            p = pins[c["fb"]]
            i = bisect.bisect_left([x[0] for x in p], e[0])
            near = {x[1] for x in p[max(0, i - 1):i + 1]}
            fence = {x[1] for x in p if x[2] == c["fence"] and abs(x[0] - e[0]) < .2}
            address = next(iter(near)) if len(near) == 1 else next(iter(fence)) if len(fence) == 1 else None
            how["neighbouring pins" if len(near) == 1 else "fence" if address else "not tied"] += 1
            hashed = tie[address].most_common(1)[0][0] if address in tie else None
            where = "not tied" if hashed is None else "OFF the card" if place.get(hashed, 2) != 2 else "on the card"
            count[("tearing" if c["tearing"] else "no async flag", where, "refused" if c["res"] else "passed")] += 1
            if where != "on the card" or c["res"]:
                special.append(f"  trace {number} {c['checked']:.6f} {name(c['task']):14s} fb {c['fb']} async {c['tearing']} {where:12s} res {c['res']}")
            if c["task"].startswith("DP-5"):
                last = (c["fb"], c["fence"])
            elif last and c["tearing"]:
                same["same" if (c["fb"], c["fence"]) == last else "other"] += 1
        print(f"trace {number}: tearing tests of kwin_wa with the framebuffer and fence of DP-5's last commit: {same['same']} of {sum(same.values())}")
    print("tied by:", dict(how))
    for k, v in sorted(count.items()):
        print(f"{v:6d}  {', '.join(k)}")
    print("every check that was refused, off the card or not tied:")
    print("\n".join(special))


def moves(path, begin, end):
    for e in events(path):
        if e[1] == "move" and begin <= e[0] <= end:
            print(f"{e[0]:.6f} {name(e[2]):15s} {e[3]} {PLACE[e[4]]} -> {PLACE[e[5]]}{'  inside a pin' if e[6] else ''}")


def calls(path, begin, end):
    ev = events(path)
    label = {a: "buffer " + "ABCDEFGH"[i] for i, a in enumerate(sorted(ties([ev])))}
    for t, c in picture_calls(ev):
        if begin <= c["begin"] <= end:
            pin = ", pin of " + label.get(c["pins"][0][1], "another buffer") + f" at {c['pins'][0][0]:.6f}" if c["pins"] else ""
            print(f"{c['begin']:.6f} to {c['end']:.6f} {c['task']:14s} fb {c['fb']} fence {c['fence']} async {c['tearing']} "
                  f"check {c['res']} at {c['checked']:.6f}, call {c['ret']}{pin}")


if __name__ == "__main__":
    if sys.argv[1] == "checks":
        checks(sys.argv[2:])
    else:
        {"moves": moves, "calls": calls}[sys.argv[1]](sys.argv[2], float(sys.argv[3]), float(sys.argv[4]))
