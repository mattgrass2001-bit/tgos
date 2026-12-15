import random, sys
sys.path.insert(0, "evidence/audit-2026-12-15/review/cmdline")
from ref_ports import systemd262
from tgos.policy import cmdline as kcmd
ALPH = ["a", "b", ".", "=", " ", "\t", "\n", "\r", "\v", "\f", "\xa0", '"', "'", "\\", "-", "_"]
random.seed(3)
bad = 0
for _ in range(100000):
    s = "".join(random.choice(ALPH) for _ in range(random.randint(1, 14)))
    if kcmd.systemd_split(s + "\n") != systemd262(s):
        bad += 1
        if bad < 4: print(repr(s))
print("systemd port (given /proc/cmdline's trailing newline) vs v262 transcription: differences =", bad)
