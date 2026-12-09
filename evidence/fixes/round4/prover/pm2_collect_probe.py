"""Prover (round 4): can the PM-2 facts be collected inside tgos-status.service's sandbox?

Prints which facts collect_protected_enforcement('/') and collect_sysctl_values() obtain, and every collection error,
so that a run inside a transient unit with tgos-status.service's exact sandbox (pm2_collect_probe.sh) can be compared
with a run as plain root. In WSL the TGOS lock is of course NOT in force (no protected boot): only the COLLECTION is
compared, never the verdict.
"""
import json
import os
import sys

from tgos.status import collectors as c

rec = c.collect_protected_enforcement("/")
units = rec.get("units") or {}
summary = {
    "euid": os.geteuid(),
    "boot_id_read": bool(rec.get("boot_id")),
    "pid1_capbnd_read": rec.get("pid1_capbnd") is not None,
    "usermodehelper_bset_read": rec.get("usermodehelper_bset") is not None,
    "rawio_scan_error": rec.get("rawio_scan_error"),
    "rawio_holders_total": rec.get("rawio_holders_total"),
    "holder_user_ns_unreadable": sum(1 for h in (rec.get("rawio_holders") or []) if "unreadable" in str(h.get("user_ns"))),
    "hardening_error": rec.get("hardening_error"),
    "units_error": rec.get("units_error"),
    "units": {u: sorted(k for k in v if k != "mask_files") for u, v in units.items()},
    "sysctl_values_unreadable": sorted(k for k, v in c.collect_sysctl_values(open("/proc/cmdline", "rb").read()).items()
                                       if v is None),
}
json.dump(summary, sys.stdout, indent=1, sort_keys=True)
print()
