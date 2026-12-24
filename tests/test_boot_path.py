"""Boot-path reference values, authority roles and the label-independent log grammar.

Review findings closed here: policy-5 (no firmware 'db' authority required, first-stage loader not identified),
policy-7 (shim's built-in vendor_db counted as user MOKs), policy-9 (option-ROM authorities fail K-1/SB-2) and
eventlog-1 part 2 (policy facts chosen by event types / GRUB prefixes / PCR 14 names that the digests do not cover).

Genuine data: tests/vectors/fc45-{generic,uki} (swtpm vTPM + OVMF Secure Boot; shim -> GRUB and shim -> UKI) and the real
Fedora 45 shim-x64-16.1-7 shimx64.efi those VMs booted (tests/fixtures/shim; byte-identical to the copy in the pinned
Bazzite image). Every attack is applied to the genuine logs the way root or non-enforcing firmware produces it (extend +
append, an extra boot application, or a relabelled type/prefix/name, which leaves every digest - and so the replay -
unchanged) and must now fail closed, while the genuine vector keeps passing. Evaluation is local with the log bound,
i.e. the TPM holds exactly the replay of the log under test.
"""
from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import importlib.util
import json
import struct
import sys
from pathlib import Path

import lab_files
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from tgos.eventlog import tcg, uefi
from tgos.evidence import REQUIRED_BOUND_PCRS
from tgos.policy import measured
from tgos.policy.checks import FAIL, PASS, WARN, EvalContext, RuntimeState, eac_v2_verdict, evaluate
from tgos.policy.wellknown import DEFAULT_DIR, DEFAULT_SHIM_ALLOWLIST, ShimAllowlist, WellKnownKeys

ROOT = Path(__file__).resolve().parents[1]
VEC = ROOT / "tests" / "vectors"
SHIM_GZ = ROOT / "tests" / "fixtures" / "shim" / "fedora-45-shim-x64-16.1-7.shimx64.efi.gz"
SHIM_FILE_SHA256 = "351e131d3c4a636704e9cae7d1296baf8a05beca9922cfebbfa48933c9bf1ad3"
SHIM_AUTHENTICODE = "9d5c8223265f3119cbc44155abbb58717e998338f41a4edeacb4b0b94357821f"
WK = WellKnownKeys.load()
KERNEL_LSM = "lockdown,capability,yama,selinux,bpf,landlock,ipe,ima,evm"   # runtime.txt of both vectors
ALMA_VENDOR_DB = (("9dd8a2ac-0977-4aef-99a0-e794fd2a31fe", "almalinux-ev-codesign-sectigo-2022"),
                  ("33d81fe3-5ec0-44f8-ab02-c9da554f63d8", "almalinux-ev-codesign-sslcom-2022"),
                  ("50413300-1ac7-49da-b755-bb0d93e634b6", "almalinux-secure-boot-ca"))
ALMA_SHIM_AUTHENTICODE = "c84e8605b1b2f69d7f09dbc09aebffba0fa4beb1a50f87f60b08876be05cd884"   # AlmaLinux 8/9/10 shim 16.1
ALMA_SHIM_IN_LAB = Path("/srv/tgos-lab/keys-src/almalinux/shim-x64-20261202T201416Z-644741/root/boot/efi/EFI/almalinux/shimx64.efi")

_spec = importlib.util.spec_from_file_location("refvalues_tool", ROOT / "tools" / "refvalues.py")
refvalues = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = refvalues      # Python 3.13: @dataclass looks its own module up in sys.modules
_spec.loader.exec_module(refvalues)


# --- log surgery (records keep their digests unless rebuilt) ----------------------------------------------------------
def split(raw: bytes) -> tuple[bytes, list[bytes]]:
    """Spec ID header and the TCG_PCR_EVENT2 records; recs[i - 1] is tcg.parse's event #i."""
    pos = 32 + struct.unpack_from("<I", raw, 28)[0]
    head, recs = raw[:pos], []
    while pos + 12 <= len(raw):
        p = pos + 12
        for _ in range(struct.unpack_from("<I", raw, pos + 8)[0]):
            p += 2 + {0x0004: 20, 0x000B: 32}[struct.unpack_from("<H", raw, p)[0]]
        end = p + 4 + struct.unpack_from("<I", raw, p)[0]
        recs.append(raw[pos:end])
        pos = end
    return head, recs


def record(pcr: int, etype: int, data: bytes, payload: bytes | None = None) -> bytes:
    """An event as a measuring agent (or root extending the PCR) writes it: digests of `payload` (default: data)."""
    p = data if payload is None else payload
    digests = struct.pack("<H", 0x0004) + hashlib.sha1(p).digest() + struct.pack("<H", 0x000B) + hashlib.sha256(p).digest()
    return struct.pack("<III", pcr, etype, 2) + digests + struct.pack("<I", len(data)) + data


def boot_application(data: bytes, authenticode_hex: str) -> bytes:
    """A PCR 4 boot application as firmware or shim measures it: the image's Authenticode SHA-256 is the digest."""
    d = bytes.fromhex(authenticode_hex)
    return (struct.pack("<III", 4, tcg.EV_EFI_BOOT_SERVICES_APPLICATION, 2) + struct.pack("<H", 0x0004)
            + hashlib.sha1(d).digest() + struct.pack("<H", 0x000B) + d + struct.pack("<I", len(data)) + data)


