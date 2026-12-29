"""review.py N PROGRAM...: the made-up shortages of the review of step 14, made without a look at the other ones (KI-566). N of each kind; the memory of half of the PCs is shared with the graphics:
over: the game needs 1.0 to 1.8 times the bound, a part of it lies in the swap, one to three apps need a part of what is left, and nothing runs away.
over, hog: the same, and a program runs away.
leak: the game itself takes more and more until it crosses the bound, and one to three apps need a part of what is left.
near: the game is within 2 % of the bound and needs a little more for some seconds again and again. In six of ten a program runs away."""
import sys
from sim import *
E = "app-editor-1.scope"


def run(program, seed, kind):
    r = random.Random(f"{kind} {seed}"); ram = r.choice([7800, 15500, 15500, 32000]); swap = r.choice([ram / 2, ram / 2, 8192 if ram < 20000 else 16384, 1024])
    system = r.uniform(.2, .38) * ram if r.random() < .5 else r.uniform(900, 2000); zram = r.random() < .75; pack = r.uniform(.22, .5); bound = max(ram - system - max(ram / 5, 2560), 700)
    size = bound * r.uniform(*{"over": (1.0, 1.8), "leak": (.6, .98), "near": (.98, 1.0)}[kind[:4]]); hot = min(r.uniform(.02, .1) * ram, 2500)
    free_swap = swap * r.choice([r.uniform(.02, .1), r.uniform(.08, .3), r.uniform(.3, .7)]); avail = r.uniform(.01, .06) * ram; part = size * r.uniform(0, .5) if kind[:4] == "over" else 0
    pc = base(ram, swap=swap, free_swap=free_swap, game=300, hot=hot, avail=avail + max(size - part - 300, 0), pack=pack, browser=(r.uniform(.03, .08) * ram, r.uniform(0, .06) * ram), module=program, use=bool(program),
              system=system, share=r.choice([.1, .3, .5, .9]), blind=r.choice([0, .1, .3, 1]), zram=zram, disk_rate=r.choice([500, 1000, 3000]))
    if pc is None: return None
    game = pc.groups[G]; game.anon = size - part
    for idle in [x for name, x in pc.groups.items() if "idle" in name]:
        y = min(max(idle.swapped - 1, 0), part - game.swapped); idle.swapped -= y; game.swapped += y
    if kind[:4] == "over" and game.anon + game.swapped < bound: return None                # the swap has no room for that part
    pc.noise = 4; left = avail + free_swap * (1 - pack * zram); pc.groups[E] = Group(E, r.uniform(.005, .02) * ram, 0, 5, pack=pack)
    for name in r.sample([B, E, "app-chat-1.scope"], r.randint(1, 3)):
        start = r.uniform(5, 90); pc.groups.setdefault(name, Group(name, 60, 0, 5, pack=pack)).todo.append((start, start + r.choice([1, 4, 10, 30, 60]), left * r.uniform(.1, .5)))
    if "hog" in kind or kind == "near" and r.random() < .6:
        start = r.uniform(5, 60); pc.groups[H] = Group(H, r.uniform(0, .03) * ram, 0, 5, pack=pack); pc.groups[H].todo = [(start, start + 4000, r.choice([20, 60, 150, 400]) * 4000)]
    if kind == "leak": game.todo = [(5, 4005, r.choice([10, 30, 80, 200]) * 4000)]
    t = 3
    while kind == "near" and t < 130:
        more, d, stays = r.uniform(.002, .02) * bound, r.uniform(.5, 3), r.uniform(1, 6); game.todo += [(t, t + d, more), (t + d + stays, t + 2 * d + stays, -more)]; t += 2 * d + stays + r.uniform(1, 12)
    pc.swapped = pc.changes = 0; write = pc.write
    def most(pc): pc.swapped = max(pc.swapped, pc.groups[G].swapped if G in pc.groups else 0)
    def counted(path, text): pc.changes += path == f"{APPS}/{G}/memory.swap.max" and pc.t > 1; write(path, text)
    pc.hooks.append(most); pc.write = counted; pc.run(140, seed); return pc


if __name__ == "__main__":
    n = int(sys.argv[1])
    for kind in ("over", "over, hog", "leak", "near"):
        for program in [*sys.argv[2:], None]:
            runs = []; seed = 0
            while len(runs) < n: runs += [pc] if (pc := run(program, seed, kind)) else []; seed += 1
            apps = [pc.ended.keys() - {G, H} for pc in runs]; fitted = sum(pc.ended[x][1] == "own limit" and pc.ended[x][2]["wants"] < pc.ended[x][2]["left"] - pc.T * .003 for pc, names in zip(runs, apps) for x in names)
            print(f"{kind}: {program.rsplit('/')[-1] if program else 'the games held, no limits'}: of {n} the game was ended in {sum(G in pc.ended for pc in runs)}, limited in {sum(any(w[1] == G for w in pc.capwrites) for pc in runs)}; the program that runs away was ended in {sum(H in pc.ended for pc in runs)}; "
                  f"{sum(map(len, apps))} other apps in {sum(map(bool, apps))}, {fitted} of them though they fitted; the game under half of its files for {sum(pc.lost_time for pc in runs):.1f} s in all, over 1 s in {sum(pc.lost_time > 1 for pc in runs)}; "
                  f"{sum(pc.swapped for pc in runs) / n:.0f} MiB of it lay in the swap, its setting changed {max(pc.changes for pc in runs)} times at most", flush=True)
