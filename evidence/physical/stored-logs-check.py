"""All measurement logs that Windows keeps of a PC's starts (C:/Windows/Logs/MeasuredBoot/*.log, readable without administrator rights), read with TGOS's own parser and
firmware-phase policy. Prints counts only: no names, serial numbers, paths or digests.   usage: stored-logs-check.py SRC LOGDIR"""
import collections
import pathlib
import sys
import warnings

sys.path.insert(0, sys.argv[1])
warnings.filterwarnings("ignore")
from tgos.eventlog import tcg  # noqa: E402
from tgos.policy import measured  # noqa: E402

read, failed, sizes, mismatch, odd, sb, seps = 0, 0, [], 0, collections.Counter(), collections.Counter(), collections.Counter()
for p in sorted(pathlib.Path(sys.argv[2]).glob("*.log")):
    try:
        log = tcg.parse(p.read_bytes())
        log.replay("sha256")
        mb = measured.interpret(log)
    except Exception as exc:  # noqa: BLE001
        failed += 1
        print("not readable:", type(exc).__name__, exc)
        continue
    read += 1
    sizes.append(len(log.events))
    mismatch += len(tcg.check_all(log))
    sb[(mb.secure_boot, mb.pk_present and mb.kek_present and mb.db_present and mb.dbx_present)] += 1
    seps[sum(1 for e in log.events if e.pcr < 8 and e.type == tcg.EV_SEPARATOR)] += 1
    for a in mb.anomalies:
        odd["in PCR 14, which Windows uses in its own way and shim in another" if "PCR 14" in a else "elsewhere: " + a.split(":", 1)[-1][:80]] += 1
print(f"logs read: {read}, not readable: {failed}, {min(sizes)} to {max(sizes)} entries each")
print(f"entries whose data does not match their digest: {mismatch}")
print(f"(Secure Boot on, all four key databases set): {dict(sb)}")
print(f"separators in PCR 0 to 7 per log: {dict(seps)}")
print(f"anomalies by TGOS's rules: {dict(odd)}")
