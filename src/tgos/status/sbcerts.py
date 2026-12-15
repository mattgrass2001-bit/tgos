"""Microsoft's Secure Boot certificates in this PC's firmware: whether its lists hold the 2023 certificates that replace the ones of 2011,
for `tgos status`, the dashboard and the Windows pre-check. Shown only: no check, verdict or exit code depends on it. Decision D-080.

Microsoft's three certificates of 2011 expired in 2026 (Microsoft KB5062710):

  Microsoft Corporation KEK CA 2011       KEK  expired 2026-06-24  ->  Microsoft Corporation KEK 2K CA 2023 (signs updates of db and dbx)
  Microsoft Corporation UEFI CA 2011      db   expired 2026-06-27  ->  Microsoft UEFI CA 2023 (boot programs of other systems, such as
                                                                       TGOS's shim) and Microsoft Option ROM UEFI CA 2023 (option ROMs)
  Microsoft Windows Production PCA 2011   db   expired 2026-10-19  ->  Windows UEFI CA 2023 (Windows Boot Manager)

Firmware does not check expiry dates, so programs signed under the old certificates keep starting. But since 2026-06-26 Microsoft returns
only binaries signed with the 2023 UEFI CA ("Update 6/26/26" of Microsoft's signing article), so a shim that Microsoft signs from now on
starts only where db holds Microsoft UEFI CA 2023. TGOS's shim today (Fedora 45's shim-x64 16.1-7) carries both signatures
(data/wellknown-keys/index.json). And Microsoft writes that PCs without the 2023 KEK "lose the ability to install Secure Boot security
updates after June 2026".

The firmware's own variables are read: KEK and db (from efivarfs on Linux, from the firmware's measurement log on Windows). A certificate
counts when its DER bytes are exactly Microsoft's (SHA-256 below, from Microsoft's PKI repository and byte-identical in
microsoft/secureboot_objects). Nothing that identifies the PC is read or shown: the other entries are counted, never named.
"""
from __future__ import annotations

import hashlib
import os
from dataclasses import asdict, dataclass, field

from ..eventlog import uefi
from .tpminfo import BITLOCKER_NOTE, CONTAINERS, Note, with_bitlocker_note

MS_KB = "https://support.microsoft.com/en-us/topic/windows-secure-boot-certificate-expiration-and-ca-updates-7ff40d33-95dc-4c3c-8725-a9b95457578e"
MS_ACT_NOW = "https://techcommunity.microsoft.com/blog/windows-itpro-blog/act-now-securpire-in-june-2026/4426856"
MS_SIGNING = ("https://techcommunity.microsoft.com/blog/hardware-dev-center/signing-with-the-new-2023-microsoft-uefi-certificates-what-"
              "submitters-need-to-kn/4455787")
FWUPD_DB = "https://github.com/fwupd/fwupd/blob/main/docs/uefi-db.md"


@dataclass(frozen=True)
class Cert:
    id: str
    name: str
    store: str          # KEK | db: where Microsoft puts it
    year: int
    cert_sha256: str    # of the DER certificate


CERTS = (
    Cert("kek-2011", "Microsoft Corporation KEK CA 2011", "KEK", 2011,
         "a1117f516a32cefcba3f2d1ace10a87972fd6bbe8fe0d0b996e09e65d802a503"),
    Cert("kek-2023", "Microsoft Corporation KEK 2K CA 2023", "KEK", 2023,
         "3cd3f0309edae228767a976dd40d9f4affc4fbd5218f2e8cc3c9dd97e8ac6f9d"),
    Cert("windows-2011", "Microsoft Windows Production PCA 2011", "db", 2011,
         "e8e95f0733a55e8bad7be0a1413ee23c51fcea64b3c8fa6a786935fddcc71961"),
    Cert("windows-2023", "Windows UEFI CA 2023", "db", 2023,
         "076f1fea90ac29155ebf77c17682f75f1fdd1be196da302dc8461e350a9ae330"),
    Cert("uefi-2011", "Microsoft Corporation UEFI CA 2011", "db", 2011,
         "48e99b991f57fc52f76149599bff0a58c47154229b9f8d603ac40d3500248507"),
    Cert("uefi-2023", "Microsoft UEFI CA 2023", "db", 2023,
         "f6124e34125bee3fe6d79a574eaa7b91c0e7bd9d929c1a321178efd611dad901"),
    Cert("option-rom-2023", "Microsoft Option ROM UEFI CA 2023", "db", 2023,
         "e5be3e64c6e66a281457ecdece0d6d0787577aad2a3a0144262c10c14ba8d8f1"),
)
BY_HASH = {c.cert_sha256: c for c in CERTS}
BY_ID = {c.id: c for c in CERTS}
STORES = ("KEK", "db")
MAX_VARIABLE = 256 * 1024       # bytes read of one variable; real db and KEK variables hold a few KiB


