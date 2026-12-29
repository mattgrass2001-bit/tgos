"""search.py PROGRAM FROM TO SECONDS [EXAMPLES] [large]: made-up PCs and shortages, one for each number from FROM to TO, judged against the same one without the limits.
large: the game has so much of what idle apps have in the others that it is 1 to 15 % above the bound up to which it is kept out of the swap."""
import collections, sys, time
from sim import *
G = "app-steam-app10-1.scope"; B = "app-firefox@1.service"
def build(seed, use, module, levels=True):
    r = random.Random(seed)
    ram = r.choice([8192, 16384, 16384, 32768, 32768, 65536])
    kind = r.choice(["zram"] * 5 + ["disk", "none", "tiny"])
    swap = {"zram": min(ram / 2, 16384), "disk": min(ram / 2, 16384), "none": 0, "tiny": 512}[kind]
    pack = r.uniform(.25, .5)
    hot = r.uniform(.02, .1) * ram
    hot = min(hot, 3000)
    fs = swap * r.choice([r.uniform(.01, .1), r.uniform(.05, .3), r.uniform(.3, .6)]); av = r.uniform(.008, .06) * ram
    pc = base(ram, swap=swap, free_swap=fs, game=r.uniform(.08, .3) * ram, hot=hot, avail=av, pack=pack, browser=(r.uniform(.02, .08) * ram, r.uniform(0, .08) * ram),
              share=r.choice([.1, .3, .5, .9]), blind=r.choice([0, .1, .3, 1]), zram=kind == "zram", disk_rate=r.choice([500, 1000, 3000]), module=module, use=use)
    if pc is None: return None
    if "large" in sys.argv:
        g = pc.groups[G]; more = (ram - 1500 - max(ram / 5, 2560)) * random.Random(seed).uniform(1.01, 1.15) - g.anon
        for idle in [x for n, x in pc.groups.items() if "idle" in n]:
            y = max(min(idle.anon - 1, more), 0); idle.anon -= y; g.anon += y; more -= y; y = max(min(idle.swapped, more), 0); idle.swapped -= y; g.swapped += y; more -= y
        if more > 1: return None
    left = av + fs * (1 - pack * pc.zram)
    what = r.choice(["finite", "finite", "hog", "hog+browser", "two hogs"])
    note = [f"{ram} {kind} pack {pack:.2f} share {pc.share} blind {pc.blind} hot {hot:.0f} swapfree {fs:.0f} avail {av:.0f}", what]
    budget = left * r.uniform(.3, .85)
    # finite wants
    if what != "hog" and what != "two hogs":
        names = [B, "app-editor-1.scope", "app-cc-1.scope", "app-vm-1.scope"]
        k = r.randint(1, 4); parts = [r.random() + .1 for _ in range(k)]; tot = sum(parts)
        for p in parts:
            n = r.choice(names); m = budget * p / tot
            if n not in pc.groups: pc.groups[n] = Group(n, 5, 0, 5, pack=pack)
            t0 = r.uniform(5, 110); d = r.choice([1, 3, 6, 12, 30]); pc.groups[n].todo.append((t0, t0 + d, m)); note.append(f"{n} +{m:.0f} at {t0:.0f} in {d}")
            if n == "app-cc-1.scope":                          # short processes: it comes and goes
                t = t0 + d
                while t < 130:
                    e = r.uniform(.5, 4); pc.groups[n].todo += [(t, t + .5, -m * .8), (t + .5, t + .5 + e, m * .8)]; t += .5 + e
    if what != "finite":
        for i in range(2 if what == "two hogs" else 1):
            n = f"app-hog{i}-1.scope"; rate = r.choice([20, 60, 150, 400, 1000]); t0 = r.uniform(5, 60)
            pc.groups[n] = Group(n, r.uniform(0, .03) * ram, 0, 5, pack=pack); pc.groups[n].todo = [(t0, t0 + 4000, rate * 4000)]; note.append(f"{n} {rate}/s from {t0:.0f}")
    if levels and r.random() < .4:
        t = r.uniform(5, 60); new = hot * r.uniform(.3, .9)
        def h(pc, t=t, new=new):
            if pc.t >= t and G in pc.groups: pc.groups[G].want_hot = new
        pc.hooks.append(h); note.append(f"level at {t:.0f}: hot {new:.0f}")
    if r.random() < .3:
        t = r.uniform(5, 100); rate = r.choice([30, 100, 300])
        def h2(pc, t=t, rate=rate):
            if G in pc.groups: pc.groups[G].reads = rate if t <= pc.t < t + 25 else 0
        pc.hooks.append(h2); note.append(f"reads {rate}/s from {t:.0f}")
    return pc, note, what
def judge(seed, module, levels=True):
    x = build(seed, True, module, levels)
    if x is None: return None
    pc, note, what = x; pc.run(140, seed); bad = []
    fin = {k: v for k, v in pc.ended.items() if "hog" not in k}
    if G in pc.ended: bad.append(('GAME ENDED', pc.ended[G], 'without', build(seed, False, module, levels)[0].run(140, seed).ended.get(G)))
    if fin or pc.lost_time > 1 or len(pc.log) > 12:
        q = build(seed, False, module, levels)[0].run(140, seed)
        for k, v in fin.items():
            if v[1] == "own limit" and v[2]["wants"] < v[2]["left"] - pc.T * .003: bad.append(("ENDED THOUGH IT FITTED", k, v, "without: ended", q.ended, "game kept", round(min(h[1] for h in q.hist), 2)))
            elif k not in q.ended and what == "finite": bad.append(("ended, not without", k, v, "without game kept", round(min(h[1] for h in q.hist), 2)))
            elif v[1] == "own limit" and what != "finite": bad.append(("browser ended beside a hog", k, v, {a: b[:2] for a, b in q.ended.items()}))
        if pc.lost_time > 1 and what != "finite": bad.append(("GAME WITHOUT FILES", round(pc.lost_time, 1), "without the program", round(q.lost_time, 1)))
        if len(pc.log) > 12: bad.append(("LINES", len(pc.log)))
    if pc.writes_per_s() > 3: bad.append(("RENEWED OFTEN", round(pc.writes_per_s(), 1)))
    return bad, note, pc
def wps(pc):
    c = collections.Counter(int(w[0]) for w in pc.capwrites); run = best = 0
    for t in range(150):
        run = run + 1 if c.get(t, 0) >= 3 else 0; best = max(best, run)
    return 9 if best > 5 else 0
Pc.writes_per_s = wps
if __name__ == "__main__":
    mod, a, b, secs = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), float(sys.argv[4]); levels = "nolevel" not in sys.argv
    t = time.time(); n = 0; kinds = collections.Counter(); ex = collections.defaultdict(list)
    for seed in range(a, b):
        if time.time() - t > secs: break
        try: x = judge(seed, mod, levels)
        except Exception as e: kinds["CRASH " + repr(e)] += 1; ex["CRASH"].append(seed); continue
        if x is None: continue
        n += 1
        for bad in x[0]: kinds[bad[0]] += 1; ex[bad[0]].append((seed, bad[1:], x[1]))
    print(mod.rsplit("/")[-1], "runs", n, "seeds", a, seed, f"{time.time()-t:.0f}s", dict(kinds))
    for k, v in ex.items():
        print("--", k)
        for e in v[:int(sys.argv[5]) if len(sys.argv) > 5 and sys.argv[5].isdigit() else 6]: print("   ", *e if isinstance(e, tuple) else (e,))
