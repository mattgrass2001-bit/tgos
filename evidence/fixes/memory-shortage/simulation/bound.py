"""bound.py N PROGRAM...: a game near the bound up to which it is kept out of the swap, or above it (KI-566). Four kinds, N of each, on PCs with a swap in the memory and on a disk:
crossing: a program runs away, and when it has filled the swap the game needs 100 to 500 MiB more, which is over the bound.
swinging: the same, but the graphics driver takes 60 to 300 MiB and gives them back every four seconds, so that the game fits and does not fit in turns.
large: the game is above the bound from the beginning, a part of it lies in the swap, and a program runs away.
fits: the same large game, nothing runs away, and a browser needs 0.4 to 0.95 of what is really left: it must not be ended."""
import sys
from sim import *


def run(program, seed, kind):
    r = random.Random(seed); ram = r.choice([16384, 32768]); swap = min(ram / 2, 16384); zram = r.random() < .5; pack = r.uniform(.2, .3); hot = r.uniform(.01, .04) * ram; bound = ram - 1500 - max(ram / 5, 2560); d = r.uniform(60, 300)
    size = bound * r.uniform(1.01, 1.15) if kind in ("large", "fits") else bound - d / 2
    pc = base(ram, free_swap=swap * r.uniform(.03, .2), game=300, hot=hot, avail=r.uniform(.01, .03) * ram + size - 300, browser=(300, 500), pack=pack, zram=zram, use=bool(program), share=r.choice([.1, .3, .5]), blind=r.choice([.1, .3, 1]), module=program)
    if pc is None: return None
    pc.noise = 4; game = pc.groups[G]; idle = pc.groups["app-idle2-1.scope"]; part = min(size * r.uniform(.05, .2), idle.swapped - 1) if kind in ("large", "fits") else 0
    game.anon, game.swapped, idle.swapped = size - part, part, idle.swapped - part
    pc.changes, write = 0, pc.write
    def counted(path, text): pc.changes += path == f"{APPS}/{G}/memory.swap.max" and pc.t > 1; write(path, text)
    pc.write = counted
    if kind == "fits":
        seconds = r.choice([4, 8, 15]); need = r.uniform(.4, .95)
        def browser(pc): pc.groups[B].todo = [(pc.t, pc.t + seconds, pc.truth(pc.groups[B]) * need)]
        pc.hooks.append(at(20, browser)); pc.run(60, seed); return pc
    rate = r.choice([100, 200, 400]); pc.groups[H] = Group(H, 50, 0, 5, pack=pack); pc.groups[H].todo = [(10, 4010, rate * 4000)]
    if kind == "crossing": pc.hooks.append(at(10 + pc.truth(pc.groups[H]) * .8 / rate, lambda pc: game.todo.append((pc.t, pc.t + 1, d / 2 + r.uniform(100, 500)))))
    if kind == "swinging": pc.outside_todo = [x for t in range(4, 90, 8) for x in ((t, t + 1, d), (t + 4, t + 5, -d))]
    pc.run(90, seed); return pc


if __name__ == "__main__":
    n = int(sys.argv[1])
    for kind in ("crossing", "swinging", "large", "fits"):
        for program in [*sys.argv[2:], None]:
            runs = []; seed = 0
            while len(runs) < n:
                runs += [pc] if (pc := run(program, seed, kind)) else []; seed += 1
            print(f"{kind}, {program.rsplit('/')[-1] if program else 'the games held, no limits'}: {n} PCs, " + (f"the browser was ended in {sum(B in pc.ended for pc in runs)}" if kind == "fits" else
                  f"the program that runs away was ended in {sum(H in pc.ended for pc in runs)}, at its limit in {sum(pc.ended.get(H, '  ')[1] == 'own limit' for pc in runs)}")
                  + f"; the game in {sum(G in pc.ended for pc in runs)}, others in {sum(bool(pc.ended.keys() - {H, G, B}) for pc in runs)}; the game under half of its files for {sum(pc.lost_time for pc in runs):.1f} s in all, over 1 s in {sum(pc.lost_time > 1 for pc in runs)}; "
                  f"its setting changed {max(pc.changes for pc in runs)} times at most", flush=True)
