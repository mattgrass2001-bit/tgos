"""tgos-gpu-runtime-pm's decide() on made-up sysfs trees: hybrid laptops (each portable signal alone), and a desktop APU + dGPU whose
per-card line is gone from the kernel log while amdgpu's driver-wide ATPX line is still there."""
import importlib.machinery, importlib.util, os, sys, tempfile
from pathlib import Path
p = "/tmp/review-B/image/files/usr/libexec/tgos/tgos-gpu-runtime-pm"
spec = importlib.util.spec_from_loader("g", importlib.machinery.SourceFileLoader("g", p)); g = importlib.util.module_from_spec(spec); spec.loader.exec_module(g)

def tree(root, chassis=3, profile=1, battery=None, cards=(("0000:03:00.0", "0x030000"), ("0000:00:02.0", "0x030000")), atpx=True):
    for slot, cls in cards:
        d = root / "sys/devices/pci0000:00" / slot; d.mkdir(parents=True)
        (d / "class").write_text(cls + "\n"); (d / "power").mkdir(); (d / "power/runtime_status").write_text("active\n")
        drv = root / "sys/bus/pci/drivers/amdgpu"; drv.mkdir(parents=True, exist_ok=True); os.symlink(drv, d / "driver")
        link = root / "sys/bus/pci/devices" / slot; link.parent.mkdir(parents=True, exist_ok=True); os.symlink(d, link)
    (root / "sys/class/dmi/id").mkdir(parents=True); (root / "sys/class/dmi/id/chassis_type").write_text(f"{chassis}\n")
    (root / "sys/firmware/acpi").mkdir(parents=True); (root / "sys/firmware/acpi/pm_profile").write_text(f"{profile}\n")
    (root / "sys/firmware/acpi/tables").mkdir(); (root / "sys/firmware/acpi/tables/SSDT1").write_bytes(b"xxATPXyy" if atpx else b"none")
    ps = root / "sys/class/power_supply"; ps.mkdir(parents=True)
    if battery:
        b = ps / "BAT0"; b.mkdir(); (b / "type").write_text("Battery\n")
        if battery == "device": (b / "scope").write_text("Device\n")
    return root / "sys/devices/pci0000:00/0000:03:00.0"

ATPX_LINE = ["amdgpu: vga_switcheroo: detected switching method \\_SB_.PCI0.GFX0.ATPX handle"]
cases = [
  ("laptop: battery only (chassis 3, profile 1)", dict(battery="system"), ["amdgpu 0000:03:00.0: Using ATPX for runtime pm"]),
  ("laptop: chassis 10 only, no battery", dict(chassis=10), ["amdgpu 0000:03:00.0: Using ATPX for runtime pm"]),
  ("laptop: ACPI profile Mobile only", dict(profile=2), ["amdgpu 0000:03:00.0: Using ATPX for runtime pm"]),
  ("laptop misreporting everything (chassis 3, profile 1, no battery)", dict(), ["amdgpu 0000:03:00.0: Using ATPX for runtime pm"]),
  ("desktop, dGPU uses BACO", dict(), ["amdgpu 0000:03:00.0: Using BACO for runtime pm"]),
  ("desktop, user forced runpm=1", dict(), ["amdgpu 0000:03:00.0: Forcing BACO for runtime pm"]),
  ("desktop, log rotated, driver-wide ATPX line only", dict(), ATPX_LINE),
  ("desktop, log unreadable, ATPX in tables", dict(), None),
  ("desktop, log unreadable, no ATPX in tables", dict(atpx=False), None),
  ("desktop, a mouse battery (scope Device)", dict(battery="device"), ["amdgpu 0000:03:00.0: Using ATPX for runtime pm"]),
]
for name, kw, log in cases:
    with tempfile.TemporaryDirectory() as t:
        dev = tree(Path(t), **kw)
        keep, why, prio = g.decide(Path(t), dev, log)
        print(f"{'KEEP ON' if keep else 'leave  '} | {name}: {why[:110]}")
