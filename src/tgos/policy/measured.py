"""Derive boot facts from a (replay-verified) TCG event log. Only digest-bound event data is read.

The caller must already have bound the log to a TPM quote (remote verifier) or to the local TPM's PCR values
(local dashboard); this module only interprets. Every fact records where it came from.

Append-only threat (TGOS finding R1/M6): PCRs 0-15 can be extended from the running OS by anyone who can reach the
TPM (root, even under lockdown). Replay binding therefore proves the log's digests, not that every event happened
before the OS ran: an attacker on an UNPROTECTED boot can extend e.g. PCR 8 with a forged "kernel_cmdline: ...
lockdown=integrity ..." and append the matching event, and replay still matches. Appending can never remove or
precede the genuine events, so for every policy-relevant fact this module uses the FIRST occurrence and records
any further occurrence (or a PCR 7 configuration event after the PCR 7 separator) as an anomaly; checks fail closed
on anomalies. A genuine boot where GRUB loaded two kernels (failed entry + fallback) is also rejected - the booted
kernel is ambiguous from measurements alone.

Label-independent grammar (review eventlog-1 part 2, policy-5): replay binds each PCR's sequence of DIGESTS, not the
event types or the GRUB "grub_cmd: "/"kernel_cmdline: " prefixes, and not the PCR 14 names. Those labels are therefore
never used to select a policy fact:
  * PCR 4: every extension whose digest is not one of the fixed firmware action/separator digests is a boot
    application, recorded in TPM-bound order with its digest (K-1 requires the first to be an allowlisted shim).
  * PCR 8: the kernel command line is the body that IMMEDIATELY follows the single GRUB 'linux <image> <args>' body
    in PCR 8 and equals GRUB's quoting of those same arguments (grub_create_loader_cmdline); more than one kernel load,
    chainloader/exit, an unpaired command-line-like body, or a body its digest does not prove is an anomaly.
  * PCR 14: shim measures MokList, MokListX, MokListTrusted in that order; they are bound by position.
  * PCR 7/8/9/14 accept only the event types their writers log (anomaly otherwise); PCR 0-6 stay lenient because
    real firmware logs vendor-specific types there.

Boot-path anchor (round 3, tester residual "IMA never extended PCR 10"): the IMA boot_aggregate seal holds only if the
kernel's IMA extended PCR 10 at boot. Without it (initcall_blacklist, kdump-mode ima=off, IMA in TPM-bypass) root can
append a well-formed GRUB chain to PCR 8/9 of a boot GRUB never ran (shim -> kernel/UKI) and fabricate a matching IMA
list. tgos_boot_path() therefore anchors the boot path in facts that are TPM-bound WITHOUT IMA:
  * PCR 4 (order of Authenticode digests): TGOS accepts exactly one path - an allowlisted shim, then an allowlisted GRUB
    build (data/reference/grub-allowlist.json), then exactly one more application: the kernel GRUB had shim verify
    (shim 16.1 verify.c shim_verify() measures it into PCR 4, with no device path, before verifying it). A kernel or UKI
    started by shim directly (UEFI boot entry with LoadOptions, GRUB skipped) is the second application. Root can only
    append, never insert, so a later "GRUB" measurement cannot move into second place. A firmware "Returning from EFI
    Application from Boot Option" (or a further "Calling ...") after the first application means a boot application
    returned and another boot attempt followed: anomaly.
  * PCR 7 (order of data-bound authority events, checked by K-1): the firmware's 'db' boot-CA authority for shim must
    precede shim's own SbatLevel measurement, which every allowlisted shim makes at startup (shim 16.1 mok.c, SbatLevel
    MOK_VARIABLE_MEASURE into PCR 7, before init_grub()); an authority appended after boot always lands after it.
  * PCR 9 (labels are NOT digest-bound: consistency check only): on a GRUB boot GRUB's file measurements must include the
    kernel image of the single PCR 8 'linux' command and then its initrd, and no Linux EFI-stub EV_EVENT_TAG may be
    present - the stub measures LOADED_IMAGE::LoadOptions only when entered through its PE entry point
    (drivers/firmware/efi/libstub x86-stub.c efi_allocate_bootparams -> efi_convert_cmdline, v7.3.5), never through
    the handover entry Fedora's GRUB uses (genuine tests/vectors/fc45-generic: no tag).
ima_seal_params() lists the kernel parameters that keep IMA from extending PCR 10 at boot or weaken its boot_aggregate.

Round 4 (false-fail review FF3-1/3/4/6/8). Every rule still fails closed; only honest boots and wordings change:
  * FF3-1, GRUB allowlist for LOCAL appraisal: bootupd updates the ESP's GRUB but never downgrades it, so after a rollback
    the booted deployment's own grub-allowlist.json may not list the GRUB on the ESP. When the installed copy is used on a
    booted ostree/bootc system (/run/ostree-booted), grub_allowlist_for() adds the builds of every deployment's
    /ostree/deploy/*/deploy/*/usr/lib/tgos/data/reference/grub-allowlist.json (each shipped by a TGOS release) and of
    /etc/tgos/grub-allowlist.d/*.json. Every extra entry passes the structural checks of refvalues.py verify-grub; a
    file with one that does not lists no build and is named (GrubAllowlist.skipped). A verifier on a non-ostree host keeps its own file.
  * FF3-4, MokManager: shim 16.1 starts MokManager after measuring its MOK state and before GRUB when a MOK request is
    pending, and measures it into PCR 4. It is accepted between shim and GRUB only when its Authenticode digest is listed
    with the allowlisted shim build that ran (data/reference/shim-allowlist.json "mokmanager"); MokManager resets the
    machine after any change. Genuine vector: tests/vectors/fc45-mokmanager.
  * FF3-6, PCR 4 before shim: PCR 4 order is TPM-bound, so applications and boot-attempt actions measured before the first
    allowlisted shim ran before shim. They get their own problem (P_PRESHIM) instead of the post-boot wording, and K-1
    still fails on them: the log cannot prove what they were. Boot-attempt markers are classified by DIGEST (PFP 1.06 r52
    Tables 9/29/30, incl. "Booting to <Boot####> Option" and EV_OMIT_BOOT_DEVICE_EVENTS "BOOT ATTEMPTS OMITTED").
  * FF3-8, PCR 7 SPDM device policy/authority (PFP 1.06 r52 3.3.4.8 items 4-5): digest-bound like the Secure Boot
    variables, accepted only for the device signature database 'devdb', and kept apart from the boot authorities
    (MeasuredBoot.device_authorities; SB-2 reports them as a WARN via device_authority_warning()).
  * FF3-3, ima_seal_params: an initcall_blacklist= of the protected line is accepted for known-harmless CPU-frequency
    and firmware-framebuffer initcalls only (HARMLESS_INITCALLS); an ima_hash= value the kernel rejects is a no-op.
  * boot_problem_remediation(problem): the specific remediation for every problem kind this module produces.

Round 4b:
  * M1, PCR 14: shim 15.6+ logs MokPolicy directly after MokListTrusted when that variable exists. _pcr14_positions()
    accepts it there for a first-stage shim build whose own MOK table logs it there (shim-allowlist.json "pcr14_log",
    read from the binary by tools/refvalues.py add-pcr14) and only with the digest of 0x00 or 0x01
    (MOK_POLICY_REQUIRE_NX); the value is reported (MeasuredBoot.mok_policy), never credited. MokSBState is now placed by
    its digest-bound PCR 7 measurement as well, so relabeling it cannot shift MokListTrusted into MokPolicy's place.
    Genuine boots: tests/vectors/fc45-mokpolicy and tests/fixtures/eventlogs.
  * DV-R02 support, ima_seal_params: IMA's first PCR 10 extension needs more initcalls than IMA's own and the TPM drivers'
    (IMA_DEPENDENCY_INITCALLS, shown on real boots: PCR 10 stays zero without crypto_sha256_mod_init, crypto_sha1_mod_init
    or ecdh_init although the TPM works), so a line that blacklists one now `disables` the seal on every boot entry.
    SECURITY_INITCALLS names the TGOS kernel's other security-relevant initcalls (measured sysctls, IOMMU, LSMs, keyrings,
    BPF; several, e.g. printk_late_init and ir_dev_scope_init, have no telling name), blocked_sysctls() the measured sysctls
    a line's initcall_blacklist keeps from existing (K-4: kernel.kexec_load_disabled). K-6 counts every
    initcall_blacklist= finding on every line, also names TGOS does not know, so HARMLESS_INITCALLS now also has the three
    AF_ALG initcalls that distributions tell users to blacklist against CVE-2026-31431.

Audit 2026-12-15 (evidence/audit-2026-12-15/fixes/policy.md):
  * SB-1: a PCR 7 event's type is not covered by its digest. Every PCR 7 event that interpret() reads under its logged type
    and then skips (a separator that is not the first or not zero; a configuration or SPDM device policy event after the
    separator or repeated) also goes to pcr7_unexplained, so SB-2 fails: it may be a relabeled authority.
  * LOG-1: MOK lists and 'devdb' are read through uefi's bounded parser (uefi.MAX_SIGNATURE_ENTRIES); the 'devdb' policy
    is only counted, from the list headers.
  * Independent review, second round. RP-1: a configuration event for a variable outside PCR7_CONFIGURATION, a
    missing PCR 7 separator, and shim's SbatLevel before the separator are unexplained too. RP-2: subjects and issuers
    are cut to TEXT_LIMIT characters.

Microsoft's dbx list (D-078, E-155): every PCR 2 and PCR 4 extension whose SHA-256 digest is the Authenticode hash of a
program that Microsoft revoked for 64-bit x86 PCs (DBX_REVOKED, built from tgos.status.dbxlist: X64 and X64_OPTIONAL)
is recorded in MeasuredBoot.dbx_revoked, whatever its logged type, and tgos_boot_path() makes each one a problem (K-1
fails; MB-2 too on a GRUB boot). The PC's own dbx is not read for this: a stale or empty dbx lets a revoked program run.
The appraiser's copy of the list decides (a verifier's, not the attester's), and an empty copy fails closed.
Independent review (RX-4): K-1 names each revoked digest once, with its first event and how many events carry it, at most
DBX_NAMED of them, and counts the rest; the logged device path is cut to TEXT_LIMIT characters. One problem stays for any
number of hits, so the verdict still fails.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import itertools
import json
import re
import unicodedata
from dataclasses import dataclass, field, replace
from pathlib import Path, PureWindowsPath

from ..eventlog import tcg, uefi
from ..evidence import SURROGATE, strict_json_loads
from ..status import dbxlist, sbcerts
from ..tpm.ekcert import load_certificate
from . import cmdline as kcmd
from . import virtual
from .bootfiles import ListUnreadable, is_there, pinned_or, refusal_keys, withdrawal_keys
from .refusal import Refusal, parse_refusal


@dataclass
class Authority:
    variable: str          # db | MokListRT | MokList | Shim | SbatLevel ...
    subject: str = ""
    issuer: str = ""
    spki_sha256: str = ""
    cert_sha256: str = ""
    raw_data: bytes = b""
    kind: str = ""         # x509 | hash | unparsed | sbat
    index: int = 0         # event index: PCR 7 order is TPM-bound (K-1 orders the firmware's 'db' authority by it)

    @property
    def is_certificate(self) -> bool:
        return bool(self.spki_sha256)


@dataclass
class BootApp:
    pcr: int
    path: str              # device path from the event data: display only, NOT covered by the digest
    sha256: str            # TPM-bound: the image's Authenticode SHA-256
    index: int = 0
    type_name: str = ""    # logged event type: display only, NOT covered by the digest


# Microsoft's revocations in dbx for 64-bit x86 PCs (D-078): Authenticode SHA-256 -> (its table in tgos.status.dbxlist,
# the date Microsoft added it). Both tables count: X64, what Microsoft's signed dbx updates carry, and X64_OPTIONAL
# (Windows boot managers signed under PCA 2011 and three GRUB files), which they leave out; TGOS's boot path needs none
# of them. Read at each appraisal, so the appraiser's own copy decides: a verifier judges with the list of its version.
DBX_REVOKED: dict[str, tuple[str, str]] = {
    **{h.lower(): ("X64", d) for d, hashes in dbxlist.X64.items() for h in hashes},
    **{h.lower(): ("X64_OPTIONAL", d) for d, hashes in dbxlist.X64_OPTIONAL.items() for h in hashes},
}
# Firmware extends PCR 4 with each boot application's Authenticode SHA-256 and PCR 2 with each driver's that it loads
# from an option ROM or a Driver#### entry (TCG PC Client PFP); shim extends PCR 4 with each image it verifies.
DBX_PCRS = (2, 4)
# D-107: the firmware-log PCRs whose events the policy reads - facts from PCR 4, 7, 8, 9 and 14, the dbx check from
# PCR 2 and 4 (D-078). From PCR 0, 1, 3, 5 and 6 it reads only three facts, all of which fail MB-2 or K-1: an error
# separator, a second separator, an event that contradicts its digest (separator_errors, anomalies, unbound_events).
# A log that replays these PCRs, but not all of PCR 0-9 and 14, still fails MB-1; if IMA's boot_aggregate equals the
# TPM's own PCR 0-9 the other checks are judged, and MB-2 and K-1 can at best be unknown (policy/checks.py,
# gap_excused, GAP_UNPROVABLE; independent review RG-1).
POLICY_PCRS = (2, 4, 7, 8, 9, 14)
# Distinct revoked digests that K-1's detail and evidence name, each once (independent review RX-4: one text per event made
# 20,000 appended events 33 MB of checks); the rest are counted. The verdict does not depend on it.
DBX_NAMED = 8


@dataclass
class RevokedImage:
    """A PCR 2 or PCR 4 extension whose SHA-256 digest is on Microsoft's dbx list (D-078)."""
    pcr: int
    index: int
    sha256: str            # TPM-bound: the digest that was extended
    table: str             # X64 | X64_OPTIONAL
    added: str             # the date Microsoft added it
    path: str = ""         # display only, NOT covered by the digest
    type_name: str = ""    # display only, NOT covered by the digest


# Fixed PCR 4 measurements that are not applications (TCG PC Client PFP): EV_EFI_ACTION / EV_ACTION strings and the
# EV_SEPARATOR value. Classified by DIGEST, so relabeling an application as one of these types cannot hide it: an
# application's Authenticode digest is never the hash of one of these strings.
#   PFP 1.06 r52 Table 30 (EV_EFI_ACTION, PCR 4): "Calling EFI Application from Boot Option", "Returning from EFI
#   Application from Boot Option", "Booting to <Boot####> Option" (new in 1.06; see _BOOTING_TO); Table 29 (EV_ACTION,
#   PCR 4): "Calling Ready to Boot", "Returned Ready to Boot", "Return via INT 18h"; older PFP/BIOS: "Calling INT 19h",
#   "Returned INT 19h"; Table 9: EV_OMIT_BOOT_DEVICE_EVENTS, event field "BOOT ATTEMPTS OMITTED", measured once instead of
#   the per-attempt "Calling ..." when firmware does not record boot attempts (3.3.4.5: every UEFI application is still
#   measured into PCR 4).
_PCR4_ACTIONS = (b"Calling EFI Application from Boot Option", b"Returning from EFI Application from Boot Option",
                 b"Calling INT 19h", b"Returned INT 19h", b"Return via INT 18h", b"Calling Ready to Boot",
                 b"Returned Ready to Boot", b"BOOT ATTEMPTS OMITTED")
_BOOTING_TO = re.compile(rb"Booting to Boot[0-9A-Fa-f]{4} Option")
_SEPARATOR_DIGEST = hashlib.sha256(b"\x00\x00\x00\x00").digest()
_PCR4_BENIGN = {hashlib.sha256(s + nul).digest() for s in _PCR4_ACTIONS for nul in (b"", b"\x00")} | {_SEPARATOR_DIGEST}
# The boot manager measures these around boot attempts (TCG PC Client PFP; EDK2 Tcg2Dxe OnReadyToBoot logs "Returning
# ..." then "Calling ..." again for every attempt after the first). After the first application they mean that an
# application returned to the firmware and another boot attempt followed (or that PCR 4 was extended after boot):
# _pcr4_applications() and tgos_boot_path() tell which from their TPM-bound position relative to shim and the kernel.
_PCR4_BOOT_ATTEMPT = {hashlib.sha256(s + nul).digest(): s.decode() for s in _PCR4_ACTIONS for nul in (b"", b"\x00")}
_SPDM_TYPES = (tcg.EV_EFI_SPDM_DEVICE_POLICY, tcg.EV_EFI_SPDM_DEVICE_AUTHORITY)
# Event types each policy PCR's writer logs (firmware PCR 7 incl. PFP 1.06 SPDM device authentication, GRUB PCR 8/9,
# Linux EFI stub PCR 9, shim PCR 7/14).
_ALLOWED_TYPES = {
    7: {tcg.EV_EFI_VARIABLE_DRIVER_CONFIG, tcg.EV_EFI_VARIABLE_AUTHORITY, tcg.EV_SEPARATOR, tcg.EV_EFI_ACTION,
        *_SPDM_TYPES},
    8: {tcg.EV_IPL, tcg.EV_SEPARATOR},
    9: {tcg.EV_IPL, tcg.EV_EVENT_TAG, tcg.EV_SEPARATOR},
    14: {tcg.EV_IPL, tcg.EV_SEPARATOR},
}
_PCR7_ACTIONS = {"DMA Protection Disabled": "note", "UEFI Debug Mode": "anomaly"}
# The variables firmware measures into PCR 7 as Secure Boot configuration (EV_EFI_VARIABLE_DRIVER_CONFIG): EDK2
# (Tcg2Dxe MeasureAllSecureVariables; Variable RuntimeDxe Measurement.c mVariableType, whose 'devdb' is an SPDM device
# policy) and U-Boot (efi_tcg2.c secure_variables; its DeployedMode and AuditMode go to PCR 1), read 2026-12-15; the
# TCG PFP from memory. Every recorded log has exactly the first five. Audit review RP-1: any other name may be a
# relabeled authority (shim logs 'MokListRT', 'Shim', 'vendor_db', 'SbatLevel', 'MokSBState' and 'db'), so it is
# unexplained, wherever the separator is. Firmware that measures a vendor variable here fails closed (none is known).
PCR7_CONFIGURATION = frozenset({"SecureBoot", "PK", "KEK", "db", "dbx", "dbt", "dbr"})
# Audit review RP-2: a certificate's subject or issuer can be as long as the certificate, and SB-2, SB-3, K-1 and the
# signed result name it. Longer texts are cut to this many characters, and say how long they were.
TEXT_LIMIT = 256
# KI-112: per-event lists in MB-2's and K-1's detail and evidence name at most LISTED_NAMED kinds of text, each cut to
# ITEM_LIMIT characters (named()); 20,000 appended firmware actions made 19 MB of checks before. The verdict reads the
# whole lists.
LISTED_NAMED = 20
ITEM_LIMIT = 1024
_EVENT_NUMBER = re.compile(r"#\d+")
MOK_MEASUREMENTS = ("MokList", "MokListX", "MokListTrusted")     # shim's PCR 14 order (mok.c mok_state_variable_data)
# Round 4b (M1). shim 15.6+ (every listed 15.8/16.1 build) logs its MokPolicy variable into PCR 14 directly after
# MokListTrusted when the variable exists (mok.c: MOK_MIRROR_DELETE_FIRST | MOK_VARIABLE_LOG, .pcr = 14; tpm_log_event:
# EV_IPL, digest = SHA-256 of the variable's data, event data "MokPolicy"). It is a one-byte bit mask (shim reads
# data[0] only from a one-byte variable); include/mok.h defines one bit, MOK_POLICY_REQUIRE_NX (pe.c then refuses to load
# an image with a writable and executable section). Accepted values, by the digest shim logs for them: 0x00 and 0x01.
MOK_POLICY = "MokPolicy"
MOK_POLICY_REQUIRE_NX = 0x01
_MOK_POLICY_BY_DIGEST = {hashlib.sha256(bytes([v])).digest(): v for v in range(256) if not v & ~MOK_POLICY_REQUIRE_NX}
GRUB_KERNEL_LOADS = {"linux", "linuxefi", "linux16"}

