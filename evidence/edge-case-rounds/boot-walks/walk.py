import sys, json, collections, copy, traceback
from world import *
"""python walk.py FIRSTSEED COUNT [opts]: random walks. Each step is a session."""
SECS = float(os.environ.get("SECS", "100"))

class Life:
    def __init__(L, seed, folder, faults=True):
        r = L.r = random.Random(seed); L.seed = seed; L.found = []; L.faults = faults
        nums = iter(f"0.9.{i}" for i in range(1, 60)); names = iter("ABCDEFGHIJKLMNPQRSTUVWXYZ" + "abcdefghijklmnopqrstuvwxyz")
        L.names, L.nums = names, nums
        n = r.choice([2, 2, 3, 3, 4]); imgs = [next(names) for _ in range(n)]
        vers = {i: [next(nums), "ok"] for i in imgs}
        progs = {i: "old" for i in imgs[:-1] if r.random() < .15}
        menu = [E(i) for i in reversed(imgs)]
        for d in menu[1:]: d.pinned = True
        if len(menu) > 1: menu[1].pinned = r.random() < .3
        L.w = w = World(folder, vers, menu, progs)
        L.stamp, L.current, L.warned, L.byhand = 0, None, set(), False
        L.fallback = False
        L.pick_p, L.line = r.choice([.1, .4, .8]), r.choice([1, 2, 2, 3])
        L.upd_ok = r.choice([1, .9, .4]); L.daily = r.choice([.9, .5]); L.cutp = r.choice([0, 0, .1])
        L.dirty, L.failstarts = set(), collections.Counter()
        L.change()                                           # the first use
        L.session(None, quiet=True)
    def change(L):
        pass
    def fault(L, kind, *what):
        L.found.append((kind, " ".join(map(str, what)), len(L.w.trace)))
        L.w.note("   !!!", kind, *what)
    def use(L):
        """The person changes a setting in the running version, the one that they use."""
        L.stamp += 1; w = L.w
        w.booted.etc |= {L.stamp}; L.current = L.stamp; L.warned = set(); L.byhand = False
    def holds(L): return [d for d in L.w.menu if L.current in d.etc]
    def check_loss(L, where):
        if L.current is None or L.holds(): return
        n = len(L.warned)
        if n >= 7: L.w.note("   (settings gone after", n, "days with the sentence)")
        elif L.byhand: L.w.note("   (settings gone by hand)")
        else: L.fault("LOST" + ("-after-0.1.10" if L.old_updated else "-order-by-hand" if L.hand else ""), where, "waited on", n, "days")
        L.current = None
    def starts(L, choice):
        """Starts until somebody can use the PC."""
        w = L.w
        for i in range(12):
            before = list(w.menu); first = w.menu[0]
            if choice is None and L.faults and L.r.random() < L.cutp: w.writes_left = L.r.randrange(6)
            try: said = w.start(choice)
            except PowerLoss:
                said = "power loss"; L.dirty.add(getattr(w.booted, "img", "-"))
            w.writes_left = None
            w.note("start", "" if choice is None else f"line {choice+1} picked", "->", w.booted, said, "| menu", w.menu, "| told", w.told().get("kind"), w.told().get("left"), "| cnt", w.env.get(CNT), w.env.get("tgos_counted","")[:20], w.env.get("tgos_left","")[:26])
            if w.booted is not None and said not in ("healthy", "stays"): L.failstarts[w.booted.img] += 1
            L.lists()
            if choice is None and w.booted is not None and said not in ("healthy", "stays", "power loss") and w.v[w.booted.img][1] != "ok" and w.booted.img not in L.passed:
                L.failstarts["never", w.booted.img] += 1
                if L.failstarts["never", w.booted.img] == 6 and w.booted.img not in L.dirty: L.fault("SECOND-ROUND", w.booted, "never passed its check and gets more than its four starts by itself")
            if said == "healthy":
                L.passed.add(w.booted.img); t = w.told()
                if t.get("kind") in ("went_back", "count_ended", "start_count_ended") and not L.dirty:
                    bad = [i for i, x in w.v.items() if x[0] == t["left"].split(" ")[0]]
                    if bad and w.v[bad[0]][1] == "ok" and not any(d.karg in ("dies", "fails") for d in w.menu): L.fault("TOLD-WRONG", t)
            if said == "healthy": return said, choice is not None
            if said == "stays": return said, choice is not None
            if said in ("menu", "firmware") and len(w.menu) > 1 and w.kind(w.menu[1]) == "ok" and choice is None: L.fault("GRUB-WAITS", first, "cannot be loaded, and GRUB does not go on to", w.menu[1])
            if said in ("menu", "firmware"): choice = L.r.randrange(len(w.menu)); continue
            choice = None if L.r.random() < .8 else L.r.randrange(len(w.menu))
        return "stuck", False
    def lists(L):
        w = L.w
        try: es = json.loads((w.dir / "var/failed-updates.json").read_text())["entries"]
        except (OSError, ValueError): return
        for e in es:
            img = next(i for i in w.v if digest(i) == e["digest"])
            if e.get("by") is None and w.v[img][1] == "ok" and img not in L.dirty and not any(d.img == img and d.karg in ("dies", "fails") for d in w.menu) and img not in L.wrongly:
                L.wrongly.add(img); L.fault("LISTED", img, "is on the list as failed, and it never failed here; told", w.told().get("kind"), w.told().get("left"))
    wrongly = frozenset(); hand = False; passed = frozenset()
    def update(L, why):
        w, r = L.w, L.r
        how = "works" if r.random() < L.upd_ok else r.choice(["offline", "server", "server"])
        first = w.menu[0]; a = w.update(how)
        if w.progs.get(w.booted.img) == "old" and w.staged and w.booted is not first: L.old_updated = True
        w.note("  update", why, how, "->", a, "|", w.deps(), "| days", json.loads((w.dir / "var/update-waits.json").read_text()).get("days") if (w.dir / "var/update-waits.json").exists() else "-")
        if a == "waits":
            L.warned.add(int((w.now - 4 * 3600) // DAY))
            if w.booted is first: L.fault("WAITS-IN-FIRST", w.booted)
    old_updated = False
    def session(L, choice, quiet=False):
        w, r = L.w, L.r
        if not L.wrongly: L.wrongly = set()
        if not L.passed: L.passed = set()
        said, picked = L.starts(choice)
        if said == "stuck":
            if any(w.kind(d) == "ok" for d in w.menu[:2]): L.fault("STUCK", w.menu, [w.kind(d) for d in w.menu])
            return False
        L.old_updated = False
        if said == "stays": w.shut_down(); return True
        at_first = w.booted is w.menu[0]
        if at_first and not picked and L.current is not None and L.current not in w.booted.etc:
            alive = [d for d in L.holds() if w.kind(d) == "ok"]
            left = w.told().get("kind") in ("went_back", "count_ended", "start_count_ended", "went_back_unlisted", "count_ended_unlisted", "not_started", "change_not_started") or L.fallback
            if alive and not left: L.fault("OTHER-FIRST", w.booted, "starts by itself; the settings are in", alive, "; told", w.told().get("kind"))
            if not alive and L.holds(): L.w.note("   (the settings stay in", L.holds(), "which does not work)")
            L.current = None                                                              # UP-03: they work with this one now
        L.fallback = L.fallback and picked
        if at_first: L.use(); L.hand = False
        for day in range(r.choice([1, 1, 1, 2, 5])):
            if w.soon: w.soon = 0; L.update("soon")
            if w.due() and r.random() < L.daily: w.stamp = w.now; L.update("timer")
            x = r.random()
            if quiet: break
            if x < .06:
                was = w.menu[0]; ok = w.back(); w.note("  back ->", ok, w.menu)
                if ok and w.booted is w.menu[0]: L.use()
                elif ok: L.byhand = L.fallback = True
            elif x < .09 and not at_first and w.progs.get(w.booted.img) != "old": w.tgos("put-first"); w.note("  put-first", w.menu); L.use() if w.booted is w.menu[0] else None
            elif x < .12 and w.staged is None and len(w.menu) > 1 and not w.booted.pkg:
                with contextlib.suppress(subprocess.CalledProcessError):
                    w.rollback(); w.note("  bootc rollback by hand", w.menu); L.fallback = L.hand = True
                    if w.booted is w.menu[0]: L.use()
            elif x < .2 and w.staged is None and at_first:
                e = E(w.booted.img, pkg=w.booted.pkg + ("p%d" % len(w.booted.pkg),), karg=w.booted.karg, tag=w.booted.tag) if r.random() < .5 else E(w.booted.img, pkg=w.booted.pkg, karg=r.choice(["k", "k2", "dies", "fails"]), tag=w.booted.tag)
                w.fix_serial(e); w.stage(e); w.note("  added", e)
            elif x < .23: r.choice(w.menu).pinned = True; w.note("  pin", w.menu)
            elif x < .25 and at_first: w.booted.timer = not w.booted.timer; w.note("  timer", w.booted.timer)
            if r.random() < .3:
                img = next(L.names, None)
                if img: w.v[img] = [next(L.nums), r.choice(["ok", "ok", "ok", "dies", "fails", "noload"])]; w.latest = img; w.note("  published", img, w.v[img][1])
            w.now += DAY if day else r.choice([600, 7200, 36000])
        if at_first and w.booted is w.menu[0] and r.random() < .5: L.use()
        if r.random() < .04:
            d = r.choice(w.menu)
            if w.v[d.img][1] == "ok" and sum(w.v[x.img][1] == "ok" for x in w.menu) > 1: w.v[d.img][1] = r.choice(["dies", "fails"]); w.note("  breaks", d, w.v[d.img][1])
        if r.random() < L.cutp and L.faults: w.note("power cut in the session"); L.dirty.add(w.booted.img)
        else:
            if L.faults and r.random() < L.cutp: w.writes_left = r.randrange(5)
            try: w.shut_down()
            except PowerLoss: w.note("power loss at the shutdown"); L.dirty.add(w.booted.img)
            w.writes_left = None; w.stops = False; w.drop_staged()
        w.note("off  | menu", w.menu, "| settings", L.current, "in", [d for d in w.menu if L.current in d.etc])
        L.check_loss("at the shutdown of " + repr(w.booted))
        w.now += r.choice([300, 3600, DAY // 2, DAY, DAY, 3 * DAY, 10 * DAY])
        return True
    def step(L):
        w, r = L.w, L.r
        c = None
        if r.random() < L.pick_p and len(w.menu) > 1: c = min(L.line, len(w.menu) - 1) if r.random() < .7 else r.randrange(len(w.menu))
        return L.session(c)

    # --- the end: nobody does anything any more, and a version that works is out
    def quiet_end(L, always=None):
        w = L.w; img = next(L.names, None)
        if img is None: return
        w.v[img] = [next(L.nums), "ok"]; w.latest = img; w.note(f"--- from here on: {'nobody does anything' if always is None else f'line {always+1} is picked at each start'}; {img} is out and works")
        # line `always` is that entry
        old = w.menu[always] if always is not None else None
        for day in range(1, 40):
            w.now = ((w.now - 4 * 3600) // DAY + 1) * DAY + 4 * 3600 + 9 * 3600
            c = w.menu.index(old) if old in w.menu else None
            for _ in range(12):
                said = w.start(c); c = w.menu.index(old) if old in w.menu and always is not None else None
                w.note(f"day {day} start", w.booted, said, w.menu, "cnt", w.env.get(CNT))
                if said == "healthy": break
            if said not in ("healthy", "stays") and not any(w.kind(d) == "ok" for d in w.menu[:2]): return "no good line"
            if said not in ("healthy", "stays"): L.fault("NEVER-HEALTHY", w.menu, [w.kind(d) for d in w.menu], "picked", always); return
            if w.booted.img == img: return day
            if said != "healthy": w.shut_down(); continue
            if not w.booted.timer: return "off"
            if w.booted.tag != "stable": return "held"
            if w.soon: w.update()
            if w.due(): w.stamp = w.now; w.update()
            w.note("   ", w.deps())
            if always is not None and w.staged and w.staged.img == img: return day
            w.shut_down()
        L.fault("NO-UPDATE" + ("" if always is None else "-WHEN-PICKED"), "in 39 days; menu", w.menu, [w.kind(d) for d in w.menu]); return None

if __name__ == "__main__":
    first, count = int(sys.argv[1]), int(sys.argv[2]); t0 = real.monotonic()
    best, tally, days, done = {}, collections.Counter(), collections.Counter(), 0
    for seed in range(first, first + count):
        if real.monotonic() - t0 > SECS: break
        L = None
        try:
            L = Life(seed, W / f"d{first}", faults=seed % 3 != 0)
            for n in range(L.r.choice([3, 6, 10, 16])):
                if not L.step(): break
            always = L.r.choice([None, None, 1, 2])
            if always is not None and (always >= len(L.w.menu) or L.w.kind(L.w.menu[always]) != "ok"): always = None
            d = L.quiet_end(always); days[("picked" if always is not None else "nothing", d)] += 1
        except Exception as exc:
            if L is None: raise
            L.fault("ERROR", type(exc).__name__, exc, traceback.format_exc()[-600:])
        done += 1
        for kind in {k for k, *_ in L.found}:
            tally[kind] += 1; at = next(n for k, _, n in L.found if k == kind)
            if kind not in best or at < best[kind][0]: best[kind] = at, seed, next(x for k, x, _ in L.found if k == kind), L.w.trace[:at + 1], {k: v[1] for k, v in L.w.v.items()}, L.w.progs
    print("walks", done, dict(tally)); print("days until the update runs", sorted(days.items(), key=str))
    for k, (at, seed, what, tr, v, p) in best.items():
        print(f"\n== {k}: seed {seed}, {at} lines: {what[:300]}\n   kinds {v} programs {p}"); print("\n".join("   " + x for x in tr))
