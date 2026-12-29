"""A model of a PC, written in the sixth review and extended in the later ones. It runs the real on() of tgos-game-memory over a /proc and a tree of control groups that exist only in this program.
It knows sizes and rates, not pages: what it says about the kernel is an assumption, and the small VMs and the whole TGOS check it. All sizes are MiB here and bytes in the files."""
import errno, importlib.util, importlib.machinery, io, contextlib, types, os as real_os, random
MIB = 1 << 20
APPS = "/sys/fs/cgroup/user.slice/app.slice"
SESSION = "/sys/fs/cgroup/user.slice/session.slice"

class P:                                   # a path in the made-up file system
    __slots__ = ("s", "fs")
    fsys = None
    def __init__(self, s): self.s = str(s)
    def __truediv__(self, o): return P(self.s + "/" + str(o))
    def __hash__(self): return hash(self.s)
    def __eq__(self, o): return isinstance(o, P) and self.s == o.s
    def __lt__(self, o): return self.s < o.s
    def __str__(self): return self.s
    __repr__ = __str__
    @property
    def name(self): return self.s.rsplit("/", 1)[1]
    @property
    def parent(self): return P(self.s.rsplit("/", 1)[0])
    def exists(self): return P.fsys.exists(self.s)
    is_dir = exists
    def iterdir(self): return [P(self.s + "/" + n) for n in P.fsys.listdir(self.s)]
    def glob(self, _): return [self] if self.exists() else []
    def read_text(self, **k): return P.fsys.read(self.s)
    def write_text(self, t): return P.fsys.write(self.s, t)

class Stop(BaseException): pass

class Group:
    def __init__(s, name, anon=0, swapped=0, hot=0, cold=0, shm=0, shm_mapped=True, active=True, pack=0.33, where=APPS, locked=0):
        s.name, s.anon, s.swapped, s.hot, s.want_hot, s.cold, s.shm, s.shm_mapped = name, float(anon), float(swapped), float(hot), float(hot), float(cold), float(shm), shm_mapped
        s.pack, s.where, s.max, s.swap_max = pack, where, None, None          # None: "max"
        s.xattr, s.cpu, s.active, s.locked = {}, 0.0, active, locked
        s.todo = []                       # (t0, t1, MiB)  growth (or shrink) of anon, evenly spread
        s.debt = 0.0                      # wanted and not yet given
        s.writes = 0; s.stalled = 0.0; s.reads = 0.0; s.stolen = 0.0
        s.of_game = False; s.vm = 0                  # vm: the memory that it has reserved before, in MiB; 0: it maps what it fills at once
        s.largest = 0; s.score = 100 if "steam-app" in name else 200                   # largest: the size of its largest process when it has several, 0: it is one process
    def current(s): return s.anon + s.shm + s.hot + s.cold
    def size(s): return s.anon + s.shm + s.swapped

