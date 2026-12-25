"""Microsoft's Secure Boot certificates in this PC's firmware: whether its lists hold the 2023 certificates that replace the ones of 2011,
for `tgos status`, the dashboard and the Windows pre-check. Shown only: no check, verdict or exit code depends on it. Decision D-080.

Microsoft's three certificates of 2011 expired in 2026 (Microsoft KB5062710):

  Microsoft Corporation KEK CA 2011       KEK  expired 2026-06-24  ->  Microsoft Corporation KEK 2K CA 2023 (signs updates of db and dbx)
  Microsoft Corporation UEFI CA 2011      db   expired 2026-06-27  ->  Microsoft UEFI CA 2023 (boot programs of other systems, such as
                                                                       TGOS's shim) and Microsoft Option ROM UEFI CA 2023 (option ROMs)
  Microsoft Windows Production PCA 2011   db   expired 2026-10-19  ->  Windows UEFI CA 2023 (Windows Boot Manager)

Firmware does not check expiry dates, so programs signed under the old certificates keep starting. But since 2026-06-26 Microsoft returns
only binaries signed with the 2023 UEFI CA ("Update 6/26/26" of Microsoft's signing article), so a shim that Microsoft signs from now on
starts only where db holds Microsoft UEFI CA 2023. TGOS's shim today (Fedora 45's shim-x64 16.1-7, tests/fixtures/shim) carries two
signatures, one under each certificate (tests/test_secure_boot_certs.py reads them; the second verifies under the 2023 certificate with
sbverify, data/wellknown-keys/index.json). And Microsoft writes that PCs without the 2023 KEK "lose the ability to install Secure Boot security
updates after June 2026".

The firmware's own variables are read: KEK and db (from efivarfs on Linux, from the firmware's measurement log on Windows). A certificate
counts when its DER bytes are exactly Microsoft's (SHA-256 below, from Microsoft's PKI repository and byte-identical in
microsoft/secureboot_objects). Nothing that identifies the PC is read or shown: the other entries are counted, never named.

dbx, the firmware's list of revoked boot programs, is read too (decision D-081). It is compared with Microsoft's own list for 64-bit x86
PCs (src/tgos/status/dbxlist.py, made by tools/gen-dbx-list.py from microsoft/secureboot_objects): which of the revocations that Microsoft's
signed dbx updates carry are missing, by the date Microsoft added them; how many of the ones its list marks optional are there (never a
warning: Microsoft's updates leave them out); and which of Microsoft's certificates dbx revokes. EDK2's source refuses a boot program when any
one of its signatures chains to a certificate in dbx (DxeImageVerificationLib, EDK2_DBX below); TGOS's shim carries a signature under each of
Microsoft's UEFI CAs, so firmware that does the same refuses it when either is in dbx (read in the source, not tried).

The comparison of this PC's dbx is shown only. Microsoft's list itself (dbxlist) is used by the verdict too (decision D-078): a PCR 2 or PCR 4
measurement on it fails K-1 (src/tgos/policy/measured.py DBX_REVOKED), whatever this PC's dbx holds.
"""
from __future__ import annotations

import hashlib
import os
import platform
from dataclasses import asdict, dataclass, field

from ..eventlog import uefi
from . import dbxlist
from .tpminfo import BITLOCKER_NOTE, CONTAINERS, Note, with_bitlocker_note

MS_KB = "https://support.microsoft.com/en-us/topic/windows-secure-boot-certificate-expiration-and-ca-updates-7ff40d33-95dc-4c3c-8725-a9b95457578e"
MS_ACT_NOW = "https://techcommunity.microsoft.com/blog/windows-itpro-blog/act-now-securpire-in-june-2026/4426856"
MS_SIGNING = ("https://techcommunity.microsoft.com/blog/hardware-dev-center/signing-with-the-new-2023-microsoft-uefi-certificates-what-"
              "submitters-need-to-kn/4455787")