# Audit B4-1 and review RA4-1 (fourth audit, 2026-12-16; D-124), read in Fedora 45's GRUB (rhboot fedora-45): words of a
# measured GRUB command that open a way to read files, or to run commands, without a PCR 8 measurement.
# - 'gfxterm': the only terminal with a full-screen menu (term/gfxterm.c sets .fullscreen); with it and the variable
#   'theme', normal/menu.c menu_init() calls gfxmenu, which opens the theme file (gfxmenu/theme_loader.c) on every draw.
# - 'normal_exit': the one command that ends normal mode (normal/main.c); kern/main.c then runs rescue mode, whose parser
#   (kern/rescue_parser.c) runs commands without grub_verify_string(): there 'terminal_output gfxterm', 'load_env -f F'
#   (F measured into PCR 9) and 'boot' leave nothing in PCR 8.
UNMEASURED_PATH_WORDS = frozenset({"gfxterm", "normal_exit"})
GRUB_INITRD_LOADS = {"initrd", "initrdefi", "initrd16"}
GRUB_FOREIGN_BOOTS = {"chainloader", "exit", "multiboot", "multiboot2", "appleloader", "kfreebsd", "knetbsd",
                      "kopenbsd", "legacy_kernel", "xnu_kernel", "xnu_kernel64"}
# Linux EFI stub tagged events (drivers/firmware/efi/libstub/efi-stub-helper.c, PCR 9)
# E-235, D-117 (PKfail): a platform key that is a known test key. The rule is fwupd's Uefi.Pk test
# (plugins/uefi-boot/fu-uefi-boot-pk-device.c at fwupd c2466cbc): "DO NOT TRUST" or "DO NOT SHIP" in the subject or the
# issuer of a PK certificate, or AMI's test key by the SHA-1 of the entry's data after its owner GUID (what fwupd hashes).
# TGOS matches the words in any case of their ASCII letters (fwupd: as written), and in the raw bytes of an entry the
# library cannot read as a certificate (a UTF-16 name there is missed). SB-1
# shows a finding as a WARN; the verdict does not change (D-117).
PK_TEST_KEY_SHA1 = {"a773113bafaf5129aa83fd0912e95da4fa555f91": "AMI's test platform key (fwupd's list)"}
PK_TEST_KEY_WORDS = ("DO NOT TRUST", "DO NOT SHIP")
PK_MAX_ENTRIES = 16        # a PK holds one entry (UEFI 2.10, 32.3.1); more is read as "not checked", never as a finding
PK_TEXT_LIMIT = 160


# E-472 (KI-260): bootupd 0.3.2 refuses to update the boot loader while Secure Boot is on and db lacks Microsoft UEFI CA 2023.
# SB-5 says so where its advice is to update the boot loader. A certificate counts by its exact DER bytes, as sbcerts counts it
# (D-080: bytes after the DER certificate in an entry, which some firmware adds, are left out). bootupd compares the list's
# entries with the certificate (src/secureboot.rs); whether its parser leaves such bytes out too was not checked (review RB472-8).
UEFI_CA_2023_SHA256 = sbcerts.BY_ID["uefi-2023"].cert_sha256
DB_MAX_ENTRIES = uefi.MAX_SIGNATURE_ENTRIES
DB_TEXT_LIMIT = 160


def db_holds_uefi_ca_2023(data: bytes) -> tuple[bool | None, str]:
    """(whether db's contents, the digest-bound data of its PCR 7 configuration event, hold Microsoft UEFI CA 2023, why they
    could not be read). (None, reason) when they could not be read; an empty db holds nothing (False)."""
    if not data:
        return False, ""
    try:
        lists = uefi.parse_signature_lists(data, DB_MAX_ENTRIES)
    except uefi.SignatureListTooLong:
        return None, f"it holds more than the {DB_MAX_ENTRIES} entries TGOS reads in a signature database"
    except uefi.UEFIParseError as e:
        return None, cut(f"it is not a valid signature list ({e})", DB_TEXT_LIMIT)
    return any(sbcerts.microsoft_cert(sl, entry) is sbcerts.BY_ID["uefi-2023"] for sl in lists for entry in sl.entries), ""


def pk_test_key(data: bytes) -> tuple[str, str]:
    """Read the PK's contents, the digest-bound data of its PCR 7 configuration event. Returns (finding, not_read):
    `finding` says which entry is a known test key and why; `not_read` says why the contents could not be read, so no
    test was made. Both empty: read, and no entry is a known test key."""
    try:
        lists = uefi.parse_signature_lists(data, PK_MAX_ENTRIES)
    except uefi.SignatureListTooLong:
        return "", f"it holds more than the {PK_MAX_ENTRIES} entries TGOS reads in a platform key"
    except uefi.UEFIParseError as e:
        return "", cut(f"it is not a valid signature list ({e})", PK_TEXT_LIMIT)
    n = 0
    for sl in lists:
        for entry in sl.entries:
            n += 1
            sha1 = hashlib.sha1(entry.data).hexdigest()
            if sha1 in PK_TEST_KEY_SHA1:
                return f"entry {n} is {PK_TEST_KEY_SHA1[sha1]} (SHA-1 {sha1})", ""
            if sl.type != "x509":
                continue
            try:
                cert = load_certificate(entry.data)
                names = (("subject", cert.subject.rfc4514_string()), ("issuer", cert.issuer.rfc4514_string()))
            except Exception:  # noqa: BLE001 - not readable as a certificate: its bytes are searched, and not shown
                names = (("bytes", entry.data.decode("latin-1")),)
            for where, text in names:
                # ASCII letters only are upper-cased: Unicode case rules would turn other letters into these words
                upper = "".join(ch.upper() if ch.isascii() else "?" for ch in text)
                for word in PK_TEST_KEY_WORDS:
                    if word not in upper:
                        continue
                    if where == "bytes":
                        return f"entry {n} is not a readable certificate and its bytes contain '{word}'", ""
                    # The name is the PK maker's text: control characters (terminal escapes, line breaks) are not shown
                    shown = "".join(ch if ch.isprintable() else "?" for ch in text)
                    return cut(f"entry {n}'s {where} contains '{word}': {shown}", PK_TEXT_LIMIT), ""
    return "", ""


STUB_TAGS = {tcg.LINUX_LOAD_OPTIONS_EVENT_TAG: "Linux EFI stub 'LOADED_IMAGE::LoadOptions'",
             tcg.LINUX_INITRD_EVENT_TAG: "Linux EFI stub 'Linux initrd'"}


@dataclass
class MeasuredBoot:
    secure_boot: bool | None = None
    secure_boot_raw: bytes | None = None
    pk_present: bool = False
    pk_test_key: str = ""                     # E-235: why the PK is a known test key (PKfail); "" when it is not one
    pk_unread: str = ""                       # E-235: why the PK's contents could not be read for that test
    kek_present: bool = False
    db_present: bool = False
    db_uefi_ca_2023: bool | None = None       # E-472: db holds Microsoft UEFI CA 2023, by its exact bytes (D-080); None: not read
    db_unread: str = ""                       # E-472: why db's contents were not read for that
    dbx_present: bool = False
    authorities: list[Authority] = field(default_factory=list)
    sbat_level: str = ""
    boot_apps: list[BootApp] = field(default_factory=list)   # PCR 4 applications in TPM-bound order (label-independent)
    bootloader: str = "unknown"               # grub | uki | unknown
    kernel_cmdline: kcmd.KernelCmdline | None = None
    kernel_cmdline_events: int = 0            # PCR 8 bodies that are (or look like) a kernel command line
    kernel_loads: int = 0                     # GRUB 'linux' commands measured in PCR 8
    kernel_image: str = ""                    # image argument of the paired GRUB 'linux' command (digest-bound)
    initrd_images: list[str] = field(default_factory=list)   # arguments of the GRUB 'initrd' command after it, verbatim
                                                             # (digest-bound; KI-147: none is dropped or unwrapped)
    # KI-147: the GRUB commands measured in PCR 8 after the paired kernel command line, in order (None for a measurement
    # whose string is unknown). K-10 requires exactly one, the 'initrd' command (bootfiles.initrd_command_problem).
    after_kernel_commands: list[str | None] = field(default_factory=list)
    # Audit B4-1 and review RA4-1 (2026-12-16, fourth audit; D-124): GRUB commands in PCR 8, anywhere, with a word of
    # UNMEASURED_PATH_WORDS ('#<index> <command>'): a way for GRUB to read files, or run commands, that PCR 8 does not
    # show, so K-10 cannot tell which command read the files after the kernel (bootfiles.unmeasured_path_problem).
    unmeasured_paths: list[str] = field(default_factory=list)
    grub_files: list[tuple[str, str]] = field(default_factory=list)   # (path, sha256) measured into PCR 9
    pcr9_foreign: list[str] = field(default_factory=list)    # PCR 9 events GRUB never logs (EFI-stub tags); labels only
    # D-106 (K-10): (event index, SHA-256 hex) of every PCR 9 extension in log order, whatever its logged type: what
    # replay binds. Empty when PCR 9 is not among the bound PCRs.
    pcr9_digests: list[tuple[int, str]] = field(default_factory=list)
    bound_pcrs: frozenset[int] | None = None  # interpret()'s `bound_pcrs` (None: no binding was asked for)
    uki_sections: list[str] = field(default_factory=list)
    mok_event_digests: dict[str, str] = field(default_factory=dict)  # MokList/MokListX/MokListTrusted -> sha256
    separator_errors: list[int] = field(default_factory=list)
    unbound_events: list[str] = field(default_factory=list)
    anomalies: list[str] = field(default_factory=list)   # structural evidence of post-boot PCR extension/tampering
    # PCR 7 events the policy could not evaluate (SB-2 fails): unbound, undecodable, of a type PCR 7's writers never log,
    # an unknown action, and (audit 2026-12-15, SB-1) every event read under its logged type and then skipped - a
    # separator that is not the first or not zero, a configuration or SPDM policy event after the separator or
    # repeated - and (review RP-1) a configuration event for a variable firmware does not measure, a missing PCR 7
    # separator, and shim's SbatLevel before the separator.
    pcr7_unexplained: list[str] = field(default_factory=list)
    firmware_version: str = ""
    virtual_firmware: str = ""                # D-355: what in the log says that the firmware is made for virtual machines
    notes: list[str] = field(default_factory=list)
    # Round 4. PCR 4 boot-attempt markers (by digest) after the first application: (event index, marker text).
    pcr4_boot_attempts: list[tuple[int, str]] = field(default_factory=list)
    # PCR 4 events TPM-bound to precede the first allowlisted shim (FF3-6): descriptions, and that shim's event index.
    pcr4_preshim: list[str] = field(default_factory=list)
    preshim_shim_index: int | None = None
    # PCR 7 SPDM device authentication (TCG PFP 1.06), digest-bound and kept apart from `authorities`: they verified a
    # device, not the boot chain. Epic has not said whether it accepts them (SB-2: WARN, see device_authority_warning()).
    device_authorities: list[Authority] = field(default_factory=list)    # EV_EFI_SPDM_DEVICE_AUTHORITY ('devdb')
    spdm_device_policy: list[str] = field(default_factory=list)          # EV_EFI_SPDM_DEVICE_POLICY ('devdb'), described
    # Round 4b (M1): the MokPolicy value shim logged into PCR 14 after MokListTrusted, recovered from the digest (None:
    # not logged). Informational only: PCR 14 is outside the IMA seal and its labels are not digest-bound, so a value
    # here never makes a check pass.
    mok_policy: int | None = None
    # D-078: PCR 2 and PCR 4 extensions whose digest is on Microsoft's dbx list (DBX_REVOKED), in log order.
    dbx_revoked: list[RevokedImage] = field(default_factory=list)


def cut(text: str, limit: int = TEXT_LIMIT) -> str:
    """`text`, or its first `limit` characters and its length (audit review RP-2). Display text only: no decision reads
    a subject or an issuer; keys are matched by the SHA-256 of their public key."""
    return text if len(text) <= limit else f"{text[:limit]}… [{len(text)} characters]"


def logged(entry) -> str:
    """How a text names an application of the log. The PC itself wrote the path, so it has no quote of its own: boot_problem_remediation() leaves it out."""
    return "logged as '" + cut(entry.path or entry.type_name).replace("'", "\u2019") + "'"


def named(items, what: str, limit: int = LISTED_NAMED) -> list[str]:
    """A list of per-event texts as a check's detail or evidence shows it (KI-112): texts that differ only in their event
    numbers (`#123`) are one kind, named once by its first text with the number of the others; at most `limit` kinds are
    named, each cut to ITEM_LIMIT characters, and one more item counts the events of the rest. Display only: every
    decision reads the whole list, so any number of events still fails."""
    kinds: dict[str, list] = {}
    for text in items:
        kinds.setdefault(_EVENT_NUMBER.sub("#", text), [text, 0])[1] += 1
    groups = list(kinds.values())
    out = [cut(text, ITEM_LIMIT) + (f" (and {n - 1:,} more like it)" if n > 1 else "") for text, n in groups[:limit]]
    rest = sum(n for _, n in groups[limit:])
    if rest:
        out.append(f"and {rest:,} more {what} of {len(groups) - limit:,} other kind(s)")
    return out


def _cert_authority(name: str, data: bytes) -> Authority:
    """Authority payloads come in two shapes, and the variable's name decides which, never the bytes. shim measures its
    built-in vendor or build certificate as a bare DER certificate under the name "Shim" (shim 16.1 verify.c,
    tpm_measure_variable(L"Shim", ..., vendor_cert)). Everything else is an EFI_SIGNATURE_DATA, a 16-byte owner GUID and
    then the certificate or hash that verified the image: firmware for 'db' (TCG PFP), shim for 'db', 'vendor_db' and
    'MokListRT' (check_db_cert_in_ram/check_db_hash_in_ram measure the whole EFI_SIGNATURE_DATA), firmware for the SPDM
    'devdb'. Whoever enrolls an entry chooses its owner GUID, so the whole EFI_SIGNATURE_DATA is never read as a
    certificate: with the right 16 bytes it parses as a certificate that shows a well-known key, while the firmware or
    shim used the certificate after them (status tester F1, 2026-12-15).

    The library refuses some certificates at once and others only when their key or a name is read (an unknown key
    algorithm, a name that is not valid text). Either way the authority stays "unparsed", and SB-2, SB-3 and K-1 fail."""
    return _certificate_authority(name, data, data if name == "Shim" else data[16:])


def _certificate_authority(name: str, raw: bytes, der: bytes) -> Authority:
    """An Authority for the certificate `der`; `raw` is what the event or the list held. A `raw` that is not a certificate
    is "unparsed", or "hash" if it has the size of an EFI_SIGNATURE_DATA with a SHA-256 image hash (db hash entry)."""
    from cryptography.hazmat.primitives import serialization

    a = Authority(variable=name, raw_data=raw, kind="unparsed")
    try:
        if not der:
            raise ValueError("no certificate")
        cert = load_certificate(der)
        spki = cert.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        subject, issuer = cert.subject.rfc4514_string(), cert.issuer.rfc4514_string()
    except Exception:  # noqa: BLE001 - not a certificate: SB-2, SB-3 and K-1 fail
        if len(raw) == 16 + 32:
            a.kind, a.subject = "hash", f"image hash {raw[16:].hex()[:16]}…"
        return a
    a.subject, a.issuer = cut(subject), cut(issuer)
    a.spki_sha256 = hashlib.sha256(spki).hexdigest()
    a.cert_sha256 = hashlib.sha256(der).hexdigest()
    a.kind = "x509"
    return a


