"""A launcher in the game's own group is the process with the most mapped files when memory is short; the kernel takes them; it stays open in the background and does not read them again. The game itself
starts, maps its files and becomes the largest. Then a browser needs PART of what is really left. Nothing runs away: it must not be ended."""
import sys
from sim import *
L = "launcher"
def run(program, seed):
    r = random.Random(seed); ram = r.choice([16384, 32768]); swap = min(ram / 2, 16384); hot = r.uniform(.03, .08) * ram; lf = r.uniform(250, 600)
    pc = base(ram, free_swap=swap * r.uniform(.04, .15), game=ram * .05, hot=30, avail=r.uniform(.02, .04) * ram + hot, use=bool(program), share=r.choice([.1, .3, .5]), blind=r.choice([.3, 1]), module=program)
    if pc is None: return None
    g = pc.groups[G]; g.vm = ram; pc.noise = 4
    x = pc.groups[L] = Group(L, 200, 0, lf, where="/other"); x.vm = ram; pc.groups["app-idle1-1.scope"].anon -= min(lf + 200, pc.groups["app-idle1-1.scope"].anon - 1)
    read = pc.read
    def patched(path):
        if path == f"{APPS}/{G}/cgroup.procs": return f"{G}\n{L}\n"
        if path == f"/proc/{L}/status": return f"Name:\tx\nVmSize:\t {ram * 1024} kB\nRssAnon:\t {int(x.anon * 1024)} kB\nRssFile:\t {int(x.hot * 1024)} kB\nRssShmem:\t 0 kB\n"
        return read(path)
    pc.read = patched
    # the kernel takes the files of the one that is not in use (the launcher) first
    def idle(pc):
        x.want_hot = x.hot
        if 12 <= pc.t < 14:
            y = min(x.hot - lf * .15, lf * .85 * pc.dt / 2)
            if y > 0: x.hot -= y; x.want_hot = x.hot; pc.fstolen += y; x.stolen += y
        if pc.t >= 15: g.want_hot = min(hot, g.want_hot + hot * pc.dt / 6)
    pc.hooks.append(idle); wait = r.choice([5, 20, 60]); seconds, part = r.choice([4, 8, 15]), r.uniform(.4, .95); note = {}
    def browser(pc):
        left = pc.truth(pc.groups[B]); note.update(left=round(left), needs=round(left * part), missed={k[-12:]: round(v / MIB) for k, v in pc.last.missed.items()} if program and isinstance(pc.last.missed, dict) else None)
        pc.groups[B].todo = [(pc.t, pc.t + seconds, left * part)]
    pc.hooks.append(at(23 + wait, browser)); pc.run(23 + wait + seconds + 25, seed)
    return pc, B in pc.ended, note, (ram, round(lf), wait, seconds)
n = int(sys.argv[1])
for program in [*sys.argv[2:], None]:
    ended, ex, k = 0, [], 0
    for seed in range(n):
        y = run(program, seed)
        if y is None: continue
        k += 1; ended += y[1]
        if y[1]: ex.append((seed, y[2], y[3], y[0].ended[B][:2]))
    print(program and program.rsplit("/")[-1], "browser ended in", ended, "of", k, flush=True)
    for e in ex[:4]: print("   ", e)