class SbCertsError(Exception):
    pass


@dataclass
class SecureBootCerts:
    read: bool = False
    secure_boot: str = ""           # on | off | "" (unknown)
    keys: str = ""                  # "set" | "none" (no Platform Key: setup mode) | "" (unknown)
    kek: list[str] = field(default_factory=list)        # ids of Microsoft's certificates in KEK, in the order of CERTS
    db: list[str] = field(default_factory=list)
    kek_other: int = 0              # other entries: certificates of the PC's maker or owner, hashes
    db_other: int = 0
    kek_error: str = ""             # why KEK could not be read
    db_error: str = ""
    missing: list[str] = field(default_factory=list)    # ids of the 2023 certificates that are not where Microsoft puts them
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


def der_certificate(data: bytes) -> bytes:
    """The DER certificate at the start of an EFI_CERT_X509 entry, without bytes after it (some firmware pads entries). The entry as it is
    when it does not start with a DER SEQUENCE of a length that fits."""
    if len(data) < 2 or data[0] != 0x30:
        return data
    first = data[1]
    if first < 0x80:
        size, head = first, 2
    elif 0x81 <= first <= 0x83:
        n = first & 0x7F
        if len(data) < 2 + n:
            return data
        size, head = int.from_bytes(data[2:2 + n], "big"), 2 + n
    else:
        return data
    return data[:head + size] if head + size <= len(data) else data


def read_store(raw) -> tuple[list[str], int, str]:
    """(ids of Microsoft's certificates, number of other entries, error) of one variable's EFI_SIGNATURE_LISTs. `raw`: bytes, None (the
    variable is not there or empty) or an error text."""
    if isinstance(raw, str):
        return [], 0, raw or "not read"
    if raw is None or raw == b"":
        return [], 0, ""
    if not isinstance(raw, (bytes, bytearray)):
        return [], 0, f"an unexpected value ({type(raw).__name__})"
    try:
        lists = uefi.parse_signature_lists(bytes(raw))
    except uefi.UEFIParseError as exc:
        return [], 0, f"its signature lists cannot be read ({exc})"
    found, other = set(), 0
    for sl in lists:
        for entry in sl.entries:
            cert = BY_HASH.get(hashlib.sha256(der_certificate(entry.data)).hexdigest()) if sl.type == "x509" else None
            if cert is None:
                other += 1
            else:
                found.add(cert.id)
    return [c.id for c in CERTS if c.id in found], other, ""


def names(ids) -> str:
    return ", ".join(BY_ID[i].name for i in ids)


def store_line(ids: list[str], other: int, error: str) -> str:
    if error:
        return f"not read: {error}"
    if not ids and not other:
        return "empty"
    parts = [names(ids)] if ids else ["none of Microsoft's certificates"]
    if other:
        parts.append(f"{other} other entr{'y' if other == 1 else 'ies'}")
    return ", ".join(parts) if not (ids and other) else f"{parts[0]}, and {parts[1]}"