FWUPD_DB = "https://github.com/fwupd/fwupd/blob/main/docs/uefi-db.md"
EDK2_DBX = ("https://github.com/tianocore/edk2/blob/873230250d05237f97054ceed30b45845c8eef0f/SecurityPkg/Library/DxeImageVerificationLib/"
            "DxeImageVerificationLib.c#L1976-L1983")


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
MAX_VARIABLE = 256 * 1024       # bytes read of one variable; real db and KEK variables hold a few KiB, a full dbx about 21 KiB
# dbx: Microsoft's revocations for 64-bit x86 PCs, {Authenticode SHA-256: the date Microsoft added it}: the ones its signed updates carry,
# and the ones its list marks optional
DBX_X64 = {h: d for d, hashes in dbxlist.X64.items() for h in hashes}
DBX_OPTIONAL = {h: d for d, hashes in dbxlist.X64_OPTIONAL.items() for h in hashes}
DBX_KNOWN, DBX_OPTIONAL_KNOWN = len(DBX_X64), len(DBX_OPTIONAL)
DBX_MAX_ENTRIES = MAX_VARIABLE // 16    # the most entries a variable of MAX_VARIABLE bytes can hold: its size is the bound
X64_MACHINES = ("x86_64", "amd64", "x64")   # platform.machine() on Linux and on Windows
NOT_COMPARED = "not compared: "
UEFI_CAS = ("uefi-2011", "uefi-2023")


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
    dbx_checked: bool = False       # whether dbx was looked at (the caller gave it)
    dbx_list_date: str = ""         # the date of Microsoft's list it was compared with ("" when it was not compared)
    dbx_known: int = 0              # how many revocations Microsoft's signed updates carry for 64-bit x86 PCs
    dbx_missing: dict[str, int] = field(default_factory=dict)   # {date Microsoft added them: how many of those dbx lacks}
    dbx_optional_known: int = 0     # how many its list marks optional
    dbx_optional: int = 0           # how many of those dbx holds
    dbx_revoked: list[str] = field(default_factory=list)        # ids of Microsoft's certificates in dbx, in the order of CERTS
    dbx_other: int = 0              # other entries: hashes and certificates that are not on Microsoft's list, Windows' version floors
    dbx_error: str = ""             # why dbx could not be read ("not compared: ..." when it was read but not compared)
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


def signature_lists(raw, max_entries: int = uefi.MAX_SIGNATURE_ENTRIES) -> tuple[list, str]:
    """(EFI_SIGNATURE_LISTs, error) of one variable. `raw`: bytes, None (the variable is not there or empty) or an error text."""
    if isinstance(raw, str):
        return [], raw or "not read"
    if raw is None or raw == b"":
        return [], ""
    if not isinstance(raw, (bytes, bytearray)):
        return [], f"an unexpected value ({type(raw).__name__})"
    try:
        return uefi.parse_signature_lists(bytes(raw), max_entries), ""
    except uefi.UEFIParseError as exc:
        return [], f"its signature lists cannot be read ({exc})"


def microsoft_cert(sl, entry) -> Cert | None:
    """The certificate of Microsoft's in CERTS that this entry holds, by its exact DER bytes."""
    return BY_HASH.get(hashlib.sha256(der_certificate(entry.data)).hexdigest()) if sl.type == "x509" else None


def read_store(raw) -> tuple[list[str], int, str]:
    """(ids of Microsoft's certificates, number of other entries, error) of one variable's EFI_SIGNATURE_LISTs. `raw`: bytes, None (the
    variable is not there or empty) or an error text."""
    lists, error = signature_lists(raw)
    found, other = set(), 0
    for sl in lists:
        for entry in sl.entries:
            cert = microsoft_cert(sl, entry)
            if cert is None:
                other += 1
            else:
                found.add(cert.id)
    return [c.id for c in CERTS if c.id in found], other, error


