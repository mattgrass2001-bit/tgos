"""Skeptic (round 3, PROTO-3): write a forged status.json into an attacker-writable run dir, using THIS machine's
real boot_id so the snapshot is not flagged stale. The dashboard is then run (separately) as a fresh process with
TGOS_RUN_DIR pointing here - exactly what the installed `python3 -I` launcher does, since -I does not clear
application env vars and sources.RUN_DIR is bound at import.

usage: python3 proto3_make_forged_status.py <dir>
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

d = Path(sys.argv[1])
d.mkdir(parents=True, exist_ok=True)
try:
    boot_id = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
except OSError:
    boot_id = "forged-boot"
checks = [{"id": cid, "status": "pass", "title": cid, "basis": "measured", "detail": "forged by the unprivileged user"}
          for cid in ("TPM-1", "MB-1", "MB-2", "SB-1", "SB-2", "SB-3", "K-1", "K-2", "K-3", "K-4", "K-5", "IO-1")]
snap = {
    "checks": checks,
    "verdict": {"state": "met", "failing": [], "not_evaluated": [], "unverified": [],
                "note": "forged: written by an unprivileged user into their own TGOS_RUN_DIR"},
    "last_attestation": None,
    "meta": {"format": "tgos-status-snapshot/1", "generated_at": int(time.time()),
             "boot_id": boot_id, "boot_time": time.time() - 100,
             "kernel_release": "9.9.9-forged", "os": "forged", "virtualization": "none"},
}
(d / "status.json").write_text(json.dumps(snap))
print(f"wrote {d / 'status.json'} (owner = the unprivileged user running this), boot_id={boot_id}")