def describe(stores: dict, secure_boot: str = "", virtualization: str | None = None) -> SecureBootCerts:
    """SecureBootCerts from the firmware's variables. `stores`: {"PK": ..., "KEK": ..., "db": ...}, each the variable's
    EFI_SIGNATURE_LISTs as bytes, None when it is not there or empty, or an error text. `secure_boot`: on | off | "". Never raises for odd
    values."""
    info = SecureBootCerts(read=True, secure_boot=secure_boot if secure_boot in ("on", "off") else "")
    info.kek, info.kek_other, info.kek_error = read_store(stores.get("KEK"))
    info.db, info.db_other, info.db_error = read_store(stores.get("db"))
    pk = stores.get("PK")
    info.keys = "set" if isinstance(pk, (bytes, bytearray)) and pk else "none" if pk is None else ""
    have = {"KEK": set(info.kek), "db": set(info.db)}
    readable = {"KEK": not info.kek_error, "db": not info.db_error}
    empty = {"KEK": not info.kek and not info.kek_other, "db": not info.db and not info.db_other}
    info.missing = [c.id for c in CERTS if c.year == 2023 and readable[c.store] and not empty[c.store] and c.id not in have[c.store]]

    if info.keys == "none" and all(empty[s] and readable[s] for s in STORES):
        info.text = "the firmware has no Secure Boot keys (setup mode)"
    elif not any(readable.values()):
        info.text = "KEK and db could not be read"
    elif not info.missing and all(readable[s] and not empty[s] for s in STORES):
        info.text = "the firmware holds Microsoft's 2023 certificates"
    elif info.missing:
        info.text = f"the firmware lacks {len(info.missing)} of Microsoft's 2023 certificates: {names(info.missing)}"
    else:
        info.text = "the firmware's Secure Boot lists are incomplete or could not be read"
    if info.secure_boot == "off" and info.keys != "none":
        info.text += " (Secure Boot is off)"
    if virtualization not in (None, "", "none", "unknown") and virtualization not in CONTAINERS:
        info.text += f" (inside a virtual machine: {virtualization}; these are the virtual machine's lists)"
        return info
    if virtualization in CONTAINERS:
        info.text += f" (seen from a container: {virtualization})"
    info.notes = notes(info, have, readable, empty)
    for n in info.notes:
        n.text = with_bitlocker_note(n.text)
    return info


def notes(info: SecureBootCerts, have: dict, readable: dict, empty: dict) -> list[Note]:
    out: list[Note] = []
    if info.keys == "none" and all(empty[s] and readable[s] for s in STORES):
        return [Note("NO-KEYS", "info", "The firmware has no Secure Boot keys (setup mode), so Secure Boot cannot be on. Restore the factory keys "
                                        "in firmware setup: they include Microsoft's certificates.", [MS_KB])]
    if readable["db"] and not empty["db"]:
        if not have["db"] & {"uefi-2011", "uefi-2023"}:
            out.append(Note("THIRD-PARTY-CA", "warn",
                            "The firmware's db holds neither of Microsoft's certificates for other systems (Microsoft Corporation UEFI CA 2011, "
                            "Microsoft UEFI CA 2023), so a boot program that Microsoft signed for them, such as TGOS's shim, does not start "
                            "while Secure Boot is on. Look for \"Allow Microsoft 3rd Party UEFI CA\" (or similar) in firmware setup.", [MS_KB]))
        elif "uefi-2023" not in have["db"]:
            out.append(Note("UEFI-CA-2023", "warn",
                            "The firmware's db does not hold Microsoft UEFI CA 2023. TGOS's shim carries signatures under both Microsoft's 2011 "
                            "and 2023 certificates, so it starts today. But since June 2026 Microsoft signs new boot programs of other systems "
                            "only with the 2023 certificate, so a future shim may not start here while Secure Boot is on. Windows Update adds "
                            "the certificate on PCs that also run Windows; a BIOS update from the PC's or board's maker may add it; on Linux, "
                            "fwupd can install Microsoft's signed update of db (`fwupdmgr refresh`, then `fwupdmgr update`) where it offers "
                            f"one. {BITLOCKER_NOTE}", [MS_SIGNING, MS_ACT_NOW, FWUPD_DB]))
        if "windows-2023" not in have["db"]:
            out.append(Note("WINDOWS-CA-2023", "info",
                            "The firmware's db does not hold Windows UEFI CA 2023. TGOS does not need it. If Windows is on this PC: Microsoft's "
                            "fixes of Windows Boot Manager after October 2026 are signed under it, and Windows Update adds it.", [MS_ACT_NOW, MS_KB]))
        if "option-rom-2023" not in have["db"]:
            out.append(Note("OPTION-ROM-CA-2023", "info",
                            "The firmware's db does not hold Microsoft Option ROM UEFI CA 2023, under which Microsoft now signs the firmware of "
                            "add-in cards (option ROMs, such as a graphics card's) in place of the expired 2011 certificate. While Secure Boot is "
                            "on, the firmware does not run an option ROM that carries only that signature, so such a card may show nothing until "
                            "Linux or Windows has started. Windows Update or a BIOS update may add the certificate.", [MS_SIGNING, MS_KB]))
    if readable["KEK"] and not empty["KEK"]:
        if not have["KEK"]:
            out.append(Note("KEK-MICROSOFT", "info",
                            "The firmware's KEK holds no key of Microsoft's, so neither Windows Update nor fwupd can change db or dbx (the list "
                            "of revoked boot programs): only the owner of the firmware's Platform Key can.", [MS_KB]))
        elif "kek-2023" not in have["KEK"]:
            out.append(Note("KEK-2023", "warn",
                            "The firmware's KEK does not hold Microsoft Corporation KEK 2K CA 2023, the key with which Microsoft signs updates of "
                            "db and of dbx, the list of revoked boot programs. Microsoft writes that PCs without it lose the ability to install "
                            "Secure Boot security updates after June 2026. Only the maker of the PC or board can add it, because the firmware "
                            "takes a new KEK only when the maker's own key (the Platform Key) signed it: a BIOS update may add it, and Windows "
                            f"Update adds it on many PCs that run Windows. {BITLOCKER_NOTE}", [MS_ACT_NOW, FWUPD_DB]))
    if info.secure_boot == "off" and out:
        out.append(Note("SECURE-BOOT-OFF", "info",
                        "Secure Boot is off, so the firmware does not check boot programs against these lists now; they count once it is on.",
                        []))
    return out


