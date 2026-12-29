"""same.py PROGRAM PROGRAM FROM TO: do two versions of the program do the same in each of these made-up shortages? The game has one process there, as in search.py. The older versions write "any more" in the journal, the later ones "anymore"."""
import sys
from search import *
old, new, a, b = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
same = other = 0
for seed in range(a, b):
    runs = []
    for program in (old, new):
        if (made := build(seed, True, program)) is None: break
        pc = made[0]; pc.run(140, seed); runs.append(repr((pc.ended, [str(line).replace("any more", "anymore") for line in pc.log], pc.capwrites, pc.lost_time, pc.hist)))
    if len(runs) == 2:
        same += runs[0] == runs[1]; other += runs[0] != runs[1]
print("numbers", a, "to", b - 1, "- the same:", same, "- different:", other)
