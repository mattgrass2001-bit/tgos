#!/usr/bin/env python3
"""Time-boxed OS stability soak (run as root): mixed stress-ng load, then a kernel-log / journal error scan.

usage: soak.py [--seconds 600] [--net-peer HOST:PORT] [--io-dir DIR]

Load mix (all at once, sized to the machine): CPU (matrix + FP), memory (vm stressor, 25% of RAM, with
verification), block I/O through the real disk (hdd stressor: exercises DMA mappings, i.e. the IOMMU in
Protected Gaming Mode), scheduler/IPC churn (switch, futex), page-fault and mmap churn, loopback sockets, timers.
Optionally a parallel TCP stream to --net-peer (virtio-net/NIC DMA through the IOMMU).
Pass = stress-ng exit 0 with no verification failures, same boot_id before and after (no reboot/crash), and no
crash / IOMMU-fault / hang / OOM / I/O-error signature in the kernel log or the journal during the soak.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bootinfo import scan_kernel_log  # noqa: E402
from gutil import boot_mode, emit, hardware_class, have, log, read, sh, tail  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=int, default=600)
    ap.add_argument("--net-peer", default="")
    ap.add_argument("--io-dir", default="/var/tmp/tgos-bench-soak")
    a = ap.parse_args()
    if not have("stress-ng"):
        emit({"ok": False, "error": "stress-ng missing"})
        return
    ncpu = os.cpu_count() or 2
    os.makedirs(a.io_dir, exist_ok=True)
    boot0 = read("/proc/sys/kernel/random/boot_id")
    # A journal cursor, not a wall-clock --since: lab guests boot with the host's clock and chrony steps it later,
    # so early-boot entries can carry timestamps "after" a later wall-clock time (lab finding M7).
    m = re.search(r"cursor:\s*(\S+)", sh("journalctl -n 0 --show-cursor --no-pager", timeout=60)["out"])
    cursor = m.group(1) if m else None
    taint0 = read("/proc/sys/kernel/tainted")
    cmd = ["stress-ng", "--timeout", f"{a.seconds}s", "--metrics-brief", "--verify", "--temp-path", a.io_dir,
           "--cpu", str(max(1, ncpu // 2)), "--cpu-method", "matrixprod",
           "--vm", "1", "--vm-bytes", "25%",
           "--hdd", "1", "--hdd-bytes", "512M",
           "--switch", "1", "--futex", "1", "--fault", "1", "--mmap", "1", "--mmap-bytes", "128M",
           "--sock", "1", "--timer", "1"]
    net = None
    if a.net_peer:
        host, _, port = a.net_peer.rpartition(":")
        here = os.path.dirname(os.path.abspath(__file__))
        net = subprocess.Popen([sys.executable, os.path.join(here, "netperf.py"), "client", "--host", host, "--port",
                                port, "--mode", "send", "--seconds", str(max(10, a.seconds - 15))],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    log("soak: " + " ".join(cmd))
    r = sh(cmd, timeout=a.seconds + 300)
    net_res = None
    if net:
        try:
            o, e = net.communicate(timeout=120)
            net_res = o.strip() or tail(e, 3)
        except subprocess.TimeoutExpired:
            net.kill()
            net_res = "timeout"
    boot1 = read("/proc/sys/kernel/random/boot_id")
    sel = ["--after-cursor", cursor] if cursor else ["-b"]
    klog = sh(["journalctl", "-k", *sel, "--no-pager", "-q", "-o", "short-monotonic"], timeout=120)["out"]
    jerr = sh(["journalctl", *sel, "-p", "err", "--no-pager", "-q", "-o", "short-monotonic"], timeout=120)["out"]
    scan = scan_kernel_log(klog)
    text = r["err"] + r["out"]
    stressors = []
    for m in re.finditer(r"(?:info|metrc):\s+\[\d+\]\s+(\w[\w-]*)\s+(\d+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)", text):
        if m.group(1) in ("stressor", "metrc"):
            continue
        stressors.append({"stressor": m.group(1), "bogo_ops": int(m.group(2)), "real_s": float(m.group(3)),
                          "bogo_ops_per_s_real": float(m.group(6))})
    verify_fail = re.findall(r"(?:verif\w* fail\w*|unsuccessful run|failed: [1-9])", text, re.I)
    ok = r["rc"] == 0 and not verify_fail and boot0 == boot1 and not scan
    emit({"boot": boot_mode(), "hardware_class": hardware_class(), "seconds": a.seconds, "cmd": " ".join(cmd),
          "stress_ng_rc": r["rc"], "stress_ng_wall_s": r["seconds"], "stressors": stressors,
          "verify_failures": verify_fail[:10], "same_boot": boot0 == boot1, "taint_before": taint0,
          "taint_after": read("/proc/sys/kernel/tainted"), "kernel_log_scan": scan,
          "journal_err_count": len([ln for ln in jerr.splitlines() if ln.strip()]),
          "journal_err_first": jerr.splitlines()[:10], "journal_cursor_used": bool(cursor),
          "net_stream": net_res, "ok": ok,
          "stress_ng_tail": tail(text, 12)})


if __name__ == "__main__":
    main()
