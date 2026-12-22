#!/usr/bin/env python3
"""Walk through every order of power cuts, broken versions, menu choices and updates (tests/softboot.py) and print one line per case.

  PYTHONPATH=src python3 evidence/edge-cases-1.0/tools/recovery_walk.py [--wide]
  TGOS_TEST_IMAGE_FILES=<another tree>/image/files ... for the program of another version

UNIT: a simulation around the real tgos-failed-updates. --wide: more power cuts in a row and two updates with every fault at once.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tests"))
from softboot import AFTER_CHECK, chosen_by_hand, walk  # noqa: E402

TWO, NEW = {"A": "ok", "O": "ok"}, {"N": "ok", "A": "ok"}
CASES = [(f"an update that {k}, GRUB {'saves' if s else 'does not save'} boot_success",
          dict(kinds=TWO | {"N": k}, menu=["A", "O"], updates=["N"], saves_success=s)) for k in ("dies", "fails", "noload") for s in (True, False)]
CASES += [(f"the running version later {k}, GRUB {'saves' if s else 'does not save'} boot_success",
           dict(kinds=NEW, menu=["N", "A"], turns={"N": k}, saves_success=s)) for k in ("dies", "fails", "noload") for s in (True, False)]
CASES += [(f"an update that {k}, and /boot is full", dict(kinds=TWO | {"N": k}, menu=["A", "O"], updates=["N"], rollback_fails=True, failing_writes=False))
          for k in ("dies", "fails", "noload")]
CASES += [(f"an update that {k}, on a PC with layered packages (KI-186)", dict(kinds=TWO | {"N": k}, menu=["A", "O"], updates=["N"], names_updates=False))
          for k in ("dies", "fails", "noload")]
CASES += [(f"an update that {k}, then a good one, one cut", dict(kinds=TWO | {"N": k, "M": "ok"}, menu=["A", "O"], updates=["N", "M"], cuts=1,
                                                                 failing_writes=False)) for k in ("dies", "fails", "noload")]
CASES += [(f"the running version once more with a kernel parameter with which it {k}", dict(kinds=TWO | {"A'": k}, menu=["A", "O"], updates=["A'"]))
          for k in ("dies", "fails", "noload")]
CASES += [(f"an update that {k}, and `ujust tgos-updates back` in any session", dict(kinds=TWO | {"N": k}, menu=["A", "O"], updates=["N"], back=True))
          for k in ("dies", "fails", "noload")]
CASES += [(f"back to an older version that later {k}", dict(kinds=NEW, menu=["N", "A"], turns={"A": k}, back=True)) for k in ("dies", "fails", "noload")]
CASES += [("a single version, six cuts in a row", dict(kinds={"A": "ok"}, menu=["A"], cuts=6))]
KINDS = ("ok", "dies", "fails", "noload")
CASES += [(f"a single version that fails the check, and an update that is {k}", dict(kinds={"A": "fails", "N": k}, menu=["A"], updates=["N"])) for k in KINDS]
CASES += [(f"two versions that fail the check, and an update that is {k}, two cuts", dict(kinds={"A": "fails", "O": "fails", "N": k}, menu=["A", "O"],
                                                                                        updates=["N"], cuts=2, failing_writes=False)) for k in KINDS]
CASES += [(f"an update that later dies, and another one that is {k}, two cuts", dict(kinds=TWO | {"N": "dies", "M": k}, menu=["A", "O"], updates=["N", "M"],
                                                                                    turns={"N": "dies"}, cuts=2, failing_writes=False)) for k in KINDS]
CASES += [(f"the running version later {k}, and the older one fails the check", dict(kinds={"N": "ok", "A": "fails"}, menu=["N", "A"], turns={"N": k}))
          for k in ("dies", "fails", "noload")]
CASES += [(f"an update that {k} and that nothing can name at the shutdown, {'an older version' if o else 'a single version'} that {a}, no choice in the menu",
           dict(kinds={"A": a, "N": k} | ({"O": a} if o else {}), menu=["A", *o], updates=["N"], names_updates=False, bootc_silent=True, by_hand=False))
          for a, o in (("ok", ["O"]), ("fails", []), ("fails", ["O"])) for k in KINDS]
CASES += [(f"two updates ({a}, {b}), two cuts, no choice in the menu", dict(kinds=TWO | {"N": a, "M": b}, menu=["A", "O"], updates=["N", "M"], cuts=2, by_hand=False))
          for a in ("dies", "fails", "noload") for b in KINDS]
if "--wide" in sys.argv:
    CASES += [(f"an update that {k}, then a good one, three cuts, every failing write",
               dict(kinds=TWO | {"N": k, "M": "ok"}, menu=["A", "O"], updates=["N", "M"])) for k in ("dies", "noload")]
    CASES += [("an update that fails, then a good one, two cuts, every failing write",
               dict(kinds=TWO | {"N": "fails", "M": "ok"}, menu=["A", "O"], updates=["N", "M"], cuts=2))]
    CASES += [(f"two broken updates ({a}, {b}), two cuts, every failing write", dict(kinds=TWO | {"N": a, "M": b}, menu=["A", "O"], updates=["N", "M"], cuts=2))
              for a, b in (("dies", "fails"), ("fails", "noload"), ("fails", "fails"))]

print(f"arm-next after the check: {'yes' if AFTER_CHECK.exists() else 'no'}")
print("  states  stuck  chosen  starts  case")
total = stuck = chosen = 0
for name, how in CASES:
    t = time.time()
    states, bad, worst = walk(**how)
    by_hand = [b for b in bad if any(kind == "ok" and chosen_by_hand(b, v) for v, kind in how["kinds"].items())]
    bad = [b for b in bad if b not in by_hand]
    total, stuck, chosen = total + len(states), stuck + len(bad), chosen + len(by_hand)
    print(f"{len(states):8d} {len(bad):6d} {len(by_hand):7d} {worst:7d}  {name} ({time.time() - t:.0f} s)", flush=True)
    if bad:
        steps, state, said = min(bad, key=lambda b: len(b[0]))
        print("          the shortest way to a state that the PC does not leave by itself:")
        for step in steps:
            print(f"            {step}")
        print(f"            then: {', '.join(f'{v or chr(45)} {r}' for v, r in said[:5])}, ... (24 starts)")
print(f"{total:8d} {stuck:6d} {chosen:7d}          in all. stuck: from there 24 starts reach no version that passes the check or, when the boot menu has none, no rest in one "
      "that can be used; chosen: it stays in a version that can be used and that the person took in the boot menu instead of a good update; "
      "starts: the most that any other state needed")
