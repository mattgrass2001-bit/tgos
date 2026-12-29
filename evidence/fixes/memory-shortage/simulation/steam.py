"""steam.py N PROGRAM...: Steam's own group fills the memory with processes that are each smaller than its client of 0.85 GiB, beside a game of 15 to 45 % of the memory (KI-566). Who is ended? In half of the PCs another
program runs away as well. At a limit of its own the model ends the whole group; the kernel ends one process there, and that would be the client."""
import sys
from sim import *
STEAM = "app-steam@autostart.service"


def run(program, seed):
    r = random.Random(seed); ram = r.choice([15500, 32000]); swap = ram / 2; pack = r.uniform(.22, .5)
    pc = base(ram, swap=swap, free_swap=swap * r.uniform(.05, .4), game=r.uniform(.15, .45) * ram, hot=r.uniform(.02, .08) * ram, avail=r.uniform(.01, .05) * ram, pack=pack, module=program, use=bool(program),
              browser=(r.uniform(.02, .08) * ram, r.uniform(0, .06) * ram), share=r.choice([.1, .3, .5]), blind=r.choice([.1, .3, 1]))
    if pc is None: return None
    rate = r.choice([60, 150, 400]); pc.groups[STEAM] = Group(STEAM, 600, 250, 60, pack=pack); pc.groups[STEAM].todo = [(8, 4008, rate * 4000)]
    if seed % 2: pc.groups[H] = Group(H, 50, 0, 5, pack=pack); pc.groups[H].todo = [(8, 4008, rate * r.uniform(.4, .9) * 4000)]
    for name, size in ((STEAM, 850), (B, 700), *((f"app-idle{i}-1.scope", 600) for i in range(4))): pc.groups[name].largest = size
    pc.run(110, seed); return pc


if __name__ == "__main__":
    n = int(sys.argv[1])
    for program in [*sys.argv[2:], None]:
        runs = []; seed = 0
        while len(runs) < n: runs += [pc] if (pc := run(program, seed)) else []; seed += 1
        how = lambda name, by: sum(pc.ended.get(name, "  ")[1] == by for pc in runs)
        print(f"{program.rsplit('/')[-1] if program else 'the games held, no limits'}: of {n} the game was ended in {how(G, 'global')}, first of all in {sum(next(iter(pc.ended), '') == G for pc in runs)}; Steam's group at its limit in {how(STEAM, 'own limit')}, by a choice among all in {how(STEAM, 'global')}; "
              f"the other program that runs away at its limit in {how(H, 'own limit')}, by a choice among all in {how(H, 'global')}; the game under half of its files for {sum(pc.lost_time for pc in runs):.1f} s in all, over 1 s in {sum(pc.lost_time > 1 for pc in runs)}", flush=True)