class Pc:
    """share: the part of what is reclaimed that comes from anon memory while the swap has room. blind: how willingly mapped files go, 1 = as others."""
    def __init__(s, ram, swap, system=1500, share=0.5, blind=0.3, zram=True, disk_rate=1000, dt=0.05, module=None, use=True, no_reclaim=True):
        s.T, s.swap, s.system, s.share, s.blind, s.zram, s.rate, s.dt = float(ram), float(swap), system, share, blind, zram, disk_rate, dt
        s.groups, s.t, s.log, s.ended, s.use, s.boot = {}, 0.0, [], {}, use, 1000.0
        s.outside, s.outside_todo, s.gpu, s.gpu_reclaim = 0.0, [], 0.0, None
        s.hooks = []; s.end = 100; s.hist = []; s.out = io.StringIO(); s.capwrites = []
        s.low = ram * 0.004; s.reserve = ram * 0.006
        s.pack_of_swap = 0.0; s.lost_time = 0.0; s.zstore = 0.0
        s.path = str(module)
    # ---- numbers
    def used_swap(s): return sum(g.swapped for g in s.groups.values()) + s.other_swapped
    fstolen = 0.0; other_swapped = 0.0; dead_mapped = 0.0; dead_stolen = 0.0; noise = 0.0
    def zs(s): return sum(g.swapped * g.pack for g in s.groups.values()) + s.other_swapped * 0.33 if s.zram else 0.0
    def free(s): return s.T - s.system - s.outside - s.gpu - s.zs() - sum(g.current() for g in s.groups.values())
    def swap_free(s): return max(s.swap - s.used_swap(), 0.0)
    def files(s): return sum(g.hot + g.cold for g in s.groups.values())
    def available(s):
        f = s.files(); return max(s.free() - s.reserve + f - min(f / 2, s.low), 0)
    # ---- the file system
    def group_of(s, path):
        where, _, name = path.rpartition("/")
        g = s.groups.get(name)
        return g if g and g.where == where else None
    def exists(s, path): return s.group_of(path) is not None
    def listdir(s, path): return [n for n, g in s.groups.items() if g.where == path]
    def read(s, path):
        b = lambda x: str(int(x * MIB) // 4096 * 4096)
        k = lambda x: int(x * 1024)
        if path == "/proc/meminfo":
            an = sum(g.anon for g in s.groups.values()); sh = sum(g.shm for g in s.groups.values())
            t = (f"MemTotal: {k(s.T)} kB\nMemFree: {k(max(s.free(),0))} kB\nMemAvailable: {k(max(s.available() + (s.rng.uniform(-s.noise, s.noise) if s.noise else 0), 0))} kB\nBuffers: 0 kB\nCached: {k(s.files()+sh)} kB\n"
                 f"AnonPages: {k(an)} kB\nSReclaimable: 0 kB\nSwapTotal: {k(s.swap)} kB\nSwapFree: {k(s.swap_free())} kB\n")
            return t + (f"GPUReclaim: {k(s.gpu_reclaim)} kB\n" if s.gpu_reclaim is not None else "")
        if path.startswith("/proc/") and path.endswith("/status"): g = s.groups[path.split("/")[2]]; m = g.shm if g.shm_mapped else 0; more = [x for x in s.groups.values() if x.of_game] if "steam-app" in g.name else []; hot = g.hot + sum(x.hot for x in more); want = max(g.want_hot, g.hot) + sum(max(x.want_hot, x.hot) for x in more); return f"Name:\tx\nVmSize:\t {int(((g.vm if g.vm else g.anon + g.swapped) + m + want + 500) * 1024)} kB\nRssAnon:\t {int(g.anon * 1024)} kB\nRssFile:\t {int(hot * 1024)} kB\nRssShmem:\t {int(m * 1024)} kB\n"
        if path.endswith("/comm"): return "steam\n" if "app-steam@" in path else "x\n"
        if path == "/proc/vmstat": return f"nr_zspages {int(s.zs()*256)}\npgsteal_file {int(s.fstolen*256)}\n"
        if path == APPS + "/memory.stat":
            gs = [g for g in s.groups.values() if g.where == APPS]
            return f"file_mapped {b(sum(g.hot + (g.shm if g.shm_mapped else 0) for g in gs) + s.dead_mapped)}\npgsteal {int((sum(g.stolen for g in gs) + s.dead_stolen) * 256)}\n"
        where, _, f = path.rpartition("/"); g = s.group_of(where)
        if g is None: raise FileNotFoundError(errno.ENOENT, path)
        if f == "memory.stat":
            files = g.hot + g.cold
            return (f"anon {b(g.anon)}\nfile {b(files+g.shm)}\nshmem {b(g.shm)}\nfile_mapped {b(g.hot + (g.shm if g.shm_mapped else 0))}\nactive_file {b(files*.3)}\ninactive_file {b(files*.7)}\npgsteal {int(g.stolen*256)}\n")
        if f == "memory.current": return b(g.current()) + "\n"
        if f == "memory.swap.current": return b(g.swapped) + "\n"
        if f == "memory.max": return ("max" if g.max is None else b(g.max)) + "\n"
        if f == "memory.swap.max": return ("max" if g.swap_max is None else b(g.swap_max)) + "\n"
        if f == "cgroup.events": return "populated 1\n"
        if f == "cpu.stat": return f"usage_usec {int(g.cpu*1e6)}\n"
        if f == "cgroup.procs": return g.name + "\n"
        raise FileNotFoundError(path)
    def write(s, path, text):
        where, _, f = path.rpartition("/"); g = s.group_of(where)
        if g is None: raise FileNotFoundError(errno.ENOENT, path)
        v = None if text == "max" else int(text) / MIB
        if f == "memory.max":
            g.max = v
            if v is not None: g.writes += 1; s.capwrites.append((s.t, g.name, v - g.current(), (g.swap_max or 0) - g.swapped))
        elif f == "memory.swap.max": g.swap_max = v
    # ---- the kernel
    def swap_out(s, g, x):
        """x of g's memory goes into the swap; answer: what went."""
        x = min(x, max(g.anon - g.locked, 0), s.swap_free(), float("inf") if g.swap_max is None else max(g.swap_max - g.swapped, 0))
        g.anon -= x; g.swapped += x; g.stolen += x; return x
    def reclaim(s, need):
        """global: until `need` more is free"""
        for _ in range(12):
            if need <= 0.01: return True
            can = [g for g in s.groups.values() if g.swap_max != 0 and g.anon > g.locked + 1]
            idle = {g: (g.anon - g.locked) * (0.15 if g.active else 1.0) for g in can}
            a = need * s.share if idle and s.swap_free() > 0.5 else 0.0
            files = {(g, k): getattr(g, k) * w for g in s.groups.values() for k, w in (("cold", 1.0), ("hot", s.blind)) if getattr(g, k) > 0.01}
            total = sum(files.values())
            if total < 1: a = need if a else 0.0
            before = s.free()
            if a:
                tot = sum(idle.values())
                for g, w in idle.items(): s.swap_out(g, a / (1 - g.pack * s.zram) * w / tot)
            fneed = need - (s.free() - before)
            if total > 0 and fneed > 0:
                for (g, k), w in files.items():
                    y = min(getattr(g, k), fneed * w / total); setattr(g, k, getattr(g, k) - y); g.stolen += y; s.fstolen += y
            got = s.free() - before
            if got < 0.005: return False
            need -= got
        return need <= 0.5
    def kill(s, g, how):
        s.ended[g.name] = (round(s.t, 2), how, dict(debt=g.debt, left=s.truth(g), wants=g.debt + sum(m * (min(1, (t1 - s.t) / (t1 - t0)) if s.t > t0 else 1) for t0, t1, m in g.todo if t1 > s.t and m > 0)))
        s.dead_stolen += g.stolen if g.where == APPS else 0
        del s.groups[g.name]
    def truth(s, g=None):
        """What could still be taken without a file that the games and KDE use: free memory, cold files, other apps' files, and the swap for what it holds packed."""
        need_hot = sum(x.want_hot - x.hot for x in s.groups.values() if x.where == SESSION_WHERE or "steam-app" in x.name)
        others = sum(x.hot for x in s.groups.values() if not (x.where == SESSION_WHERE or "steam-app" in x.name))
        return s.free() - s.reserve - s.low + sum(x.cold for x in s.groups.values()) + others + s.swap_free() * (1 - (g.pack if g else .33) * s.zram) - need_hot
    def give(s, g, x, kind="anon"):
        """g takes x more. False when it was ended for it."""
        if g.max is not None and g.current() + x > g.max:
            need = g.current() + x - g.max
            y = min(g.cold, need); g.cold -= y; need -= y; g.stolen += y; s.fstolen += y
            if need > 0: need -= s.swap_out(g, need)
            if need > 0: y = min(g.hot, need); g.hot -= y; need -= y; g.stolen += y; s.fstolen += y
            if need > 0.02:
                if kind != "anon": return True
                s.kill(g, "own limit"); return False
        lack = x + s.low - s.free()
        if lack > 0 and not s.reclaim(lack) and s.free() < x:
            if kind != "anon": return True
            big = max(s.groups.values(), key=lambda q: (q.largest or q.anon + q.swapped) + q.score / 1000 * (s.T + s.swap) if q.where == APPS else 0)
            s.kill(big, "global")
            if big is g: return False
        setattr(g, kind, getattr(g, kind) + x); return True
    def step(s, dt):
        s.t += dt
        for h in s.hooks: h(s)
        for t0, t1, m in s.outside_todo:
            if t0 < s.t <= t1 + 1e-9:
                x = m * dt / (t1 - t0); lack = x + s.low - s.free()
                if lack > 0: s.reclaim(lack)
                s.outside += x
        order = list(s.groups.values()); s.rng.shuffle(order)
        for g in order:
            if g.name not in s.groups: continue
            if g.active: g.cpu += dt
            alive = True
            for t0, t1, m in g.todo:
                if t0 < s.t <= t1 + 1e-9:
                    x = m * dt / (t1 - t0)
                    if x >= 0: alive = s.give(g, x)
                    else:
                        x = -x; y = min(g.anon * g.anon / max(g.anon + g.swapped, 1), x); g.anon -= y; g.swapped = max(g.swapped - (x - y), 0)
                    if not alive: break
            if not alive: continue
            if g.hot > g.want_hot: g.cold += g.hot - g.want_hot; g.hot = g.want_hot      # munmap: the pages stay in the cache
            elif g.hot < g.want_hot - 0.01: s.give(g, min(g.want_hot - g.hot, s.rate * dt), "hot")
            if g.reads: s.give(g, g.reads * dt, "cold")
        game = [g for g in s.groups.values() if "steam-app" in g.name]
        if game:
            w = sum(g.want_hot for g in game); r = sum(g.hot for g in game)
            part = r / w if w else 1
            s.hist.append((s.t, part, s.swap_free(), s.truth()))
            if part < 0.5 and s.swap_free() <= s.swap * .1: s.lost_time += dt
    # ---- run
    def run(s, end, seed=0):
        s.end = end; s.rng = random.Random(seed); P.fsys = s
        if not s.use:
            for g in s.groups.values():
                if "steam-app" in g.name: g.swap_max = 0
            while s.t < end: s.step(s.dt)
            return s
        spec = importlib.util.spec_from_loader("tgm", importlib.machinery.SourceFileLoader("tgm", s.path)); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        def sleep(x):
            for _ in range(max(1, round(x / s.dt))): s.step(s.dt)
            if s.t >= end: raise Stop
        def setx(p, n, v):
            g = s.group_of(p.s)
            if g is None: raise FileNotFoundError(errno.ENOENT, p.s)
            g.xattr[n] = v
        def getx(p, n):
            g = s.group_of(p.s)
            if g is None or n not in g.xattr: raise OSError(errno.ENODATA, p.s)
            return g.xattr[n]
        def rmx(p, n): getx(p, n); del s.group_of(p.s).xattr[n]
        m.time = types.SimpleNamespace(monotonic=lambda: s.boot + s.t, sleep=sleep)
        m.os = types.SimpleNamespace(setxattr=setx, getxattr=getx, removexattr=rmx, environ={}, open=lambda path, flags: path, O_WRONLY=1, O_TRUNC=2, O_NONBLOCK=4)
        class F:
            def __init__(f, path, mode): f.path = path
            def __enter__(f): return f
            def __exit__(f, *a): return False
            def write(f, text): f.path.write_text(text)
        m.open = F
        m.PROC = P("/proc"); m.CGROUP = P("/sys/fs/cgroup"); m.apps_slice = lambda: P(APPS); s.m = m
        real_last = m.Last
        def last(): s.last = real_last(); return s.last
        m.Last = last
        class Out(io.StringIO):
            def write(o, text):
                if text.strip(): s.log.append((round(s.t, 2), text.strip()))
                return len(text)
        with contextlib.redirect_stdout(Out()):
            try: m.on()
            except Stop: pass
        return s

def base(ram=32768, swap=None, free_swap=1500, game=8000, hot=1500, avail=500, pack=0.33, browser=(1500, 2000), hog=None, game_name="app-steam-app10-1.scope", idle_pack=None, **k):
    """A PC with a game, KDE, a browser and idle apps that fill the rest, so that `avail` MiB can be had beside the files in use and `free_swap` of the swap is free."""
    swap = min(ram / 2, 16384) if swap is None else swap
    pc = Pc(ram, swap, **k)
    pc.groups[game_name] = Group(game_name, game, 0, hot)
    pc.groups["session.slice"] = Group("session.slice", 500, 200 if swap else 0, 250, where=SESSION, pack=pack); pc.groups["session.slice"].where = SESSION.rsplit("/", 1)[0]
    pc.groups["app-firefox@1.service"] = Group("app-firefox@1.service", browser[0], browser[1] if swap else 0, 150, pack=pack)
    if hog: pc.groups["app-hog-1.scope"] = Group("app-hog-1.scope", hog[0], hog[1], 5, pack=pack)
    rest_swap = swap - free_swap - pc.used_swap()
    n = 4
    for i in range(n): pc.groups[f"app-idle{i}-1.scope"] = Group(f"app-idle{i}-1.scope", 1, max(rest_swap / n, 0), 0, active=False, pack=pack)
    spare = pc.free() - pc.reserve - avail
    if spare < 0: return None
    for i in range(n): pc.groups[f"app-idle{i}-1.scope"].anon += spare / n
    pc.groups["app-idle0-1.scope"].cold = 0
    return pc
SESSION_WHERE = "/sys/fs/cgroup/user.slice"


G = "app-steam-app10-1.scope"; H = "app-hog-1.scope"; B = "app-firefox@1.service"
def at(t, f):
    done = []
    def h(pc):
        if not done and pc.t >= t: done.append(1); f(pc)
    return h
