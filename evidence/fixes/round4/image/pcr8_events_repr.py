"""Print selected PCR 8 events of a genuine vector exactly (repr of the event data), plus whether the digest binds.

usage: PYTHONPATH=src python3 pcr8_events_repr.py EVENTLOG FIRST LAST
"""
import hashlib
import sys

from tgos.eventlog import tcg

log = tcg.parse(open(sys.argv[1], "rb").read())
lo, hi = int(sys.argv[2]), int(sys.argv[3])
for ev in log.events:
    if lo <= ev.index <= hi and ev.pcr in (8, 9):
        text = ev.data.rstrip(b"\x00")
        body = text.split(b": ", 1)[1] if text.startswith((b"grub_cmd: ", b"kernel_cmdline: ")) else text
        bound = ev.digests.get("sha256") in (hashlib.sha256(body).digest(), hashlib.sha256(body + b"\x00").digest())
        print(f"#{ev.index} PCR{ev.pcr} body-bound={bound} {text!r}")
