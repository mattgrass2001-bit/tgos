"""List the PCR 8 / PCR 9 events of a genuine vector's event log (body abbreviated), to see what GRUB measured.

usage: PYTHONPATH=src python3 pcr8_events.py tests/vectors/tgos-dev-protected/eventlog.bin
"""
import sys
from tgos.eventlog import tcg

log = tcg.parse(open(sys.argv[1], "rb").read()) if hasattr(tcg, "parse") else tcg.EventLog.parse(open(sys.argv[1], "rb").read())
for ev in log.events:
    if ev.pcr not in (8, 9):
        continue
    t = ev.data.rstrip(b"\x00").decode("utf-8", "replace").replace("\n", "\n").replace("\t", "\t")
    print(f"#{ev.index:3} PCR{ev.pcr} {ev.type_name:28} {t[:170]}")
