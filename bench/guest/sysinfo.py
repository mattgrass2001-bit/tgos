#!/usr/bin/env python3
"""Describe the machine under test: OS, kernel, boot mode, hardware class (VIRTUAL/PHYSICAL), CPU, memory, GPUs."""
from __future__ import annotations

import os
import platform
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gutil import boot_mode, emit, hardware_class, meminfo, read, sh, virtualization  # noqa: E402

PCI_DISPLAY = ("0x0300", "0x0302", "0x0380")


def os_release() -> dict:
    d = {}
    for line in (read("/etc/os-release", "") or "").splitlines():
        k, _, v = line.partition("=")
        if k in ("NAME", "VERSION", "VERSION_ID", "ID", "VARIANT_ID", "IMAGE_ID", "IMAGE_VERSION", "BUILD_ID"):
            d[k] = v.strip('"')
    return d


def gpus() -> list[dict]:
    out = []
    for dev in sorted(Path("/sys/bus/pci/devices").glob("*")):
        cls = read(str(dev / "class"), "") or ""
        if cls[:6] in PCI_DISPLAY:
            drv = dev / "driver"
            out.append({"slot": dev.name, "class": cls, "vendor": read(str(dev / "vendor")),
                        "device": read(str(dev / "device")),
                        "driver": os.path.basename(os.readlink(drv)) if drv.exists() else None})
    return out


def cpu_model() -> str:
    for line in (read("/proc/cpuinfo", "") or "").splitlines():
        if line.startswith("model name"):
            return line.split(":", 1)[1].strip()
    return platform.processor()


def secure_boot() -> int | None:
    for f in Path("/sys/firmware/efi/efivars").glob("SecureBoot-*"):
        try:
            return f.read_bytes()[4]
        except OSError:
            return None
    return None


def main() -> None:
    bm = boot_mode()
    mi = meminfo()
    up = float((read("/proc/uptime", "0 0") or "0 0").split()[0])
    rpms = sh("rpm -q kernel-core mesa-vulkan-drivers wine-core wine-dxvk mingw64-vkd3d stress-ng fio sysbench 7zip "
              "vulkan-loader mangohud 2>/dev/null", timeout=30)["out"].splitlines()
    emit({
        "hostname": platform.node(),
        "os_release": os_release(),
        "kernel": platform.release(),
        "arch": platform.machine(),
        **bm,
        "virtualization": virtualization(),
        "hardware_class": hardware_class(),
        "dmi": {k: read(f"/sys/class/dmi/id/{k}") for k in ("sys_vendor", "product_name", "board_name", "bios_version")},
        "cpu_model": cpu_model(),
        "cpus": os.cpu_count(),
        "mem_total_kib": mi.get("MemTotal"),
        "boot_id": read("/proc/sys/kernel/random/boot_id"),
        "uptime_s": up,
        "gpus": gpus(),
        "secure_boot": secure_boot(),
        "bootc_or_ostree": os.path.exists("/run/ostree-booted"),
        "packages": [p.strip() for p in rpms if p.strip() and "not installed" not in p],
    })


if __name__ == "__main__":
    main()
