"""This PC's board, BIOS and chipset, and whether the board's maker lists such boards as having the pre-boot DMA flaw (CERT VU#382314):
for `tgos status`, the dashboard and the Windows pre-check. Shown only: no check, verdict or exit code depends on it. Decision D-048.

The flaw: on boards of ASUS, GIGABYTE, MSI and ASRock the firmware said that it protected memory against devices before the start
(pre-boot DMA protection) but switched the IOMMU on too late, so a device in a PCIe slot could read and change memory before the operating
system started (CVE-2025-11901, -14302, -14303, -14304). Riot Games found it in 2025 ("earlier this year", 2025-12-18); CERT/CC
published it on 2025-12-17. Riot's Vanguard may ask for the BIOS update before VALORANT starts (VAN:Restriction).

The makers name chipsets, not boards or BIOS versions:

  ASUS      CVE-2025-11901  Intel Z490, W480, B460, H410, Z590, B560, H510, Z690, B660, W680, Z790, B760, W790 (ASUS's statement in
                            VU#382314)
  GIGABYTE  CVE-2025-14302  Intel Z890, W880, Q870, B860, H810, Z790, B760, Z690, Q670, B660, H610, W790; AMD X870E, X870, B850, B840,
                            X670, B650, A620, A620A; TRX50 (its update was planned for 2026 Q1). TGOS counts X670E and B650E boards as the
                            X670 and B650 platforms that GIGABYTE names.
  MSI       CVE-2025-14303  "Intel 600/700 chipset motherboard" (TWCERT): H610, B660, H670, Q670, Z690, W680; B760, H770, Z790
  ASRock    CVE-2025-14304  "Intel 500 / 600 / 700 / 800 series platform" (the 500 series' update was in progress in December 2025)

So whether a given BIOS has the fix cannot be read from any list. One thing is certain: a BIOS dated before 2025 cannot have it, because
the flaw was found in 2025. Such a BIOS gets a warning; a newer one, or one without a date, gets an information note.

The chipset is read from the Intel chipset's LPC/eSPI controller (its PCI device id; the names are pci.ids', version 2026.12.14), else
from the board's name ("ROG STRIX B650E-F GAMING WIFI" gives B650E). AMD's chipsets have no PCI id per model, so on AMD boards only the name
tells. Mobile chipsets (HM, QM, WM) are not on the makers' lists of motherboards and are not looked up.

The firmware's own claim is shown too: the ACPI flag that Windows' Kernel DMA Protection and Linux read (DMAR DMA_CTRL_PLATFORM_OPT_IN_FLAG
on Intel, IVRS IVinfo "DMA remap support" on AMD; Microsoft's OEM requirements for Kernel DMA Protection). The flaw was firmware that set
this flag without protecting the start, so the flag is shown, never trusted.

Nothing that identifies the PC is read: no serial number, UUID or asset tag, only the board's maker and model and the BIOS's version and date.
"""
from __future__ import annotations

import os
import re
from dataclasses import asdict, dataclass, field

from .tpminfo import CONTAINERS, Note

CERT = "https://kb.cert.org/vuls/id/382314"
RIOT = "https://www.riotgames.com/en/news/vanguard-security-update-motherboard"
GIGABYTE_ADVISORY = "https://www.gigabyte.com/Support/Security/2338"
MSI_ADVISORY = "https://www.twcert.org.tw/en/cp-139-10577-3cd58-2.html"
ASROCK_ADVISORY = "https://www.asrock.com/support/Security.asp?iD=1"
MS_KDMA = "https://learn.microsoft.com/en-us/windows-hardware/design/device-experiences/oem-kernel-dma-protection"
FOUND = (2025, 1, 1)          # a BIOS dated before this cannot have the fix (the flaw was found in 2025)

