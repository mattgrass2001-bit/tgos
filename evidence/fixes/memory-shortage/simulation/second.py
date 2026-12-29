"""second.py N PROGRAM...: two of Steam's apps at once that together need more than what may stay out of the swap (KI-566). Three kinds, N of each:
leak: a game is played, and the other app, a tool, takes memory without end.
start: a game was left open in its menu, where it draws on, and the one that is played now starts beside it. It needs 0.6 to 1.1 times what is really left.
level: both are open, and the one that is played loads a level that needs as much.
For the game that is played: in how many it got a limit, in how many it was ended, how much of it lay in the swap at most (the mean), and for how long less than half of its files were there with less than a tenth of the
swap free."""
import sys
from sim import *
S = "app-steam-app20-1.scope"                                                           # the other app; G is the one that is played


def run(program, seed, kind):
    r = random.Random(seed); ram = r.choice([16384, 32768]); swap = min(ram / 2, 16384); pack = r.uniform(.25, .45); hot = r.uniform(.03, .08) * ram; bound = ram - 1500 - max(ram / 5, 2560)
    other = r.uniform(.3, .55) * bound if kind != "leak" else 5
    all_of_it = bound * r.uniform(1.03, 1.15)                                           # what both need in the end
    small = {"leak": r.uniform(.2, .35) * bound, "start": 300, "level": (all_of_it - other) * r.uniform(.5, .8)}[kind]
    more = all_of_it - other - small; fs = swap * r.uniform(.3, .95) if kind != "leak" else swap * r.uniform(.6, .95); part = r.uniform(.6, 1.1)
    avail = more / part - fs * (1 - pack) if kind != "leak" else r.uniform(.45, .55) * ram
    if avail < ram * .01: return None
    pc = base(ram, free_swap=fs, game=small, hot=hot, avail=avail + other, pack=pack, use=bool(program), share=r.choice([.1, .3, .5]), blind=r.choice([.1, .3, 1]), module=program)
    if pc is None: return None
    pc.noise = 4; pc.groups[S] = Group(S, other, 0, 100, pack=pack); seconds = r.choice([15, 40, 90]) if kind == "start" else r.choice([3, 8, 20])
    if kind == "leak": rate = r.choice([100, 200, 400]); pc.groups[S].todo = [(5, 4005, rate * 4000)]
    else: pc.groups[G].todo = [(10, 10 + seconds, more)]
    pc.swapped = 0
    def most(pc): pc.swapped = max(pc.swapped, pc.groups[G].swapped if G in pc.groups else 0)
    pc.hooks.append(most)
    pc.run(260 if kind == "leak" else 10 + seconds + 40, seed)
    return pc


if __name__ == "__main__":
    n = int(sys.argv[1])
    for kind in ("leak", "start", "level"):
        for program in [*sys.argv[2:], None]:
            runs = []; seed = 0
            while len(runs) < n:                                                        # a PC that cannot be made is left out, the same ones for each program
                runs += [pc] if (pc := run(program, seed, kind)) else []; seed += 1
            limited = lambda name: sum(any(w[1] == name for w in pc.capwrites) for pc in runs)
            print(f"{kind}, {program.rsplit('/')[-1] if program else 'the games held, no limits'}: of {len(runs)} the played game got a limit in {limited(G)} and was ended in {sum(G in pc.ended for pc in runs)}, and {sum(pc.swapped for pc in runs) / n:.0f} MiB of it lay in the swap; "
                  f"the other one: {limited(S)} and {sum(S in pc.ended for pc in runs)}; under half of its files for {sum(pc.lost_time for pc in runs):.1f} s in all, over 1 s in {sum(pc.lost_time > 1 for pc in runs)}", flush=True)