def interpret(log: tcg.EventLog, bound_pcrs: set[int] | None = None, shims=None) -> MeasuredBoot:
    """`bound_pcrs`: PCRs whose replay was proven equal to the TPM. Events in other PCRs are attester-supplied and are
    not interpreted (e.g. PCR 11 UKI events are only usable once systemd's PCR 11 log is replayed and bound).
    `shims`: the shim allowlist (WellKnownKeys.shims) that locates the first-stage loader in PCR 4; default: the installed
    data/reference/shim-allowlist.json. It only decides how PCR 4 events BEFORE that shim are worded and where they are
    reported (FF3-6), and whether the build that ran logs MokPolicy into PCR 14 (M1: a property of the binary its digest
    names); K-1 and tgos_boot_path() judge the first stage with the caller's own allowlist."""
    mb = MeasuredBoot()
    mb.bound_pcrs = None if bound_pcrs is None else frozenset(bound_pcrs)
    mismatched = tcg.check_all(log)
    mb.unbound_events = [f"#{e.index} PCR{e.pcr} {e.type_name}" for e in mismatched]
    bad = {e.index for e in mismatched}
    # A PCR 7 event whose data contradicts its digest is skipped below; it may be a relabeled/re-worded authority.
    mb.pcr7_unexplained = [f"#{e.index} data contradicts digest" for e in mismatched if e.pcr == 7]
    separators: dict[int, int] = {}
    seen_config: set[str] = set()
    seen_spdm_policy: set[str] = set()
    for ev in log.events:
        # D-106: PCR 9's digest sequence as replay extends it (every type but EV_NO_ACTION), before any label is read
        if ev.pcr == 9 and ev.type != tcg.EV_NO_ACTION and (bound_pcrs is None or 9 in bound_pcrs):
            d = ev.digests.get("sha256")
            mb.pcr9_digests.append((ev.index, d.hex() if isinstance(d, (bytes, bytearray)) else ""))
        if ev.index in bad:
            continue
        if ev.type == tcg.EV_SEPARATOR:
            odd = []
            if ev.data not in (b"\x00\x00\x00\x00", b""):
                mb.separator_errors.append(ev.pcr)
                odd.append("data other than zero")
            separators[ev.pcr] = separators.get(ev.pcr, 0) + 1
            if ev.pcr <= 7 and separators[ev.pcr] > 1:
                mb.anomalies.append(f"#{ev.index}: second EV_SEPARATOR in PCR {ev.pcr}")
                odd.append("not the first")
            if ev.pcr == 7 and odd:     # audit SB-1: the type is not digest-bound, the event may be a relabeled authority
                mb.pcr7_unexplained.append(f"#{ev.index} EV_SEPARATOR ({', '.join(odd)})")
        if ev.type == tcg.EV_S_CRTM_VERSION and isinstance(ev.decoded, str):
            mb.firmware_version = ev.decoded
        if ev.pcr == 7 and ev.type == tcg.EV_EFI_VARIABLE_DRIVER_CONFIG and isinstance(ev.decoded, uefi.VariableData):
            v = ev.decoded
            # Audit SB-1: an event skipped here is not read as an authority either; its type is not digest-bound, so it
            # may be one (shim's MOK authority relabeled after the separator, a firmware 'db' authority before it).
            if separators.get(7):
                mb.anomalies.append(f"#{ev.index}: PCR 7 configuration event '{v.name}' after the PCR 7 separator (post-boot injection?)")
                mb.pcr7_unexplained.append(f"#{ev.index} configuration event '{v.name}' after the separator")
                continue
            if v.name in seen_config:
                mb.anomalies.append(f"#{ev.index}: duplicate PCR 7 configuration event '{v.name}' (first one is authoritative)")
                mb.pcr7_unexplained.append(f"#{ev.index} second configuration event '{v.name}'")
                continue
            seen_config.add(v.name)
            if v.name not in PCR7_CONFIGURATION:
                # Audit review RP-1: with the separator late or absent, shim's kernel authority relabeled as
                # configuration was the first configuration event named 'MokListRT', read here and skipped.
                mb.anomalies.append(f"#{ev.index}: PCR 7 configuration event '{v.name}', a variable that firmware does "
                                    "not measure as Secure Boot configuration (relabeled event?)")
                mb.pcr7_unexplained.append(f"#{ev.index} configuration event '{v.name}', which firmware does not "
                                           "measure")
                continue
            if v.name == "SecureBoot":
                mb.secure_boot_raw = v.data
                mb.secure_boot = v.data == b"\x01"
            elif v.name == "PK":
                mb.pk_present = len(v.data) > 0
                if mb.pk_present:
                    mb.pk_test_key, mb.pk_unread = pk_test_key(v.data)
            elif v.name == "KEK":
                mb.kek_present = len(v.data) > 0
            elif v.name == "db":
                # Its certificates do not count as authorities: only one that verified something counts, and that one is an
                # authority (below). Whether it holds Microsoft UEFI CA 2023 is read for SB-5 alone (KI-260, E-472).
                mb.db_present = len(v.data) > 0
                mb.db_uefi_ca_2023, mb.db_unread = db_holds_uefi_ca_2023(v.data)
            elif v.name == "dbx":
                mb.dbx_present = len(v.data) > 0
        if ev.pcr == 7 and ev.type == tcg.EV_EFI_VARIABLE_AUTHORITY and isinstance(ev.decoded, uefi.VariableData):
            v = ev.decoded
            if v.name == "SbatLevel":
                if mb.sbat_level:
                    mb.anomalies.append(f"#{ev.index}: duplicate SbatLevel authority event")
                    continue
                if not separators.get(7):
                    # Audit review RP-1: firmware measures the PCR 7 separator before any boot application runs, so it
                    # precedes shim's first PCR 7 measurement. Without it there, configuration and authority events
                    # cannot be told apart (an option ROM's 'db' authority may still come before the separator).
                    mb.anomalies.append(f"#{ev.index}: shim's SbatLevel before the PCR 7 separator (relabeled or late "
                                        "separator?)")
                    mb.pcr7_unexplained.append(f"#{ev.index} shim's SbatLevel before the PCR 7 separator")
                mb.sbat_level = v.data.decode(errors="replace").strip()
                mb.authorities.append(Authority(variable="SbatLevel", raw_data=v.data, kind="sbat", index=ev.index))
            else:
                a = _cert_authority(v.name, v.data)
                a.index = ev.index
                mb.authorities.append(a)
        if ev.pcr == 7 and ev.type in _SPDM_TYPES and isinstance(ev.decoded, uefi.VariableData):
            _spdm_event(ev, mb, bool(separators.get(7)), seen_spdm_policy)
        if (ev.pcr == 7 and ev.type in (tcg.EV_EFI_VARIABLE_DRIVER_CONFIG, tcg.EV_EFI_VARIABLE_AUTHORITY, *_SPDM_TYPES)
                and not isinstance(ev.decoded, uefi.VariableData)):
            mb.anomalies.append(f"#{ev.index}: undecodable PCR 7 {ev.type_name} event - its variable cannot be evaluated")
            mb.pcr7_unexplained.append(f"#{ev.index} undecodable {ev.type_name}")
        if ev.pcr == 7 and ev.type == tcg.EV_EFI_ACTION:
            action = _PCR7_ACTIONS.get(ev.text())
            if action == "note":
                mb.notes.append(f"#{ev.index}: firmware reports '{ev.text()}' (PCR 7)")
            elif action == "anomaly":
                mb.anomalies.append(f"#{ev.index}: firmware measured '{ev.text()}' into PCR 7 - Secure Boot guarantees do "
                                    "not hold in firmware debug mode")
                mb.pcr7_unexplained.append(f"#{ev.index} '{ev.text()}'")
            else:
                mb.anomalies.append(f"#{ev.index}: unknown EV_EFI_ACTION {ev.text()[:48]!r} in PCR 7 (relabeled event?)")
                mb.pcr7_unexplained.append(f"#{ev.index} unknown EV_EFI_ACTION")
        if ev.pcr == 9 and ev.type == tcg.EV_IPL:
            mb.grub_files.append((ev.text(), ev.digests.get("sha256", b"").hex()))
        elif ev.pcr == 9 and ev.type not in (tcg.EV_SEPARATOR, tcg.EV_NO_ACTION):
            mb.pcr9_foreign.append(_pcr9_label(ev))
        if ev.pcr == 11 and ev.type == tcg.EV_IPL:
            if bound_pcrs is not None and 11 not in bound_pcrs:
                if "PCR 11 events ignored: not bound to the TPM" not in mb.notes:
                    mb.notes.append("PCR 11 events ignored: not bound to the TPM")
                continue
            mb.uki_sections.append(ev.text())
            mb.bootloader = "uki" if mb.bootloader == "unknown" else mb.bootloader
    if not separators.get(7) and any(e.pcr == 7 and e.type != tcg.EV_NO_ACTION for e in log.events):
        # Audit review RP-1: without a PCR 7 separator nothing marks the end of the configuration.
        mb.anomalies.append("PCR 7 has no EV_SEPARATOR: the end of the Secure Boot configuration is not marked "
                            "(relabeled event?)")
        mb.pcr7_unexplained.append("no PCR 7 separator")
    mb.virtual_firmware = virtual.firmware(log)
    _check_event_types(log, mb)
    _dbx_revoked(log, mb)
    shims = shims if shims is not None else default_shim_allowlist()
    _pcr4_applications(log, mb, shims)
    _pcr8_grammar(log, mb)     # a paired GRUB kernel load sets bootloader=grub (with bound UKI sections: anomaly)
    _pcr14_positions(log, mb, shims)   # needs the PCR 4 applications (which shim build ran) and the PCR 7 authorities
    _preshim_markers(mb)       # needs the boot loader: off the GRUB path, pre-shim boot attempts stay MB-2 anomalies
    return mb


def _check_event_types(log: tcg.EventLog, mb: MeasuredBoot) -> None:
    for ev in log.events:
        allowed = _ALLOWED_TYPES.get(ev.pcr)
        if allowed is not None and ev.type != tcg.EV_NO_ACTION and ev.type not in allowed:
            mb.anomalies.append(f"#{ev.index}: event type {ev.type_name} in PCR {ev.pcr}, which its boot component never "
                                "logs (relabeled event?)")
            if ev.pcr == 7:   # e.g. an authority relabeled to hide it: SB-2 cannot claim it saw every authority
                mb.pcr7_unexplained.append(f"#{ev.index} {ev.type_name}")


def _dbx_revoked(log: tcg.EventLog, mb: MeasuredBoot) -> None:
    """D-078: every PCR 2 and PCR 4 extension whose SHA-256 digest (the bank the quote binds) is on Microsoft's dbx list,
    whatever its logged type: types are not covered by the digest, and a digest equal to a revoked image's Authenticode
    hash is that image. EV_NO_ACTION records are never extended (replay skips them). Not limited to the bound PCRs: a
    revocation can only add a failure, and without a bound log MB-1 fails anyway."""
    table = DBX_REVOKED
    for ev in log.events:
        if ev.pcr not in DBX_PCRS or ev.type == tcg.EV_NO_ACTION:
            continue
        digest = ev.digests.get("sha256", b"").hex()
        hit = table.get(digest)
        if hit is None:
            continue
        path = ev.decoded.device_path if isinstance(ev.decoded, uefi.ImageLoadEvent) else ""
        mb.dbx_revoked.append(RevokedImage(ev.pcr, ev.index, digest, hit[0], hit[1], path, ev.type_name))


def _spdm_event(ev: tcg.Event, mb: MeasuredBoot, after_separator: bool, seen_policy: set[str]) -> None:
    """PCR 7 SPDM device policy / device authority (TCG PFP 1.06 r52 3.3.4.8 items 4-5; EDK2 Tcg2Dxe
    MeasureAllSecureVariables and SpdmSecurityLib SpdmAuthentication.c). tcg.check_event_data() bound the digest to the
    whole UEFI_VARIABLE_DATA before this runs, so the variable named here is TPM-bound. Firmware logs both events for
    its device signature database 'devdb' (EFI_DEVICE_SIGNATURE_DATABASE_GUID) only: anything else under these types is
    a relabeled event and stays unexplained (SB-2 and K-1 fail), e.g. a 'db' authority relabeled to hide it."""
    v = ev.decoded
    if v.vendor_guid != uefi.EFI_DEVICE_SIGNATURE_DATABASE_GUID or v.name != uefi.EFI_DEVICE_SECURITY_DATABASE:
        mb.anomalies.append(f"#{ev.index}: PCR 7 {ev.type_name} whose digest-bound data names the variable '{v.name}' "
                            f"({v.vendor_guid}), not the device signature database 'devdb' that firmware measures for "
                            "SPDM device authentication (relabeled event?)")
        mb.pcr7_unexplained.append(f"#{ev.index} {ev.type_name} for '{v.name}'")
        return
    if ev.type == tcg.EV_EFI_SPDM_DEVICE_POLICY:
        # Audit SB-1: a skipped policy event may be a relabeled 'devdb' device authority, which SB-2 must name.
        if after_separator:     # measured with the Secure Boot policy variables, before the PCR 7 separator
            mb.anomalies.append(f"#{ev.index}: PCR 7 SPDM device policy 'devdb' after the PCR 7 separator (post-boot "
                                "injection?)")
            mb.pcr7_unexplained.append(f"#{ev.index} SPDM device policy 'devdb' after the separator")
            return
        if v.key in seen_policy:
            mb.anomalies.append(f"#{ev.index}: duplicate PCR 7 SPDM device policy 'devdb' (the first one is authoritative)")
            mb.pcr7_unexplained.append(f"#{ev.index} second SPDM device policy 'devdb'")
            return
        seen_policy.add(v.key)
        try:      # the headers only (audit LOG-1): the entries are counted, never built
            n = uefi.count_signature_entries(v.data)
            what = f"{n} signature entr{'y' if n == 1 else 'ies'}" if v.data else "variable absent or empty"
        except uefi.SignatureListTooLong as exc:
            what = f"{len(v.data)} bytes, {exc}"
        except uefi.UEFIParseError as exc:
            what = f"{len(v.data)} bytes that are not EFI_SIGNATURE_LISTs ({exc})"
        mb.spdm_device_policy.append(f"#{ev.index}: devdb ({what})")
        mb.notes.append(f"#{ev.index}: firmware measured its SPDM device signature database 'devdb' ({what}) into PCR 7")
        return
    a = _cert_authority(uefi.EFI_DEVICE_SECURITY_DATABASE, v.data)
    a.index = ev.index
    mb.device_authorities.append(a)
    mb.notes.append(f"#{ev.index}: firmware verified an SPDM device against 'devdb' with "
                    f"{a.subject or (a.kind + ' authority')} (PCR 7; a device identity, not the boot chain)")


_SHIM_CACHE: dict[tuple, object] = {}


def default_shim_allowlist():
    """The installed data/reference/shim-allowlist.json (wellknown.ShimAllowlist), re-read when it changes. An unreadable
    or malformed file gives an empty allowlist: no shim is located and PCR 4 keeps its round-3 classification."""
    from .wellknown import DEFAULT_SHIM_ALLOWLIST, ShimAllowlist

    key = (str(DEFAULT_SHIM_ALLOWLIST), _mtime(DEFAULT_SHIM_ALLOWLIST))
    if key not in _SHIM_CACHE:
        try:
            _SHIM_CACHE[key] = ShimAllowlist.load(DEFAULT_SHIM_ALLOWLIST)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            _SHIM_CACHE[key] = ShimAllowlist([], source=f"{DEFAULT_SHIM_ALLOWLIST} (unreadable)")
    return _SHIM_CACHE[key]


def _pcr4_marker(ev: tcg.Event) -> str | None:
    """The fixed boot-manager string this PCR 4 measurement is - proven by its SHA-256 digest, never by its type or data
    alone - else None. "Booting to <Boot####> Option" (PFP 1.06 r52 Table 30) is matched on the event data and accepted
    only if the digest is that string's hash."""
    digest = ev.digests.get("sha256", b"")
    marker = _PCR4_BOOT_ATTEMPT.get(digest)
    if marker is not None:
        return marker
    text = ev.data.rstrip(b"\x00")
    if _BOOTING_TO.fullmatch(text) and digest in (hashlib.sha256(text).digest(), hashlib.sha256(text + b"\x00").digest()):
        return text.decode("ascii")
    return None


def _pcr4_applications(log: tcg.EventLog, mb: MeasuredBoot, shims) -> None:
    """Every PCR 4 extension except the separator and the fixed boot-manager markers (by digest), in TPM-bound order,
    whatever its logged type, is a boot application. A boot-attempt marker after the first application means an
    application returned to the boot manager and another boot option ran, or PCR 4 was extended after boot. Markers and
    applications BEFORE the first allowlisted shim ran before shim (root can only append): they are recorded in
    `pcr4_preshim` (FF3-6; tgos_boot_path() and K-1 reject them with their own wording), the others are anomalies."""
    for ev in log.events:
        if ev.pcr != 4 or ev.type == tcg.EV_NO_ACTION:
            continue
        digest = ev.digests.get("sha256", b"")
        if digest == _SEPARATOR_DIGEST:
            continue
        marker = _pcr4_marker(ev)
        if marker is not None:
            if mb.boot_apps:
                mb.pcr4_boot_attempts.append((ev.index, marker))
            elif marker == "BOOT ATTEMPTS OMITTED":
                mb.notes.append(f"#{ev.index}: the firmware does not record boot attempts (EV_OMIT_BOOT_DEVICE_EVENTS in "
                                "PCR 4); it still measures every boot application (PFP 1.06 r52 3.3.4.5)")
            continue
        path = ev.decoded.device_path if isinstance(ev.decoded, uefi.ImageLoadEvent) else ""
        mb.boot_apps.append(BootApp(4, path, digest.hex(), ev.index, ev.type_name))
    if not mb.boot_apps:
        return
    first = mb.boot_apps[0]
    match = getattr(shims, "match", None)
    shim = next((a for a in mb.boot_apps if callable(match) and match(a.sha256) is not None), None)
    preshim: list[tuple[int, str]] = []
    if shim is not None and shim is not first:
        mb.preshim_shim_index = shim.index
        preshim = [(a.index, f"#{a.index} application {logged(a)}")
                   for a in mb.boot_apps if a.index < shim.index]
    for idx, marker in mb.pcr4_boot_attempts:
        if shim is not None and idx < shim.index:
            preshim.append((idx, f"#{idx} firmware action '{marker}'"))
            continue
        where = (f"(shim, #{shim.index})" if shim is first else
                 f"(#{first.index})" + (f", after the first-stage loader (shim, #{shim.index})" if shim is not None else ""))
        mb.anomalies.append(f"#{idx}: firmware action '{marker}' in PCR 4 after the first boot application {where} - a "
                            "boot application returned to the firmware and another boot attempt followed, or PCR 4 was "
                            "extended after boot: the chain that started the kernel is ambiguous")
    mb.pcr4_preshim = [text for _, text in sorted(preshim)]


def _preshim_markers(mb: MeasuredBoot) -> None:
    """Off the GRUB path tgos_boot_path() does not feed MB-2, so boot-attempt markers before the shim stay an MB-2
    anomaly there (as in round 3), worded as what they are; on the GRUB path the boot path reports them (FF3-6)."""
    markers = [d for d in mb.pcr4_preshim if " firmware action " in f" {d}"]
    if markers and mb.bootloader != "grub":
        mb.anomalies.append(f"{'; '.join(markers[:3])}: PCR 4 boot-attempt markers before the allowlisted shim "
                            f"(#{mb.preshim_shim_index}) - {P_PRESHIM} (they ran before shim: PCR 4 order is TPM-bound)")


def _digest_proves(ev: tcg.Event, payload: bytes) -> bool:
    d = ev.digests.get("sha256")   # the bank the quote binds
    return d is not None and hashlib.sha256(payload).digest() == d


def _ipl_body(ev: tcg.Event) -> str | None:
    """The string whose hash IS the event's SHA-256 digest, without any GRUB label (labels are not hashed), or None."""
    text = ev.data.rstrip(b"\x00")
    for prefix in tcg.GRUB_PREFIXES:
        if text.startswith(prefix.encode()):
            body = text[len(prefix):]
            if _digest_proves(ev, body) or _digest_proves(ev, body + b"\x00"):
                return body.decode("utf-8", "replace")
            return None
    if _digest_proves(ev, text) or _digest_proves(ev, ev.data):
        return text.decode("utf-8", "replace")
    return None


