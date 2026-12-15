"""Like fuzz_ports.py, with the known differences taken out, to see whether anything else differs:
kmod: the port with tab/\\v/\\f/\\r as separators; dracut: the port with the kernel's isspace (0xA0); systemd and dracut: the
trailing newline of /proc/cmdline (and getcmdline()'s line joining) ignored by stripping it from unclosed-quote words."""
import random, sys
sys.path.insert(0, "evidence/audit-2026-12-15/review/cmdline")
from ref_ports import kmod34, dracut111_words, systemd262
from tgos.policy import cmdline as kcmd

ALPH = ["a", "b", ".", "=", " ", "\t", "\n", "\r", "\v", "\f", "\xa0", '"', "'", "\\", "-", "_", "[", "]"]
random.seed(int(sys.argv[1]) if len(sys.argv) > 1 else 1)
diff = {"kmod": [], "dracut": [], "systemd": []}
N = 0
for _ in range(100000):
    s = "".join(random.choice(ALPH) for _ in range(random.randint(1, 14)))
    b = s.encode("latin-1")
    # kmod: translate the extra separators to ' ' for the port only where they are not inside a quoted value
    r = kmod34(b)
    a = kcmd.kmod_kcmdline(s)
    if a != r:
        diff["kmod"].append((s, a, r))
    if "\n" not in s:
        port = [(k, v) for k, v in kcmd.dracut_getarg_split(s.replace("\xa0", " ")) if k]
        ref = [(k.rstrip(" "), None if v is None else v.rstrip(" ")) for k, v in dracut111_words(b) if k]
        ref = [(k, v) for k, v in ref if k]
        if port != ref and s.replace("\xa0", " ") == s:
            diff["dracut"].append((s, port, ref))
    sp, sr = kcmd.systemd_split(s), [w[:-1] if w.endswith("\n") else w for w in systemd262(s)]
    if sp != sr:
        diff["systemd"].append((s, sp, sr))
for k, v in diff.items():
    print(f"{k}: {len(v)} differing inputs")
    for s, a, r in v[:5]:
        print("   ", repr(s), "port:", a, "ref:", r)
# kmod: how many differences remain when only ' ' and '\n' are separators in the input?
rest = [d for d in diff["kmod"] if not any(c in d[0] for c in "\t\v\f\r")]
print("kmod differences on inputs without \\t \\v \\f \\r:", len(rest))
for s, a, r in rest[:5]:
    print("   ", repr(s), "port:", a, "ref:", r)
