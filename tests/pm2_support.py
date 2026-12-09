"""Test support for PM-2 (decision D-009, round 4): what an honest TGOS Protected Gaming Mode boot reports about its
runtime enforcement, in the shape status/collectors.py collects it (schema tgos-pm2-facts/1) and the agent sends it.

D-009 makes PM-2 count in the verdict. Locally a protected boot passes it only when the collected facts show the
IOMMU domain type lock of this boot in force, both enforcement units neither masked nor failed, and every measured
sysctl.* value in force. Tests that model "an honest protected boot, local mode" therefore have to carry these facts:
    RuntimeState(..., **enforcement_ok(measured_body))
The values mirror evidence/M5/tgos-dev-protected.txt (TGOS 0.1.x on the lab VM: PID 1 CapBnd 000001fffffdffff after
the drop) and the image's result files (image/files/usr/libexec/tgos/tgos-protected-{hardening,sysctl}).
"""
from __future__ import annotations

import copy

from tgos.policy import cmdline as kcmd

# Literal on purpose (no import of round-4 names), so that the counterfactual run against the pre-round-4 tree fails
# on the defects themselves, test by test, rather than on an import.
PM2_UNITS = ("tgos-protected-hardening.service", "tgos-protected-sysctl.service")
BOOT_ID = "6f2b6d7e-0e7d-4c2f-9d3a-5a1f0c9b8e21"


def measured_sysctls(cmd: kcmd.KernelCmdline) -> dict[str, str]:
    """{sysctl path: value} as the kernel applied the line (last occurrence wins; no value: refused)."""
    out: dict[str, str] = {}
    for k, v in cmd.params:
        p = kcmd.sysctl_path(k)
        if p and v:
            out.pop(p, None)
            out[p] = v
    return out
CAPBND_DROPPED = "000001fffffdffff"          # every capability but CAP_SYS_RAWIO (bit 17)
CAPBND_FULL = "000001ffffffffff"
UMH_DROPPED = "4294836223\t511"              # /proc/sys/kernel/usermodehelper/bset: 0xfffdffff, 0x1ff
UMH_FULL = "4294967295\t511"


def hardening_file(boot_id: str | None = BOOT_ID, result: str = "ok", active: bool = True,
                   holders: list[dict] | None = None) -> dict:
    """/run/tgos/protected-hardening.json as tgos-protected-hardening writes it (schema 2 plus the round-4 fields)."""
    doc = {"schema": "tgos-protected-hardening/2", "time": 1796341152, "result": result,
           "iommu_type_lock": {"active": active, "pid1_capbnd_before": CAPBND_FULL, "pid1_capbnd_after": CAPBND_DROPPED,
                               "daemon_reexec": "ok", "pid1_has_cap_sys_rawio": not active,
                               "usermodehelper_bset": UMH_DROPPED, "usermodehelper_has_cap_sys_rawio": "no",
                               "self_test": {"new_process_capbnd": CAPBND_DROPPED, "new_process_has_cap_sys_rawio": "no",
                                             "iommu_type_write": "refused group=1 error=Permission denied"},
                               "earlier_processes_with_cap_sys_rawio": [f"{h['pid']}:{h['comm']}" for h in holders or []]},
           "dev.tty.ldisc_autoload": "0", "iommu_groups": 6, "iommu_group_types": ["DMA"], "identity_groups": [],
           "problems": [] if result == "ok" else ["PID 1 still has CAP_SYS_RAWIO in its bounding set"],
           "rawio_holders": holders or []}
    if boot_id is not None:
        doc["boot_id"] = boot_id
    return doc


def sysctl_file(cmd: kcmd.KernelCmdline, boot_id: str | None = BOOT_ID, result: str = "ok") -> dict:
    """/run/tgos/protected-sysctl.json as tgos-protected-sysctl writes it (applied: sysctl, measured, before, after)."""
    applied = [{"sysctl": p.replace("/", "."), "measured": v, "before": v, "after": v}
               for p, v in measured_sysctls(cmd).items()]
    doc = {"schema": "tgos-protected-sysctl/1", "time": 1796341153, "applied": applied, "errors": [], "result": result}
    if boot_id is not None:
        doc["boot_id"] = boot_id
    return doc


def enforcement_ok(body: str | bytes, boot_id: str = BOOT_ID) -> dict:
    """RuntimeState fields of an honest protected boot whose measured command line is `body` (GRUB's kernel_cmdline
    body or a /proc/cmdline text): lock in force, units fine, every measured sysctl in force."""
    cmd = kcmd.parse(body)
    values = measured_sysctls(cmd)
    values.setdefault("dev/tty/ldisc_autoload", "0")
    record = {"schema": "tgos-pm2-facts/1", "boot_id": boot_id,
              "hardening": hardening_file(boot_id), "hardening_error": None,
              "sysctl": sysctl_file(cmd, boot_id), "sysctl_error": None,
              "pid1_capbnd": CAPBND_DROPPED, "usermodehelper_bset": UMH_DROPPED,
              "rawio_holders": [], "rawio_holders_total": 0, "rawio_scan_error": None,
              "units": {u: {"mask_files": [], "load_state": "loaded", "active_state": "active", "sub_state": "exited",
                            "result": "success", "unit_file_state": "static"} for u in PM2_UNITS},
              "units_error": None}
    return {"protected_enforcement": record, "sysctl_values": values, "dmesg_restrict": 1, "ldisc_autoload": 0}


def with_record(fields: dict, **changes) -> dict:
    """A deep copy of enforcement_ok()'s fields with keys of protected_enforcement replaced (None deletes nothing)."""
    out = copy.deepcopy(fields)
    out["protected_enforcement"].update(changes)
    return out