def _grub_argv(s: str) -> list[str] | None:
    """Inverse of GRUB's grub_create_loader_cmdline(): split a measured kernel command line back into the 'linux'
    command's arguments (arguments containing a space are double-quoted; \\ ' " are backslash-escaped)."""
    out, i, n = [], 0, len(s)
    if not s:
        return None
    while True:
        cur = []
        quoted = s[i] == '"' if i < n else False
        if quoted:
            i += 1
        while i < n:
            c = s[i]
            if c == "\\" and i + 1 < n and s[i + 1] in "\\'\"":
                cur.append(s[i + 1])
                i += 2
                continue
            if (quoted and c == '"') or (not quoted and c == " "):
                break
            cur.append(c)
            i += 1
        if quoted:
            if i >= n:
                return None
            i += 1
        out.append("".join(cur))
        if i >= n:
            return out
        if s[i] != " ":
            return None
        i += 1


def _cmdline_like(body: str) -> bool:
    # GRUB command bodies start with a command name; a kernel command line starts with the image path.
    return body[:1] in ("/", "(") or body.startswith("BOOT_IMAGE=")


def _initrd_files(bodies: list[str | None]) -> list[str]:
    """Arguments of the last GRUB 'initrd' command among `bodies` (the PCR 8 commands after the kernel load; a later
    initrd command replaces an earlier one), verbatim. GRUB measures a command as its words joined by single spaces.

    KI-147 (audit 2026-12-16, B-1 to B-3): every argument is kept as written. GRUB's 'initrd' takes no options; it opens
    every argument as a file, and when one fails the command fails and the kernel starts without an initrd, after the
    earlier files were already measured. An argument that starts with '-' is therefore one more file, not an option. A
    'newc:NAME:PATH' component is not unwrapped: Fedora's x86_64 EFI loader (grub-core/loader/i386/efi/linux.c) opens the
    whole word as a file name, and upstream's (grub-core/loader/linux.c grub_initrd_init) puts PATH into an archive as
    one file named NAME, so the kernel does not unpack it as its initrd. K-10 (bootfiles.initrd_command_problem) refuses
    an argument that is not a file name, and any command but one 'initrd' after the kernel's command line."""
    args: list[str] = []
    for body in bodies:
        word, _, rest = (body or "").partition(" ")
        if word in GRUB_INITRD_LOADS:
            args = rest.split(" ") if rest else []
    return args


def _pcr9_label(ev: tcg.Event) -> str:
    """What a PCR 9 event that GRUB did not log claims to be (event type and tag are NOT covered by the digest)."""
    if ev.type == tcg.EV_EVENT_TAG and isinstance(ev.decoded, dict):
        tag = ev.decoded.get("tag", 0)
        return f"#{ev.index} {STUB_TAGS.get(tag, 'EV_EVENT_TAG')} (tag 0x{tag:08x})"
    return f"#{ev.index} {ev.type_name}"


def _pcr8_grammar(log: tcg.EventLog, mb: MeasuredBoot) -> None:
    seq = [ev for ev in log.events if ev.pcr == 8 and ev.type != tcg.EV_NO_ACTION
           and ev.digests.get("sha256") != _SEPARATOR_DIGEST]
    bodies: list[str | None] = []
    for ev in seq:
        body = _ipl_body(ev)
        if body is None and ev.data_check != "mismatch":       # "mismatch" is already an unbound event (MB-2)
            mb.anomalies.append(f"#{ev.index}: PCR 8 measurement whose digest matches no string in the log - "
                                "what was measured is unknown")
        bodies.append(body)
    loads = []
    for i, body in enumerate(bodies):
        # B4-1, RA4-1: GRUB measures a command after it has expanded the words (script/execute.c), so in normal mode a
        # variable, a function or 'eval' cannot hide these words. Rescue mode measures nothing, which is why leaving
        # normal mode ('normal_exit') is one of them.
        if body is not None and UNMEASURED_PATH_WORDS & set(body.split(" ")):
            mb.unmeasured_paths.append(f"#{seq[i].index} {body[:80]!r}")
        word = body.split(" ", 1)[0] if body is not None else ""
        if word in GRUB_KERNEL_LOADS:
            loads.append(i)
        elif word in GRUB_FOREIGN_BOOTS:
            mb.anomalies.append(f"#{seq[i].index}: GRUB '{word}' measured in PCR 8 - control may have passed to something "
                                "other than the measured kernel")
    mb.kernel_loads = len(loads)
    if len(loads) > 1:
        mb.anomalies.append(f"GRUB measured {len(loads)} kernel loads in PCR 8 ({', '.join('#%d' % seq[i].index for i in loads)}) "
                            "- booted kernel and command line ambiguous")
    paired: set[int] = set()
    for i in loads:
        word, _, rest = bodies[i].partition(" ")
        k = bodies[i + 1] if i + 1 < len(bodies) else None
        argv = _grub_argv(k[len("BOOT_IMAGE="):] if k and k.startswith("BOOT_IMAGE=") else k) if k else None
        if argv is not None and " ".join(argv) == rest:
            paired.add(i + 1)
            if mb.kernel_cmdline is None:   # a second kernel load is already an anomaly
                mb.kernel_cmdline = kcmd.parse(k)
                mb.bootloader = "grub"
                mb.kernel_image = argv[0]   # the file GRUB's 'linux' opened (and measured into PCR 9 under this name)
                mb.initrd_images = _initrd_files(bodies[i + 2:])
                mb.after_kernel_commands = list(bodies[i + 2:])
        else:
            mb.anomalies.append(f"#{seq[i].index}: GRUB '{word}' kernel load is not immediately followed in PCR 8 by its "
                                "kernel command line - booted command line unknown")
    unpaired = [i for i, body in enumerate(bodies) if body is not None and i not in paired
                and (_cmdline_like(body) or seq[i].text().startswith("kernel_cmdline: "))]
    for i in unpaired:
        mb.anomalies.append(f"#{seq[i].index}: additional kernel_cmdline-like measurement in PCR 8 that no 'linux' command "
                            "produced (post-boot PCR 8 extension?) - booted command line ambiguous")
    mb.kernel_cmdline_events = len(paired) + len(unpaired)
    if loads and mb.uki_sections:
        mb.anomalies.append("both a GRUB kernel load (PCR 8) and UKI sections (PCR 11) are measured - booted kernel ambiguous")


def _first_shim_build(mb: MeasuredBoot, shims):
    """The allowlisted shim build that ran as the first stage (the first allowlisted PCR 4 application; K-1 separately
    requires it to be the first application), else None."""
    match = getattr(shims, "match", None)
    if not callable(match):
        return None
    return next((b for b in (match(a.sha256) for a in mb.boot_apps) if b is not None), None)


def _pcr14_positions(log: tcg.EventLog, mb: MeasuredBoot, shims=None) -> None:
    """shim logs its MOK state into PCR 14 in the order of its table (mok.c mok_state_variable_data[]; 15.8 and 16.1):
    MokList and MokListX always (MOK_MIRROR_KEYDB adds a dummy entry to an empty list), then - each only when it has data
    on this boot - MokSBState (image validation disabled), MokListTrusted (MOK_VARIABLE_INVERSE: logged as 0x01 while the
    MokListTrusted variable does NOT exist, the default) and MokPolicy. The names in the event data are not hashed and the
    one-byte values collide (MokSBState 1, MokListTrusted 1 and MokPolicy 1 all log SHA-256(0x01)), so the digests are
    bound by position:
      * MokList, MokListX: positions 1 and 2;
      * MokSBState: shim also measures it into PCR 7 (MOK_VARIABLE_MEASURE, tpm_measure_variable: UEFI_VARIABLE_DATA, so
        the name is digest-bound there) before it logs it here; that PCR 7 fact places it at position 3 whatever its PCR 14
        label says (a relabeled MokSBState cannot shift MokListTrusted into MokPolicy's place), and a PCR 14 label
        MokSBState counts too (fail closed either way). Validation disabled is an anomaly;
      * MokListTrusted: the next position;
      * MokPolicy (round 4b, M1): directly after MokListTrusted, labeled MokPolicy, only for a first-stage shim build
        whose table logs it there (data/reference/shim-allowlist.json "pcr14_log") and only with the digest of a value
        shim defines (0x00 or 0x01 = MOK_POLICY_REQUIRE_NX). The value is recovered from the digest (mb.mok_policy) and
        only reported: root can append this one event after boot, which hides nothing - the measurement carries no fact
        TGOS uses. Without MokListTrusted (the variable exists) a MokPolicy event cannot be told from MokListTrusted and
        stays an anomaly.
    Anything else is a post-boot extension."""
    seq = [ev for ev in log.events if ev.pcr == 14 and ev.type != tcg.EV_NO_ACTION
           and ev.digests.get("sha256") != _SEPARATOR_DIGEST]
    labels = [ev.text() if ev.type == tcg.EV_IPL else ev.type_name for ev in seq]
    pos = 0

    def bind(name: str) -> None:
        nonlocal pos
        ev, label = seq[pos], labels[pos]
        mb.mok_event_digests[name] = ev.digests.get("sha256", b"").hex()
        if label == MOK_POLICY and name == "MokListTrusted":
            mb.anomalies.append(
                f"#{ev.index}: {P_MOKPOLICY} in place of MokListTrusted (PCR 14 measurement {pos + 1}): shim omits "
                "MokListTrusted only while the MokListTrusted variable exists (MOK keys untrusted with `mokutil "
                "--untrust-mok`), and TGOS accepts MokPolicy only directly after MokListTrusted, because MokListTrusted "
                "and MokPolicy 0x01 log the same digest and labels are not digest-bound - bound by position as "
                "MokListTrusted")
        elif label != name:
            mb.anomalies.append(f"#{ev.index}: PCR 14 measurement {pos + 1} is labeled '{label}' but shim logs {name} "
                                f"there (relabeled event?) - bound by position as {name}")
        pos += 1

    for name in MOK_MEASUREMENTS[:2]:
        if pos < len(seq):
            bind(name)
    sbstate7 = next((a for a in mb.authorities if a.variable == "MokSBState"), None)
    sbstate14 = pos == 2 and pos < len(seq) and (sbstate7 is not None or labels[pos] == "MokSBState")
    if sbstate7 is not None or sbstate14:
        where = f" (PCR 7 #{sbstate7.index}, whose digest binds the name)" if sbstate7 is not None else ""
        mb.anomalies.append(f"#{seq[pos].index if sbstate14 else sbstate7.index}: shim measured MokSBState{where} - "
                            "shim's image validation is disabled (mokutil --disable-validation)")
        if sbstate14:
            pos += 1
    trusted = pos == (3 if sbstate14 else 2) and pos < len(seq)     # MokList and MokListX bound (and MokSBState)
    if trusted:
        bind("MokListTrusted")
    if trusted and pos < len(seq) and labels[pos] == MOK_POLICY:
        ev = seq[pos]
        build = _first_shim_build(mb, shims)
        value = _MOK_POLICY_BY_DIGEST.get(ev.digests.get("sha256", b""))
        if build is None:
            why = "no allowlisted shim build ran as the first stage, so nothing says that this shim logs MokPolicy"
        elif not build.logs_after("MokListTrusted", MOK_POLICY):
            why = (f"the {build.label} shim does not log MokPolicy directly after MokListTrusted (its MOK state table as "
                   f"data/reference/shim-allowlist.json records it: {', '.join(build.pcr14_log) or 'not recorded'})")
        elif value is None:
            why = (f"its SHA-256 {ev.digests.get('sha256', b'').hex()} is not that of a one-byte MokPolicy value whose "
                   f"bits shim defines (0x00, or 0x{MOK_POLICY_REQUIRE_NX:02x} = MOK_POLICY_REQUIRE_NX)")
        else:
            why = None
        if why is None:
            mb.mok_policy = value
            meaning = ("MOK_POLICY_REQUIRE_NX: shim refuses to load images with a writable and executable section"
                       if value & MOK_POLICY_REQUIRE_NX else "no policy bit set")
            mb.notes.append(f"#{ev.index}: the {build.label} shim logged MokPolicy = 0x{value:02x} ({meaning}) into PCR "
                            "14 after MokListTrusted (value recovered from the digest; reported only - PCR 14 is outside "
                            "the IMA seal)")
        else:
            mb.anomalies.append(f"#{ev.index}: {P_MOKPOLICY} directly after shim's MokListTrusted: {why}")
        pos += 1
    for ev, label in zip(seq[pos:], labels[pos:]):
        what = (f"duplicate PCR 14 '{label}' measurement" if label in (*MOK_MEASUREMENTS, "MokSBState", MOK_POLICY)
                else f"extra PCR 14 measurement '{label}'")
        mb.anomalies.append(f"#{ev.index}: {what} after shim's MokList/MokListX/MokListTrusted (post-boot PCR 14 "
                            "extension?) - the positional measurements are authoritative")


def bind_mok_variables(mb: MeasuredBoot, variables: dict[str, bytes]) -> dict[str, str]:
    """Check attester-supplied MOK variable contents against the PCR 14 event digests shim extended.

    Returns {name: "bound" | "mismatch" | "missing" | "not-measured"} for MokList/MokListX/MokListTrusted."""
    out = {}
    for measured_name, var in (("MokList", "MokListRT"), ("MokListX", "MokListXRT"), ("MokListTrusted", "MokListTrustedRT")):
        want = mb.mok_event_digests.get(measured_name)
        have = variables.get(var)
        if want is None:
            out[measured_name] = "not-measured"
        elif have is None:
            out[measured_name] = "missing"
        else:
            out[measured_name] = "bound" if hashlib.sha256(have).hexdigest() == want else "mismatch"
    return out


def mok_certificates(raw: bytes) -> list[Authority]:
    """The entries of a MokListRT, in order. Raises uefi.UEFIParseError for a list that is not a concatenation of
    EFI_SIGNATURE_LISTs and uefi.SignatureListTooLong beyond uefi.MAX_SIGNATURE_ENTRIES entries (audit LOG-1); SB-3 turns
    both into a FAIL with the reason (audit SB-3)."""
    out = []
    for sl in uefi.parse_signature_lists(raw):
        for ent in sl.entries:
            if sl.type == "x509":
                # The certificate is the entry's data; its owner GUID is never part of it (status tester F1).
                out.append(_certificate_authority("MokListRT", uefi.guid_bytes(ent.owner) + ent.data, ent.data))
            else:
                out.append(Authority(variable=f"MokListRT:{sl.type}", raw_data=ent.data))
    return out


# --- TGOS boot path: shim -> [MokManager] -> GRUB -> kernel (round 3; round 4: FF3-1, FF3-4, FF3-6) ------------------
GRUB_ALLOWLIST_FORMAT = "tgos-grub-allowlist/1"
DEFAULT_GRUB_ALLOWLIST = Path(__file__).resolve().parents[3] / "data" / "reference" / "grub-allowlist.json"
# Core-image objects that switch PCR 8 measurement or shim verification off inside a signed GRUB (tools/refvalues.py).
GRUB_REFUSED_OBJECTS = frozenset({"disable_shim_lock", "disable_tpm_string_pcr"})
# LOCAL appraisal on a booted ostree/bootc system (round 4, FF3-1). ostree v2026.4 checks every deployment out as a
# hardlink tree <sysroot>/ostree/deploy/<stateroot>/deploy/<checksum>.<serial> (ostree-sysroot.c
# ostree_sysroot_get_deployment_dirpath; ostree-sysroot-deploy.c checkout_deployment_tree, also with composefs, which only
# adds .ostree.cfs to it), ostree-prepare-root writes /run/ostree-booted on every ostree boot (otcore.h OTCORE_RUN_BOOTED)
# and the TGOS image links /ostree -> sysroot/ostree. So the allowlist every installed TGOS release shipped is readable
# there. The drop-in directory holds an administrator's own entries.
OSTREE_BOOTED = Path("/run/ostree-booted")
OSTREE_DEPLOY_ROOT = Path("/ostree/deploy")
DEPLOYMENT_GRUB_ALLOWLIST = "usr/lib/tgos/data/reference/grub-allowlist.json"
GRUB_ALLOWLIST_DROPIN_DIR = Path("/etc/tgos/grub-allowlist.d")
_EXTRA_REQUIRED = ("package", "version", "package_url", "package_sha256", "package_verified", "files", "sbat")


# E-381 (D-183): a listed GRUB build can lack security fixes that were published after it was built. Its entry then
# names each such fix ("lacks_fixes"); K-1 still accepts the build (withdrawing it would fail every PC that boots it),
# and SB-5 shows what it lacks, not counted, until the first day of the entry's `refusal` when it has one (D-332,
# refusal.py): from that day K-1 refuses the build. Bounds keep a hostile extra list small.
GRUB_FLAW_MAX = 16                       # fixes one entry may list
GRUB_FLAW_CVES_MAX = 64                  # CVE ids one fix may name
_CVE_ID = re.compile(r"CVE-[0-9]{4}-[0-9]{4,7}")
_ISO_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def _plain_line(v) -> bool:
    """A short printable line: no control, format (bidi), surrogate, private-use or unassigned character (review
    RG81-9), so that what SB-5 shows reads as written and always encodes as UTF-8."""
    return (isinstance(v, str) and bool(v.strip()) and len(v) <= 200
            and not any(unicodedata.category(c).startswith("C") for c in v))


@dataclass(frozen=True)
class GrubFlaw:
    """Published security fixes that a listed GRUB build lacks: the advisory that brought them (`advisory`, e.g. a
    Fedora update id), the build that has them (`fixed_in`, a `version` of the same package in the list), the day the
    flaws were made public (`published`), their CVE ids and where that is written (`source`, an https address)."""
    advisory: str
    fixed_in: str
    published: str
    cves: tuple[str, ...]
    source: str


def grub_flaws(entry: dict) -> tuple[GrubFlaw, ...]:
    """The `lacks_fixes` of a GRUB allowlist entry, checked; () when it has none. Raises ValueError when the field is
    malformed: not a list of at most GRUB_FLAW_MAX objects each with a short advisory and fixed_in, a real ISO day, an
    https source and 1..GRUB_FLAW_CVES_MAX distinct CVE ids, or when two items name the same advisory."""
    raw = entry.get("lacks_fixes")
    if raw is None:
        return ()
    if not isinstance(raw, list) or len(raw) > GRUB_FLAW_MAX:
        raise ValueError(f"lacks_fixes is not a list of at most {GRUB_FLAW_MAX} items")
    out: list[GrubFlaw] = []
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError("a lacks_fixes item is not an object")
        text = {k: item.get(k) for k in ("advisory", "fixed_in", "published", "source")}
        bad = [k for k, v in text.items() if not _plain_line(v)]
        if bad:
            raise ValueError(f"lacks_fixes item {item.get('advisory')!r}: {', '.join(bad)} missing or not a short line")
        if not _ISO_DAY.fullmatch(text["published"]):
            raise ValueError(f"lacks_fixes item {text['advisory']!r}: published {text['published']!r} is not YYYY-MM-DD")
        try:
            _dt.date.fromisoformat(text["published"])
        except ValueError:
            raise ValueError(f"lacks_fixes item {text['advisory']!r}: published {text['published']!r} is no real day")
        src = text["source"]
        if not src.startswith("https://") or not src[len("https://"):].split("/", 1)[0] or " " in src:
            raise ValueError(f"lacks_fixes item {text['advisory']!r}: source is not an https address with a host")
        cves = item.get("cves")
        if (not isinstance(cves, list) or not cves or len(cves) > GRUB_FLAW_CVES_MAX
                or not all(isinstance(c, str) and _CVE_ID.fullmatch(c) for c in cves) or len(set(cves)) != len(cves)):
            raise ValueError(f"lacks_fixes item {text['advisory']!r}: cves is not a list of 1 to {GRUB_FLAW_CVES_MAX} "
                             "distinct CVE ids")
        if any(f.advisory == text["advisory"] for f in out):
            raise ValueError(f"lacks_fixes names the advisory {text['advisory']!r} twice")
        out.append(GrubFlaw(text["advisory"], text["fixed_in"], text["published"], tuple(cves), text["source"]))
    return tuple(out)


