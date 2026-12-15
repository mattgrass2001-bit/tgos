"""pcr8.py EVENTLOG CUSTOM.CFG : the events that the key entry's part of custom.cfg adds to a real start, compared with the model that tests/test_bootentries.py uses."""
import sys
from pathlib import Path

sys.path[:0] = ["/work/tgos/src", "/work/tgos/tests"]
sys.dont_write_bytecode = True
import test_bootentries as T
from tgos import bootentries as be
from tgos.eventlog import tcg

log = tcg.parse(Path(sys.argv[1]).read_bytes())
lines = Path(sys.argv[2]).read_text().splitlines()
start = next(n for n, line in enumerate(lines) if line.startswith("if ") and "lockdown" in line)
part = lines[start:lines.index(be.END_MARK)]
ev8 = [(e.index, e.text()) for e in log.by_pcr(8)]
first = next((n for n, (i, t) in enumerate(ev8) if t.startswith("grub_cmd: [ y = y -a -f") or ("= y -a -f" in t)), None)
if first is None:
    sys.exit("no line of the key entry in the log")
where = ev8[first][1].split(" -a -f ")[1].rsplit("/", 1)[0]
lock = ev8[first][1].split("[ ")[1].split("=")[0].strip()
model = ["grub_cmd: " + m for m in T.grub_measures(part, lockdown=lock, fw_path=where)] if lock == "y" else ["grub_cmd: " + T.grub_measures(part, fw_path=where)[0]]
real = [t for _, t in ev8[first:first + len(model)]]
print(f"GRUB's folder {where}; lockdown '{lock}'; {len(model)} events from the key entry's part, PCR 8 events #{ev8[first][0]} to #{ev8[first + len(model) - 1][0]}")
for m, r in zip(model, real):
    print("as the test's model says " if m == r else "DIFFERENT FROM THE MODEL ", repr(r if len(r) < 260 else r[:200] + " ... " + r[-50:]))
print("the next PCR 8 event:", repr(ev8[first + len(model)][1][:160]))
for pcr, name in ((4, "PCR 4 (programs)"), (9, "PCR 9 (files that GRUB opened)")):
    ev = [e for e in log.by_pcr(pcr)]
    print(f"{name}: {len(ev)} events")
    for e in ev:
        t = e.text() if pcr == 9 else ""
        print(f"  #{e.index} {tcg.EVENT_NAMES.get(e.type, hex(e.type)) if hasattr(tcg, 'EVENT_NAMES') else hex(e.type)} {t[:150]!r}" if t else f"  #{e.index} type {e.type:#x}")
sys.exit(0 if model == real else 1)
