"""Well-known Secure Boot / MOK signing keys (EAC Linux v2 'well-known key list' model).

Keys are identified by the SHA-256 of their SubjectPublicKeyInfo, so a re-issued certificate for the same key
still matches while a different key with a look-alike subject never does. Every entry is pinned in
data/wellknown-keys/index.json and loading fails if a PEM file does not match its pinned fingerprint.

Roles decide how a key is treated beyond "well-known" (Epic-listed): an Epic-listed 'db' CA is a boot CA that K-1
requires as a firmware 'db' authority; an 'option-rom'-only CA is named with an SB-2 WARN and never counted (review
policy-9); a 'shim-vendor-db' leaf is accepted in MokListRT by SB-3, only when the shim that ran carries it,
but never as a boot authority (review policy-7; audit 2026-12-15, SB-4).
The first-stage reference values (data/reference/shim-allowlist.json, Authenticode digests of Microsoft-signed shim
builds; tools/refvalues.py) travel with the key list as `WellKnownKeys.shims` (K-1, review policy-5).

Round 4 (FF3-4): an entry may also list the MokManager image(s) of the SAME shim package ("mokmanager": Authenticode
digests proven by tools/refvalues.py add-mokmanager - an embedded signature over exactly that digest verifies and chains to
a vendor certificate that this shim build embeds, so this shim accepts it). shim 16.1 starts MokManager (\\mm<arch>.efi)
from import_mok_state() when a MOK request is pending, after measuring its MOK state and before it starts GRUB, through
the same loader that measures GRUB into PCR 4 (mok.c check_mok_request -> shim.c start_image -> pe.c handle_image ->
tpm_log_pe); MokManager resets the machine after any change (MokManager.c enter_mok_menu: mok_changed -> reset_system),
so a boot that goes on to GRUB ran it without a change. measured.tgos_boot_path accepts only a digest listed with the
shim build that ran (ShimAllowlist.mokmanagers()).

Round 4b (M1): an entry may also record "pcr14_log", the MOK state variables the build logs into PCR 14 in its table
order (tools/refvalues.py add-pcr14 reads mok_state_variable_data[] from the binary; every listed 15.8/16.1 build logs
MokList, MokListX, MokSBState, MokListTrusted, MokPolicy, the Ubuntu 15.4 build only the first three). The PCR 14 grammar
accepts shim's optional MokPolicy measurement only for a build that logs it directly after MokListTrusted
(ShimBuild.logs_after()).

Audit 2026-12-15: an entry's "vendor_certs" (the certificates built into the binary, read by tools/refvalues.py) travel
as ShimBuild.vendor_spki. SB-3 accepts a 'shim-vendor-db' leaf in MokListRT only when the shim build that ran carries it
(SB-4): any other copy was enrolled as a MOK. K-1 accepts after shim's SbatLevel only authorities whose role verifies
GRUB or a kernel (KERNEL_PATH_ROLES; SB-2).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass, field, replace
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import serialization

from ..evidence import strict_json_loads
from .bootfiles import LISTS, is_there, own_list, pinned_or, refusal_keys, withdrawal_keys

DEFAULT_DIR = Path(__file__).resolve().parents[3] / "data" / "wellknown-keys"
DEFAULT_SHIM_ALLOWLIST = Path(__file__).resolve().parents[3] / "data" / "reference" / "shim-allowlist.json"
SHIM_ALLOWLIST_FORMAT = "tgos-shim-allowlist/1"
_MOK_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,63}")

# Key roles (data/wellknown-keys/index.json "semantics.roles"). Only these decide how a PCR 7 authority is treated:
ROLE_DB = "db"                          # in the UEFI 'db': firmware verifies first-stage loaders (shim) against it
ROLE_OPTION_ROM = "option-rom"          # signs only option ROMs / UEFI drivers: never a boot-path authority
ROLE_SHIM_VENDOR_DB = "shim-vendor-db"  # built into a shim's vendor_db, mirrored into MokListRT; not a boot authority
SIGNING_ROLES = {"shim-vendor", "mok", "kernel-signer", "module-signer", ROLE_SHIM_VENDOR_DB}
# Audit 2026-12-15 (SB-2): the roles of a key that may verify an image once shim runs (GRUB, MokManager, the kernel). shim
# checks the firmware's 'db' too, but Microsoft's UEFI CAs sign shims and other UEFI programs and the Option ROM CA signs
# option ROMs; none of them signs GRUB or a Linux kernel. A module signer verifies modules in the kernel, never in PCR 7.
KERNEL_PATH_ROLES = frozenset({"shim-vendor", "mok", "kernel-signer"})


@dataclass(frozen=True)
class ShimBuild:
    """One Microsoft-signed shim build, identified by the Authenticode SHA-256 firmware extends into PCR 4."""
    authenticode_sha256: str
    distro: str
    release: str
    package: str
    version: str
    microsoft_signed_under: tuple[str, ...]
    mokmanager: tuple[str, ...] = ()      # Authenticode SHA-256 of this package's MokManager image(s) (FF3-4)
    # Round 4b (M1): the MOK state variables this build logs into PCR 14, in its order (each only when the variable has
    # data), read from the binary's mok_state_variable_data[] by tools/refvalues.py add-pcr14. () = not recorded: the
    # PCR 14 grammar then accepts nothing optional after MokListTrusted for this build (fail closed).
    pcr14_log: tuple[str, ...] = ()
    # Audit 2026-12-15 (SB-4): the SHA-256 of the public key of every certificate built into this binary (its
    # vendor_cert, or each entry of its vendor_db), as tools/refvalues.py reads them from the .vendor_cert section
    # ("vendor_certs"). shim mirrors them into MokListRT. () = not recorded: SB-3 then accepts no vendor_db leaf for it.
    vendor_spki: tuple[str, ...] = ()

    @property
    def label(self) -> str:
        return f"{self.distro} {self.release} {self.package} {self.version}".strip()

    def carries(self, spki_fp: str) -> bool:
        """Whether a certificate with this public key is built into this shim binary (vendor_cert or vendor_db)."""
        return (spki_fp or "").lower() in self.vendor_spki

    def logs_after(self, earlier: str, later: str) -> bool:
        """Whether this build logs `later` into PCR 14 directly after `earlier` (both in its table order)."""
        log = list(self.pcr14_log)
        return earlier in log and later in log and log.index(later) == log.index(earlier) + 1


def _hex64(value) -> str | None:
    d = str(value or "").lower() if isinstance(value, str) else ""
    return d if len(d) == 64 and all(c in "0123456789abcdef" for c in d) else None


class ShimAllowlist:
    """data/reference/shim-allowlist.json (built and proven by tools/refvalues.py). A missing file allowlists nothing,
    so every first-stage loader is then unknown (fail closed); a malformed file raises."""

    def __init__(self, builds: list[ShimBuild], source: str = ""):
        self.builds = builds
        self.source = source
        self._by_digest: dict[str, ShimBuild] = {}
        self._mokmanagers: dict[str, frozenset[str]] = {}
        for b in builds:
            cur = self._by_digest.setdefault(b.authenticode_sha256, b)
            if b.pcr14_log and cur.pcr14_log and b.pcr14_log != cur.pcr14_log:
                raise ValueError(f"{source}: shim build {b.authenticode_sha256} is listed with two PCR 14 log orders")
            if b.vendor_spki and cur.vendor_spki and set(b.vendor_spki) != set(cur.vendor_spki):
                raise ValueError(f"{source}: shim build {b.authenticode_sha256} is listed with two sets of vendor "
                                 "certificates")
            if b.pcr14_log and not cur.pcr14_log:      # the same binary listed twice (Fedora package, Bazzite image)
                cur = self._by_digest[b.authenticode_sha256] = replace(cur, pcr14_log=b.pcr14_log)
            if b.vendor_spki and not cur.vendor_spki:
                self._by_digest[b.authenticode_sha256] = replace(cur, vendor_spki=b.vendor_spki)
            self._mokmanagers[b.authenticode_sha256] = (self._mokmanagers.get(b.authenticode_sha256, frozenset())
                                                        | frozenset(b.mokmanager))

    @classmethod
    def load(cls, path: Path = DEFAULT_SHIM_ALLOWLIST) -> "ShimAllowlist":
        path = Path(path)
        if not path.exists():
            return cls([], source=f"{path} (missing)")
        try:
            doc = strict_json_loads(path.read_text(encoding="utf-8"))       # of a key that stands twice, one value would be lost (D-466)
        except ValueError as exc:
            raise ValueError(f"{path}: {exc}") from None
        if not isinstance(doc, dict) or doc.get("format") != SHIM_ALLOWLIST_FORMAT:
            raise ValueError(f"{path}: format {doc.get('format') if isinstance(doc, dict) else None!r} is not {SHIM_ALLOWLIST_FORMAT}")
        if odd := withdrawal_keys(doc) + refusal_keys(doc):
            raise ValueError(f"{path}: nothing in this list reads the key {odd[0]!r:.60}. A build that is no longer accepted is taken out of it")
        builds = []
        try:
            for e in doc.get("entries", []):
                builds.append(cls._build(path, e))
        except (AttributeError, KeyError, TypeError) as exc:
            raise ValueError(f"{path}: entry {len(builds)} is not of this form ({type(exc).__name__}: {exc})") from None
        return cls(builds, source=str(path))

    @staticmethod
    def _build(path: Path, e: dict) -> ShimBuild:
        d = str(e.get("authenticode_sha256", "")).lower()
        if len(d) != 64 or any(c not in "0123456789abcdef" for c in d):
            raise ValueError(f"{path}: bad authenticode_sha256 {d!r}")
        if not e.get("microsoft_signed_under"):
            raise ValueError(f"{path}: {d} has no verified Microsoft signature recorded")
        return ShimBuild(d, e.get("distro", ""), e.get("release", ""), e.get("package", ""),
                         e.get("version", ""), tuple(e["microsoft_signed_under"]),
                         _mokmanager_digests(path, d, e.get("mokmanager", [])),
                         _pcr14_log(path, d, e.get("pcr14_log")),
                         _vendor_spki(path, d, e.get("vendor_certs")))

    def match(self, authenticode_hex: str) -> ShimBuild | None:
        return self._by_digest.get((authenticode_hex or "").lower())

    def mokmanagers(self, shim_authenticode_hex: str) -> frozenset[str]:
        """Authenticode digests of the MokManager images listed with the shim build `shim_authenticode_hex` (over every
        entry with that digest: the Fedora package and the Bazzite image carry the same build). Empty if none."""
        return self._mokmanagers.get((shim_authenticode_hex or "").lower(), frozenset())

    def __len__(self) -> int:
        return len(self._by_digest)


def _mokmanager_digests(path: Path, shim: str, listed) -> tuple[str, ...]:
    """Schema check of an entry's "mokmanager" list: [{"authenticode_sha256": hex64, "signed_under": [ids], ...}].
    Every listed image needs a verified signature recorded (refvalues.py add-mokmanager); a malformed list raises."""
    if not isinstance(listed, list):
        raise ValueError(f"{path}: {shim} 'mokmanager' is not a list")
    out = []
    for m in listed:
        md = _hex64(m.get("authenticode_sha256")) if isinstance(m, dict) else None
        if md is None:
            raise ValueError(f"{path}: {shim} lists a MokManager without a valid authenticode_sha256")
        signed = m.get("signed_under")
        if not (isinstance(signed, list) and signed and all(isinstance(s, str) and s for s in signed)):
            raise ValueError(f"{path}: {shim} MokManager {md} has no verified signature recorded")
        if md == shim:
            raise ValueError(f"{path}: {shim} lists itself as its MokManager")
        out.append(md)
    return tuple(out)


def _pcr14_log(path: Path, shim: str, listed) -> tuple[str, ...]:
    """Schema check of an entry's "pcr14_log" (round 4b, M1): absent, or a list of distinct MOK variable names as
    tools/refvalues.py reads them from the build's table. A malformed list raises (the loader fails closed)."""
    if listed is None:
        return ()
    if not (isinstance(listed, list) and listed and all(isinstance(n, str) and _MOK_NAME.fullmatch(n) for n in listed)
            and len(set(listed)) == len(listed)):
        raise ValueError(f"{path}: {shim} 'pcr14_log' is not a list of distinct MOK variable names")
    return tuple(listed)


