"""again.py N PROGRAM...: a program runs away and is ended at its limit; GAP seconds later it is started again (another scope) and runs away again. How much of the game's files goes the second time?"""
import collections, sys
from sim import *
H2 = "app-hog-2.scope"
def run(mod, seed, use=True):
    r = random.Random(seed); ram = r.choice([16384, 32768]); sw = min(ram/2, 16384); hot = min(r.uniform(.04, .09)*ram, 2500)
    pc = base(ram, free_swap=sw*r.uniform(.03, .3), game=ram*.2, hot=hot, avail=r.uniform(.01, .05)*ram, use=use, share=r.choice([.1, .3, .5]), blind=r.choice([.1, .3, 1]), module=mod); pc.noise = 4
    rate = r.choice([150, 300, 700, 1500]); gap = r.choice([2, 5, 15, 30]); pc.groups[H] = Group(H, 50, 0, 5); pc.groups[H].todo = [(10, 2010, rate*2000)]; st = [None, None, None]
    def h(pc):
        if st[0] is None and H in pc.ended: st[0] = pc.t; st[2] = [k.name if hasattr(k,'name') else k for k in getattr(pc, "last").capped] if hasattr(pc, "last") else None
        if st[0] and st[1] is None and pc.t > st[0] + gap:
            st[1] = pc.t; pc.groups[H2] = Group(H2, 50, 0, 5); pc.groups[H2].todo = [(pc.t, pc.t+2000, rate*2000)]; pc.lost1 = pc.lost_time; pc.lost_time = 0; pc.hist.clear(); st[2] = [str(k)[-15:] for k in pc.last.capped] if use else []
    pc.hooks.append(h); pc.run(110, seed); return pc, st, [ram, f"rate {rate} gap {gap} share {pc.share} blind {pc.blind}"]
if __name__ == "__main__":
    n = int(sys.argv[1]); base_ = None
    for mod in sys.argv[2:]:
        L, M, stale, ex = [], [], 0, []
        for seed in range(n):
            pc, st, note = run(mod, seed)
            if st[1] is None: continue
            m = min((h[1] for h in pc.hist), default=1); L.append(pc.lost_time); M.append(m); stale += bool(st[2]); ex.append((round(m, 2), round(pc.lost_time, 1), seed, *note, st[2], {k[4:]: v[:2] for k, v in pc.ended.items()}))
        S = [m for m, e in zip(M, ex) if e[5]]
        print(f"{mod.rsplit("/")[-1]}: runs {len(L)} first one still in capped {stale}; second time: under half of the files {sum(L):.1f} s, over 1 s {sum(x > 1 for x in L)}; least part of files, mean {sum(M)/len(M):.2f}, where stale {sum(S)/max(len(S),1):.2f}", flush=True)
        for e in sorted(ex, key=lambda e: e[0])[:3]: print("    ", *e)