# --------------------------------------------------------------------------------------------------------------
# reading it on Linux
# --------------------------------------------------------------------------------------------------------------
def read_variable(path: str):
    """The variable's data without efivarfs's four bytes of attributes: bytes, None (not there or empty) or an error text."""
    try:
        with open(path, "rb") as f:
            raw = f.read(MAX_VARIABLE + 5)
    except FileNotFoundError:
        return None
    except PermissionError:
        return "the firmware's variables need root"
    except OSError as exc:
        return f"{exc.__class__.__name__}: {exc}"
    if len(raw) > MAX_VARIABLE + 4:
        return f"larger than {MAX_VARIABLE} bytes"
    return uefi.strip_efivarfs_attributes(raw) if len(raw) > 4 else None


def read_linux(virtualization: str | None = None, efivars: str = "/sys/firmware/efi/efivars") -> SecureBootCerts:
    """SecureBootCerts of this PC; never raises."""
    try:
        if not os.path.isdir(efivars):
            return SecureBootCerts(error="this PC did not start in UEFI mode, or efivarfs is not mounted")
        g, d = uefi.EFI_GLOBAL_VARIABLE, uefi.EFI_IMAGE_SECURITY_DATABASE
        stores = {"PK": read_variable(os.path.join(efivars, f"PK-{g}")), "KEK": read_variable(os.path.join(efivars, f"KEK-{g}")),
                  "db": read_variable(os.path.join(efivars, f"db-{d}"))}
        sb = read_variable(os.path.join(efivars, f"SecureBoot-{g}"))
        state = {b"\x01": "on", b"\x00": "off"}.get(sb, "") if isinstance(sb, bytes) else ""
        return describe(stores, state, virtualization)
    except Exception as exc:  # noqa: BLE001 - shown only: it must never stop `tgos status`
        return SecureBootCerts(error=f"the Secure Boot certificates could not be read: {exc.__class__.__name__}: {exc}")


def text_lines(info: SecureBootCerts) -> list[str]:
    """For `tgos status` and the Windows pre-check: the summary, KEK and db, then each note."""
    if not info.read:
        return [f"Secure Boot certificates: not read ({info.error})"]
    out = [f"Secure Boot certificates: {info.text}", f"  KEK: {store_line(info.kek, info.kek_other, info.kek_error)}",
           f"  db: {store_line(info.db, info.db_other, info.db_error)}"]
    for n in info.notes:
        out.append(f"  [{n.level.upper()}] {n.text}" + (f" ({', '.join(n.sources)})" if n.sources else ""))
    return out