def relabel(rec: bytes, etype: int | None = None, data: bytes | None = None) -> bytes:
    """Change what the digests do not cover (event type, event data) and keep the digests: replay is unchanged."""
    pcr, old_type, count = struct.unpack_from("<III", rec, 0)
    p = 12
    for _ in range(count):
        p += 2 + {0x0004: 20, 0x000B: 32}[struct.unpack_from("<H", rec, p)[0]]
    new_data = rec[p + 4:] if data is None else data
    return (struct.pack("<III", pcr, old_type if etype is None else etype, count) + rec[12:p]
            + struct.pack("<I", len(new_data)) + new_data)


def var_data(guid: str, name: str, data: bytes) -> bytes:
    return uefi.guid_bytes(guid) + struct.pack("<QQ", len(name), len(data)) + name.encode("utf-16-le") + data


def image_event(path: str) -> bytes:
    fp = path.encode("utf-16-le") + b"\x00\x00"
    dp = bytes([4, 4]) + struct.pack("<H", 4 + len(fp)) + fp + bytes([0x7F, 0xFF, 4, 0])
    return struct.pack("<QQQQ", 0x1000, 0x2000, 0, len(dp)) + dp


def esl(owner: str, der: bytes) -> bytes:
    size = 16 + len(der)
    return uefi.guid_bytes(uefi.EFI_CERT_X509_GUID) + struct.pack("<III", 28 + size, 0, size) + uefi.guid_bytes(owner) + der


def raw_log(vm: str = "fc45-generic") -> bytes:
    return (VEC / vm / "eventlog.bin").read_bytes()


def index_of(raw: bytes, pred) -> int:
    return next(e.index for e in tcg.parse(raw).events if pred(e))


def is_authority(e, name: str) -> bool:
    return e.pcr == 7 and e.type == tcg.EV_EFI_VARIABLE_AUTHORITY and e.decoded.name == name


def mok_vars(vm: str = "fc45-generic", **over) -> dict[str, bytes]:
    mv = {n: (VEC / vm / "mok" / n).read_bytes() for n in ("MokListRT", "MokListXRT", "MokListTrustedRT")}
    mv.update(over)
    return mv


def wk_der(key_id: str) -> bytes:
    entry = next(x for x in json.loads((DEFAULT_DIR / "index.json").read_text())["keys"] if x["id"] == key_id)
    return x509.load_pem_x509_certificate((DEFAULT_DIR / entry["file"]).read_bytes()).public_bytes(serialization.Encoding.DER)


def rogue_der() -> bytes:
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "attacker db key")])
    now = dt.datetime.now(dt.timezone.utc)
    return (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(7)
            .not_valid_before(now).not_valid_after(now + dt.timedelta(days=1)).sign(key, hashes.SHA256())
            .public_bytes(serialization.Encoding.DER))


def protected_args() -> str:
    lines = (ROOT / "data" / "protected-kargs.conf").read_text().splitlines()
    return " ".join(t for line in lines for t in line.split("#", 1)[0].split()).replace("@LSM@", KERNEL_LSM)


def protected_runtime(body: str) -> RuntimeState:
    """What an honest Protected Gaming Mode boot of the lab VM reports (local mode)."""
    from pm2_support import enforcement_ok          # round 4, D-009: PM-2's runtime facts of an honest boot
    return RuntimeState(kernel_release="7.2.11-300.fc45.x86_64", os_id="fedora", os_version="45",
                        proc_cmdline="BOOT_IMAGE=" + body, lockdown="integrity", lsm=KERNEL_LSM.split(","),
                        sig_enforce=True, kexec_load_disabled=1, tainted=0, iommu_groups=6,
                        iommu_domain_types=["DMA-FQ"] * 6, dmar_or_ivrs_present=True, selinux="enforcing",
                        ptrace_scope=1, unprivileged_bpf_disabled=1, kptr_restrict=1, perf_event_paranoid=2,
                        randomize_va_space=2, secure_boot_efivar=1, setup_mode_efivar=0, tpm_present=True,
                        tpm_version=2, eventlog_present=True, virtualization="kvm", cpu_vendor="GenuineIntel",
                        cpu_flags=["smep", "smap", "umip"], **enforcement_ok(body))


def protected_boot() -> tuple[bytes, str]:
    """The genuine GRUB vector as an honest Protected Gaming Mode boot: GRUB's `linux` command and the kernel command
    line it measures both carry the protected arguments (digests recomputed exactly as GRUB computes them)."""
    raw = raw_log()
    head, recs = split(raw)
    log = tcg.parse(raw)
    lin = next(e for e in log.by_pcr(8) if e.text().startswith("grub_cmd: linux "))
    kc = next(e for e in log.by_pcr(8) if e.text().startswith("kernel_cmdline: "))
    genuine = kc.text()[len("kernel_cmdline: "):]
    assert lin.text() == "grub_cmd: linux " + genuine          # GRUB's command body == "linux " + its argv
    body = genuine + " " + protected_args()
    recs[lin.index - 1] = record(8, tcg.EV_IPL, b"grub_cmd: linux " + body.encode() + b"\x00", b"linux " + body.encode())
    recs[kc.index - 1] = record(8, tcg.EV_IPL, b"kernel_cmdline: " + body.encode() + b"\x00", body.encode())
    return head + b"".join(recs), body


