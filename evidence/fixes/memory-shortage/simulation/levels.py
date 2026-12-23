"""levels.py N PROGRAM...: a game changes its level while the swap is nearly full, and then a browser needs a part of what is really left. Nothing runs away, so the browser must not be ended.
Three kinds: the game gives back memory of its own (and keeps the addresses) and files; it maps other files in the place of the first; the same while it reads 300 MiB of new files each second."""
import sys
from sim import *


def run(program, seed, kind):
    r = random.Random(seed); ram = r.choice([16384, 32768]); swap = min(ram / 2, 16384); hot = r.uniform(.03, .09) * ram
    pc = base(ram, free_swap=swap * r.uniform(.01, .09), game=ram * .2, hot=hot, avail=r.uniform(.01, .03) * ram, use=bool(program), share=r.choice([.1, .3, .5]), blind=r.choice([.1, .3, 1]), module=program)
    pc.noise, game, gives = 4, pc.groups[G], hot * r.uniform(.3, .8); game.vm = ram
    new = r.uniform(.005, .05) * ram if kind == 0 else gives * r.uniform(.1, .5); T = 30 + r.random() * 2
    if kind == 0: game.todo = [(T, T + .2, -new)]                                       # memory of its own; the addresses stay
    if kind == 2: game.reads = 300
    def level(pc):
        if kind == 0: game.want_hot = hot - gives
        else: game.cold += min(gives, game.hot); game.hot -= min(gives, game.hot); game.want_hot = hot - gives + new; game.vm = ram + gives - new
    pc.hooks.append(at(T + (.1 if kind == 0 else 0), level)); wait, seconds, part = r.choice([1, 5, 20]), r.choice([3, 8, 15]), r.uniform(.3, .9)
    def browser(pc): pc.groups[B].todo = [(pc.t, pc.t + seconds, pc.truth(pc.groups[B]) * part)]
    pc.hooks.append(at(T + wait, browser)); pc.run(80, seed)
    return B in pc.ended


if __name__ == "__main__":
    n = int(sys.argv[1])
    for program in [*sys.argv[2:], None]:
        print(f"{program.rsplit('/')[-1] if program else 'without the program'}: of {n} changes of each kind the browser was ended in", ", ".join(str(sum(run(program, seed, kind) for seed in range(n))) for kind in range(3)), flush=True)
