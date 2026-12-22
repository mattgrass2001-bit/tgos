#!/usr/bin/env python3
"""histories_d176.py N HANDS CHOOSE: E-314's random histories (evidence/fixes/keep-version/tools/histories.py), with what D-176 adds.

That model has what tests/softboot.py leaves out: three versions in the boot menu, pins, extra packages and `back`. Added here, on its text:
`arm-next` right after greenboot's check, `rest` after a check that failed for good, and the journal of the start before for `went_back`."""
import sys
from pathlib import Path

MODEL = Path(__file__).resolve().parents[3] / "evidence/fixes/keep-version/tools/histories.py"
CHANGES = [
    ('fu.ask = lambda c, timeout=10: "inactive\\n"',
     's.down = False; fu.ask = lambda c, timeout=10: s.prevj if c[0] == "journalctl" else "stopping\\n" if s.down else "inactive\\n"'),
    ('prev, s.journal = s.journal, ""', 'prev, s.journal = s.journal, ""; s.prevj = prev'),
    ('if cmd[0] == "bootc":', 'if cmd[0] == "sync": return ""\n        if cmd[0] == "bootc":'),
    ('else: choice = lambda s, df: s.r.randrange(len(s.deps))\n                continue',
     'else: fu.rest(); choice = lambda s, df: s.r.randrange(len(s.deps))\n                continue'),
    ('e.pop("boot_counter", None); e.pop("greenboot_next_deployment_id", None)\n            return',
     'e.pop("boot_counter", None); e.pop("greenboot_next_deployment_id", None)\n            fu.arm_next(); return'),
    ('fu.arm(); fu.arm_next()', 's.down = True; fu.arm(); fu.arm_next(); s.down = False'),
]
text = MODEL.read_text()
for old, new in CHANGES:
    assert text.count(old) == 1, old
    text = text.replace(old, new)
exec(compile(text, str(MODEL), "exec"), {"__name__": "__main__", "__file__": str(MODEL)})
