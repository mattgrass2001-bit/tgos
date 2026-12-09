"""Serial-console log scan for boot-reliability runs (firmware + GRUB + kernel + systemd output of one boot)."""
from __future__ import annotations

import re

# signature -> regex. "bad" signatures make a boot non-clean; "info" ones are recorded.
BAD = {
    "kernel_panic": r"Kernel panic",
    "oops_bug": r"\bOops\b|BUG: |kernel BUG at",
    "call_trace": r"Call Trace:",
    "emergency_mode": r"emergency mode|Entering emergency|You are in emergency mode",
    "dracut_timeout": r"dracut-initqueue.*timeout|Could not boot",
    "grub_error": r"^error: |\berror: (file|no such|invalid|out of memory|you need to load)",
    "secure_boot_violation": r"Secure Boot Violation|Access Denied|verification failed|bad shim signature|"
                             r"Failed to open \\EFI",
    "systemd_failed_unit": r"\[FAILED\] Failed to start",
    "iommu_fault": r"DMAR: \[DMA (Read|Write)|DMAR: DRHD: handling fault|IO_PAGE_FAULT",
    "hung_task": r"blocked for more than \d+ seconds",
    "watchdog": r"soft lockup|hard LOCKUP|watchdog: BUG",
}
INFO = {
    "login_prompt": r"login:",
    "multi_user_reached": r"Reached target .*Multi-User System",
    "dmar_enabled": r"DMAR: IOMMU enabled",
    "lockdown": r"Kernel is locked down from|Lockdown: ",
    "secure_boot_enabled": r"Secure boot enabled",
}
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b[()][A-Z0-9]|\r")


def scan_serial(text: str) -> dict:
    clean = ANSI.sub("", text)
    lines = clean.splitlines()
    bad, info = {}, {}
    for k, pat in BAD.items():
        hits = [ln.strip()[:240] for ln in lines if re.search(pat, ln)]
        if hits:
            bad[k] = {"count": len(hits), "first": hits[:3]}
    for k, pat in INFO.items():
        n = sum(1 for ln in lines if re.search(pat, ln))
        if n:
            info[k] = n
    return {"bad": bad, "info": info, "lines": len(lines)}
