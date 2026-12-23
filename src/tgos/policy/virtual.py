"""Signs that a PC is a virtual machine, besides systemd-detect-virt's word (TPM-1 and VIRT-1; D-355, KI-42).

A sign is something that a virtual machine's program or firmware puts there and a real PC does not have. Each one only takes away:
a PC with a sign gives at most met_on_virtual_tpm, and no sign is never "this is a real PC" (docs/threat-model.md, R7). The first five
are read on the PC (status/virtsigns.py), so in remote attestation they are the attester's word. The last one is in the firmware's
start-up log. When it is there, the TPM vouches for it: nobody can put it into another PC's log. When it is missing, that says nothing, because
the TPM signs an event's digest and not its text (KI-395).

A real PC must not get a sign: that would take `met` from an honest player. So each one needs a source, and what real PCs show too was
left out (evidence/virtual-signs/README.md): firmware parts at low addresses (Dell servers, MSI boards with Dasharo), a firmware without
a version (Dell laptops), a log that does not replay, the chipset that QEMU imitates (Intel sold it), virtio's vendor id (network
cards), and Google's or Microsoft's name in the ACPI tables or the TPM (Chromebooks, Surface, Pluton).
"""
from __future__ import annotations

import hashlib
import re
import struct
from dataclasses import dataclass

from ..eventlog import tcg
from ..status.tpminfo import CONTAINERS

SIGNS = {
    "firmware-log": "a start-up log of firmware for virtual machines",
    "hypervisor-flag": "a processor that says a hypervisor runs below the system",
    "acpi-table": "ACPI tables made by a program for virtual machines",
    "acpi-device": "ACPI devices that only virtual machines have",
    "pci-device": "PCI devices that only virtual machines have",
    "tpm-maker": "a TPM that says it is a program",
}
UNKNOWN_SIGN = "a sign that this version does not know"
SEEN = {                                                      # the only forms in which something that the attester sends is shown
    "firmware-log": r"edk2-[0-9A-Za-z.~+-]{6,40}|20\d\d\.\d\d[0-9A-Za-z.~+-]{0,40}|GCE Virtual Firmware v?\d{1,3}|OVMF without a version",
    "acpi-table": r"[0-9A-Za-z]{2,6}",
    "acpi-device": r"[0-9A-Za-z]{5,8}",
    "pci-device": r"(?:subsystem )?[0-9a-f]{4}:[0-9a-f]{4}",
    "tpm-maker": r"IBM SW[0-9A-Z ]{0,8}",
}
LISTED = 3                                                    # of each kind
NAME = re.compile(r"[0-9A-Za-z._-]{1,32}")                    # systemd's words, such as kvm and vm-other

# The version that the firmware measures first (EV_S_CRTM_VERSION; the digest covers its text). Linux distributions write the version of
# their OVMF package there, which is built for virtual machines only: Fedora with the name, Debian and Ubuntu without.
FIRMWARE_NAMED = re.compile(r"edk2-(?:stable)?\d{6}|GCE Virtual Firmware")
FIRMWARE_RELEASE = re.compile(r"20\d\d\.(?:02|05|08|11)(?:-|$)")      # EDK II's release number
OVMF_PARTS = ({0x820000, 0x900000}, {0x830000, 0x900000})            # where OVMF unpacks its two parts in memory


def firmware(log: tcg.EventLog) -> str:
    """What in the start-up log says that this firmware is made for virtual machines, or "". Only a version counts that its digest
    covers. A part's digest covers its content and not its address, so the addresses count only beside a version without a name, and only
    OVMF's exact ones."""
    versions, parts = [], []
    for ev in log.events:
        if ev.pcr != 0:
            continue
        if ev.type == tcg.EV_S_CRTM_VERSION and isinstance(ev.decoded, str) and hashlib.sha256(ev.data).digest() == ev.digests.get("sha256"):
            versions.append(ev.decoded.strip("\0 "))
        elif ev.type in (tcg.EV_EFI_PLATFORM_FIRMWARE_BLOB, tcg.EV_EFI_PLATFORM_FIRMWARE_BLOB2):
            data = ev.data[1 + ev.data[0]:] if ev.type == tcg.EV_EFI_PLATFORM_FIRMWARE_BLOB2 and ev.data else ev.data
            parts.append(struct.unpack_from("<Q", data)[0] if len(data) >= 16 else 0)
    for text in versions:
        if FIRMWARE_NAMED.match(text):
            return text
    if set(parts) in OVMF_PARTS:
        for text in versions:
            if not text or FIRMWARE_RELEASE.match(text):
                return text or "OVMF without a version"
    return ""


@dataclass(frozen=True)
class Virtual:
    """Whether the PC is known to be a virtual machine: `said`, systemd-detect-virt's word ("" for none), and the signs, in words."""
    said: str = ""
    signs: tuple[str, ...] = ()
    measured: bool = False             # one of the signs is in a log that the TPM binds
    reported: bool = False             # the PC says it itself, by systemd's word or by a sign that it read
    container: bool = False            # all there is: systemd names a container, whose TPM is the PC's own

    def __bool__(self) -> bool:
        return bool(self.said or self.signs)


def words(signs: list) -> tuple[str, ...]:
    """Signs such as "pci-device:1b36:000d" in words, each kind once. One that this version does not know, or cannot read, still counts."""
    kinds: dict[str, dict[str, None]] = {}
    for sign in signs:
        name, _, seen = sign.partition(":") if isinstance(sign, str) else ("", "", "")
        kinds.setdefault(SIGNS.get(name, UNKNOWN_SIGN), {}).update({seen: None} if name in SEEN and re.fullmatch(SEEN[name], seen) else {})
    return tuple(kind + (f" ({', '.join(list(seen)[:LISTED])}{f' and {len(seen) - LISTED} more' if len(seen) > LISTED else ''})" if seen else "")
                 for kind, seen in kinds.items())


def find(mb, rt, bound: bool) -> Virtual:
    """All of it, from the start-up log (`mb`, measured.MeasuredBoot or None) and what the PC reports (`rt`, checks.RuntimeState).
    `bound`: the TPM binds the log."""
    said = rt.virtualization if isinstance(rt.virtualization, str) and rt.virtualization not in ("none", "unknown", "") else ""
    if said and not NAME.fullmatch(said):
        said = "unreadable-name"
    sent = [] if rt.virtual_signs is None else rt.virtual_signs if isinstance(rt.virtual_signs, list) else [None]
    sent = ["firmware-log" if isinstance(s, str) and s.startswith("firmware-log:") else s for s in sent]     # the name is read from the log itself
    log = mb.virtual_firmware if mb is not None else ""
    flag = (not said or said in CONTAINERS) and isinstance(rt.cpu_flags, (list, tuple)) and "hypervisor" in rt.cpu_flags
    signs = words([f"firmware-log:{log}"] * bool(log) + ["hypervisor-flag"] * flag + sent)
    return Virtual(said, signs, bool(log and bound), bool(said or flag or sent), said in CONTAINERS and not signs)
