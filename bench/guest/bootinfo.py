#!/usr/bin/env python3
"""Post-boot snapshot (run as root right after a boot): boot mode, boot health, boot time, memory after settling.

usage: bootinfo.py [--settle SECONDS] [--wait SECONDS]

 * waits for `systemctl is-system-running --wait` (bounded), records the final state (running / degraded / ...)
 * systemd-analyze time (firmware/loader only when the boot loader reports them; GRUB does not), blame top 5
 * failed units, journal errors of this boot, kernel log scan for crash / IOMMU-fault / hang signatures
 * after --settle seconds of idle: /proc/meminfo, top slab caches, IOMMU-related slab caches, effective protections
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gutil import boot_mode, emit, meminfo, read, sh  # noqa: E402

# Kernel-log signatures that make a boot (or a soak) suspicious. Keep in sync with bench/tgosbench/scan.py.
KERNEL_BAD = {
    "panic": r"Kernel panic",
    "oops": r"\bOops\b|BUG: |kernel BUG at",
    "warn_trace": r"WARNING: CPU: \d+ PID",
    "call_trace": r"Call Trace:",
    "hung_task": r"blocked for more than \d+ seconds",
    "soft_lockup": r"soft lockup|hard LOCKUP|rcu_sched self-detected stall|rcu: INFO: rcu_.* detected stall",
    "iommu_fault": r"DMAR: \[DMA (Read|Write)|DMAR: DRHD: handling fault|AMD-Vi: Event logged|IO_PAGE_FAULT|iommu fault",
    "oom": r"Out of memory: Killed process|invoked oom-killer",
    "segfault": r"segfault at|traps: .* general protection",
    "mce": r"Machine check events logged|mce: \[Hardware Error\]",
    "io_error": r"I/O error, dev|blk_update_request: I/O error|Buffer I/O error",
}
# Expected consequences of the protections (recorded, never counted as failures): e.g. every Secure Boot boot logs
# "Lockdown: swapper/0: hibernation is restricted", and the bench's own enforcement probes log rejections.
KERNEL_INFO = {
    "module_rejected": r"Loading of (unsigned module|module with unavailable key) is rejected|module verification failed",
    "lockdown_denied": r"Lockdown: .*is restricted",
}


def scan_kernel_log(text: str, table: dict | None = None) -> dict:
    out = {}
    for k, pat in (table or KERNEL_BAD).items():
        hits = [ln for ln in text.splitlines() if re.search(pat, ln)]
        if hits:
            out[k] = {"count": len(hits), "first": hits[:3]}
    return out


def systemd_time() -> dict:
    r = sh(["systemd-analyze", "time"], timeout=60)
    txt = r["out"]
    d: dict = {"raw": txt.strip()}
    m = re.search(r"Startup finished in (.*?) = ([\d.]+(?:min )?[\d.]*m?s)", txt)

    def secs(s: str) -> float:
        total = 0.0
        for v, u in re.findall(r"([\d.]+)(min|ms|s)", s):
            total += float(v) * {"min": 60, "s": 1, "ms": 0.001}[u]
        return round(total, 3)

    if m:
        for part in m.group(1).split("+"):
            pm = re.search(r"([\d.]+(?:min)?\s*[\d.]*m?s)\s*\((\w+)\)", part.strip())
            if pm:
                d[pm.group(2) + "_s"] = secs(pm.group(1))
        d["total_s"] = secs(m.group(2))
    t = re.search(r"(\S+\.target) reached after ([\d.]+(?:min )?[\d.]*m?s) in userspace", txt)
    if t:
        d["target"] = t.group(1)
        d["target_reached_userspace_s"] = secs(t.group(2))
    return d


def slab_top(n: int = 12) -> dict:
    rows = []
    try:
        for line in Path("/proc/slabinfo").read_text().splitlines()[2:]:
            f = line.split()
            name, num_objs, objsize = f[0], int(f[2]), int(f[3])
            rows.append((name, num_objs * objsize))
    except (OSError, ValueError, IndexError):
        return {"error": "slabinfo unreadable (needs root)"}
    rows.sort(key=lambda x: -x[1])
    iommu = {k: v for k, v in rows if re.search(r"iommu|iova|dmar|amd_iommu", k)}
    return {"top_kib": {k: v // 1024 for k, v in rows[:n]}, "iommu_related_kib": {k: v // 1024 for k, v in iommu.items()},
            "total_kib": sum(v for _, v in rows) // 1024}


def protections() -> dict:
    groups = sorted(Path("/sys/kernel/iommu_groups").glob("*"))
    types: dict[str, int] = {}
    for g in groups:
        t = read(str(g / "type"), "?") or "?"
        types[t] = types.get(t, 0) + 1
    return {
        "lockdown": read("/sys/kernel/security/lockdown"),
        "lsm": read("/sys/kernel/security/lsm"),
        "module_sig_enforce": read("/sys/module/module/parameters/sig_enforce"),
        "kexec_load_disabled": read("/proc/sys/kernel/kexec_load_disabled"),
        "ptrace_scope": read("/proc/sys/kernel/yama/ptrace_scope"),
        "kptr_restrict": read("/proc/sys/kernel/kptr_restrict"),
        "dmesg_restrict": read("/proc/sys/kernel/dmesg_restrict"),
        "unprivileged_bpf_disabled": read("/proc/sys/kernel/unprivileged_bpf_disabled"),
        "perf_event_paranoid": read("/proc/sys/kernel/perf_event_paranoid"),
        "iommu_groups": len(groups),
        "iommu_group_types": types,
        "iommu_strict": "iommu.strict=1" in (read("/proc/cmdline", "") or ""),
        "tainted": read("/proc/sys/kernel/tainted"),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--settle", type=float, default=30.0)
    ap.add_argument("--wait", type=float, default=240.0)
    a = ap.parse_args()
    up0 = float((read("/proc/uptime", "0 0") or "0").split()[0])
    st = sh(["systemctl", "is-system-running", "--wait"], timeout=a.wait)
    state = (st["out"] or "").strip() or ("timeout" if st["rc"] == 124 else "unknown")
    up_ready = float((read("/proc/uptime", "0 0") or "0").split()[0])
    failed = [ln.split()[0] for ln in sh("systemctl --failed --plain --no-legend", timeout=30)["out"].splitlines() if ln.strip()]
    jerr = sh("journalctl -b -p err --no-pager -o short-monotonic -q", timeout=60)["out"].splitlines()
    klog = sh("journalctl -k -b --no-pager -o short-monotonic -q", timeout=60)["out"]
    blame = sh("systemd-analyze blame --no-pager", timeout=60)["out"].splitlines()[:5]
    remaining = a.settle - max(0.0, float((read("/proc/uptime", "0 0") or "0").split()[0]) - up_ready)
    if remaining > 0:
        time.sleep(remaining)
    mi = meminfo()
    keys = ("MemTotal", "MemAvailable", "MemFree", "Buffers", "Cached", "Slab", "SReclaimable", "SUnreclaim",
            "KernelStack", "PageTables", "SecPageTables", "Percpu", "VmallocUsed", "AnonPages", "Shmem")
    emit({
        "boot": boot_mode(),
        "boot_id": read("/proc/sys/kernel/random/boot_id"),
        "uptime_at_start_s": up0,
        "uptime_system_ready_s": up_ready,
        "system_state": state,
        "systemd_analyze": systemd_time(),
        "blame_top5": [b.strip() for b in blame],
        "failed_units": failed,
        "journal_err_count": len(jerr),
        "journal_err_first": jerr[:15],
        "kernel_log_scan": scan_kernel_log(klog),
        "kernel_log_info": scan_kernel_log(klog, KERNEL_INFO),
        "settle_s": a.settle,
        "meminfo_kib": {k: mi.get(k) for k in keys if k in mi},
        "slab": slab_top(),
        "protections": protections(),
    })


if __name__ == "__main__":
    main()