def read_dbx(raw) -> tuple[dict[str, int], int, list[str], int, str]:
    """({date: how many of Microsoft's revocations of that date are missing}, how many of its optional ones are there, ids of Microsoft's
    certificates in dbx, number of other entries, error) of the dbx variable. `raw` as for read_store. A hash counts when an EFI_CERT_SHA256
    entry holds it, whoever its owner; a second copy is not another entry."""
    lists, error = signature_lists(raw, DBX_MAX_ENTRIES)
    if error:
        return {}, 0, [], 0, error
    hashes, optional, found, other = set(), set(), set(), 0
    for sl in lists:
        for entry in sl.entries:
            digest = entry.data.hex() if sl.type == "sha256" and len(entry.data) == 32 else ""
            cert = microsoft_cert(sl, entry)
            if digest in DBX_X64:
                hashes.add(digest)
            elif digest in DBX_OPTIONAL:
                optional.add(digest)
            elif cert is not None:
                found.add(cert.id)
            else:
                other += 1
    missing: dict[str, int] = {}
    for date, listed in dbxlist.X64.items():
        n = sum(1 for h in listed if h not in hashes)
        if n:
            missing[date] = n
    return dict(sorted(missing.items())), len(optional), [c.id for c in CERTS if c.id in found], other, ""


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


def dbx_line(missing: dict[str, int], optional: int, revoked: list[str], other: int, error: str) -> str:
    """dbx in one line, from the fields of SecureBootCerts (the dashboard rebuilds it from them). `missing` must hold only dates and counts
    of dbxlist.X64, `optional` at most DBX_OPTIONAL_KNOWN."""
    if error:
        return error if error.startswith(NOT_COMPARED) else f"not read: {error}"
    lacking = sum(missing.values())
    have = DBX_KNOWN - lacking
    if not have and not optional and not revoked and not other:
        return "empty"
    source = f"for 64-bit x86 PCs (its list as of {dbxlist.LIST_DATE})"
    if not lacking:
        parts = [f"all {DBX_KNOWN} of Microsoft's revocations {source}"]
    elif not have:
        parts = [f"none of Microsoft's {DBX_KNOWN} revocations {source}"]
    else:
        dates = sorted(missing)
        when = (", ".join(f"{missing[d]} added {d}" for d in dates) if len(dates) <= 3
                else f"{lacking} added between {dates[0]} and {dates[-1]}")
        parts = [f"{have} of Microsoft's {DBX_KNOWN} revocations {source}; missing: {when}"]
    if optional:
        parts.append(f"{'all' if optional == DBX_OPTIONAL_KNOWN else optional} of its {DBX_OPTIONAL_KNOWN} optional ones")
    if revoked:
        parts.append(f"revokes {names(revoked)}")
    if other:
        parts.append(f"{other} other entr{'y' if other == 1 else 'ies'}")
    return "; ".join(parts)


def describe(stores: dict, secure_boot: str = "", virtualization: str | None = None, setup_mode: bool | None = None,
             machine: str | None = "x86_64") -> SecureBootCerts:
    """SecureBootCerts from the firmware's variables. `stores`: {"PK": ..., "KEK": ..., "db": ..., "dbx": ...}, each the variable's
    EFI_SIGNATURE_LISTs as bytes, None or b"" when the variable is not there or empty, or an error text; without the key "dbx", dbx is not
    looked at. `secure_boot`: on | off | "". `setup_mode`: the firmware's SetupMode variable (True, False, or None when unknown). Setup mode
    is claimed only when SetupMode says so, or, without it, when PK was read and is empty and Secure Boot is not on. `machine`: the
    firmware's processor as platform.machine() names it; dbx is compared with Microsoft's list for 64-bit x86 PCs only. Never raises, whatever the
    values."""
    stores = stores if isinstance(stores, dict) else {}
    virtualization = virtualization if isinstance(virtualization, str) else None
    info = SecureBootCerts(read=True, secure_boot=secure_boot if secure_boot in ("on", "off") else "")
    info.kek, info.kek_other, info.kek_error = read_store(stores.get("KEK"))
    info.db, info.db_other, info.db_error = read_store(stores.get("db"))
    if "dbx" in stores:
        info.dbx_checked = True
        if not isinstance(machine, str) or machine.lower() not in X64_MACHINES:
            shown = "".join(ch for ch in machine if ch.isprintable())[:20] if isinstance(machine, str) and machine else "unknown"
            info.dbx_error = f"{NOT_COMPARED}TGOS has Microsoft's list only for 64-bit x86 firmware (this one: {shown})"
        else:
            info.dbx_missing, info.dbx_optional, info.dbx_revoked, info.dbx_other, info.dbx_error = read_dbx(stores.get("dbx"))
            if not info.dbx_error:
                info.dbx_list_date, info.dbx_known, info.dbx_optional_known = dbxlist.LIST_DATE, DBX_KNOWN, DBX_OPTIONAL_KNOWN
    pk = stores.get("PK")
    if isinstance(pk, (bytes, bytearray)) and pk:
        info.keys = "set"
    elif setup_mode is True or (setup_mode is None and (pk is None or pk == b"") and info.secure_boot == "off"):
        info.keys = "none"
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
    if not info.text.startswith("the firmware has no Secure Boot keys"):
        info.text += dbx_clause(info)
    if info.keys == "none" and not info.text.startswith("the firmware has no Secure Boot keys"):
        info.text += " (setup mode: no Platform Key)"
    elif info.secure_boot == "off" and info.keys != "none":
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