def _vendor_spki(path: Path, shim: str, listed) -> tuple[str, ...]:
    """Schema check of an entry's "vendor_certs" (audit 2026-12-15, SB-4): absent, or a list of objects that each carry
    the "spki_sha256" of a certificate built into the binary. A malformed list raises (the loader fails closed)."""
    if listed is None:
        return ()
    if not isinstance(listed, list):
        raise ValueError(f"{path}: {shim} 'vendor_certs' is not a list")
    out = []
    for c in listed:
        fp = _hex64(c.get("spki_sha256")) if isinstance(c, dict) else None
        if fp is None:
            raise ValueError(f"{path}: {shim} lists a vendor certificate without a valid spki_sha256")
        out.append(fp)
    return tuple(dict.fromkeys(out))


@dataclass
class WellKnownKey:
    id: str
    name: str
    epic_listed: bool
    epic_list_entry: str
    spki_sha256: str
    cert_sha256: str
    subject: str
    source: str
    roles: list[str] = field(default_factory=list)


def spki_sha256(cert: x509.Certificate) -> str:
    spki = cert.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return hashlib.sha256(spki).hexdigest()


class WellKnownKeys:
    def __init__(self, keys: list[WellKnownKey], shims: ShimAllowlist | None = None, reference: Path | None = None):
        self.keys = keys
        self.reference = reference          # the folder of other lists that belongs to these keys (bootfiles.pinned_or); None: the package's own
        self.own_lists: dict[str, Path] = {}         # which of those lists were seen there: they are never replaced by the package's (bootfiles.pinned_or)
        self._by_spki = {k.spki_sha256: k for k in keys}
        # First-stage reference values travel with the key list so every evaluate() caller gets them (K-1, policy-5).
        self.shims = shims if shims is not None else ShimAllowlist.load()

    @classmethod
    def load(cls, directory: Path = DEFAULT_DIR, shim_allowlist: Path | None = None) -> "WellKnownKeys":
        """`shim_allowlist` defaults to <directory>/../reference/shim-allowlist.json, else the repository copy."""
        directory = Path(directory)
        if shim_allowlist is None:
            beside = [Path(os.path.abspath(directory)).parent / "reference", directory.resolve().parent / "reference"]         # "." and a link to the folder too
            reference = next((f for f in beside if is_there(f)), beside[0])
            shim_allowlist = own_list(reference, "shim-allowlist.json") or DEFAULT_SHIM_ALLOWLIST          # a link to nothing lists nothing
        else:
            reference = Path(shim_allowlist).parent
        source = directory / "index.json"
        text = source.read_bytes()
        try:
            index = strict_json_loads(text.decode("utf-8"))
        except ValueError as exc:
            raise ValueError(f"{source}: {exc}") from None
        if not isinstance(index, dict) or not isinstance(index.get("keys"), list) or not all(
                isinstance(e, dict) and all(isinstance(e.get(k), str) for k in ("id", "name", "file", "spki_sha256")) for e in index["keys"]):
            raise ValueError(f"{source}: it is no object with a list 'keys' whose entries have id, name, file and spki_sha256")
        if odd := withdrawal_keys(index) + refusal_keys(index):
            raise ValueError(f"{source}: nothing in this list reads the key {odd[0]!r:.60}. A key that is no longer accepted is taken out of it")
        keys = []
        for entry in index["keys"]:
            pem = (directory / entry["file"]).read_bytes()
            try:
                cert = x509.load_pem_x509_certificate(pem)
            except ValueError as exc:
                raise ValueError(f"{directory / entry['file']}: {exc}") from None
            fp = spki_sha256(cert)
            if fp != entry["spki_sha256"]:
                raise ValueError(f"{entry['file']}: SPKI fingerprint {fp} does not match pinned {entry['spki_sha256']}")
            keys.append(WellKnownKey(
                id=entry["id"], name=entry["name"], epic_listed=entry.get("epic_listed", False),
                epic_list_entry=entry.get("epic_list_entry", ""), spki_sha256=fp,
                cert_sha256=hashlib.sha256(cert.public_bytes(serialization.Encoding.DER)).hexdigest(),
                subject=cert.subject.rfc4514_string(), source=entry.get("source", ""), roles=entry.get("roles", [])))
        wk = cls(keys, ShimAllowlist.load(shim_allowlist), reference if reference != DEFAULT_SHIM_ALLOWLIST.parent else None)
        for name in LISTS if wk.reference is not None else ():
            pinned_or(wk, name, DEFAULT_SHIM_ALLOWLIST.parent / name)           # look now: what is there when the keys are read stays the list that counts
        return wk

    def match(self, spki_fp: str) -> WellKnownKey | None:
        return self._by_spki.get(spki_fp)

    def is_well_known(self, spki_fp: str, require_epic_listed: bool = True) -> bool:
        k = self.match(spki_fp)
        return bool(k and (k.epic_listed or not require_epic_listed))

    def has_role(self, spki_fp: str, role: str) -> bool:
        k = self.match(spki_fp)
        return bool(k and role in k.roles)

    def is_boot_ca(self, spki_fp: str) -> bool:
        """An Epic-listed firmware 'db' CA that verifies first-stage boot loaders (Microsoft UEFI CA 2011 / 2023)."""
        k = self.match(spki_fp)
        return bool(k and k.epic_listed and ROLE_DB in k.roles and ROLE_OPTION_ROM not in k.roles)

    def is_option_rom_only(self, spki_fp: str) -> bool:
        """A recognized, not Epic-listed CA whose only signing role is option ROMs / drivers (Microsoft Option ROM UEFI
        CA 2023). Firmware logs it in PCR 7 for a GPU/NIC option ROM; it never signs a Linux boot path."""
        k = self.match(spki_fp)
        return bool(k and not k.epic_listed and ROLE_OPTION_ROM in k.roles and not set(k.roles) & SIGNING_ROLES)

    def is_kernel_path_key(self, spki_fp: str) -> bool:
        """A recognized key that may verify GRUB, MokManager or the kernel once shim runs: a shim vendor certificate, an
        enrolled MOK or a kernel signer (KERNEL_PATH_ROLES). K-1 requires it of every authority shim logs after its
        SbatLevel (audit 2026-12-15, SB-2); whether the key is Epic-listed is K-1's separate question."""
        k = self.match(spki_fp)
        return bool(k and KERNEL_PATH_ROLES & set(k.roles))

    def is_shim_vendor_db(self, spki_fp: str) -> bool:
        """A certificate built into a listed shim's vendor_db that is not itself a boot authority (SB-3 accepts it as
        part of MokListRT; SB-2/K-1 never count it)."""
        return self.has_role(spki_fp, ROLE_SHIM_VENDOR_DB)
