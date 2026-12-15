"""Differential fuzzing: the ports in cmdline.py against ref_ports.py (transcribed from the fetched C sources)."""
import random, sys
sys.path.insert(0, "evidence/audit-2026-12-15/review/cmdline")
from ref_ports import kmod34, dracut111_words, systemd262
from tgos.policy import cmdline as kcmd

ALPH = ["a", "b", ".", "=", " ", "\t", "\n", "\r", "\v", "\f", "\xa0", '"', "'", "\\", "-", "_", "[", "]"]
random.seed(int(sys.argv[1]) if len(sys.argv) > 1 else 1)
diff = {"kmod": [], "dracut": [], "systemd": []}
for _ in range(60000):
    s = "".join(random.choice(ALPH) for _ in range(random.randint(1, 14)))
    b = s.encode("latin-1")
    a, r = kcmd.kmod_kcmdline(s), kmod34(b)
    if a != r:
        diff["kmod"].append((s, a, r))
    port = [(k, v) for k, v in kcmd.dracut_getarg_split(s)]
    ref = [(k, v) for k, v in dracut111_words(b) if k != ""]
    port = [(k, v) for k, v in port if k != ""]
    if port != ref:
        diff["dracut"].append((s, port, ref))
    if kcmd.systemd_split(s) != systemd262(s):
        diff["systemd"].append((s, kcmd.systemd_split(s), systemd262(s)))
for k, v in diff.items():
    print(f"{k}: {len(v)} differing inputs")
    for s, a, r in v[:6]:
        print("   ", repr(s), "port:", a, "ref:", r)