INTEL = {
    400: ("H410", "B460", "H470", "Q470", "Z490", "W480"),
    500: ("H510", "B560", "H570", "Q570", "Z590", "W580"),
    600: ("H610", "B660", "H670", "Q670", "Z690", "W680"),
    700: ("B760", "H770", "Z790"),
    800: ("H810", "B860", "Q870", "Z890", "W880"),
}
# PCI device ids (vendor 0x8086) of the desktop chipsets' LPC/eSPI controllers, from pci.ids. W790 is left out: pci.ids gives it an id in
# the 600 series' range, which TGOS could not confirm; a W790 board is recognised by its name.
PCH = {
    0x0684: "H470", 0x0685: "Z490", 0x0687: "Q470", 0x0697: "W480", 0xA3C8: "B460", 0xA3DA: "H410",
    0x4384: "Q570", 0x4385: "Z590", 0x4386: "H570", 0x4387: "B560", 0x4388: "H510", 0x438F: "W580",
    0x7A83: "Q670", 0x7A84: "Z690", 0x7A85: "H670", 0x7A86: "B660", 0x7A87: "H610", 0x7A88: "W680",
    0x7A04: "Z790", 0x7A05: "H770", 0x7A06: "B760",
    0x7F03: "Q870", 0x7F04: "Z890", 0x7F06: "B860", 0x7F07: "H810", 0x7F08: "W880",
}


@dataclass(frozen=True)
class Advisory:
    maker: str
    cve: str
    sources: tuple[str, ...]
    chipsets: frozenset[str]
    pending: frozenset[str] = frozenset()     # chipsets whose update the maker had not yet released when it published the advisory


ADVISORIES = {
    "asus": Advisory("ASUS", "CVE-2025-11901", (CERT,), frozenset(
        "Z490 W480 B460 H410 Z590 B560 H510 Z690 B660 W680 Z790 B760 W790".split())),
    "gigabyte": Advisory("GIGABYTE", "CVE-2025-14302", (GIGABYTE_ADVISORY, CERT), frozenset(
        "Z890 W880 Q870 B860 H810 Z790 B760 Z690 Q670 B660 H610 W790 X870E X870 B850 B840 X670E X670 B650E B650 A620 A620A TRX50".split()),
        frozenset({"TRX50"})),
    "msi": Advisory("MSI", "CVE-2025-14303", (MSI_ADVISORY, CERT), frozenset(INTEL[600] + INTEL[700])),
    "asrock": Advisory("ASRock", "CVE-2025-14304", (ASROCK_ADVISORY, CERT), frozenset(INTEL[500] + INTEL[600] + INTEL[700] + INTEL[800]),
                       frozenset(INTEL[500])),
}

# A chipset in a board's name: a letter, two digits and 0 (Z790, B650, X870), with an optional E or A that is part of the chipset's name
# (X870E, A620A), then an optional M or I for the board's size (B650M, Z790I), and no letter or digit before or after.
CHIPSET_IN_NAME = re.compile(r"(?<![A-Z0-9])(TRX50|[ABHQWXZ]\d\d0[EA]?)[MI]?(?![A-Z0-9])")
DMI = ("board_vendor", "board_name", "bios_version", "bios_date")


class BoardInfoError(Exception):
    pass


@dataclass
class BoardInfo:
    read: bool = False
    vendor: str = ""                # the board's maker, as the firmware writes it (SMBIOS type 2)
    name: str = ""                  # the board's model
    bios_version: str = ""
    bios_date: str = ""             # YYYY-MM-DD, or "" if the firmware gives none that can be read
    chipset: str = ""
    chipset_from: str = ""          # "PCI id" | "board name" | ""
    dma_protection: str = ""        # on | off | "" (unknown)
    dma_protection_text: str = ""
    text: str = ""
    notes: list[Note] = field(default_factory=list)
    error: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def status(self) -> str:
        if not self.read:
            return "unknown"
        return "warn" if any(n.level == "warn" for n in self.notes) else "info"


def clean(value: str | None, limit: int = 64) -> str:
    """Printable ASCII only, without spaces at the ends, at most `limit` characters."""
    return "".join(ch for ch in (value or "") if 0x20 <= ord(ch) < 0x7F).strip()[:limit]


def maker_key(vendor: str) -> str | None:
    v = vendor.strip().lower()
    if v.startswith("asustek"):
        return "asus"
    if v.startswith("gigabyte"):
        return "gigabyte"
    if v.startswith("micro-star"):
        return "msi"
    if v.replace(" ", "") == "asrock":           # ASRock Rack ("ASRockRack") is another company
        return "asrock"
    return None


def bios_date(text: str) -> tuple[int, int, int] | None:
    """(year, month, day) from SMBIOS's MM/DD/YYYY, or None. Two-digit years (an old SMBIOS form) are read as 19YY."""
    m = re.fullmatch(r"\s*(\d{1,2})/(\d{1,2})/(\d{4}|\d{2})\s*", text or "")
    if not m:
        return None
    month, day, year = int(m[1]), int(m[2]), int(m[3])
    if len(m[3]) == 2:
        year += 1900
    if not (1 <= month <= 12 and 1 <= day <= 31 and 1980 <= year <= 2100):
        return None
    return year, month, day