def _join_flaws(a: tuple[GrubFlaw, ...], b: tuple[GrubFlaw, ...]) -> tuple[GrubFlaw, ...]:
    """`a` with the fixes of `b` added: an advisory both name keeps `a`'s fields and gets the CVE ids of both (at most
    GRUB_FLAW_CVES_MAX); an advisory only `b` names is appended."""
    out = list(a)
    for f in b:
        i = next((n for n, g in enumerate(out) if g.advisory == f.advisory), None)
        if i is None:
            out.append(f)
        else:
            cves = out[i].cves + tuple(c for c in f.cves if c not in out[i].cves)
            out[i] = replace(out[i], cves=cves[:GRUB_FLAW_CVES_MAX])
    return tuple(out)


@dataclass(frozen=True)
class GrubBuild:
    """One distribution-signed GRUB build, identified by the Authenticode SHA-256 shim extends into PCR 4."""
    authenticode_sha256: str
    distro: str
    release: str
    package: str
    version: str
    signed_under: tuple[str, ...]
    source: str = ""        # "" = the appraiser's own allowlist; else the extra local allowlist that listed it (FF3-1)
    lacks_fixes: tuple[GrubFlaw, ...] = ()      # E-381 (D-183): published fixes this build lacks; SB-5 shows them
    fixes_unread: tuple[str, ...] = ()           # extra lists with a part that could not be read and may be about this build's fixes or refusal
    refusal: Refusal | None = None              # D-332: K-1 refuses the build from this day on
    listed: bool = True     # False: from an extra list that fails its checks. It accepts no build, but what it says against one counts (D-466)

    @property
    def label(self) -> str:
        base = f"{self.distro} {self.release} {self.package} {self.version}".strip()
        return f"{base} (listed by {self.source})" if self.source else base


_HEX64 = re.compile("[0-9a-f]{64}")


class _AllValues(dict):
    """A JSON object that remembers each value of a key that stands more than once in it (as a dict it has the last one)."""

    def __init__(self, pairs):
        super().__init__(pairs)
        self.pairs = pairs

    def all(self, key: str) -> list:
        return [v for k, v in self.pairs if k == key]

    @property
    def twice(self) -> bool:
        return len(self.pairs) != len(self)


def _mended(raw: object) -> object:
    """`raw` with U+FFFD for each unpaired surrogate, which no text and no signed result can carry."""
    if isinstance(raw, _AllValues):
        return _AllValues([(_mended(k), _mended(v)) for k, v in raw.pairs])
    if isinstance(raw, list):
        return [_mended(v) for v in raw]
    return SURROGATE.sub("\ufffd", raw) if isinstance(raw, str) else raw


def _twice_anywhere(raw: object) -> bool:
    todo = [raw]
    while todo:
        x = todo.pop()
        if isinstance(x, _AllValues):
            if x.twice:
                return True
            todo += x.values()
        elif isinstance(x, list):
            todo += x
    return False


def _readable_facts(e: _AllValues) -> tuple[tuple[GrubFlaw, ...], Refusal | None, bool]:
    """Of an entry of an EXTRA list: the missing fixes and the earliest day of refusal that can be read, and whether that is all that
    it says of them. A mistake beside a refusal must not undo the refusal (D-466)."""
    flaws, days, whole = (), [], True
    for listed in e.all("lacks_fixes"):
        for item in listed[:GRUB_FLAW_MAX] if isinstance(listed, list) else [listed]:
            try:
                flaws = _join_flaws(flaws, grub_flaws({"lacks_fixes": [item]}))
            except ValueError:
                whole = False
    try:
        grub_flaws(e)               # what each item for itself does not show: too many, or one advisory twice
    except ValueError:
        whole = False
    for raw in e.all("refusal"):
        each = [dict(zip(raw, values)) for values in itertools.islice(itertools.product(*map(raw.all, raw)), 64)] if isinstance(raw, _AllValues) else [raw]
        for one in each:            # a field twice in it: each value counts
            try:
                days += [r] if (r := parse_refusal(one)) else []
            except ValueError:
                whole = False
    if refusal_keys({k: v for k, v in e.items() if k != "refusal"}) or (days and not flaws):
        whole = False
    return flaws, min(days, key=lambda r: r.first_day, default=None), whole


def _extra_entry_problem(e: dict, vendor_cas: frozenset[str]) -> str | None:
    """The structural checks of tools/refvalues.py verify-grub, for an entry of an EXTRA local allowlist (another
    deployment's file or an /etc drop-in): an entry that fails them never adds a build."""
    signed = e.get("signed_under")
    if not isinstance(signed, list) or not signed or not {str(s) for s in signed} <= vendor_cas:
        return f"signed_under {signed!r} is not a non-empty list of shim vendor CAs of data/wellknown-keys"
    missing = [k for k in _EXTRA_REQUIRED if not e.get(k)]
    if missing:
        return f"missing {', '.join(missing)}"
    if "grub," not in str(e.get("sbat")):
        return "its SBAT names no 'grub' component"
    objects = e.get("core_image_objects")
    if not isinstance(objects, dict) or not objects or set(objects) & GRUB_REFUSED_OBJECTS:
        return (f"core image objects {objects!r} missing or include a marker that switches off PCR 8 measurement or shim "
                "verification")
    return None


class GrubAllowlist:
    """data/reference/grub-allowlist.json (built and proven by tools/refvalues.py add-grub). A missing file allowlists
    nothing, so no boot is on the TGOS path (K-1 fails closed); a malformed file raises. `skipped` names the extra local
    allowlists (union()) that failed their checks and list no build."""

    def __init__(self, builds: list[GrubBuild], source: str = "", skipped: list[str] | None = None):
        self.builds = builds
        self.source = source
        self.skipped = list(skipped or [])
        self._by_digest: dict[str, GrubBuild] = {}
        for b in sorted(builds, key=lambda b: not b.listed):
            first = self._by_digest.setdefault(b.authenticode_sha256, b) if b.listed else self._by_digest.get(b.authenticode_sha256)
            if first is not None and first is not b:
                # E-381: the first listing names the build, but the fixes it lacks are those of EVERY list that names it,
                # so an older deployment's list (written before a fix was published, or before its advisory was revised
                # to name more CVEs, review RG81-3) cannot hide what a newer one records.
                # The same for a refusal: the earliest day of any list counts (D-332).
                joined = _join_flaws(first.lacks_fixes, b.lacks_fixes)
                unread = tuple(dict.fromkeys((*first.fixes_unread, *b.fixes_unread)))
                refused = min((r for r in (first.refusal, b.refusal) if r), key=lambda r: r.first_day, default=None)
                self._by_digest[b.authenticode_sha256] = replace(first, lacks_fixes=joined, fixes_unread=unread, refusal=refused)

    @classmethod
    def load(cls, path: Path = DEFAULT_GRUB_ALLOWLIST, vendor_cas: frozenset[str] | None = None,
             source_label: str = "") -> "GrubAllowlist":
        """`vendor_cas`/`source_label` are for EXTRA local allowlists only: every entry must then also pass
        _extra_entry_problem(), and its builds are labeled with where they were listed. A mistake in the judge's own list raises. In an
        extra one (another deployment's, perhaps written by a newer TGOS with other bounds, or a drop-in) what can be read counts: with an
        entry that fails the checks the file lists no build, but the missing fixes and the refusals that it names stay (D-466). Nor does it list
        a build beside which it speaks of a withdrawal, which no version writes into this list. `skipped` names each such part."""
        path = Path(path)
        extra = vendor_cas is not None
        if not extra and not path.exists():
            return cls([], source=f"{path} (missing)")
        text = path.read_text(encoding="utf-8")
        if extra:
            try:
                read = json.loads(text, object_pairs_hook=_AllValues)
                doc = _mended(read)
            except RecursionError:
                raise ValueError(f"{path}: nested too deeply") from None
        else:
            try:
                doc = strict_json_loads(text)       # of a key that stands twice, one value would be lost (D-466)
            except ValueError as exc:
                raise ValueError(f"{path}: {exc}") from None
        if not isinstance(doc, dict) or GRUB_ALLOWLIST_FORMAT not in (formats := doc.all("format") if extra else [doc.get("format")]):
            raise ValueError(f"{path}: format {doc.get('format') if isinstance(doc, dict) else None!r} is not "
                             f"{GRUB_ALLOWLIST_FORMAT}")
        problems: list[str] = []            # with one of these an extra list accepts no build
        notes: list[str] = []               # it says something that this version cannot read, and still accepts the builds

        def wrong(what: str) -> None:
            if not extra:
                raise ValueError(f"{path}: {what}")
            problems.append(what)
        if any(one != GRUB_ALLOWLIST_FORMAT for one in formats):
            wrong("a second format")
        parts = doc.all("entries") if extra else [doc.get("entries", [])]
        if not parts or not all(isinstance(part, list) for part in parts):
            wrong("'entries' is not a list")
        about = {k: v for k, v in doc.items() if k != "entries"}
        if withdrawal_keys(about):
            wrong("a withdrawal outside the entries, where nothing reads it")
        if refusal_keys(about):
            if not extra:
                raise ValueError(f"{path}: a refusal outside the entries")
            notes.append("a refusal outside the entries")
        if extra and (doc.twice or _twice_anywhere(list(about.values()))):
            notes.append("a key that stands twice outside the entries")
        if extra and doc != read:
            wrong("text that is not Unicode (an unpaired surrogate)")
        builds = []
        for e in (e for part in parts if isinstance(part, list) for e in part):
            if not isinstance(e, dict):
                wrong("an entry is not an object")
                continue
            d = str(e.get("authenticode_sha256", "")).lower()
            if not _HEX64.fullmatch(d):
                wrong(f"bad authenticode_sha256 {d!r:.80}")
                continue
            signed = e.get("signed_under")
            if not signed:
                wrong(f"{d} has no verified signature recorded")
            elif extra and (problem := _extra_entry_problem(e, vendor_cas)):
                wrong(f"{d}: {problem}")
            unread: tuple[str, ...] = ()
            withdrawn = withdrawal_keys(e)
            if withdrawn and not extra:
                raise ValueError(f"{path}: {d}: nothing in this list reads the key {withdrawn[0]!r:.60}. A build that is no longer accepted is taken out of it, or gets a refusal")
            if extra:
                if _twice_anywhere(e):                          # one of the two values would count without a word
                    wrong(f"{d}: a key stands twice in its entry")
                if withdrawn:
                    notes.append(f"{d}: a withdrawal, which nothing in this list reads")
                flaws, refused, whole = _readable_facts(e)
                unread = () if whole else (source_label or str(path),)
            else:
                try:
                    if misplaced := refusal_keys({k: v for k, v in e.items() if k != "refusal"}):       # nobody would read it there (D-466)
                        raise ValueError(f"the key {misplaced[0]!r:.60} is not 'refusal' of the entry")
                    flaws = grub_flaws(e)
                    refused = parse_refusal(e.get("refusal"))
                    if refused is not None and not flaws:
                        raise ValueError("a refusal needs the lacks_fixes that it is for")
                except ValueError as exc:
                    raise ValueError(f"{path}: {d}: {exc}") from None
            builds.append(GrubBuild(d, str(e.get("distro", "")), str(e.get("release", "")), str(e.get("package", "")),
                                    str(e.get("version", "")), tuple(map(str, signed)) if isinstance(signed, list) else (), source_label,
                                    flaws, unread, refused, listed=not withdrawn))
            if extra:           # a digest that stands beside another one lists no build either
                others = {str(v).lower() for v in e.all("authenticode_sha256")} - {d}
                builds += [replace(builds[-1], authenticode_sha256=o, listed=False) for o in sorted(others) if _HEX64.fullmatch(o)]
        if problems:
            builds = [replace(b, listed=False) for b in builds]
        return cls(builds, source=str(path), skipped=[f"{path}: {what}" for what in problems + notes])

    @classmethod
    def union(cls, primary: "GrubAllowlist", extras: list[Path], vendor_cas: frozenset[str]) -> "GrubAllowlist":
        """`primary` plus the builds of every extra local allowlist that passes the checks (FF3-1). The primary's entry
        wins for a digest listed twice, except that the fixes the build lacks are joined from every list (E-381). An extra file with an
        entry that fails them lists no build, and one that cannot be read at all says nothing: both are named in `skipped`, and for every
        build it is noted that such a list may say something about it (D-466)."""
        builds, skipped, used, unread = list(primary.builds), [], [primary.source], []
        for p in extras:
            label = _local_source_label(p)
            try:
                extra = cls.load(p, vendor_cas=vendor_cas, source_label=label)
            except (OSError, ValueError) as exc:
                skipped.append(f"{p}: {exc}")
                unread.append(label)
                continue
            builds += extra.builds
            if extra.skipped:
                skipped.append("; ".join(extra.skipped[:2]))
                unread.append(label)
            else:
                used.append(str(p))
        if unread:
            builds = [replace(b, fixes_unread=tuple(dict.fromkeys((*b.fixes_unread, *unread)))) for b in builds]
        return cls(builds, source=" + ".join(used), skipped=skipped)

    def match(self, authenticode_hex: str) -> GrubBuild | None:
        return self._by_digest.get((authenticode_hex or "").lower())

    def __len__(self) -> int:
        return len(self._by_digest)


def _local_source_label(path: Path) -> str:
    parts, root = Path(path).parts, OSTREE_DEPLOY_ROOT.parts
    if parts[:len(root)] == root and len(parts) > len(root) + 2 and parts[len(root) + 1] == "deploy":
        return f"TGOS deployment {parts[len(root)]}/{parts[len(root) + 2]}"
    return str(path)


def local_grub_allowlist_sources() -> list[Path]:
    """The extra GRUB allowlists of LOCAL appraisal (FF3-1): on a booted ostree/bootc system, every deployment's
    usr/lib/tgos/data/reference/grub-allowlist.json and /etc/tgos/grub-allowlist.d/*.json; elsewhere none. One that is there and
    cannot be read is among them, so that union() names it (D-466)."""
    try:
        if not OSTREE_BOOTED.exists():
            return []
        out = sorted(p for p in (d / DEPLOYMENT_GRUB_ALLOWLIST for d in OSTREE_DEPLOY_ROOT.glob("*/deploy/*")) if is_there(p))
        if GRUB_ALLOWLIST_DROPIN_DIR.is_dir():
            out += sorted(GRUB_ALLOWLIST_DROPIN_DIR.glob("*.json"))
        return out
    except OSError:          # unreadable (not root): no extra builds - the appraiser's own file only (fail closed)
        return []


_GRUB_CACHE: dict[tuple, GrubAllowlist] = {}


def _mtime(path: Path) -> tuple[int, ...] | None:
    """What changes with a file: two versions of it can have one time and one size (a copy that keeps the time, an image whose files all have the same),
    but no copy sets the time of the last change of the file itself (st_ctime_ns)."""
    try:
        s = Path(path).stat()
        return s.st_ctime_ns, s.st_mtime_ns, s.st_size, s.st_ino, s.st_dev
    except OSError:
        return None


def grub_allowlist(path: Path | str | None = None) -> GrubAllowlist:
    """The GRUB allowlist at `path` (default: the repository / image copy), re-read when the file changes. ListUnreadable for one that is there and
    cannot be read."""
    path = Path(path) if path is not None else DEFAULT_GRUB_ALLOWLIST
    key = (str(path), _mtime(path))
    if key not in _GRUB_CACHE:
        try:
            listed = GrubAllowlist.load(path)
        except (OSError, ValueError) as exc:
            raise ListUnreadable(path, exc) from None
        if key[1] is None:
            return listed
        _GRUB_CACHE[key] = listed
    return _GRUB_CACHE[key]


def list_name(source: str) -> str:
    """The file names in the `source` of a list, for a text that leaves the judge (RB-6)."""
    return " + ".join(Path(part).name for part in source.split(" + "))


def _shim_vendor_ca_ids(wk) -> frozenset[str]:
    """ids of the 'shim-vendor' CAs of `wk` (WellKnownKeys), else of the installed data/wellknown-keys index; empty if
    neither is readable, which makes every extra allowlist entry fail its check (fail closed)."""
    keys = getattr(wk, "keys", None)
    if isinstance(keys, list) and keys:
        return frozenset(str(k.id) for k in keys if "shim-vendor" in (getattr(k, "roles", None) or []))
    try:
        doc = json.loads((Path(__file__).resolve().parents[3] / "data" / "wellknown-keys" / "index.json")
                         .read_text(encoding="utf-8"))
        return frozenset(str(k["id"]) for k in doc.get("keys", []) if "shim-vendor" in (k.get("roles") or []))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return frozenset()


def grub_allowlist_for(wk) -> GrubAllowlist:
    """The GRUB allowlist that travels with a WellKnownKeys `wk`: an explicit `wk.grubs`, else grub-allowlist.json next to
    the shim allowlist `wk` was loaded with, else the default copy. When that is the installed default copy and this runs
    on a booted ostree/bootc system (local appraisal: `tgos status`, the dashboard helper), the builds listed by every
    installed deployment and by /etc/tgos/grub-allowlist.d/*.json are added (FF3-1: bootupd never downgrades the ESP's
    GRUB, so after a rollback the ESP can hold a build that only a newer deployment lists). Pin an appraiser to one file
    with `wk.grubs = GrubAllowlist.load(path)`, or a --wellknown directory outside the installed tree."""
    explicit = getattr(wk, "grubs", None)
    if isinstance(explicit, GrubAllowlist):
        return explicit
    base = pinned_or(wk, "grub-allowlist.json", DEFAULT_GRUB_ALLOWLIST)
    before = _mtime(Path(base))             # a list that changes while it is read must not stay the answer for its next version
    primary = grub_allowlist(base)
    try:
        is_default = Path(base).resolve() == DEFAULT_GRUB_ALLOWLIST.resolve()
    except OSError:
        is_default = False
    extras = local_grub_allowlist_sources() if is_default else []
    if not extras:
        return primary
    cas = _shim_vendor_ca_ids(wk)
    key = ("union", str(base), before, tuple(sorted(cas)), tuple((str(p), _mtime(p)) for p in extras))
    if key not in _GRUB_CACHE:
        _GRUB_CACHE[key] = GrubAllowlist.union(primary, extras, cas)
    return _GRUB_CACHE[key]