def dbx_compared(info: SecureBootCerts) -> bool:
    return info.dbx_checked and not info.dbx_error and info.dbx_known > 0


def dbx_empty(info: SecureBootCerts) -> bool:
    return sum(info.dbx_missing.values()) == DBX_KNOWN and not info.dbx_optional and not info.dbx_revoked and not info.dbx_other


def dbx_clause(info: SecureBootCerts) -> str:
    """What the summary says of dbx: only what needs a look."""
    if not dbx_compared(info):
        return ""
    clauses = []
    cas = [i for i in info.dbx_revoked if i in UEFI_CAS]
    if cas:
        clauses.append(f"its dbx revokes {names(cas)}")
    lacking = sum(info.dbx_missing.values())
    if dbx_empty(info):
        clauses.append("its dbx (the list of revoked boot programs) is empty")
    elif lacking:
        clauses.append(f"its dbx lacks {lacking} of Microsoft's {DBX_KNOWN} revocations")
    return "".join(f"; {c}" for c in clauses)


def notes(info: SecureBootCerts, have: dict, readable: dict, empty: dict) -> list[Note]:
    out: list[Note] = []
    if info.keys == "none":
        none = all(empty[s] and readable[s] for s in STORES)
        out.append(Note("NO-KEYS", "info", ("The firmware has no Secure Boot keys" if none else "The firmware has no Platform Key") +
                        " (setup mode), so Secure Boot is off. Restore the factory keys in firmware setup: they include Microsoft's "
                        "certificates. The factory keys of an older BIOS may lack Windows UEFI CA 2023, under which Windows' newer boot "
                        "manager is signed: if Windows is on this PC and then does not start, turn Secure Boot off to start it.", [MS_KB]))
        if none:
            return out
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
                            "the certificate on most PCs that also run Windows, in stages; a BIOS update from the PC's or board's maker may add "
                            "it; on Linux, fwupd can install Microsoft's signed update of db (`fwupdmgr refresh`, then `fwupdmgr update`) where "
                            f"it offers one. {BITLOCKER_NOTE}", [MS_SIGNING, MS_ACT_NOW, FWUPD_DB]))
        if "windows-2023" not in have["db"]:
            out.append(Note("WINDOWS-CA-2023", "info",
                            "The firmware's db does not hold Windows UEFI CA 2023. TGOS does not need it. If Windows is on this PC: Microsoft's "
                            "fixes of Windows Boot Manager after October 2026 are signed under it, and Windows Update adds it on most PCs, in "
                            "stages.", [MS_ACT_NOW, MS_KB]))
        if "option-rom-2023" not in have["db"]:
            out.append(Note("OPTION-ROM-CA-2023", "info",
                            "The firmware's db does not hold Microsoft Option ROM UEFI CA 2023, under which Microsoft now signs the firmware of "
                            "add-in cards (option ROMs, such as a graphics card's) in place of the expired 2011 certificate. While Secure Boot is "
                            "on, firmware runs only option ROMs signed under a certificate in db, so a card whose option ROM carries only that "
                            "signature may show nothing until Linux or Windows has started. Windows Update or a "
                            "BIOS update may add the certificate.", [MS_SIGNING, MS_KB]))
    if readable["KEK"] and not empty["KEK"]:
        if not have["KEK"]:
            out.append(Note("KEK-MICROSOFT", "info",
                            "The firmware's KEK holds no key of Microsoft's, so Microsoft's signed updates of db and dbx (the list of revoked "
                            "boot programs), from Windows Update or fwupd, cannot be installed: only the holder of a key in KEK, such as the "
                            "owner of custom keys, can change them.", [MS_KB]))
        elif "kek-2023" not in have["KEK"]:
            out.append(Note("KEK-2023", "warn",
                            "The firmware's KEK does not hold Microsoft Corporation KEK 2K CA 2023, the key with which Microsoft signs updates of "
                            "db and of dbx, the list of revoked boot programs. Microsoft writes that PCs without it lose the ability to install "
                            "Secure Boot security updates after June 2026. The firmware takes a new KEK only when it is signed with the "
                            "firmware's Platform Key, which usually belongs to the PC's or board's maker: a BIOS update may add it, Windows "
                            "Update adds it on many PCs that run Windows, in stages, and fwupd can install a KEK update that the maker signed "
                            f"where it offers one. {BITLOCKER_NOTE}", [MS_ACT_NOW, MS_KB, FWUPD_DB]))
    out.extend(dbx_notes(info, have, readable))
    if info.secure_boot == "off" and info.keys != "none" and out:
        out.append(Note("SECURE-BOOT-OFF", "info",
                        "Secure Boot is off, so the firmware does not check boot programs against these lists now; they count once it is on.",
                        []))
    return out