def chipset_from_pci(devices) -> str:
    """The desktop Intel chipset among (vendor, device) ids, if exactly one is found."""
    found = {PCH[d] for v, d in devices or () if v == 0x8086 and d in PCH}
    return found.pop() if len(found) == 1 else ""


def chipset_from_name(name: str) -> str:
    found = set(CHIPSET_IN_NAME.findall(name.upper()))
    return found.pop() if len(found) == 1 else ""


def dma_flag(acpi: dict) -> tuple[str, str]:
    """(on | off | "", text) from the DMAR or IVRS table's bytes. `acpi`: {"DMAR": bytes | None | error text, "IVRS": ...}; None means
    the firmware has no such table."""
    for sig, offset, size, bit, flag in (("DMAR", 37, 1, 0x04, "DMAR"), ("IVRS", 36, 4, 0x02, "IVRS")):
        table = acpi.get(sig)
        if isinstance(table, (bytes, bytearray)):
            if len(table) < offset + size or table[:4] != sig.encode():
                return "", f"not read: the {sig} table is malformed"
            on = bool(int.from_bytes(table[offset:offset + size], "little") & bit)
            return ("on", f"the firmware says that it offers it (ACPI {flag} flag set)") if on else \
                   ("off", f"the firmware does not offer it (ACPI {flag} flag not set)")
    errors = [v for v in (acpi.get("DMAR"), acpi.get("IVRS")) if isinstance(v, str) and v]
    if errors:
        return "", f"not read: {errors[0]}"
    return "", "the firmware has no IOMMU table (DMAR or IVRS): the IOMMU is off in firmware setup, or this PC has none"


def flaw_note(adv: Advisory, chipset: str, date: tuple[int, int, int] | None) -> Note:
    sources = list(adv.sources) + [RIOT]
    what = (f"{adv.maker} lists boards with the {chipset} chipset as having the pre-boot DMA flaw ({adv.cve}, CERT VU#382314): their "
            "firmware said that it protected memory against devices before the start, but switched the IOMMU on too late, so a device in "
            "a PCIe slot could read and change memory before Linux or Windows starts.")
    later = (f" {adv.maker} said in December 2025 that the update for {chipset} boards was not out yet." if chipset in adv.pending else "")
    iso = "%04d-%02d-%02d" % date if date else ""
    if date and date < FOUND:
        return Note("PREBOOT-DMA", "warn",
                    f"{what} This BIOS is from {iso}, before the flaw was found in 2025, so it cannot have the fix. Install the newest BIOS "
                    "from this board's support page, and turn on its pre-boot DMA protection if firmware setup has such a setting. Until "
                    f"then Riot's Vanguard may ask for the update before VALORANT starts (VAN:Restriction).{later}", sources)
    when = f"from {iso}" if iso else "whose date the firmware does not give"
    return Note("PREBOOT-DMA", "info",
                f"{what} {adv.maker} names no BIOS versions with the fix, so TGOS cannot tell whether this BIOS ({when}) has it. If this "
                f"board's support page offers no newer BIOS, this one has every fix that {adv.maker} has released.{later}", sources)


