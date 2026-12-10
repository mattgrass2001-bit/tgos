#!/usr/bin/env python3
"""Show WHERE funcs_compare.py found a difference: a unified diff of the normalised instructions (symbol names, no offsets) of
each named function, old -> new, and the same with every address operand blanked (the comparison's own "shape" view).
usage: funcs_diff.py OLD_DIR NEW_DIR NAME..."""
import difflib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import importlib.util  # noqa: E402

spec = importlib.util.spec_from_file_location("fc", Path(__file__).resolve().parent / "funcs_compare.py")
fc = importlib.util.module_from_spec(spec)
sys.argv, argv = sys.argv[:3], sys.argv          # funcs_compare.main() runs on import: give it no names
spec.loader.exec_module(fc)
old, new = Path(argv[1]), Path(argv[2])
so, sn = fc.load_map(old), fc.load_map(new)


def blank(lines):
    return [re.sub(r"<[^>]+>", "<ADDR>", re.sub(r"\$0x[0-9a-f]{6,}", "$IMM", x)) for x in lines]


for name in argv[3:]:
    ro, rn = fc.ranges(so, name), fc.ranges(sn, name)
    for (a0, e0), (a1, e1) in zip(ro, rn):
        s0, s1 = fc.disasm(old, so, a0, e0, False), fc.disasm(new, sn, a1, e1, False)
        d = [x for x in difflib.unified_diff(s0, s1, "old", "new", n=0, lineterm="") if not x.startswith(("---", "+++"))]
        b = blank(s0) == blank(s1)
        print(f"=== {name}: {len(s0)} -> {len(s1)} instructions; with every address operand blanked: {'SAME' if b else 'DIFFERENT'}")
        for x in d[:24]:
            print("    " + x)
        if len(d) > 24:
            print(f"    ... {len(d) - 24} more diff lines")