@dataclass
class BootPath:
    """TGOS's single accepted boot path. `problems` come from TPM-bound facts (PCR 4 digests in order, PCR 8 GRUB
    grammar); `consistency` from PCR 9 event labels and types, which the digests do NOT cover (attester-supplied
    structure: it can expose an honest log of another path, never vouch for one)."""
    problems: list[str] = field(default_factory=list)
    consistency: list[str] = field(default_factory=list)
    grub: GrubBuild | None = None
    kernel: BootApp | None = None
    # Round 4: the applications in their TPM-bound PCR 4 places. Cite these, not boot_apps[0]/[1]: those differ from them
    # when MokManager ran between shim and GRUB (FF3-4) or applications ran before shim (FF3-6).
    shim_app: BootApp | None = None
    mokmanager: BootApp | None = None             # the MokManager listed with the shim build that ran (FF3-4)
    grub_app: BootApp | None = None
    preboot: list[BootApp] = field(default_factory=list)     # applications measured before the allowlisted shim

    @property
    def ok(self) -> bool:
        return not (self.problems or self.consistency)

    @property
    def summary(self) -> str:
        """The accepted path with its PCR 4 event numbers ('' unless ok)."""
        if not (self.ok and self.shim_app and self.grub_app and self.kernel and self.grub):
            return ""
        mm = (f"MokManager (#{self.mokmanager.index}: a MOK request was pending; it returned without a change, since it "
              "resets the machine after any change) -> " if self.mokmanager else "")
        return (f"shim (PCR 4 #{self.shim_app.index}) -> {mm}{self.grub.label} (#{self.grub_app.index}) -> kernel "
                f"(#{self.kernel.index})")


# Stable phrases of the problems this module produces. boot_problem_remediation() recognizes them, also inside the joined
# texts that the MB-2 and K-1 checks build (checks.py prefixes and joins them).
P_PRESHIM = "firmware applications or boot attempts before shim"
P_MOKMANAGER = "MokManager ran on this boot"
P_GRUB_UNLISTED = "is not an allowlisted GRUB build"
P_NO_LIST = "allowlist unavailable"
P_GRUB_ROLLBACK = "bootupd updates the ESP's GRUB but never downgrades it"
P_DIRECT = "a kernel or UKI that shim started directly"
P_NO_GRUB = "no allowlisted GRUB build ran after"
P_NO_KERNEL = "no PCR 4 measurement of a kernel after GRUB"
P_LOADER_AS_KERNEL = "GRUB started another boot loader"
P_APPS_AFTER_KERNEL = "boot application(s) after the kernel GRUB loaded"
P_ACTION_ON_PATH = "an application on the boot path returned to the firmware"
P_ACTION_AFTER_KERNEL = "after the kernel's PCR 4 measurement"
P_MOK_MISSING = "is missing although shim started GRUB"
P_NOT_GRUB_LOADED = "the kernel was not loaded by GRUB"
P_PCR9_STUB = "PCR 9 holds measurements GRUB never makes"
P_PCR9_FILES = "GRUB's PCR 9 file measurements do not include"
P_MOKPOLICY = "PCR 14 MokPolicy measurement that TGOS does not accept"      # round 4b (M1)
P_REVOKED = "revoked by Microsoft's dbx list"                               # D-078
P_DBX_MISSING = "Microsoft's dbx list is not available to this appraiser"   # D-078


def _dbx_by_digest(mb: MeasuredBoot) -> list[tuple[RevokedImage, int]]:
    """mb.dbx_revoked by digest, in the order each digest first appears: (its first event, how many events carry it)."""
    first: dict[str, RevokedImage] = {}
    count: dict[str, int] = {}
    for r in getattr(mb, "dbx_revoked", None) or []:
        first.setdefault(r.sha256, r)
        count[r.sha256] = count.get(r.sha256, 0) + 1
    return [(r, count[d]) for d, r in first.items()]


def dbx_evidence(mb: MeasuredBoot) -> dict:
    """K-1's evidence `dbx_list` (D-078): the list this appraiser judged PCR 2 and PCR 4 against (in a signed result: the
    verifier's), and the revoked digests in the order they first appear, at most DBX_NAMED, each with its first event and
    the number of events that carry it. `revoked_digests` and `revoked_events` count all of them (review RX-4)."""
    groups = _dbx_by_digest(mb)
    return {"date": dbxlist.LIST_DATE, "source": dbxlist.SOURCE, "entries": len(DBX_REVOKED),
            "revoked": [{"pcr": r.pcr, "event": r.index, "sha256": r.sha256, "list": r.table, "added": r.added, "events": n}
                        for r, n in groups[:DBX_NAMED]],
            "revoked_digests": len(groups), "revoked_events": sum(n for _, n in groups)}


def dbx_problems(mb: MeasuredBoot, shims=None, grubs: GrubAllowlist | None = None) -> list[str]:
    """D-078: one problem for each distinct digest on Microsoft's dbx list among the PCR 2 and PCR 4 measurements
    (mb.dbx_revoked), naming its first event, how many events carry it, the table, the date Microsoft added it, the list's
    date and its source, and the allowlist entry if `shims` or `grubs` list it. At most DBX_NAMED digests are named; one
    more problem counts the rest (review RX-4), so any number of hits fails. Without the list (an empty DBX_REVOKED) no
    boot can be shown free of revoked programs: fail closed."""
    if not DBX_REVOKED:
        return [f"{P_DBX_MISSING} (no entries): revocations cannot be checked, so no boot is accepted"]
    groups = _dbx_by_digest(mb)
    out = []
    for r, n in groups[:DBX_NAMED]:
        what = ("carried by Microsoft's signed dbx updates" if r.table == "X64" else
                "marked optional, left out of Microsoft's signed dbx updates")
        listed = []
        match = getattr(shims, "match", None)
        build = match(r.sha256) if callable(match) else None
        if build is not None:
            listed.append(f"the shim allowlist lists it as {build.label}")
        if any(r.sha256 in getattr(b, "mokmanager", ()) for b in getattr(shims, "builds", None) or []):
            listed.append("the shim allowlist lists it as a MokManager")
        grub = grubs.match(r.sha256) if grubs is not None else None
        if grub is not None:
            listed.append(f"the GRUB allowlist lists it as {grub.label}")
        out.append(f"PCR {r.pcr} #{r.index} (Authenticode SHA-256 {r.sha256}, {logged(r)})"
                   + (f" and {n - 1} more PCR 2 or PCR 4 measurement(s) with the same digest are " if n > 1 else " is ")
                   + f"{P_REVOKED} for 64-bit x86 PCs ({r.table}: {what}; added {r.added}; the list as of "
                   f"{dbxlist.LIST_DATE}, {dbxlist.SOURCE}): a program that Microsoft revoked was measured on this boot"
                   + (f"; {' and '.join(listed)}, so that allowlist is out of date" if listed else ""))
    rest = groups[DBX_NAMED:]
    if rest:
        out.append(f"{len(rest)} more distinct digest(s), in {sum(n for _, n in rest)} PCR 2 or PCR 4 measurement(s), are "
                   f"{P_REVOKED} too (the list as of {dbxlist.LIST_DATE}); only the first {DBX_NAMED} digests are named")
    return out


def _logged_name(app: BootApp) -> str:
    """The file name an application was logged under, lower case (display only: device paths are not digest-bound)."""
    return PureWindowsPath((app.path or "").split("/")[-1]).name.lower()


def _unlisted_second_stage(app: BootApp, grubs: GrubAllowlist, where: str, shim_build,
                           mokmanagers: frozenset[str]) -> str:
    """Why the application after shim (or after MokManager) is not accepted. The logged name only picks the wording; the
    decision is the digest's: nothing but a listed GRUB build (or the listed MokManager) is accepted in this place."""
    ident = f"{where} (#{app.index}: Authenticode SHA-256 {app.sha256}, {logged(app)})"
    if not len(grubs):
        return (f"{ident} cannot be judged ({P_NO_LIST}: {list_name(grubs.source) or 'no list'}). Without a list of GRUB builds no PC passes, so this says nothing "
                "about the start of this one")
    count = (f"{len(grubs)} builds" + (f"; {len(grubs.skipped)} local allowlist file(s) skipped: {'; '.join(grubs.skipped[:2])}"
                if getattr(grubs, "skipped", None) else ""))
    name = _logged_name(app)
    if name.startswith("mm") and name.endswith(".efi") and shim_build is not None:
        listed = ", ".join(sorted(m[:16] + "..." for m in mokmanagers)) or "none"
        return (f"{ident} is neither an allowlisted GRUB build ({count}) nor the MokManager listed with the allowlisted "
                f"{shim_build.label} shim (listed: {listed}): {P_MOKMANAGER} (it is logged as MokManager, which shim "
                "starts before GRUB when a MOK request is pending - shim 16.1 mok.c check_mok_request), but TGOS does not "
                "list this MokManager build (the logged name is not digest-bound)")
    if name.startswith("grub") and name.endswith(".efi"):
        return (f"{ident} {P_GRUB_UNLISTED} ({count}): the ESP holds a GRUB build that this allowlist does not list - "
                f"{P_GRUB_ROLLBACK}, so after a rollback (bootc rollback, an older deployment chosen in the boot menu, "
                "greenboot's fallback), after a rebase from a newer Bazzite or with an ESP shared with another Fedora "
                "install it can hold a newer Fedora-signed GRUB than the booted deployment lists (the logged name is not "
                "digest-bound: only a listed build is accepted here)")
    return (f"{ident} {P_GRUB_UNLISTED} ({count}) - TGOS accepts exactly shim -> GRUB -> kernel; {P_DIRECT} (UEFI boot "
            "entry with LoadOptions, GRUB skipped) is measured here, and measurements appended after boot can never take "
            "this place")


def tgos_boot_path(mb: MeasuredBoot, shims, grubs: GrubAllowlist | None = None) -> BootPath:
    """Judge PCR 4 from the first allowlisted shim onward (K-1 judges that the first application IS that shim) and PCR 9
    against shim -> [MokManager] -> GRUB -> kernel: the next application an allowlisted GRUB build (after, at most, the
    MokManager listed with that shim build), then exactly one application, the kernel GRUB had shim verify (no boot
    loader build), GRUB's single paired kernel load in PCR 8, and - labels only - GRUB's PCR 9 file measurements of that
    kernel and its initrd without Linux EFI-stub tags. Applications and boot attempts before the shim get their own
    problem (FF3-6); boot attempts after it are a return to the firmware or, after the kernel, tampering. A PCR 2 or
    PCR 4 measurement on Microsoft's dbx list is a problem wherever it is (D-078, dbx_problems()), listed first."""
    grubs = grubs if grubs is not None else grub_allowlist()
    bp = BootPath()
    bp.problems += dbx_problems(mb, shims, grubs)
    apps = mb.boot_apps
    match = getattr(shims, "match", None)

    def shim_build(app: BootApp):
        return match(app.sha256) if callable(match) else None

    shim_pos = next((i for i, a in enumerate(apps) if shim_build(a) is not None), None)
    shim = apps[shim_pos] if shim_pos is not None else None
    build = shim_build(shim) if shim is not None else None
    lookup = getattr(shims, "mokmanagers", None)
    mokmanagers = frozenset(lookup(shim.sha256)) if shim is not None and callable(lookup) else frozenset()
    if shim_pos:
        bp.preboot = apps[:shim_pos]
        items = [f"#{a.index} application {logged(a)}" for a in bp.preboot[:3]]
        items += [f"#{i} firmware action '{t}'" for i, t in mb.pcr4_boot_attempts if i < shim.index][:3]
        bp.problems.append(
            f"{len(bp.preboot)} PCR 4 application(s) measured before the allowlisted {build.label} shim (#{shim.index}): "
            f"{'; '.join(items)} - {P_PRESHIM} (the firmware's setup or one-time boot menu application, a boot option "
            "that ran and returned to the firmware, or an unknown pre-loader). PCR 4 order is TPM-bound, so they ran "
            "before shim, but the log cannot prove what they were (device paths are not digest-bound), and code that runs "
            "before shim could fake every later measurement")
    bp.shim_app = shim
    rest = apps[shim_pos or 0:]    # without an allowlisted shim: judged from the first application (K-1 rejects it)

    def is_loader(app: BootApp) -> bool:
        return shim_build(app) is not None or grubs.match(app.sha256) is not None or app.sha256 in mokmanagers

    pos = 1
    if len(rest) > 1 and rest[1].sha256 in mokmanagers:
        bp.mokmanager = rest[1]
        pos = 2
    where = (f"PCR 4 boot application after MokManager (#{bp.mokmanager.index})" if bp.mokmanager else
             f"PCR 4 boot application after shim (#{shim.index})" if shim_pos else "second PCR 4 boot application")
    if len(rest) <= pos:
        bp.problems.append(f"no second PCR 4 boot application: {P_NO_GRUB} the first stage" if pos == 1 else
                           f"no PCR 4 boot application after MokManager: {P_NO_GRUB} MokManager")
    else:
        second = rest[pos]
        bp.grub = grubs.match(second.sha256)
        if bp.grub is None:
            bp.problems.append(_unlisted_second_stage(second, grubs, where, build, mokmanagers))
        elif len(rest) == pos + 1:
            bp.grub_app = second
            bp.problems.append(f"{P_NO_KERNEL}: shim measures every image GRUB has it verify (shim_lock Verify()), so "
                               "GRUB had no kernel verified by shim")
        else:
            bp.grub_app = second
            bp.kernel = rest[pos + 1]
            if is_loader(bp.kernel):
                what = ("MokManager" if bp.kernel.sha256 in mokmanagers and grubs.match(bp.kernel.sha256) is None
                        and shim_build(bp.kernel) is None else "a shim/GRUB build")
                bp.problems.append(f"third PCR 4 boot application on the path (#{bp.kernel.index}) is {what}, not a "
                                   f"kernel - {P_LOADER_AS_KERNEL}")
            extra = rest[pos + 2:]
            if extra:
                bp.problems.append(f"{len(extra)} PCR 4 {P_APPS_AFTER_KERNEL} "
                                   f"({', '.join('#%d' % a.index for a in extra[:3])}): post-boot PCR 4 extension, a "
                                   "second boot attempt, or a kernel entered through LoadImage/StartImage instead of "
                                   "GRUB's handover")
        # PCR 14 on this path: shim 16.1 logs MokList and MokListX (never empty: its vendor certificate and vendor dbx
        # are mirrored into them) in import_mok_state() BEFORE init_grub() starts GRUB, and in Secure Boot mode it shuts
        # the machine down if a measurement fails (shim.c efi_main). Once PCR 4 proves shim reached GRUB, PCR 14's first
        # two extensions are therefore shim's - positions root could otherwise fill after boot without IMA.
        missing_mok = [n for n in MOK_MEASUREMENTS[:2] if n not in mb.mok_event_digests]
        if bp.grub is not None and missing_mok:
            bp.problems.append(f"shim's PCR 14 measurement of {' and '.join(missing_mok)} {P_MOK_MISSING}: shim measures "
                               "them before it starts its second stage and stops the boot if it cannot")
    # Boot-attempt markers after the shim (interpret() made each one an anomaly as well). MokManager and GRUB are started
    # by shim and the kernel by GRUB without the firmware's boot manager, so a marker between shim and the kernel means an
    # application on the path returned to the firmware; one after the kernel's measurement is post-boot (or a kernel that
    # returned). Markers before the shim belong to the pre-shim problem above.
    if shim is not None:
        for idx, marker in mb.pcr4_boot_attempts:
            if idx < shim.index:
                continue
            if bp.kernel is not None and idx > bp.kernel.index:
                bp.problems.append(f"firmware action '{marker}' (PCR 4 #{idx}) {P_ACTION_AFTER_KERNEL} "
                                   f"(#{bp.kernel.index}): PCR 4 was extended after boot, or the kernel returned to the "
                                   "firmware - treated as tampering")
            else:
                bp.problems.append(f"firmware action '{marker}' (PCR 4 #{idx}) after shim (#{shim.index}) and before any "
                                   f"kernel measurement: {P_ACTION_ON_PATH} and another boot attempt followed")
    if mb.bootloader != "grub" or mb.kernel_loads != 1:
        bp.problems.append(f"{P_NOT_GRUB_LOADED}: PCR 8 holds no single GRUB 'linux' command paired with its kernel "
                           "command line")
        return bp
    if mb.pcr9_foreign:
        bp.consistency.append(
            f"{P_PCR9_STUB} ({', '.join(mb.pcr9_foreign[:3])}): the Linux EFI stub measures LoadOptions only when the "
            "kernel is entered through its PE entry point (firmware/shim StartImage), never through the handover entry "
            "TGOS's GRUB uses, so the kernel's command line may not be the one in PCR 8")
    labels = [p for p, _ in mb.grub_files]
    if mb.kernel_image not in labels:
        bp.consistency.append(f"{P_PCR9_FILES} the kernel image of the PCR 8 'linux' command ({mb.kernel_image!r})")
    else:
        pos = labels.index(mb.kernel_image)
        for f in mb.initrd_images:
            nxt = next((j for j in range(pos + 1, len(labels)) if labels[j] == f), None)
            if nxt is None:
                bp.consistency.append(f"{P_PCR9_FILES} the initrd {f!r} of the PCR 8 'initrd' command after the kernel "
                                      "image")
                break
            pos = nxt
    return bp


