#!/usr/bin/env python3
"""Independent check: the initcalls of the old and the new kernel by NAME (System.map __initcall__kmod_* symbols; counters and line
numbers ignored), and whether every initcall name in TGOS's tables still exists. usage: initcalls_check.py OLD_DIR NEW_DIR REPO"""
import re
import sys
from pathlib import Path

old, new, repo = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
sys.path.insert(0, str(repo / "src"))
from tgos.policy import cmdline as kcmd  # noqa: E402
from tgos.policy import measured  # noqa: E402

LEVELS = ["early", "rootfs"] + [f"{i}s" for i in range(8)] + [str(i) for i in range(8)]


def initcalls(d: Path) -> dict[str, set[tuple[str, str]]]:
    lines = [ln.split()[:3] for ln in (d / "System.map").read_text().splitlines()]
    text = {n for _, t, n in lines if t in "tTwW"}
    out: dict[str, set[tuple[str, str]]] = {}
    for _, _, n in lines:
        m = re.match(r"__initcall__kmod_(.*?)__\d+_\d+_(.+)$", n)
        if not m:
            continue
        rest = m.group(2)
        fn, lv = rest, "?"
        for level in LEVELS:
            if rest.endswith(level) and rest[:-len(level)] in text:
                fn, lv = rest[:-len(level)], level
                break
        out.setdefault(fn, set()).add((m.group(1), lv))
    return out


o, n = initcalls(old), initcalls(new)
print(f"built-in initcalls by function name: old {len(o)}, new {len(n)}")
gone, added = sorted(set(o) - set(n)), sorted(set(n) - set(o))
print(f"only old ({len(gone)}): " + ", ".join(f"{f} {sorted(o[f])}" for f in gone))
print(f"only new ({len(added)}): " + ", ".join(f"{f} {sorted(n[f])}" for f in added))
moved = [f for f in sorted(set(o) & set(n)) if o[f] != n[f]]
print(f"same name, other module or level ({len(moved)}): " + ", ".join(f"{f} {sorted(o[f])}->{sorted(n[f])}" for f in moved))
tables = {
    "measured.HARMLESS_INITCALLS (allow list: no finding)": sorted(measured.HARMLESS_INITCALLS),
    "measured.IMA_DEPENDENCY_INITCALLS": sorted(measured.IMA_DEPENDENCY_INITCALLS),
    "measured.SECURITY_INITCALLS": sorted(measured.SECURITY_INITCALLS),
    "measured.SYSCTL_REGISTRARS (values)": sorted({x for v in measured.SYSCTL_REGISTRARS.values() for x in v}),
    "measured._IMA_INITCALLS": sorted(measured._IMA_INITCALLS),
    "cmdline.KEXEC_SYSCTL_INITCALLS": sorted(kcmd.KEXEC_SYSCTL_INITCALLS),
}
for title, names in tables.items():
    print(f"--- {title}: {len(names)} names")
    for f in names:
        a, b = sorted(o.get(f, [])), sorted(n.get(f, []))
        mark = "same" if a == b else "DIFFERENT"
        print(f"    {f:36s} old {a or 'not a built-in initcall'} | new {b or 'not a built-in initcall'} | {mark}")
hints = measured._SECURITY_INITCALL_HINTS
print(f"--- new initcall names that match TGOS's security hints {hints}:")
for f in added:
    if any(x in f.lower() for x in hints):
        print(f"    {f} {sorted(n[f])}: {measured.security_initcall_reason(f)}")
