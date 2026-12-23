import random, sys, shutil, os
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).parent))
import test_game_memory as t
from test_game_memory import pc, GIB, MIB, GAME, OTHER, BROWSER, HOG, NEW, APPS     # noqa
NAMES = [HOG, NEW, BROWSER, "app-a-1.scope", "app-b@x.service"]

@pytest.mark.parametrize("seed", range(40))
def test_fuzz(pc, seed, monkeypatch, capsys):
    """Groups and processes vanish and come again (same name, no mark, no limit) between any two reads."""
    r = random.Random(seed); m, last = pc.m, pc.m.Last(); sizes = {n: r.uniform(.1, 5) * GIB for n in NAMES}; games = {GAME: [1, 2, 3], OTHER: [4, 5]}; left = [1.2 * GIB]; caps = drops = 0
    (pc.apps.parent / "session.slice").mkdir()
    def make(n, fresh=False):
        old = {} if fresh or not (pc.apps / n / "memory.max").exists() else {f: (pc.apps / n / f).read_text() for f in ("memory.max", "memory.swap.max")}
        s = int(sizes[n]); pc.group(n, s - s // 4, swapped=s // 4 // 4096 * 4096)
        for f, v in old.items(): (pc.apps / n / f).write_text(v)
    def chaos():
        x = r.random()
        if x < .010:
            n = r.choice(NAMES); shutil.rmtree(pc.apps / n, ignore_errors=True)
            if r.random() < .5: sizes[n] = r.uniform(0, 1) * GIB; make(n, True)
        elif x < .018: shutil.rmtree(pc.proc / str(r.randint(1, 5)), ignore_errors=True)
        elif x < .020: shutil.rmtree(pc.apps / r.choice(list(games)), ignore_errors=True)
    real = m.read
    def read(path):
        chaos(); v = real(path); chaos(); return v
    monkeypatch.setattr(m, "read", read)
    for k in range(600):
        pc.clock += .25
        for n in NAMES:
            if (pc.apps / n).exists() or r.random() < .1:
                g = r.choice([0, 0, 20, 300, 900]) * MIB * .25; sizes[n] += g; left[0] = max(left[0] - g, 0); make(n, not (pc.apps / n).exists())
        if r.random() < .05: left[0] = r.uniform(0, 1.6 if r.random() < .8 else 5) * GIB
        for g, pids in games.items():
            pc.group(g, 5 * GIB, swap="0", pids=pids)
            for p in pids:
                if r.random() < .9: pc.maps(p, int(r.uniform(0, 2) * GIB), 8 * GIB)
        (pc.apps.parent / "session.slice/memory.stat").write_text(f"file_mapped {int(r.uniform(.1, .4) * GIB)}\nshmem 0\n")
        pc.takes(int(r.choice([0, 0, 1, 500, 3000]) * MIB)); pc.memory(32, 2, swap_free=left[0] / GIB, available=r.uniform(0, 4))
        played = [pc.apps / g for g in games if r.random() < .97]
        before = set(last.capped); last.look(pc.apps, played); caps += len(set(last.capped) - before)
        assert all(v >= 0 for v in last.missing.values()) and len(last.missing) <= 6 and last.enough <= pc.clock and len(last.files) <= 6
        for n in NAMES:                                       # a mark or a limit only on those that it knows
            if (pc.apps / n).exists() and pc.apps / n not in last.capped:
                v = [(pc.apps / n / f).read_text().strip() for f in ("memory.max", "memory.swap.max") if (pc.apps / n / f).exists()]
                assert all(x == "max" for x in v), (n, v)
    monkeypatch.setattr(m, "read", real); last.look(pc.apps, [])
    for n in NAMES:
        if (pc.apps / n / "memory.max").exists(): assert (pc.apps / n / "memory.max").read_text().strip() == "max" == (pc.apps / n / "memory.swap.max").read_text().strip()
    print("RESULT caps", caps)

def test_days_of_processes_that_come_and_go(pc):
    last, game = pc.m.Last(), [pc.apps / GAME]; now = 0
    for n in range(5000):
        pc.group(GAME, pids=(n, n + 1, n + 2)); [pc.maps(p, (500 + p % 7 * 100) * MIB, 4 * GIB) for p in (n, n + 1, n + 2)]; shutil.rmtree(pc.proc / str(n - 1), ignore_errors=True)
        pc.takes(300 * MIB); now += .25; last.use(pc.apps, game, now); assert len(last.missing) <= 4 and len(last.files) <= 4