def dbx_notes(info: SecureBootCerts, have: dict, readable: dict) -> list[Note]:
    if not dbx_compared(info):
        return []
    out: list[Note] = []
    cas = [i for i in info.dbx_revoked if i in UEFI_CAS]
    if cas:
        out.append(Note("DBX-UEFI-CA", "warn",
                        f"The firmware's dbx, the list of revoked boot programs, revokes {names(cas)}; Microsoft's own list revokes neither. "
                        "In EDK2's source, on which much PC firmware builds, a boot program is refused when any one of its signatures chains "
                        "to a certificate in dbx. TGOS's shim carries a signature under each of Microsoft's two UEFI CAs, so such firmware "
                        "refuses it while Secure Boot is on. Restoring the factory keys in "
                        "firmware setup would bring back the maker's lists, but also removes what Windows Update wrote since, such as "
                        "Windows UEFI CA 2023, and Windows may then not start.", [EDK2_DBX, dbxlist.SOURCE]))
    if "windows-2011" in info.dbx_revoked:
        db_known = readable["db"] and bool(info.db or info.db_other)
        lost = db_known and "windows-2023" not in have["db"]
        out.append(Note("DBX-PCA-2011", "warn" if lost else "info",
                        "The firmware's dbx revokes Microsoft Windows Production PCA 2011, as Microsoft does against the BlackLotus flaw "
                        "(CVE-2023-24932): Windows boot managers signed under it no longer start while Secure Boot is on. " +
                        ("The firmware's db lacks Windows UEFI CA 2023, so Windows' boot manager is likely refused here as well. " if lost
                         else "The firmware's db holds Windows UEFI CA 2023, under which Windows' newer boot manager is signed. " if db_known
                         else "Windows then needs a boot manager signed under Windows UEFI CA 2023, in db. ") +
                        "TGOS is not affected: its shim is signed under Microsoft's UEFI CAs.", [dbxlist.SOURCE]))
    others = [i for i in info.dbx_revoked if i not in UEFI_CAS and i != "windows-2011"]
    if others:
        out.append(Note("DBX-REVOKED", "info",
                        f"The firmware's dbx revokes {names(others)}: firmware that follows EDK2 refuses what carries a signature under it "
                        "while Secure Boot is on. Microsoft's own list does not revoke it.", [dbxlist.SOURCE]))
    lacking = sum(info.dbx_missing.values())
    if lacking:
        dates = sorted(info.dbx_missing)
        what = ("is empty, so it refuses none of the" if dbx_empty(info) else
                "holds none of the" if lacking == DBX_KNOWN else f"lacks {lacking} of the")
        since = ("" if lacking == DBX_KNOWN else f" Microsoft added them on {dates[0]}." if len(dates) == 1 else
                 f" Microsoft added the oldest of them on {dates[0]}, the newest on {dates[-1]}.")
        out.append(Note("DBX-OLD", "warn",
                        f"The firmware's dbx, the list of boot programs that Secure Boot refuses, {what} {DBX_KNOWN} revocations that "
                        f"Microsoft's signed dbx updates for 64-bit x86 PCs carry (its list as of {dbxlist.LIST_DATE}).{since} These signed "
                        "boot loaders and tools have known flaws and still start here while Secure Boot is on, so malware can use them to get "
                        "around it. Windows Update installs Microsoft's dbx updates, some in stages; on Linux, fwupd can install them where it "
                        "offers one (`fwupdmgr refresh`, then `fwupdmgr update`). Both need one of Microsoft's keys in the firmware's KEK. A "
                        f"BIOS update may bring a newer dbx too. {BITLOCKER_NOTE}",
                        [dbxlist.SOURCE, FWUPD_DB]))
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