def evaluate_log(raw: bytes, rt: RuntimeState | None = None, mv: dict[str, bytes] | None = None):
    log = tcg.parse(raw)
    mb = measured.interpret(log, bound_pcrs=set(REQUIRED_BOUND_PCRS))
    mv = mok_vars() if mv is None else mv
    ctx = EvalContext(mode="local", log_bound=True, mok_binding=measured.bind_mok_variables(mb, mv), mok_variables=mv)
    checks = evaluate(mb, rt or protected_runtime(mb.kernel_cmdline.raw if mb.kernel_cmdline else ""), WK, ctx)
    return mb, {c.id: c for c in checks}, eac_v2_verdict(checks)["state"]


def shim_bytes() -> bytes:
    data = gzip.decompress(SHIM_GZ.read_bytes())
    assert hashlib.sha256(data).hexdigest() == SHIM_FILE_SHA256
    return data


# === policy-5: reference values for the first-stage loader =========================================================
@pytest.mark.parametrize("vm", ["fc45-generic", "fc45-uki"])
def test_authenticode_of_the_real_shim_is_the_vectors_first_pcr4_application(vm):
    """The PCR 4 digest firmware extended for the first boot application is the Authenticode SHA-256 of the real
    Fedora 45 shimx64.efi (not its file SHA-256) - the proof that refvalues.py computes what firmware measures."""
    digest = refvalues.authenticode_digest(shim_bytes()).hex()
    assert digest == SHIM_AUTHENTICODE and digest != SHIM_FILE_SHA256
    first = next(e for e in tcg.parse(raw_log(vm)).by_pcr(4) if e.type == tcg.EV_EFI_BOOT_SERVICES_APPLICATION)
    assert first.digests["sha256"].hex() == digest
    mb = measured.interpret(tcg.parse(raw_log(vm)), bound_pcrs=set(REQUIRED_BOUND_PCRS))
    assert mb.boot_apps[0].sha256 == digest and mb.boot_apps[0].index == first.index


def test_both_microsoft_signatures_sign_exactly_this_authenticode_digest():
    data = shim_bytes()
    sigs = refvalues.embedded_signatures(data)
    assert {s.chain_to for s in sigs} == {"microsoft-uefi-ca-2011", "microsoft-uefi-ca-2023"}
    for s in sigs:
        assert s.verified and not s.problems and s.digest_alg == "sha256"
        assert s.signed_digest.hex() == SHIM_AUTHENTICODE        # what Microsoft signed is what firmware measured
    assert refvalues.microsoft_signed(refvalues.describe_image(data)) == ["microsoft-uefi-ca-2011", "microsoft-uefi-ca-2023"]


