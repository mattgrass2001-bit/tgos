"""Look for signs of a virtual machine besides systemd-detect-virt's word: the ACPI tables' makers, ACPI and PCI devices that only
virtual machines have, and a TPM that says it is a program (D-355; policy/virtual.py says what they mean).

It only reads sysfs and asks the TPM the one question that `tgos status` asks anyway (tpminfo.py). It loads no module, measures no time
and changes nothing. The ACPI tables and the TPM need root; what cannot be read gives no sign. Where the ids come from, and which real
PCs were looked at for false alarms, is in evidence/virtual-signs/README.md.
"""
from __future__ import annotations

from pathlib import Path

from . import tpminfo

# The maker's name in the header of every ACPI table (OEM ID, ACPI specification 5.2.6)
ACPI_MAKERS = {"BOCHS", "VBOX", "VMWARE", "VRTUAL", "PRLS", "XEN", "BHYVE", "FIRECK", "CLOUDH", "CROSVM", "ACRN"}   # BOCHS: QEMU; VRTUAL: Hyper-V
ACPI_DEVICES = ("QEMU0001", "QEMU0002", "QEMUVGID", "VMBUS")
# (vendor, device); None: every device of this vendor id
PCI_DEVICES = {(0x1234, 0x1111), (0x1B36, None), (0x80EE, None), (0x15AD, None), (0x5853, None), (0x1AB8, None), (0x1414, 0x5353)}
PCI_SUBSYSTEM = (0x1AF4, 0x1100)          # what QEMU writes into each of its emulated devices
LISTED = 8                                # of each kind


def _text(path: Path) -> str:
    try:
        return path.read_text(errors="replace").strip()
    except OSError:
        return ""


def _hex(path: Path) -> int:
    try:
        return int(_text(path), 16)
    except ValueError:
        return -1


def _entries(folder: Path) -> list[Path]:
    try:
        return sorted(folder.iterdir())
    except OSError:
        return []


def acpi_tables(folder: Path) -> list[str]:
    found = []
    for table in _entries(folder):
        try:
            with table.open("rb") as f:
                maker = f.read(16)[10:].decode("latin-1").strip("\0 ")
        except OSError:                    # a folder of the kernel's, or no right to read
            continue
        if maker.upper() in ACPI_MAKERS:
            found.append(f"acpi-table:{maker}")
    return found


def acpi_devices(folder: Path) -> list[str]:
    return [f"acpi-device:{d.name.partition(':')[0]}" for d in _entries(folder) if d.name.upper().startswith(ACPI_DEVICES)]


def pci_devices(folder: Path) -> list[str]:
    found = []
    for d in _entries(folder):
        vendor, device = _hex(d / "vendor"), _hex(d / "device")
        if (vendor, device) in PCI_DEVICES or (vendor, None) in PCI_DEVICES:
            found.append(f"pci-device:{vendor:04x}:{device:04x}")
        elif (_hex(d / "subsystem_vendor"), _hex(d / "subsystem_device")) == PCI_SUBSYSTEM:
            found.append("pci-device:subsystem 1af4:1100")
    return found


def tpm_maker(send) -> list[str]:
    try:
        tpm = tpminfo.describe(tpminfo.read_properties(send))
    except Exception:  # noqa: BLE001 - no TPM, no right to ask it, or an answer that cannot be read: no sign
        return []
    return [f"tpm-maker:IBM {tpm.vendor_string}"] if tpm.manufacturer == "IBM" and tpm.vendor_string.startswith("SW") else []     # libtpms


def look(sys_root: str = "/sys", send=tpminfo.send_linux) -> list[str]:
    """The signs of this PC, each once, at most LISTED of a kind. `send`: asks the TPM (tpminfo.read_properties)."""
    root = Path(sys_root)
    found = []
    for kind in (acpi_tables(root / "firmware/acpi/tables"), acpi_devices(root / "bus/acpi/devices"), pci_devices(root / "bus/pci/devices"),
                 tpm_maker(send)):
        found += list(dict.fromkeys(kind))[:LISTED]
    return found
