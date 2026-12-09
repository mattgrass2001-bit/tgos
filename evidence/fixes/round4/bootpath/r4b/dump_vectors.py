"""Dump PCR 4/7/14 events of the genuine vectors (index, type, sha256 prefix, decoded label) - bootpath round 4."""
import sys
from pathlib import Path
from tgos.eventlog import tcg, uefi

VEC = Path(sys.argv[1])
for vm in sys.argv[2:]:
    log = tcg.parse((VEC / vm / "eventlog.bin").read_bytes())
    print(f"== {vm}: {len(log.events)} events")
    for e in log.events:
        if e.pcr not in (4, 7, 14) or e.type == tcg.EV_NO_ACTION:
            continue
        d = e.digests.get("sha256", b"").hex()[:16]
        if isinstance(e.decoded, uefi.VariableData):
            lab = f"var {e.decoded.name} ({e.decoded.vendor_guid[:8]}) {len(e.decoded.data)}B"
        elif isinstance(e.decoded, uefi.ImageLoadEvent):
            lab = f"image {e.decoded.device_path}"
        else:
            lab = repr(e.data[:60])
        print(f"  #{e.index:3} PCR{e.pcr:2} {e.type_name:34} {d}  {lab}")