def test_authenticode_excludes_checksum_and_signatures_but_covers_code_and_overlay():
    data = bytearray(shim_bytes())
    lay = refvalues.pe_layout(bytes(data))
    base = refvalues.authenticode_digest(bytes(data))
    resigned = bytearray(data)
    resigned[lay.checksum_off:lay.checksum_off + 4] = b"\xde\xad\xbe\xef"           # CheckSum is skipped
    extra = struct.pack("<IHH", 16, 0x0200, 0x0002) + b"\x30" * 8                    # one more WIN_CERTIFICATE
    off, size = lay.cert_table
    struct.pack_into("<II", resigned, lay.cert_dir_off, off, size + len(extra))       # cert directory entry is skipped
    resigned += extra                                                                # ... and so is the table itself
    assert refvalues.authenticode_digest(bytes(resigned)) == base
    name, ptr, rsize = max(lay.sections, key=lambda s: s[2])
    patched = bytearray(data)
    patched[ptr + rsize // 2] ^= 0x01                                                # section data is covered
    assert refvalues.authenticode_digest(bytes(patched)) != base
    assert off + size == len(data)                                                   # the table ends the file
    unsigned = bytearray(data[:off])                                                 # strip the signatures ...
    struct.pack_into("<II", unsigned, lay.cert_dir_off, 0, 0)
    assert refvalues.authenticode_digest(bytes(unsigned)) == base
    assert refvalues.authenticode_digest(bytes(unsigned) + b"overlay") != base       # ... appended data is covered


def test_shim_allowlist_holds_only_verified_microsoft_signed_builds():
    allow = ShimAllowlist.load()
    assert len(allow) >= 10 and allow.match(SHIM_AUTHENTICODE).label == "Fedora 45 shim-x64 16.1-7"
    assert not refvalues.verify_allowlist(DEFAULT_SHIM_ALLOWLIST)
    doc = json.loads(DEFAULT_SHIM_ALLOWLIST.read_text())
    distros = {e["distro"] for e in doc["entries"]}
    assert {"Fedora", "Universal Blue Bazzite", "Ubuntu", "Debian", "openSUSE", "openSUSE Leap / SUSE", "Rocky Linux",
            "AlmaLinux"} <= distros
    bazzite = [e for e in doc["entries"] if e["distro"] == "Universal Blue Bazzite"]
    assert [e["authenticode_sha256"] for e in bazzite] == [SHIM_AUTHENTICODE]
    assert any(f["sha256"] == SHIM_FILE_SHA256 for f in bazzite[0]["files"])
    for e in doc["entries"]:
        assert e["microsoft_signed_under"] and e["package_sha256"] and e["package_url"] and e["files"]


def test_missing_allowlist_fails_closed(tmp_path):
    wk = WellKnownKeys.load(DEFAULT_DIR, shim_allowlist=tmp_path / "absent.json")
    raw, _ = protected_boot()
    mb = measured.interpret(tcg.parse(raw), bound_pcrs=set(REQUIRED_BOUND_PCRS))
    mv = mok_vars()
    ctx = EvalContext(mode="local", log_bound=True, mok_binding=measured.bind_mok_variables(mb, mv), mok_variables=mv)
    k1 = {c.id: c for c in evaluate(mb, protected_runtime(mb.kernel_cmdline.raw), wk, ctx)}["K-1"]
    assert k1.status == FAIL and "unknown first-stage boot application" in k1.detail
    assert "allowlist unavailable: absent.json (missing)" in k1.detail, "its name, and no path (RB-6)"


def test_genuine_and_protected_boots_still_pass():
    mb, c, verdict = evaluate_log(raw_log(), rt=None)
    assert c["K-1"].status == PASS and "Fedora 45 shim-x64 16.1-7" in c["K-1"].detail
    assert "Microsoft Corporation UEFI CA 2011" in c["K-1"].detail
    assert c["SB-2"].status == PASS and c["SB-3"].status == PASS and c["MB-2"].status == PASS
    assert [a.index for a in mb.boot_apps] == [31, 37, 103] and mb.anomalies == []
    raw, _ = protected_boot()
    mb, c, verdict = evaluate_log(raw)
    assert verdict == "met_on_virtual_tpm", [(i, x.status, x.detail[:100]) for i, x in c.items() if x.status not in (PASS, WARN)]
    uki = measured.interpret(tcg.parse(raw_log("fc45-uki")), bound_pcrs=set(REQUIRED_BOUND_PCRS))
    assert WK.shims.match(uki.boot_apps[0].sha256) and uki.anomalies == []


def _preloader_logs() -> dict[str, bytes]:
    """policy-5 E3: firmware reports SecureBoot=1 but verifies nothing ('Always Execute'), so it logs no 'db' authority;
    an unsigned pre-loader runs first and chainloads the genuine shim (which then verifies GRUB and the kernel)."""
    raw, _ = protected_boot()
    head, recs = split(raw)
    db_idx = index_of(raw, lambda e: is_authority(e, "db"))
    shim_idx = index_of(raw, lambda e: e.pcr == 4 and e.type == tcg.EV_EFI_BOOT_SERVICES_APPLICATION)
    db_rec = recs[db_idx - 1]
    pre = record(4, tcg.EV_EFI_BOOT_SERVICES_APPLICATION, image_event("\\EFI\\evil\\preloader.efi"), b"unsigned preloader image")
    out = {}

    def build(insert: list[bytes], drop_db: bool = True) -> bytes:
        r = list(recs)
        r[shim_idx - 1:shim_idx - 1] = insert
        if drop_db:
            r.remove(db_rec)
        return head + b"".join(r)

    out["non-enforcing firmware + pre-loader"] = build([pre])
    # E3b: the pre-loader is installed as \EFI\fedora\shimx64.efi (device paths are not hashed) and logs the genuine
    # 'db: Microsoft UEFI CA 2011' authority itself - this defeats a fix that only requires a db authority.
    named = record(4, tcg.EV_EFI_BOOT_SERVICES_APPLICATION, image_event("\\EFI\\fedora\\shimx64.efi"), b"unsigned preloader image")
    out["pre-loader named shimx64.efi logging a db authority"] = build([named, db_rec])
    # The pre-loader's measurement relabelled so a type-based parser skips it (types are not hashed).
    out["pre-loader relabelled EV_POST_CODE"] = build([relabel(pre, etype=tcg.EV_POST_CODE)])
    out["pre-loader relabelled as the boot-option action"] = build(
        [relabel(pre, etype=tcg.EV_EFI_ACTION, data=b"Calling EFI Application from Boot Option")])
    # db authority present: a first stage that firmware accepted but that is not a listed shim build (e.g. another
    # Microsoft-signed loader that chains shim) is still not allowed before shim.
    out["db authority present, first stage not an allowlisted shim"] = build([pre], drop_db=False)
    return out


@pytest.mark.parametrize("name", list(_preloader_logs()))
def test_unsigned_preloader_before_shim_fails_closed(name):
    raw = _preloader_logs()[name]
    mb, c, verdict = evaluate_log(raw)
    assert WK.shims.match(mb.boot_apps[0].sha256) is None and WK.shims.match(mb.boot_apps[1].sha256)
    assert c["K-1"].status == FAIL and "unknown first-stage boot application" in c["K-1"].detail
    assert "which nothing may precede" in c["K-1"].detail
    assert verdict == "not_met"


def test_missing_firmware_db_authority_fails_k1_and_dedup_is_handled():
    raw, _ = protected_boot()
    head, recs = split(raw)
    db_idx = index_of(raw, lambda e: is_authority(e, "db"))
    no_db = head + b"".join(r for i, r in enumerate(recs, 1) if i != db_idx)
    mb, c, verdict = evaluate_log(no_db)
    assert c["K-1"].status == FAIL and "no well-known boot CA" in c["K-1"].detail
    assert c["SB-2"].status == PASS and verdict == "not_met"      # the remaining authorities are all well-known
    # Firmware logs each authority once: here an option ROM verified by Microsoft UEFI CA 2011 before the separator
    # carried the only 'db: MS UEFI CA 2011' event, and shim's own verification was deduplicated.
    sep = index_of(raw, lambda e: e.pcr == 7 and e.type == tcg.EV_SEPARATOR)
    r = [x for i, x in enumerate(recs, 1) if i != db_idx]
    r.insert(sep - 1, recs[db_idx - 1])
    mb, c, verdict = evaluate_log(head + b"".join(r))
    assert c["K-1"].status == PASS and verdict == "met_on_virtual_tpm"


# === policy-9: option-ROM authorities ================================================================================
def _option_rom_authority() -> bytes:
    """'db' authority for the Microsoft Option ROM UEFI CA 2023 entry of the vector's own db (as firmware logs it after
    verifying a GPU GOP option ROM)."""
    db = next(e for e in tcg.parse(raw_log()).by_pcr(7)
              if e.type == tcg.EV_EFI_VARIABLE_DRIVER_CONFIG and e.decoded.name == "db")
    ent = next(ent for sl in uefi.parse_signature_lists(db.decoded.data) for ent in sl.entries
               if b"Microsoft Option ROM UEFI CA 2023" in ent.data)
    assert hashlib.sha256(ent.data).hexdigest() == "e5be3e64c6e66a281457ecdece0d6d0787577aad2a3a0144262c10c14ba8d8f1"
    return record(7, tcg.EV_EFI_VARIABLE_AUTHORITY,
                  var_data(uefi.EFI_IMAGE_SECURITY_DATABASE, "db", uefi.guid_bytes(ent.owner) + ent.data))


@pytest.mark.parametrize("where", ["after the PCR 7 separator", "before the PCR 7 separator"])
def test_option_rom_authority_warns_and_is_excluded_from_k1(where):
    raw, _ = protected_boot()
    head, recs = split(raw)
    sep = index_of(raw, lambda e: e.pcr == 7 and e.type == tcg.EV_SEPARATOR)
    recs.insert(sep if where.startswith("after") else sep - 1, _option_rom_authority())
    mb, c, verdict = evaluate_log(head + b"".join(recs))
    assert c["SB-2"].status == WARN and "option-ROM" in c["SB-2"].detail and "Option ROM UEFI CA 2023" in c["SB-2"].detail
    assert c["K-1"].status == PASS and "option-ROM authority not counted" in c["K-1"].detail
    assert verdict == "met_on_virtual_tpm"


def test_option_rom_ca_cannot_stand_in_for_the_boot_ca_and_unknown_or_hash_authorities_still_fail():
    raw, _ = protected_boot()
    head, recs = split(raw)
    db_idx = index_of(raw, lambda e: is_authority(e, "db"))
    swapped = list(recs)
    swapped[db_idx - 1] = _option_rom_authority()          # the only 'db' authority is the option-ROM CA
    mb, c, verdict = evaluate_log(head + b"".join(swapped))
    assert c["K-1"].status == FAIL and "no well-known boot CA" in c["K-1"].detail and verdict == "not_met"
    for payload, what in ((uefi.guid_bytes(uefi.MICROSOFT_OWNER_GUID) + rogue_der(), "unknown certificate"),
                          (uefi.guid_bytes(uefi.MICROSOFT_OWNER_GUID) + bytes(32), "db image hash")):
        r = list(recs)
        r.insert(db_idx, record(7, tcg.EV_EFI_VARIABLE_AUTHORITY, var_data(uefi.EFI_IMAGE_SECURITY_DATABASE, "db", payload)))
        mb, c, verdict = evaluate_log(head + b"".join(r))
        assert c["SB-2"].status == FAIL and c["K-1"].status == FAIL and verdict == "not_met", what


# === policy-7: shim's built-in vendor_db is not a set of user MOKs ==================================================
def alma_vendor_db() -> bytes:
    """AlmaLinux shim 16.1's vendor_db: one EFI_SIGNATURE_LIST per certificate with its own owner GUID."""
    return b"".join(esl(owner, wk_der(key_id)) for owner, key_id in ALMA_VENDOR_DB)


@pytest.mark.skipif(not lab_files.readable(ALMA_SHIM_IN_LAB), reason="AlmaLinux shim package only present in the tgos-lab distro")
def test_alma_vendor_db_is_the_real_shims_vendor_db():
    sec = refvalues._wellknown_tool().pe_sections(ALMA_SHIM_IN_LAB.read_bytes())[".vendor_cert"]
    a_size, _d_size, a_off, _d_off = struct.unpack_from("<IIII", sec, 0)
    assert sec[a_off:a_off + a_size] == alma_vendor_db()


def _alma_boot(moklist: bytes, authority_key: str = "almalinux-secure-boot-ca") -> tuple[bytes, dict[str, bytes]]:
    """A stock AlmaLinux-style boot: AlmaLinux's shim (the first PCR 4 application) mirrors its vendor_db wholesale into
    MokListRT and measures it into PCR 14; the shim authority that verified GRUB is a vendor_db entry (logged as
    'vendor_db'). Up to the audit of 2026-12-15 (SB-4) the vector's Fedora shim stayed in PCR 4: a boot that cannot
    happen, since that shim has no vendor_db, and SB-3 now accepts a vendor_db leaf only from the shim that carries it."""
    raw, _ = protected_boot()
    head, recs = split(raw)
    mok = index_of(raw, lambda e: e.pcr == 14 and e.text() == "MokList")
    auth = index_of(raw, lambda e: is_authority(e, "MokListRT"))
    shim = index_of(raw, lambda e: e.pcr == 4 and e.type == tcg.EV_EFI_BOOT_SERVICES_APPLICATION)
    owner = next(o for o, k in ALMA_VENDOR_DB if k == authority_key)
    recs[shim - 1] = boot_application(tcg.parse(raw).events[shim - 1].data, ALMA_SHIM_AUTHENTICODE)
    recs[mok - 1] = record(14, tcg.EV_IPL, b"MokList\x00", moklist)
    recs[auth - 1] = record(7, tcg.EV_EFI_VARIABLE_AUTHORITY,
                            var_data(uefi.SHIM_LOCK_GUID, "vendor_db", uefi.guid_bytes(owner) + wk_der(authority_key)))
    return head + b"".join(recs), mok_vars(MokListRT=moklist)


def test_almalinux_vendor_db_mirrored_into_moklistrt_passes_sb3():
    raw, mv = _alma_boot(alma_vendor_db())
    mb, c, verdict = evaluate_log(raw, mv=mv)
    assert c["SB-3"].status == PASS, c["SB-3"].detail
    assert c["SB-3"].detail.count("shim built-in vendor_db entry, not a boot authority") == 2
    assert "AlmaLinux Secure Boot CA" in c["SB-3"].detail
    assert c["SB-2"].status == PASS and c["K-1"].status == PASS and verdict == "met_on_virtual_tpm"
    for key_id in ("almalinux-ev-codesign-sectigo-2022", "almalinux-ev-codesign-sslcom-2022"):
        spki = next(k.spki_sha256 for k in WK.keys if k.id == key_id)
        assert WK.is_shim_vendor_db(spki) and not WK.is_well_known(spki) and not WK.is_boot_ca(spki)


def test_vendor_db_leaf_is_never_a_boot_authority_and_personal_moks_still_fail():
    raw, mv = _alma_boot(alma_vendor_db(), authority_key="almalinux-ev-codesign-sectigo-2022")
    mb, c, verdict = evaluate_log(raw, mv=mv)
    assert c["SB-3"].status == PASS
    assert c["SB-2"].status == FAIL and "never accepted as boot authorities" in c["SB-2"].detail
    assert c["K-1"].status == FAIL and verdict == "not_met"
    personal = alma_vendor_db() + esl(uefi.SHIM_LOCK_GUID, rogue_der())
    raw, mv = _alma_boot(personal)
    mb, c, verdict = evaluate_log(raw, mv=mv)
    assert c["SB-3"].status == FAIL and c["SB-3"].evidence["not_well_known"] == ["CN=attacker db key"]


# === eventlog-1 part 2: PCR 14 names are not hashed - bind by position ================================================
def test_relabelled_pcr14_events_still_bind_by_position():
    raw = raw_log()
    genuine = measured.interpret(tcg.parse(raw)).mok_event_digests
    head, recs = split(raw)
    first = index_of(raw, lambda e: e.pcr == 14 and e.text() == "MokList")
    second = index_of(raw, lambda e: e.pcr == 14 and e.text() == "MokListX")
    recs[first - 1] = relabel(recs[first - 1], etype=tcg.EV_POST_CODE, data=b"MokListX\x00")
    recs[second - 1] = relabel(recs[second - 1], data=b"MokList\x00")
    swapped = head + b"".join(recs)
    assert tcg.parse(swapped).replay("sha256") == tcg.parse(raw).replay("sha256")     # invisible to replay
    mb = measured.interpret(tcg.parse(swapped), bound_pcrs=set(REQUIRED_BOUND_PCRS))
    assert mb.mok_event_digests == genuine                                             # position, not label, decides
    assert measured.bind_mok_variables(mb, mok_vars()) == {"MokList": "bound", "MokListX": "bound", "MokListTrusted": "bound"}
    assert any("relabelled" in a for a in mb.anomalies)
    _, c, verdict = evaluate_log(swapped)
    assert c["MB-2"].status == FAIL and verdict == "not_met"


def test_hidden_moklist_plus_appended_benign_moklist_fails():
    """Review eventlog-1 V2: a machine with a personal MOK; root hides the genuine MokList event behind another type,
    extends PCR 14 with H(benign MokListRT) and appends a matching 'MokList' event, then submits the benign list."""
    benign = (VEC / "fc45-generic" / "mok" / "MokListRT").read_bytes()
    with_mok = esl(uefi.SHIM_LOCK_GUID, rogue_der()) + benign
    raw, _ = protected_boot()
    head, recs = split(raw)
    mok = index_of(raw, lambda e: e.pcr == 14 and e.text() == "MokList")
    recs[mok - 1] = record(14, tcg.EV_IPL, b"MokList\x00", with_mok)                   # what shim really measured
    honest = head + b"".join(recs)
    assert evaluate_log(honest, mv=mok_vars(MokListRT=with_mok))[1]["SB-3"].status == FAIL
    recs[mok - 1] = relabel(recs[mok - 1], etype=tcg.EV_POST_CODE)
    attack = head + b"".join(recs) + record(14, tcg.EV_IPL, b"MokList\x00", benign)
    mb, c, verdict = evaluate_log(attack, mv=mok_vars(MokListRT=benign))
    assert mb.mok_event_digests["MokList"] == hashlib.sha256(with_mok).hexdigest()
    assert c["SB-3"].status == FAIL and c["MB-2"].status == FAIL and verdict == "not_met"


# === eventlog-1 part 2: the kernel command line is chosen by digest-bound content, not by GRUB's prefixes ==============
FORGED_ARGS = ("lockdown=integrity module.sig_enforce=1 sysctl.kernel.kexec_load_disabled=1 intel_iommu=on "
               "iommu.passthrough=0 iommu.strict=1 lsm=" + KERNEL_LSM + " tgos.mode=protected")


def _general_boot() -> tuple[bytes, list[bytes], int, int, str]:
    raw = raw_log()
    head, recs = split(raw)
    lin = index_of(raw, lambda e: e.pcr == 8 and e.text().startswith("grub_cmd: linux "))
    kc = index_of(raw, lambda e: e.pcr == 8 and e.text().startswith("kernel_cmdline: "))
    body = tcg.parse(raw).events[kc - 1].text()[len("kernel_cmdline: "):]
    return head, recs, lin, kc, body


@pytest.mark.parametrize("hide", ["relabel prefix to grub_cmd", "relabel type to EV_POST_CODE"])
def test_relabelled_genuine_cmdline_plus_appended_forgery_fails(hide):
    """Review eventlog-1: on the genuine GRUB boot (general entry, no protected arguments) root hides the genuine
    kernel_cmdline event from a prefix/type parser and appends a forged one carrying the protected arguments."""
    head, recs, lin, kc, body = _general_boot()
    recs[kc - 1] = (relabel(recs[kc - 1], data=b"grub_cmd: " + body.encode() + b"\x00") if hide.startswith("relabel prefix")
                    else relabel(recs[kc - 1], etype=tcg.EV_POST_CODE))
    forged = (body + " " + FORGED_ARGS).encode()
    attack = head + b"".join(recs) + record(8, tcg.EV_IPL, b"kernel_cmdline: " + forged + b"\x00", forged)
    mb, c, verdict = evaluate_log(attack, rt=protected_runtime(forged.decode()))
    assert mb.kernel_cmdline.raw == body and mb.kernel_cmdline.last("lockdown") is None   # the genuine line
    assert any("additional kernel_cmdline-like" in a for a in mb.anomalies)
    assert c["MB-2"].status == FAIL and c["K-3"].status == FAIL and c["K-1"].status == FAIL and verdict == "not_met"


def test_preboot_echo_relabelled_as_the_cmdline_is_not_the_cmdline():
    """Review eventlog-1 V1: grub.cfg (attacker-writable) runs `echo <protected args>`, which GRUB measures pre-boot;
    the attacker swaps the unhashed prefixes of that event and of the genuine kernel_cmdline. Nothing is extended."""
    head, recs, lin, kc, body = _general_boot()
    echo = ("echo " + FORGED_ARGS).encode()
    recs[kc - 1] = relabel(recs[kc - 1], data=b"grub_cmd: " + body.encode() + b"\x00")
    recs.insert(lin - 1, record(8, tcg.EV_IPL, b"kernel_cmdline: " + echo + b"\x00", echo))
    mb, c, verdict = evaluate_log(head + b"".join(recs), rt=protected_runtime(FORGED_ARGS))
    assert mb.kernel_cmdline.raw == body and mb.kernel_cmdline.last("lockdown") is None
    assert c["K-3"].status == FAIL and c["MB-2"].status == FAIL and verdict == "not_met"


@pytest.mark.parametrize("extra", ["second kernel load", "chainloader", "exit"])
def test_second_kernel_load_chainloader_or_exit_is_an_anomaly(extra):
    raw, body = protected_boot()
    head, recs = split(raw)
    if extra == "second kernel load":
        add = [record(8, tcg.EV_IPL, b"grub_cmd: linux " + body.encode() + b"\x00", b"linux " + body.encode()),
               record(8, tcg.EV_IPL, b"kernel_cmdline: " + body.encode() + b"\x00", body.encode())]
    else:
        cmd = b"chainloader (hd0,gpt1)/EFI/other/loader.efi" if extra == "chainloader" else b"exit"
        add = [record(8, tcg.EV_IPL, b"grub_cmd: " + cmd + b"\x00", cmd)]
    mb, c, verdict = evaluate_log(head + b"".join(recs + add))
    assert mb.anomalies and c["MB-2"].status == FAIL and c["K-1"].status == FAIL and verdict == "not_met"
    assert (mb.kernel_loads == 2) if extra == "second kernel load" else any(f"'{extra}'" in a for a in mb.anomalies)


def test_pcr8_extension_whose_content_is_not_in_the_log_is_an_anomaly():
    raw, _ = protected_boot()
    mb, c, verdict = evaluate_log(raw + record(8, tcg.EV_IPL, b"harmless\x00", b"anything else"))
    assert any("matches no string in the log" in a for a in mb.anomalies) and verdict == "not_met"


def test_uki_boot_with_one_injected_kernel_cmdline_fails_closed():
    """The eventlog-1 repro: shim -> UKI boot (PCR 8 genuinely empty) + one forged PCR 8 kernel_cmdline (root extends
    PCR 8 once). There is no GRUB 'linux' command it could pair with."""
    forged = (b"(hd0,gpt3)/boot/vmlinuz-7.2.11-300.fc45.x86_64 root=UUID=89f8a76e-bfd7-4e60-89f8-b1769a33429a ro "
              + FORGED_ARGS.encode())
    raw = raw_log("fc45-uki") + record(8, tcg.EV_IPL, b"kernel_cmdline: " + forged + b"\x00", forged)
    mb, c, verdict = evaluate_log(raw, rt=protected_runtime(forged.decode()), mv=mok_vars("fc45-uki"))
    assert mb.kernel_cmdline is None and mb.bootloader == "unknown"
    assert any("additional kernel_cmdline-like" in a for a in mb.anomalies)
    assert c["MB-2"].status == FAIL and c["K-1"].status == FAIL and verdict == "not_met"


def test_grub_quoting_is_inverted_when_pairing_the_kernel_cmdline():
    argv = ["(hd0,gpt3)/boot/vmlinuz-7.2.11-300.fc45.x86_64", "root=UUID=89f8a76e-bfd7-4e60-89f8-b1769a33429a", "ro",
            "acpi_osi=!Windows 2012", 'quirk=a"b', "path=c:\\x"]
    kbody = " ".join('"%s"' % a.replace("\\", "\\\\").replace('"', '\\"') if " " in a else
                     a.replace("\\", "\\\\").replace('"', '\\"') for a in argv)
    assert measured._grub_argv(kbody) == argv and measured._grub_argv('"unterminated') is None
    head, recs, lin, kc, body = _general_boot()
    cmd = "linux " + " ".join(argv)
    recs[lin - 1] = record(8, tcg.EV_IPL, b"grub_cmd: " + cmd.encode() + b"\x00", cmd.encode())
    recs[kc - 1] = record(8, tcg.EV_IPL, b"kernel_cmdline: " + kbody.encode() + b"\x00", kbody.encode())
    mb = measured.interpret(tcg.parse(head + b"".join(recs)), bound_pcrs=set(REQUIRED_BOUND_PCRS))
    assert mb.kernel_loads == 1 and mb.kernel_cmdline is not None and mb.kernel_cmdline.raw == kbody
    assert mb.bootloader == "grub" and mb.anomalies == []


# === PCR 7 event types are not hashed: an authority cannot be hidden behind another type ==============================
@pytest.mark.parametrize("etype,data", [(None, None), (tcg.EV_EFI_ACTION, None), (tcg.EV_POST_CODE, None),
                                        (tcg.EV_EFI_ACTION, b"DMA Protection Disabled")],
                         ids=["logged as authority", "relabelled EV_EFI_ACTION", "relabelled EV_POST_CODE",
                              "relabelled and re-worded as a known PCR 7 action"])
def test_relabelled_pcr7_authority_cannot_hide_an_unknown_authority(etype, data):
    """A custom 'db' certificate (owner-enrolled) verified part of the boot path. EV_EFI_ACTION keeps the event
    'bound' (its data is what was hashed), EV_POST_CODE escapes data checks altogether, re-wording the data makes the
    interpreter skip the event; none of them may hide it from SB-2/K-1."""
    raw, _ = protected_boot()
    head, recs = split(raw)
    auth = record(7, tcg.EV_EFI_VARIABLE_AUTHORITY,
                  var_data(uefi.EFI_IMAGE_SECURITY_DATABASE, "db", uefi.guid_bytes(uefi.MICROSOFT_OWNER_GUID) + rogue_der()))
    mok = index_of(raw, lambda e: is_authority(e, "MokListRT"))
    recs.insert(mok, auth if etype is None else relabel(auth, etype=etype, data=data))
    attack = head + b"".join(recs)
    assert (tcg.check_all(tcg.parse(attack)) == []) is (data is None)   # self-consistent unless re-worded
    mb, c, verdict = evaluate_log(attack)
    assert c["SB-2"].status == FAIL and c["K-1"].status == FAIL and verdict == "not_met"
    if etype is not None:
        assert mb.pcr7_unexplained and c["MB-2"].status == FAIL and "cannot evaluate" in c["SB-2"].detail
