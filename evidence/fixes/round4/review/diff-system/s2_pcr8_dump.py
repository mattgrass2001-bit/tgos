"""diff-system S2: dump the PCR 8 EV_IPL 'grub_cmd:'/'kernel_cmdline:' events of the genuine tgos-dev-protected
vector, so the new bootentries block format (if [ -f ... ]; then menuentry ... fi) can be compared with what GRUB
actually measured on the 0.1.1 protected boot. Read-only on the vector."""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path("/srv/tgos-lab/repo")
sys.path[:0] = [str(REPO / "src")]
from tgos.eventlog import tcg

for vm in ("tgos-dev-protected", "tgos-dev-general"):
    raw = (REPO / "tests" / "vectors" / vm / "eventlog.bin").read_bytes()
    log = tcg.parse(raw)
    print(f"\n===== {vm}: PCR 8 events =====")
    for e in log.by_pcr(8):
        d = e.data
        try:
            txt = d.rstrip(b"\x00").decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            txt = repr(d)
        print(f"  type={tcg.EVENT_TYPE_NAMES.get(e.type, hex(e.type)) if hasattr(tcg,'EVENT_TYPE_NAMES') else hex(e.type)} "
              f"len={len(d)}: {txt[:160]}")