# --- IMA boot_aggregate seal: kernel parameters that disable or weaken it (round 3) --------------------------------
# Checked against Linux v7.3.5 (the kernel of TGOS 0.1.7 is 7.3.5-ogc3.1.fc45: CONFIG_IMA=y, CONFIG_IMA_INIT_LATE_SYNC unset,
# CONFIG_KALLSYMS=y, CONFIG_CRASH_DUMP=y, CONFIG_TCG_TIS=y, CONFIG_TCG_CRB=y). The kernel of 0.1.8, 7.3.6-ogc4.1.fc45, was
# compared with it by its initcalls and parameter tables only (evidence/fixes/real-pc/kernel/tables.log), not by source:
#   init/main.c initcall_blacklist=   comma list of initcall function names (exact strcmp of the kallsyms name)
#   security/lsm_init.c               IMA's init_ima() is DEFINE_LSM(ima).initcall_late, run by the late_initcall
#                                     security_initcall_late() (_late_sync with IMA_INIT_LATE_SYNC); older kernels
#                                     register init_ima itself as a late_initcall. lsm=/security= cannot drop IMA
#                                     (LSM_ORDER_LAST is always appended).
#   ima_main.c ima=off                honored only if is_kdump_kernel(), i.e. elfcorehdr= is on the line
#                                     (kernel/elfcorehdr.c early_param)
#   ima_init.c                        no TPM at init_ima() time -> "TPM-bypass": PCR 10 never extended at boot
#   ima_crypto.c                      boot_aggregate covers PCR 8/9 only outside the SHA-1 bank; ima_hash= picks the bank
#   ima_template.c                    ima_template=ima / a custom ima_template_fmt starting with 'd' log a SHA-1 digest
#   drivers/base driver_async_probe=  a TPM probed asynchronously may register after init_ima() -> TPM-bypass
# Round 4 (FF3-3), same sources (fetched with provenance: evidence/fixes/round4/bootpath/r4b/fetch_sources.log):
#   init/main.c initcall_blacklisted()  compares each listed name with strcmp() against the kallsyms name of an initcall
#       or module init function (" [module]" cut off), so a listed name blocks exactly that function, nothing else.
#   ima_main.c hash_setup() (__setup "ima_hash="): with the 'ima' template only a "sha1"/"md5" prefix (strncmp) is
#       accepted, otherwise match_string(hash_algo_name, ...) (lib/string_helpers.c: exact, case-sensitive strcmp). A
#       rejected value is logged ("invalid hash algorithm") and leaves hash_setup_done unset; init_ima() then calls
#       hash_setup(CONFIG_IMA_DEFAULT_HASH), "sha256" on the TGOS kernel (its /usr/lib/modules/<kver>/config). So a value
#       the kernel rejects changes nothing (ima_hash=SHA256 included).
IMA_SEAL_HASHES = ("sha256", "sha384", "sha512")
_IMA_INITCALLS = ("init_ima", "security_initcall_late", "security_initcall_late_sync")
_TPM_DRIVER_HINTS = ("tpm", "crb", "tis")
# lib/crypto/hash_info.c hash_algo_name[] (v7.3.5): the only names match_string() accepts for ima_hash=.
HASH_ALGO_NAMES = ("md4", "md5", "sha1", "rmd160", "sha256", "sha384", "sha512", "sha224", "rmd128", "rmd256", "rmd320",
                   "wp256", "wp384", "wp512", "tgr128", "tgr160", "tgr192", "sm3", "streebog256", "streebog512",
                   "sha3-256", "sha3-384", "sha3-512")
# Initcalls an honest boot entry may blacklist (FF3-3): CPU-frequency and firmware-framebuffer drivers and (round 4b) the
# AF_ALG mitigations below, which no TGOS guarantee depends on (no IOMMU/DMA, TPM, IMA/EVM, LSM, key/revocation list,
# module-signing code or sysctl that TGOS measures). Each name is the init function in Linux v7.3.5 and in the TGOS kernels
# 7.3.5-ogc3.1.fc45 (0.1.7) and 7.3.6-ogc4.1.fc45 (0.1.8) (System.map, tests/fixtures/kernel; acpi_cpufreq_init is the
# init of the acpi-cpufreq module, CONFIG_X86_ACPI_CPUFREQ=m):
#   acpi_cpufreq_init  drivers/cpufreq/acpi-cpufreq.c (old amd-pstate advice blacklists it)
#   amd_pstate_init / intel_pstate_init  drivers/cpufreq/{amd-pstate,intel_pstate}.c device_initcall
#   simpledrm_platform_driver_init  drivers/gpu/drm/sysfb/simpledrm.c module_platform_driver (old NVIDIA advice)
#   sysfb_init  drivers/firmware/sysfb.c device_initcall (firmware framebuffer device; GPU-passthrough guides)
#   efifb_driver_init / vesafb_driver_init  drivers/video/fbdev/{efifb,vesafb}.c platform drivers
#   algif_aead_init / af_alg_init / crypto_authenc_esn_module_init  crypto/{algif_aead,af_alg,authencesn}.c: the AF_ALG
#       user-space interface and the IPsec ESN template. Red Hat's bulletin RHSB-2026-002 gives exactly these three values as
#       mitigations of CVE-2026-31431 for kernels with AF_ALG built in, like TGOS's (CONFIG_CRYPTO_USER_API_AEAD=y); they
#       only take attack surface away. IMA still sealed a guest that had all three blacklisted
#       (evidence/fixes/round4b/bootpath/vm_ima_closure.log)
# Every other name still fails: MB-2 and K-6 on a protected line and, since round 4b (DV-R02), K-6 on every line (an
# allowlist, not a denylist: a security-relevant initcall that a denylist misses would be a false pass). The list matches
# names exactly, as the kernel does.
HARMLESS_INITCALLS = frozenset({"acpi_cpufreq_init", "amd_pstate_init", "intel_pstate_init",
                                "simpledrm_platform_driver_init", "sysfb_init", "efifb_driver_init", "vesafb_driver_init",
                                "algif_aead_init", "af_alg_init", "crypto_authenc_esn_module_init"})
# Round 4b (DV-R02 support). init/main.c skips a blacklisted initcall entirely (do_one_initcall -> initcall_blacklisted():
# strcmp() of its kallsyms name with every listed name), and kernel_init() applies the measured sysctl.* parameters
# (do_sysctl_args) only after every initcall level ran. What the initcall sets up or registers is then missing while the
# measured line still asks for it; a sysctl is left at its default ("Failed to set sysctl parameter '...': parameter not
# found", fs/proc/proc_sysctl.c) and the boot goes on. The names in the two tables are initcalls of the TGOS kernel
# 7.3.5-ogc3.1.fc45 of 0.1.7 (its System.map, identical in localhost/tgos:dev2 and localhost/tgos-nvidia:dev; list:
# tests/fixtures/kernel), each checked against the Linux v7.3.5 source at the same file and line
# (evidence/fixes/round4b/bootpath/initcall_classification.txt). The kernel of 0.1.8, 7.3.6-ogc4.1.fc45, has every one of
# them too: its initcalls differ from 7.3.5's only by dquot_init -> init_fs_dquot_sysctls (tests/fixtures/kernel,
# evidence/fixes/real-pc/kernel/tables.log). The effect of the four sysctl initcalls, pci_iommu_init and
# the five that IMA needs was shown on real boots of Fedora 45's 7.2.11 kernel (vm_genuine_boots.log part I,
# vm_ima_closure.log and vm_cryptomgr.log there).
# Not reachable through initcall_blacklist at all, because security_init() runs them from start_kernel() and not as
# initcalls (security/lsm_init.c lsm_init_single): kernel.yama.ptrace_scope (yama_init -> yama_init_sysctl),
# lockdown_lsm_init (EAC-6), bpf_lsm_init (EAC-8), landlock_init and ipe_init.
#
# 1. IMA's first PCR 10 extension needs them besides IMA's own initcall and the TPM drivers. With one of them blacklisted
# PCR 10 is still zero after boot - with the crypto ones the TPM itself works - so root can extend a wholly fabricated IMA
# list, boot_aggregate included. With 53 other built-in crypto and key initcalls blacklisted together IMA still extended
# PCR 10, and with the signature ones (rsa_init, x509_key_init, crypto_sha512_mod_init...) it reported no error
# (vm_ima_closure.log); fips=1 allows all of these algorithms (crypto/testmgr.c).
IMA_DEPENDENCY_INITCALLS = {
    "crypto_sha256_mod_init": "registers sha256, which IMA allocates first (CONFIG_IMA_DEFAULT_HASH; crypto/sha256.c, "
                              "ima_crypto.c ima_init_ima_crypto)",
    "crypto_sha1_mod_init": "registers sha1, without which ima_init_crypto() fails as well (crypto/sha1.c)",
    "ecdh_init": "registers ecdh-nist-p256, which the HMAC session of every TPM2_PCR_Extend needs (crypto/ecdh.c, "
                 "tpm2-sessions.c tpm_buf_append_salt)",
    "cryptomgr_init": "runs the crypto API's self-tests, without which every algorithm lookup, sha256 included, fails after "
                      "60 s (crypto/algboss.c, crypto/api.c crypto_larval_wait)",
    "acpi_init": "scans the ACPI devices: without it there is no TPM device and IMA runs in TPM-bypass (drivers/acpi/bus.c)",
}
# 2. The other initcalls that register a sysctl TGOS measures (data/protected-kargs.conf) or that EAC-1/5/6/7/8 depend on.
SECURITY_INITCALLS = {
    # measured sysctls
    "kexec_core_sysctl_init": "registers kernel.kexec_load_disabled (EAC-7, K-4; kernel/kexec_core.c late_initcall)",
    "printk_late_init": "registers kernel.kptr_restrict and kernel.dmesg_restrict (printk_sysctl_init; "
                        "kernel/printk/printk.c late_initcall)",
    "bpf_syscall_sysctl_init": "registers kernel.unprivileged_bpf_disabled (kernel/bpf/syscall.c late_initcall)",
    "init_events_core_sysctls": "registers kernel.perf_event_paranoid (kernel/events/core.c core_initcall)",
    # LSM initcalls (security/lsm_init.c): each runs that level's .initcall_* of every enabled LSM (IMA and EVM run from
    # security_initcall_late/_late_sync, which `disables` reports)
    "security_initcall_pure": "runs the LSMs' pure initcalls (security/lsm_init.c)",
    "security_initcall_early": "runs the LSMs' early initcalls (security/lsm_init.c)",
    "security_initcall_core": "creates securityfs and runs the LSMs' core initcalls, among them lockdown_secfs_init "
                              "(/sys/kernel/security/lockdown, EAC-6; security/lsm_init.c)",
    "security_initcall_subsys": "runs the LSMs' subsys initcalls (security/lsm_init.c)",
    "security_initcall_fs": "runs the LSMs' fs initcalls: IPE's and LoadPin's securityfs, AppArmor's aafs "
                            "(security/lsm_init.c)",
    "security_initcall_device": "runs the LSMs' device initcalls: SELinux (selinux_initcall), AppArmor's netfilter hooks "
                                "(security/lsm_init.c)",
    # IOMMU (EAC-5, IO-1): intel_iommu_init/amd_iommu_init are not initcalls, pci_iommu_init calls them
    "pci_iommu_init": "starts the IOMMU driver: x86_init.iommu.iommu_init = intel_iommu_init / amd_iommu_init "
                      "(arch/x86/kernel/pci-dma.c rootfs_initcall)",
    "iommu_init": "IOMMU core: iommu_group kset (drivers/iommu/iommu.c core_initcall)",
    "iommu_subsys_init": "IOMMU default domain type and IOTLB invalidation policy, and the IOMMU setup of devices added "
                         "later, e.g. over Thunderbolt (drivers/iommu/iommu.c subsys_initcall)",
    "iommu_dev_init": "IOMMU device class /sys/class/iommu (drivers/iommu/iommu-sysfs.c postcore_initcall)",
    "iommu_dma_init": "IOMMU-backed DMA API (drivers/iommu/dma-iommu.c arch_initcall)",
    "ir_dev_scope_init": "Intel interrupt-remapping device scopes (drivers/iommu/intel/irq_remapping.c rootfs_initcall)",
    "dmar_free_unused_resources": "Intel DMAR units (drivers/iommu/intel/dmar.c late_initcall)",
    "virtio_iommu_drv_init": "virtio-iommu driver (drivers/iommu/virtio-iommu.c)",
    # keyrings and certificates: module signatures (EAC-1), UEFI db/dbx and shim's MOK lists
    "asymmetric_key_init": "public-key type of the kernel keyrings (crypto/asymmetric_keys/asymmetric_type.c)",
    "x509_key_init": "X.509 parser of the kernel keyrings (crypto/asymmetric_keys/x509_public_key.c)",
    "platform_keyring_init": ".platform keyring (security/integrity/platform_certs/platform_keyring.c device_initcall)",
    "machine_keyring_init": ".machine keyring (security/integrity/platform_certs/machine_keyring.c device_initcall)",
    "load_uefi_certs": "loads db/MokListRT into .platform/.machine and dbx/MokListXRT into .blacklist "
                       "(security/integrity/platform_certs/load_uefi.c late_initcall)",
    "system_trusted_keyring_init": "builtin trusted keyring for module signatures (EAC-1; certs/system_keyring.c "
                                   "device_initcall)",
    "load_system_certificate_list": "loads the builtin module-signing certificates (certs/system_keyring.c "
                                    "late_initcall)",
    "blacklist_init": ".blacklist keyring of revoked hashes and certificates (certs/blacklist.c device_initcall)",
    # BPF (EAC-8: the anti-cheat's BPF LSM programs); the initcalls with 'bpf' in their name match the fragment below
    "btf_vmlinux_init": "/sys/kernel/btf/vmlinux, the kernel type information BPF LSM programs are loaded against "
                        "(kernel/bpf/sysfs_btf.c subsys_initcall)",
    "init_trampolines": "BPF trampolines, which attach BPF LSM programs to their hooks (kernel/bpf/trampoline.c "
                        "late_initcall)",
    "kfunc_init": "kernel functions that BPF programs call (kernel/bpf/helpers.c and arena.c late_initcall)",
}
# Measured sysctl -> the initcalls that register it (TGOS kernels 7.3.5 and 7.3.6, Linux v7.3.5). kernel.yama.ptrace_scope
# has none.
SYSCTL_REGISTRARS = {
    "kernel.kexec_load_disabled": ("kexec_core_sysctl_init",),
    "kernel.kptr_restrict": ("printk_late_init",),
    "kernel.dmesg_restrict": ("printk_late_init",),
    "kernel.unprivileged_bpf_disabled": ("bpf_syscall_sysctl_init",),
    "kernel.perf_event_paranoid": ("init_events_core_sysctls",),
    "kernel.yama.ptrace_scope": (),
}
# Name fragments of security-relevant code, for every other initcall: the TGOS kernel's remaining ones (e.g. bpf_init,
# efi_mokvar_sysfs_init) and those of other kernels. A match over-approximates (init_pipe_fs contains "ipe"); that only
# picks the wording, because K-6 counts an initcall TGOS does not know as well (fail closed).
_SECURITY_INITCALL_HINTS = ("iommu", "dmar", "ivrs", "tpm", "tis", "crb", "ima", "integrity", "evm", "security", "lsm",
                            "lockdown", "selinux", "yama", "landlock", "apparmor", "ipe", "bpf", "keyring", "cert",
                            "blacklist", "uefi", "efi", "sysctl", "kexec", "module", "sig", "seccomp", "random")


def security_initcall_reason(name: str) -> str | None:
    """Why blacklisting the initcall `name` weakens a measured guarantee, or None for an initcall TGOS does not know as
    security-relevant (the exact names above, else a name fragment)."""
    known = IMA_DEPENDENCY_INITCALLS.get(name) or SECURITY_INITCALLS.get(name)
    if known:
        return known
    if any(h in name.lower() for h in _SECURITY_INITCALL_HINTS):
        return "its name suggests IOMMU, TPM, IMA/EVM, LSM, BPF, key, sysctl, kexec or module code"
    return None


# The measured line comes from the attester. The kernel keeps 2047 bytes of it (a longer one is malformed: MB-2 fails), so
# ima_seal_params() judges only a few times that much and a finding spells out only a few names: text and time stay bounded.
_SEAL_LINE_LIMIT = 4 * kcmd.X86_COMMAND_LINE_SIZE
_SHOWN = 6


def _names(items: list[str], reasons: bool = False) -> str:
    """The first few items (initcalls: with what they do), and how many more there are."""
    text = ", ".join(f"{n} [{security_initcall_reason(n)}]" if reasons else n for n in items[:_SHOWN])
    return text + (f" and {len(items) - _SHOWN} more" if len(items) > _SHOWN else "")


def blocked_sysctls(cmd: kcmd.KernelCmdline | None) -> dict[str, list[str]]:
    """{sysctl TGOS measures: [initcalls of the line's initcall_blacklist= that register it]} (round 4b, DV-R02 support):
    a sysctl listed here does not exist on that boot, so a measured sysctl.* value for it is never applied
    (do_sysctl_args runs after the initcalls and only reports 'parameter not found')."""
    out: dict[str, list[str]] = {}
    if cmd is None:
        return out
    blacklisted = {e for k, v in cmd.params if k == "initcall_blacklist" for e in (v or "").split(",") if e}
    for key, registrars in SYSCTL_REGISTRARS.items():
        hit = [r for r in registrars if r in blacklisted]
        if hit:
            out[key] = hit
    return out


@dataclass
class ImaSealParams:
    """Findings of ima_seal_params(). K-6 counts `disables`, `weakens` and every initcall_blacklist= finding of
    `protected_only` on EVERY line (D-009; round 4b DV-R02), MB-2 `disables` on every line; the rest counts on protected
    lines only."""
    disables: list[str] = field(default_factory=list)        # IMA cannot extend PCR 10 at boot: a seal can be fabricated
    weakens: list[str] = field(default_factory=list)         # boot_aggregate not SHA-2 over PCR 0-9, kdump mode, EVM fix
    protected_only: list[str] = field(default_factory=list)  # initcalls not known to be harmless, driver_async_probe=
    ignored: list[str] = field(default_factory=list)         # present, but without effect on the seal (never a finding)
    # Round 4b (DV-R02 support): the protected_only findings that blacklist an initcall known to be security-relevant (a
    # sysctl TGOS measures, the IOMMU, an LSM, keyrings, BPF: security_initcall_reason()). A subset of protected_only.
    security_initcalls: list[str] = field(default_factory=list)

    def all(self) -> list[str]:
        return self.disables + self.weakens + self.protected_only


def _ima_hash_accepted(value: str) -> bool:
    """Whether hash_setup() accepts `value` under SOME template: an exact hash_algo_name, or the 'ima' template's
    "sha1"/"md5" prefix. Conservative: a value that only the 'ima' template would accept still counts as effective."""
    return value in HASH_ALGO_NAMES or value.startswith(("sha1", "md5"))