def describe(dmi: dict, pci=None, acpi: dict | None = None, virtualization: str | None = None) -> BoardInfo:
    """BoardInfo from the firmware's board and BIOS strings (`dmi`: board_vendor, board_name, bios_version, bios_date), the PCI ids
    [(vendor, device), ...] of the PC's bridges, and the ACPI DMAR/IVRS tables (see dma_flag). Never raises for odd values."""
    vals = {k: clean(dmi.get(k) if isinstance(dmi.get(k), str) else "") for k in DMI}
    info = BoardInfo(read=True, vendor=vals["board_vendor"], name=vals["board_name"], bios_version=vals["bios_version"])
    date = bios_date(vals["bios_date"])
    info.bios_date = "%04d-%02d-%02d" % date if date else ""
    info.chipset = chipset_from_pci(pci)
    if info.chipset:
        info.chipset_from = "PCI id"
    elif chipset_from_name(info.name):
        info.chipset, info.chipset_from = chipset_from_name(info.name), "board name"
    info.dma_protection, info.dma_protection_text = dma_flag(acpi or {})
    board = " ".join(x for x in (info.vendor, info.name) if x) or "a board that the firmware does not name"
    chip = f", chipset {info.chipset}" if info.chipset else ""
    bios = (f", BIOS {info.bios_version or 'of unknown version'}" + (f" from {info.bios_date}" if info.bios_date else ""))
    info.text = board + chip + bios
    if virtualization not in (None, "", "none", "unknown") and virtualization not in CONTAINERS:
        info.text += f" (inside a virtual machine: {virtualization}; this is the virtual machine's board)"
        return info
    if virtualization in CONTAINERS:
        info.text += f" (seen from a container: {virtualization})"
    key = maker_key(info.vendor)
    if key:
        adv = ADVISORIES[key]
        if info.chipset in adv.chipsets:
            info.notes.append(flaw_note(adv, info.chipset, date))
        elif not info.chipset:
            info.notes.append(Note("PREBOOT-DMA", "info",
                                   f"{adv.maker} lists some of its boards, by chipset, as having the pre-boot DMA flaw ({adv.cve}, CERT "
                                   "VU#382314). TGOS could not tell this board's chipset: compare it with the maker's list.",
                                   list(adv.sources)))
    if info.dma_protection == "off":
        info.notes.append(Note("DMA-PROTECTION", "info",
                               "The firmware does not offer Kernel DMA Protection, which protects memory against devices from the start "
                               "on. If firmware setup has a setting such as \"Pre-boot DMA protection\" or \"Kernel DMA Protection\", "
                               "turning it on adds that protection; Riot asks for it when it restricts an account. TGOS's protected "
                               "mode switches the IOMMU on by itself once Linux starts.", [MS_KDMA, RIOT]))
    return info


# --------------------------------------------------------------------------------------------------------------
# reading it on Linux
# --------------------------------------------------------------------------------------------------------------
def _read(path: str, limit: int = 256) -> str | None:
    try:
        with open(path, "rb") as f:
            return f.read(limit).decode("ascii", "replace")
    except OSError:
        return None


def pci_bridges(root: str = "/sys/bus/pci/devices") -> list[tuple[int, int]]:
    """(vendor, device) of every ISA bridge (PCI class 0x0601xx), where a chipset's LPC/eSPI controller is."""
    out = []
    try:
        names = sorted(os.listdir(root))
    except OSError:
        return out
    for name in names:
        cls, ven, dev = (_read(os.path.join(root, name, f), 32) for f in ("class", "vendor", "device"))
        try:
            if cls and int(cls, 16) >> 8 == 0x0601 and ven and dev:
                out.append((int(ven, 16), int(dev, 16)))
        except ValueError:
            continue
    return out


def acpi_tables(root: str = "/sys/firmware/acpi/tables") -> dict:
    out: dict = {}
    for sig in ("DMAR", "IVRS"):
        try:
            with open(os.path.join(root, sig), "rb") as f:
                out[sig] = f.read(64)
        except FileNotFoundError:
            out[sig] = None
        except PermissionError:
            out[sig] = "the ACPI tables need root"
        except OSError as exc:
            out[sig] = f"{exc.__class__.__name__}: {exc}"
    return out


def read_linux(virtualization: str | None = None, dmi_root: str = "/sys/class/dmi/id", pci_root: str = "/sys/bus/pci/devices",
               acpi_root: str = "/sys/firmware/acpi/tables") -> BoardInfo:
    """BoardInfo of this PC; never raises."""
    try:
        dmi = {k: _read(os.path.join(dmi_root, k)) for k in DMI}
        if not any(dmi.values()):
            return BoardInfo(error=f"no board data in {dmi_root}")
        return describe({k: v or "" for k, v in dmi.items()}, pci_bridges(pci_root), acpi_tables(acpi_root), virtualization)
    except Exception as exc:  # noqa: BLE001 - shown only: it must never stop `tgos status`
        return BoardInfo(error=f"the board could not be read: {exc.__class__.__name__}: {exc}")


def text_lines(info: BoardInfo) -> list[str]:
    """For `tgos status` and the Windows pre-check: the board, the DMA protection flag, then each note."""
    if not info.read:
        return [f"This PC's board: not read ({info.error})"]
    out = [f"This PC's board: {info.text}", f"  Kernel DMA Protection: {info.dma_protection_text}"]
    for n in info.notes:
        out.append(f"  [{n.level.upper()}] {n.text}" + (f" ({', '.join(n.sources)})" if n.sources else ""))
    return out