def firmware_machine(efivars: str) -> str:
    """The processor as the firmware runs it: platform.machine(), except "ia32" for 32-bit UEFI under a 64-bit kernel (the firmware's
    fw_platform_size, next to efivars, says 32), whose dbx holds the revocations for 32-bit PCs."""
    try:
        with open(os.path.join(os.path.dirname(os.path.normpath(efivars)), "fw_platform_size"), encoding="ascii") as f:
            if f.read(8).strip() == "32":
                return "ia32"
    except (OSError, ValueError):
        pass
    return platform.machine()


def read_linux(virtualization: str | None = None, efivars: str = "/sys/firmware/efi/efivars", machine: str | None = None) -> SecureBootCerts:
    """SecureBootCerts of this PC; never raises."""
    try:
        if not os.path.isdir(efivars):
            return SecureBootCerts(error="this PC did not start in UEFI mode, or efivarfs is not mounted")
        g, d = uefi.EFI_GLOBAL_VARIABLE, uefi.EFI_IMAGE_SECURITY_DATABASE
        sb = read_variable(os.path.join(efivars, f"SecureBoot-{g}"))
        if sb is None:          # every UEFI firmware with Secure Boot has it: efivarfs is empty or not mounted (a container, for example)
            return SecureBootCerts(error=f"no SecureBoot variable in {efivars}: efivarfs is empty or not mounted")
        stores = {"PK": read_variable(os.path.join(efivars, f"PK-{g}")), "KEK": read_variable(os.path.join(efivars, f"KEK-{g}")),
                  "db": read_variable(os.path.join(efivars, f"db-{d}")), "dbx": read_variable(os.path.join(efivars, f"dbx-{d}"))}
        state = {b"\x01": "on", b"\x00": "off"}.get(sb, "") if isinstance(sb, bytes) else ""
        setup = read_variable(os.path.join(efivars, f"SetupMode-{g}"))
        setup_mode = {b"\x01": True, b"\x00": False}.get(setup) if isinstance(setup, bytes) else None
        return describe(stores, state, virtualization, setup_mode, machine if machine is not None else firmware_machine(efivars))
    except Exception as exc:  # noqa: BLE001 - shown only: it must never stop `tgos status`
        return SecureBootCerts(error=f"the Secure Boot certificates could not be read: {exc.__class__.__name__}: {exc}")


def store_lines(info: SecureBootCerts) -> list[str]:
    """KEK, db and, when it was looked at, dbx, each in one line."""
    out = [f"KEK: {store_line(info.kek, info.kek_other, info.kek_error)}", f"db: {store_line(info.db, info.db_other, info.db_error)}"]
    if info.dbx_checked:
        out.append(f"dbx: {dbx_line(info.dbx_missing, info.dbx_optional, info.dbx_revoked, info.dbx_other, info.dbx_error)}")
    return out


def text_lines(info: SecureBootCerts) -> list[str]:
    """For `tgos status` and the Windows pre-check: the summary, KEK, db and dbx, then each note."""
    if not info.read:
        return [f"Secure Boot certificates: not read ({info.error})"]
    out = [f"Secure Boot certificates: {info.text}"] + [f"  {line}" for line in store_lines(info)]
    for n in info.notes:
        out.append(f"  [{n.level.upper()}] {n.text}" + (f" ({', '.join(n.sources)})" if n.sources else ""))
    return out