def ima_seal_params(cmd: kcmd.KernelCmdline | None) -> ImaSealParams:
    """Kernel parameters on the measured command line that keep IMA from extending PCR 10 at boot or weaken the
    boot_aggregate seal (names compared as the kernel does: '-' equals '_')."""
    out = ImaSealParams()
    if cmd is None:
        return out
    kdump = cmd.has("elfcorehdr")
    left, sysctls = _SEAL_LINE_LIMIT, None
    for k, v in cmd.params:
        tok = k if v is None else f"{k}={v}"
        left -= len(tok) + 1
        if left < 0:
            out.weakens.append(f"{tok[:60]}: not judged, nor is what follows it - the measured line is far longer than the "
                               f"{kcmd.X86_COMMAND_LINE_SIZE - 1} bytes the kernel keeps")
            break
        if k == "initcall_blacklist":
            entries = [e for e in (v or "").split(",") if e]
            ima_hit = [e for e in entries if e in _IMA_INITCALLS or e.startswith(("init_ima", "ima_", "integrity_"))]
            tpm_hit = [e for e in entries if e not in ima_hit and any(h in e.lower() for h in _TPM_DRIVER_HINTS)]
            dep_hit = [e for e in entries if e in IMA_DEPENDENCY_INITCALLS]
            if ima_hit:
                out.disables.append(f"{tok}: blacklists {_names(ima_hit)} - IMA never initializes (Linux 7.x runs "
                                    "init_ima from the LSM late initcall security_initcall_late; older kernels register "
                                    "init_ima itself), so PCR 10 receives no boot_aggregate at boot")
            if tpm_hit:
                out.disables.append(f"{tok}: blacklists {_names(tpm_hit)} - the TPM driver is not registered when IMA "
                                    "initializes, so IMA runs in TPM-bypass and never extends PCR 10 at boot")
            if dep_hit:
                out.disables.append(f"{tok}: blacklists {_names(dep_hit, reasons=True)} - IMA cannot extend the TPM at boot "
                                    f"without {'it' if len(dep_hit) == 1 else 'them'}, so PCR 10 receives no "
                                    "boot_aggregate at boot")
            other = [e for e in entries if e not in HARMLESS_INITCALLS and e not in ima_hit + tpm_hit + dep_hit]
            security = [e for e in other if security_initcall_reason(e) is not None]
            unknown = [e for e in other if e not in security]
            if security:
                if sysctls is None:                                   # {sysctl: its measured values}, once per line
                    sysctls = {s: cmd.sysctl(s.replace(".", "/")) for s in SYSCTL_REGISTRARS}
                lost = [f"sysctl.{s}={x}" for s, regs in SYSCTL_REGISTRARS.items() if set(regs) & set(security)
                        for x in sysctls[s][:_SHOWN + 1]]
                finding = (f"{tok}: blacklists {_names(security, reasons=True)} - security-relevant: the kernel skips a "
                           "blacklisted initcall entirely, so what it sets up or registers is missing on this boot"
                           + (f"; the measured {_names(lost)} {'is' if len(lost) == 1 else 'are'} never applied "
                              "('parameter not found')" if lost else ""))
                out.protected_only.append(finding)
                out.security_initcalls.append(finding)
            if unknown and not (ima_hit or tpm_hit or dep_hit):       # else the parameter is already a worse finding
                out.protected_only.append(
                    f"{tok}: blacklists {_names(unknown)} - not an initcall TGOS knows to be harmless (only "
                    f"{', '.join(sorted(HARMLESS_INITCALLS))} are accepted); a blacklisted initcall can keep a security "
                    "subsystem from initializing")
            if not (other or ima_hit or tpm_hit or dep_hit):
                out.ignored.append(f"{tok}: " + (f"blacklists only {_names(entries)} (CPU-frequency or firmware-"
                                                 "framebuffer drivers, AF_ALG) - no effect on IMA, the TPM or the IOMMU"
                                                 if entries else "names no initcall - no effect"))
        elif k == "driver_async_probe":
            names = [e for e in (v or "").split(",") if e]
            if any(n == "*" or any(h in n.lower() for h in _TPM_DRIVER_HINTS) for n in names):
                out.disables.append(f"{tok}: probes the TPM driver asynchronously - it can register after IMA initializes "
                                    "(IMA then runs in TPM-bypass and never extends PCR 10 at boot)")
            else:
                out.protected_only.append(f"{tok}: asynchronous driver probing has no place on the protected entry")
        elif k == "ima" and (v or "").startswith("off"):
            (out.disables if kdump else out.weakens).append(
                f"{tok}: disables IMA in a kdump kernel" + (" - elfcorehdr= on this line makes is_kdump_kernel() true, "
                                                             "so PCR 10 receives no boot_aggregate" if kdump else
                                                             " (ignored without elfcorehdr=, but never needed)"))
        elif k == "elfcorehdr":
            out.weakens.append(f"{tok}: declares a kdump capture kernel (is_kdump_kernel()), in which ima=off is honored "
                               "- never part of a normal boot")
        elif k == "ima_hash" and not _ima_hash_accepted(v or ""):
            out.ignored.append(f"{tok}: no effect - the kernel rejects it (hash_setup(): match_string() against "
                               "hash_algo_name[] is an exact, case-sensitive strcmp; the 'ima' template accepts only a "
                               "sha1/md5 prefix) and IMA keeps CONFIG_IMA_DEFAULT_HASH (sha256 on the TGOS kernel)")
        elif k == "ima_hash" and (v or "") not in IMA_SEAL_HASHES:
            out.weakens.append(f"{tok}: IMA's boot_aggregate is no longer a SHA-256/384/512 digest of PCR 0-9 (in the "
                               "SHA-1 bank it covers PCR 0-7 only, so PCR 8/9 are not sealed)")
        elif k == "ima_template" and v == "ima":
            out.weakens.append(f"{tok}: the legacy 'ima' template records a SHA-1 boot_aggregate over PCR 0-7 only")
        elif k == "ima_template_fmt" and (v or "").split("|", 1)[0] not in ("d-ng", "d-ngv2"):
            out.weakens.append(f"{tok}: a custom template whose first field is not d-ng/d-ngv2 does not record a SHA-2 "
                               "boot_aggregate the verifier can use")
        elif k == "evm" and (v or "").startswith("fix"):
            out.weakens.append(f"{tok}: EVM fix mode lets security.evm be rewritten regardless of integrity status")
    return out


# --- PCR 7 SPDM device authorities in SB-2 (round 4, FF3-8) ----------------------------------------------------------
def device_authority_warning(mb: MeasuredBoot | None, wk=None) -> str | None:
    """SB-2 WARN text for SPDM device authorities (TCG PFP 1.06 EV_EFI_SPDM_DEVICE_AUTHORITY, 'devdb'), else None.
    They verified a device's SPDM identity, not the boot chain, so they are not boot authorities (SB-2/K-1 never count
    them) and never a failure; Epic has not said whether it accepts them, so SB-2 shows them as a WARN, like option-ROM
    authorities. The SPDM device policy ('devdb' contents) alone is configuration, like 'db', and warrants no WARN."""
    auths = list(getattr(mb, "device_authorities", None) or [])
    if not auths:
        return None
    names = []
    for a in auths:
        k = wk.match(a.spki_sha256) if wk is not None and a.spki_sha256 else None
        who = k.name if k is not None else (a.subject or f"{a.kind} authority ({len(a.raw_data)} bytes)")
        names.append(f"#{a.index} {who}" + ("" if k is not None and k.epic_listed else " (not a well-known key)"))
    policy = list(getattr(mb, "spdm_device_policy", None) or [])
    return ("SPDM device authorities (PCR 7, TCG PFP 1.06): " + "; ".join(names)
            + (f" (device signature database: {'; '.join(policy)})" if policy else "")
            + ". They verified a device's SPDM identity against the firmware's device signature database 'devdb', not "
              "the boot chain, and are not counted as boot authorities; Epic has not said whether it accepts them.")


# --- Remediation for the problems this module produces (round 4; interface for the MB-2/K-1 remediation, FF3-9) -------
_R_PRESHIM = ("Boot TGOS directly: start it from its own firmware boot entry (first in the boot order), not through "
              "firmware setup or the one-time boot menu - if you used one, reboot once without it. If this happens on "
              "every boot, a boot option earlier in the boot order runs and returns to the firmware (for example removable "
              "media or a network boot loader): remove it or move TGOS before it. If the detail shows a path Fv(...)/FvFile(...) "
              "on every boot, the program comes from this PC's own firmware, for example the Absolute/Computrace agent of "
              "business laptops: look for it in firmware setup under Security and disable it; if that is not possible, this PC "
              "cannot meet the requirement. What ran before shim cannot be identified from PCR 4, so such a boot is not accepted.")
_R_MOKMANAGER = ("shim ran MokManager on this boot because a MOK request was pending (mokutil --import, --delete, "
                 "--password, --disable-validation and similar), and TGOS does not list that MokManager build. Reboot "
                 "once: MokManager deletes the request variables when it runs, so the next boot goes from shim straight "
                 "to GRUB. If it appears on every boot, something re-creates the request: check `mokutil --list-new` and "
                 "`mokutil --list-delete`, and withdraw it with `sudo mokutil --revoke-import` / `sudo mokutil "
                 "--revoke-delete`.")
# KI-607, D-499: ostree and grub2-mkconfig wrote the menu of an old installation, and bootupd 0.3 stops at its link before it updates anything (KI-233).
# First whether the new GRUB fits: systemd takes that program's no for a skipped unit and not for an error, and the old GRUB would go on with the new menu.
OLD_MENU_COMMAND = ("sudo /usr/libexec/tgos/tgos-boot-loader-room && "
                    "sudo bootupctl migrate-static-grub-config && sudo systemctl restart bootloader-update.service")
R_OLD_MENU = ("On a PC that was installed with an older Bazzite and changed to TGOS later, bootupd may never have updated GRUB: it stops where "
              "/boot/grub2/grub.cfg is a link, and `systemctl status bootloader-update.service` shows that it failed. "
              f"`{OLD_MENU_COMMAND}` replaces the link and then brings this version's GRUB; restart after it. It changes nothing when the EFI partition is too full, and says so. If it ends with another error, the firmware may lack Microsoft UEFI CA 2023, "
              "without which bootupd writes no boot file at all: `fwupdmgr refresh` and then `fwupdmgr update`, a firmware update from the PC's maker or Windows Update can add it. With BitLocker or an encrypted disk, have the recovery key or passphrase ready first. Then run the command again.")
_R_GRUB_UNLISTED = ("The ESP holds a GRUB build (its Authenticode SHA-256 is named in the detail) that this appraiser's "
                    "GRUB allowlist does not list. bootupd updates the ESP's GRUB but never downgrades it, so after a "
                    "rollback (bootc rollback, an older entry in the boot menu, greenboot's fallback) the ESP keeps the "
                    "newer GRUB, which the older deployment's allowlist does not know. Local status (TGOS 0.1.2 and later) "
                    "also accepts the builds listed by every installed TGOS deployment and by "
                    "/etc/tgos/grub-allowlist.d/*.json: boot the newest deployment or update TGOS so that a deployment "
                    "that lists the build is installed. A remote verifier needs the build in its "
                    "data/reference/grub-allowlist.json. Only ever list a build that tools/refvalues.py add-grub verified "
                    "from the signed grub2-efi package. " + R_OLD_MENU)
_R_NO_LIST = ("A list of accepted boot programs (data/reference/shim-allowlist.json or grub-allowlist.json) is missing or empty where this check was made. Without it "
              "no PC passes, and that says nothing about this one. At a verifier, whoever runs it has to put a whole copy from the TGOS package there and start the "
              "verifier again. If this PC checked itself, install the TGOS update and restart.")
_R_DIRECT = ("Boot TGOS through its boot menu (shim -> GRUB -> kernel). A kernel or UKI that shim starts directly from a "
             "firmware boot entry with load options (GRUB skipped) is not accepted: make the firmware's TGOS boot entry "
             "start \\EFI\\fedora\\shimx64.efi without load options (`sudo bootupctl update` restores TGOS's entry).")
_R_PATH = ("Boot a TGOS boot menu entry: GRUB must load the kernel itself (shim verifies it) and nothing else may be started "
           "on the way. If the ESP's boot files are damaged, `sudo bootupctl update` restores them.")
_R_AFTER_KERNEL = ("Reboot cleanly into a TGOS boot menu entry. PCR 4 measurements after the kernel's are post-boot "
                   "extensions (treated as tampering) or a second boot attempt; if this repeats on a clean boot, find the "
                   "software that extends PCR 4 after boot.")
_R_ACTION_ON_PATH = ("An application on the boot path returned to the firmware and the firmware started another boot "
                     "option. Reboot; if it repeats, restore the boot loader (`sudo bootupctl update`) and check the "
                     "firmware boot order.")
_R_BOOT_ATTEMPT = ("Reboot cleanly into a TGOS boot menu entry. A firmware boot-attempt marker after the first boot "
                   "application means that an application returned to the firmware and another boot option ran, or that "
                   "PCR 4 was extended after boot (treated as tampering). If it repeats, restore the boot loader (`sudo "
                   "bootupctl update`) and check the firmware boot order.")
_R_MOK_MISSING = ("shim's PCR 14 measurements of MokList/MokListX are missing although shim started GRUB: the event log is "
                  "incomplete or was altered (shim stops a Secure Boot boot when it cannot measure them). Reboot cleanly "
                  "into TGOS; if it repeats, report the event log.")
_R_NOT_GRUB = ("Boot TGOS through its GRUB boot menu entries: GRUB must load the kernel with one 'linux' command, paired "
               "with its kernel command line in PCR 8; a kernel started any other way is not accepted.")
_R_PCR9 = ("The PCR 9 log does not match a GRUB boot of the measured kernel. Reboot cleanly through TGOS's GRUB menu; if it "
           "repeats, the event log does not belong to this boot.")
_R_SHIM_VALIDATION = ("Re-enable shim's image validation: `sudo mokutil --enable-validation`, confirm it in MokManager on "
                      "the next boot, then boot TGOS. If this PC's disk is encrypted, have its passphrase ready first.")
_R_DEBUG_MODE = "Turn the firmware's debugger / debug mode off in firmware setup: Secure Boot guarantees do not hold while it is on."
_R_MOKPOLICY = ("shim logged its MokPolicy variable into PCR 14 in a form TGOS cannot accept (the detail says why). TGOS "
                "accepts MokPolicy 0x00 or 0x01 (MOK_POLICY_REQUIRE_NX) directly after shim's MokListTrusted measurement, "
                "from a listed shim build that logs it there. MokPolicy is a boot-services-only UEFI variable (GUID "
                "605dab50-e046-4300-abb6-3dd810dd8b23) that mokutil cannot change: remove it, or set it to 0 or 1, with "
                "the tool that set it, e.g. from the UEFI shell `dmpstore -d MokPolicy -guid "
                "605dab50-e046-4300-abb6-3dd810dd8b23`. If the detail says it is in place of MokListTrusted, shim did "
                "not measure MokListTrusted because the MokListTrusted variable exists (`mokutil --untrust-mok`); `sudo "
                "mokutil --trust-mok` (confirmed in MokManager on the next boot) makes shim measure it again, and also "
                "lets the kernel trust your enrolled MOK keys again. If this PC's disk is encrypted, have its passphrase ready first.")
_R_REVOKED = ("A program or driver that Microsoft revoked in dbx was measured on this boot (the detail names its PCR, its "
              "event and its Authenticode SHA-256). shim measures an image before it checks it (shim 16.1 verify.c), and "
              "firmware may too, so it either ran because this PC's dbx lacks the revocation, or it was refused and the "
              "firmware went on to the next boot option. Boot TGOS's own entry (shim -> GRUB -> kernel; `sudo bootupctl "
              "update` restores its boot files), take the revoked program out of the boot order and the ESP (for PCR 2: "
              "the device or the driver that the firmware loaded), and bring the firmware's dbx up to date (`fwupdmgr "
              "update`, Windows Update or a firmware update). If the detail says that an allowlist lists it, that "
              "allowlist is out of date and the entry must be removed from it. With BitLocker or an encrypted disk, have the recovery key or passphrase ready first.")
_R_DBX_MISSING = ("This appraiser has no copy of Microsoft's dbx list (src/tgos/status/dbxlist.py is empty), so it cannot "
                  "tell a revoked boot program from another. Reinstall TGOS or the verifier, or regenerate the list with "
                  "tools/gen-dbx-list.py.")
_R_ANOMALY = ("Reboot cleanly into a TGOS boot menu entry. The event log shows measurements that the boot components never "
              "make in that place (extended after boot, relabeled, duplicated or out of order); a boot whose log shows "
              "them is treated as tampering. If it repeats on a clean boot, report the event log (`sudo tgos status "
              "--json`) as a TGOS issue.")
# Kernel parameters ima_seal_params() reports; a finding starts with the parameter token, then ': ' (checks.py prefixes
# findings with '...: ' and joins them with '; ').
_SEAL_FINDING = re.compile(r"(?:^|: |; )((?:initcall_blacklist|driver_async_probe|elfcorehdr|ima_template_fmt|ima_template"
                           r"|ima_hash|ima|evm)(?:=[^\s;]*?)?): ")
_ANOMALY_PHRASES = ("post-boot", "relabeled", "after the PCR 7 separator", "second EV_SEPARATOR", "kernel_cmdline-like",
                    "matches no string", "undecodable PCR 7", "kernel loads in PCR 8", "not immediately followed in PCR 8",
                    "control may have passed", "both a GRUB kernel load", "duplicate", "data contradicts digest",
                    "cannot be evaluated", "after the first boot application")


def boot_problem_remediation(problem: str) -> str | None:
    """Specific remediation for an MB-2/K-1 problem string that measured.py produced (also inside the joined and
    prefixed texts checks.py builds from them), else None. The first matching kind wins; the order puts the most
    specific and most actionable first."""
    p = re.sub("logged as '[^']*'", "", problem or "")                  # a path there says nothing about the kind
    if P_REVOKED in p:
        return _R_REVOKED
    if P_DBX_MISSING in p:
        return _R_DBX_MISSING
    if P_NO_LIST in p:
        return _R_NO_LIST
    if P_PRESHIM in p:
        return _R_PRESHIM
    if P_MOKMANAGER in p:
        return _R_MOKMANAGER
    if P_GRUB_ROLLBACK in p:
        return _R_GRUB_UNLISTED
    if P_DIRECT in p:
        return _R_DIRECT
    if "MokSBState" in p:
        return _R_SHIM_VALIDATION
    if P_MOKPOLICY in p:
        return _R_MOKPOLICY
    if "UEFI Debug Mode" in p:
        return _R_DEBUG_MODE
    tokens = list(dict.fromkeys(m.group(1) for m in _SEAL_FINDING.finditer(p)))
    if tokens:
        return ("Remove " + ", ".join(tokens) + " from TGOS's boot entries: " + "; ".join(
            kcmd.kargs_delete_command(t) for t in tokens) + " (spelled as 'rpm-ostree kargs' lists it), then "
            "reboot. TGOS never sets these parameters and the protected entry needs none of them.")
    if P_ACTION_AFTER_KERNEL in p or P_APPS_AFTER_KERNEL in p:
        return _R_AFTER_KERNEL
    if P_ACTION_ON_PATH in p:
        return _R_ACTION_ON_PATH
    if "another boot attempt followed" in p:
        return _R_BOOT_ATTEMPT
    if P_NO_GRUB in p or P_NO_KERNEL in p or P_LOADER_AS_KERNEL in p or P_GRUB_UNLISTED in p:
        return _R_PATH
    if P_MOK_MISSING in p:
        return _R_MOK_MISSING
    if P_NOT_GRUB_LOADED in p:
        return _R_NOT_GRUB
    if P_PCR9_STUB in p or P_PCR9_FILES in p:
        return _R_PCR9
    if any(a in p for a in _ANOMALY_PHRASES):
        return _R_ANOMALY
    return None
