"""Random orders of updates, power losses, an update store that gives bootc or rpm-ostree or both no answer, its repair and choices of a person, in the model of tests/softboot.py (UNIT: no GRUB, greenboot or ostree runs).
After each order nobody does anything more: does the PC come to a version that works, by itself, and stay there? From the repository's root, for 10,000 orders:

  PYTHONPATH=tests python3 evidence/recovery-round-13/random-orders.py 0 10000 [--no-power-loss]

TGOS_TEST_IMAGE_FILES names the image/files of another version of the code. The numbers are the seeds, so the same ones give the same orders."""
import collections
import random
import sys

from softboot import PC, PowerLoss

KINDS = ("dies", "dies", "fails", "noload", "ok")
SILENT = ({"bootc", "rpm-ostree"}, {"bootc", "rpm-ostree"}, {"bootc"}, {"rpm-ostree"})          # which of the two gives no answer: most damage stops both


def repair(pc, goes):
    pc.no_answer = set()
    if goes and len(pc.menu) > 1:
        if hasattr(pc.fu, "before_the_menu_turns"):
            pc.tgos("menu-turns")
        pc.write()
        for v in [v for v in pc.menu if v != pc.booted][:1]:
            pc.menu.remove(v)
    if pc.kinds[pc.booted] == "ok":
        pc.checked = True
        pc.tgos("record")
        pc.tgos("arm-next")


def order(seed, power=True):
    r = random.Random(seed)
    pc = PC({"A": "ok", "O": "ok", "N": r.choice(KINDS), "M": r.choice(KINDS)}, r.choice((["A", "O"], ["A"])), saves_success=r.random() < .8)
    said = []

    def do(name, what, *a, **kw):
        cut = r.random() < .12 and power
        pc.writes_left = r.randrange(6) if cut else None
        try:
            out = what(*a, **kw)
            said.append(f"{name}:{out}" + ("(cut late)" if cut else ""))
            return out
        except PowerLoss:
            said.append(f"{name}:power lost")
            pc.booted = None
        finally:
            pc.writes_left = None
    left = ["N", "M"]
    for _ in range(r.randrange(4, 16)):
        if pc.booted is None:
            choice = r.randrange(len(pc.menu)) if r.random() < .12 else None
            out = do("start" if choice is None else f"choose {pc.menu[choice]}", pc.start, choice)
            if out == "menu":
                works = [i for i, v in enumerate(pc.menu) if pc.kinds[v] == "ok"]
                out = do("choose there", pc.start, r.choice(works)) if works else out
            if out != "healthy":
                pc.booted = None
            continue
        what = r.random()
        if what < .22 and left:
            do("restart", pc.shut_down) if len(pc.no_answer) == 2 else do("update", pc.shut_down, left.pop(0))
            pc.booted = None
            if r.random() < .6:
                pc.no_answer = r.choice(SILENT)
                said.append(f"silent: {sorted(pc.no_answer)}")
        elif what < .34:
            pc.no_answer = r.choice(SILENT)
            said.append(f"silent: {sorted(pc.no_answer)}")
        elif what < .5 and pc.no_answer:
            do("repair", repair, pc, r.random() < .5)
        elif what < .56 and "rpm-ostree" not in pc.no_answer:
            do("Keep", pc.keep)
        elif what < .85:
            do("restart", pc.shut_down)
            pc.booted = None
        else:
            said.append("reset")
            pc.booted = None
    said.append("| then")                                   # nobody does anything more
    ends = []
    for _ in range(14):
        ends.append(pc.start())
        if ends[-1] == "healthy":
            pc.shut_down()
    ok = ends[-3:] == ["healthy"] * 3
    return ok, said + ends, pc


def main(first, last, power=True):
    bad = collections.Counter()
    shown = 0
    for seed in range(first, last):
        ok, said, pc = order(seed, power)
        works = any(pc.kinds[v] == "ok" for v in pc.menu)
        if not ok:
            bad[(said[-1], "silent: " + " and ".join(sorted(pc.no_answer)) if pc.no_answer else "both answer", "works" if works else "nothing in the menu works")] += 1
            if works and shown < 2:
                shown += 1
                print(f"  {seed}: {pc.kinds}, menu {pc.menu}:", "; ".join(x for x in said[:said.index('| then') + 4]))
    print(f"{last - first} orders{'' if power else ' without a power loss'}, {sum(bad.values())} do not end in a version that works:", *(f"\n  {c} x {', '.join(k)}" for k, c in bad.most_common()))


if __name__ == "__main__":
    main(int(sys.argv[1]), int(sys.argv[2]), "--no-power-loss" not in sys.argv)
