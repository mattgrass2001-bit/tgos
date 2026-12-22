"""The policy findings of the audit of 2026-12-15 (evidence/audit-2026-12-15/README.md): SB-1, SB-2, SB-3, SB-4, LOG-1 and
CMD-3. The fixes and their record: evidence/audit-2026-12-15/fixes/policy.md.

Most tests rebuild a genuine VIRTUAL protected vector (OVMF + swtpm) with one changed event, keep
every event's data bound to its digest, and run the real evaluate() as `tgos status` runs it (the log and the MOK lists
bound, the IMA seal ok) and the real Verifier (quote ok, IMA seal ok). Every test fails on the code before the fix, except
the ones whose docstring starts with "Control", which check an attack's premise or that an honest input keeps its result.
The vector is tests/vectors/tgos-dev-protected (TGOS 0.1.1) and, review RV18-5, tests/vectors/tgos-0.1.8-protected (TGOS
0.1.8): the `vector` fixture points this module's PROT, VECTOR, GENUINE and GENUINE_MOKLIST at one of them, so every test that
uses the vector runs on both (ids 0.1.1 and 0.1.8). The tests of parsers, the allowlists and the verdict arithmetic do not.
Ported from the auditors' proof tests in evidence/audit-2026-12-15/proof-tests/ (measured/, eventlog/, checks/ CMD-3).

The last part holds the independent reviewer's tests (evidence/audit-2026-12-15/review/policy/): test_rp1_* and test_rp2_*
fail on the first round's fix and pass on the second round's; test_holds_* pass on both by design.
"""
from __future__ import annotations

import json
import shutil
import struct
import sys
import uuid
from pathlib import Path

import pytest
import test_bootpath_r4 as B
import test_ima_seal as S
import test_mok_owner_guid as G
from cryptography import x509
from cryptography.hazmat.primitives import serialization

from tgos.eventlog import tcg, uefi
from tgos.policy import measured
from tgos.policy.checks import (FAIL, NA, PASS, UNKNOWN, VERDICT_CHECKS, WARN, Check, EvalContext, RuntimeState,
                                eac_v2_verdict, evaluate)
from tgos.policy.wellknown import ShimAllowlist
from tgos.tpm import ekcert
from tgos.verifier.service import Verifier

ROOT = Path(__file__).resolve().parents[1]
PROT = "tgos-dev-protected"              # the names PROT, VECTOR, GENUINE and GENUINE_MOKLIST are re-pointed by the `vector` fixture
VECTOR = ROOT / "tests" / "vectors" / PROT               # the genuine files, never changed here
GENUINE = (VECTOR / "eventlog.bin").read_bytes()
GENUINE_MOKLIST = (VECTOR / "mok" / "MokListRT").read_bytes()
VECTORS = [pytest.param(PROT, id="0.1.1"), pytest.param(B.PROT_018, id="0.1.8")]
KEYS = ROOT / "data" / "wellknown-keys"
WK = S.WK
FEDORA_SHIM = "9d5c8223265f3119cbc44155abbb58717e998338f41a4edeacb4b0b94357821f"   # Fedora 45 shim-x64 16.1-7 (the vector's)
ALMA_SHIM = "c84e8605b1b2f69d7f09dbc09aebffba0fa4beb1a50f87f60b08876be05cd884"     # AlmaLinux 8/9/10 shim-x64 16.1
ALMA_LEAF = "almalinux-ev-codesign-sectigo-2022"        # role shim-vendor-db, not Epic-listed
DEVDB_GUID = uefi.EFI_DEVICE_SIGNATURE_DATABASE_GUID
EV_SPDM_POLICY, EV_SPDM_AUTHORITY = tcg.EV_EFI_SPDM_DEVICE_POLICY, tcg.EV_EFI_SPDM_DEVICE_AUTHORITY


# --- helpers ------------------------------------------------------------------------------------------------------------
def local(log: bytes, moklist: bytes | None = None) -> dict[str, Check]:
    """evaluate() as `tgos status` runs it: the log bound to the TPM, the MOK lists bound to PCR 14, the IMA seal ok.
    (Default arguments here are None, not GENUINE*: those names change per vector, and a default is fixed at import.)"""
    moklist = GENUINE_MOKLIST if moklist is None else moklist
    mb = B.interp(log)
    mv = {n: (VECTOR / "mok" / n).read_bytes() for n in S.MOK_NAMES} | {"MokListRT": moklist}
    ctx = EvalContext(mode="local", log_bound=True, mok_binding=measured.bind_mok_variables(mb, mv), mok_variables=mv,
                      boot_seal="ok")
    return {c.id: c for c in evaluate(mb, RuntimeState(), WK, ctx)}


@pytest.fixture(params=VECTORS)
def vector(request, monkeypatch):
    """Run the test on one genuine protected vector: this module's names for it point there for the test."""
    name = request.param
    here = sys.modules[__name__]
    monkeypatch.setattr(here, "PROT", name)
    monkeypatch.setattr(here, "VECTOR", ROOT / "tests" / "vectors" / name)
    monkeypatch.setattr(here, "GENUINE", (ROOT / "tests" / "vectors" / name / "eventlog.bin").read_bytes())
    monkeypatch.setattr(here, "GENUINE_MOKLIST", (ROOT / "tests" / "vectors" / name / "mok" / "MokListRT").read_bytes())
    return name


@pytest.fixture
def vfy(tmp_path, monkeypatch, vector):
    """The real Verifier, and a copy of the vector whose MokListRT a test may change (test_ima_seal reads its VEC)."""
    shutil.copytree(VECTOR, tmp_path / "vectors" / PROT)
    monkeypatch.setattr(S, "VEC", tmp_path / "vectors")
    tpm = S.SimTPM(tmp_path)
    trust = ekcert.TrustStore()
    trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
    return tpm, Verifier(trust, WK, tmp_path / "state")


def remote(vfy, log: bytes, moklist: bytes | None = None) -> tuple[dict[str, dict], str, dict]:
    """The real Verifier on this boot: (checks by id, verdict state, the signed result)."""
    moklist = GENUINE_MOKLIST if moklist is None else moklist
    (S.VEC / PROT / "mok" / "MokListRT").write_bytes(moklist)
    res = B.honest(vfy, PROT, log)
    return S.by_id(res), S.state(res), res


def wk_der(key_id: str) -> bytes:
    entry = next(k for k in json.loads((KEYS / "index.json").read_text())["keys"] if k["id"] == key_id)
    return x509.load_pem_x509_certificate((KEYS / entry["file"]).read_bytes()).public_bytes(serialization.Encoding.DER)


def mok_measurement() -> tcg.Event:
    return next(e for e in tcg.parse(GENUINE).by_pcr(14) if e.data == b"MokList\x00")


def with_moklist(moklist: bytes, log: bytes | None = None) -> bytes:
    """`log` (default: the genuine log) with shim's PCR 14 MokList measurement of `moklist` (what shim measured on that boot)."""
    log = GENUINE if log is None else log
    mok = mok_measurement()
    return S.rewrite(log, replace={mok.index: S.tcg_event(14, mok.type, mok.data, moklist)})


def firmware_db_authority() -> tcg.Event:
    """PCR 7: the firmware's 'db' authority for shim (Microsoft Corporation UEFI CA 2011)."""
    return next(e for e in tcg.parse(GENUINE).by_pcr(7)
                if e.type == tcg.EV_EFI_VARIABLE_AUTHORITY and e.decoded.name == "db")


def first7(kind: int | None) -> int:
    return next(e.index for e in tcg.parse(GENUINE).events if e.pcr == 7 and (kind is None or e.type == kind))


def own_key_boot(etype: int) -> tuple[bytes, bytes]:
    """The kernel was signed with the owner's own key C, enrolled with `mokutil --import` (shim's owner GUID): shim logged
    C's EFI_SIGNATURE_DATA as a 'MokListRT' authority in PCR 7 and the new MokListRT in PCR 14. Then only the logged TYPE
    of that PCR 7 authority is changed to `etype`; the type is not covered by the digest, so every PCR stays the same."""
    _guid, c, _key = G.crafted()
    entry = G.SHIM_OWNER + c
    auth = G.kernel_authority(GENUINE)
    moklist = GENUINE_MOKLIST + G.esl(G.SHIM_OWNER, c)
    log = S.rewrite(with_moklist(moklist), replace={
        auth.index: S.tcg_event(7, etype, G.variable(auth.decoded.vendor_guid, "MokListRT", entry))})
    assert tcg.check_all(tcg.parse(log)) == []
    return log, moklist


def counted_entries(monkeypatch) -> list[int]:
    """Count the EFI_SIGNATURE_DATA entries that uefi.parse_signature_lists() builds (objects, not time or memory)."""
    built = [0]
    real = uefi.SignatureEntry

    def counting(*args, **kwargs):
        built[0] += 1
        return real(*args, **kwargs)
    monkeypatch.setattr(uefi, "SignatureEntry", counting)
    return built


# E-235 (D-117): interpret() reads the platform key, and the genuine log's PK holds one entry. E-472 (KI-260): it reads db
# too, for SB-5, and the genuine logs' db holds five (Microsoft's two certificates of 2011 and three of 2023). A count above
# this means that entries of the huge list were built.
PK_ENTRIES, DB_ENTRIES = 1, 5
READ_ENTRIES = PK_ENTRIES + DB_ENTRIES


def minimal_entries(n: int, lists: int = 1) -> bytes:
    """`lists` EFI_SIGNATURE_LISTs of type X.509 that hold `n` entries in all, each entry only an owner GUID (16 bytes,
    the smallest SignatureSize the parser accepts)."""
    per = [n // lists + (1 if i < n % lists else 0) for i in range(lists)]
    return b"".join(uefi.guid_bytes(uefi.EFI_CERT_X509_GUID) + struct.pack("<III", 28 + 16 * k, 0, 16) + bytes(16 * k)
                    for k in per)


# === SB-1: a PCR 7 event whose logged type was changed hides an authority from SB-2 ======================================
@pytest.mark.usefixtures("vector")
def test_control_the_owners_own_kernel_key_fails_sb2_under_its_genuine_type():
    """Control (passes before the fix too): logged as what it is, the owner's own key fails SB-2 and is named."""
    c = local(*own_key_boot(tcg.EV_EFI_VARIABLE_AUTHORITY))
    assert c["SB-2"].status == FAIL and G.ATTACKER in c["SB-2"].detail, c["SB-2"].detail


@pytest.mark.parametrize("etype", [tcg.EV_EFI_VARIABLE_DRIVER_CONFIG, tcg.EV_SEPARATOR],
                         ids=["as-configuration-after-the-separator", "as-second-separator"])
@pytest.mark.usefixtures("vector")
def test_sb1_an_authority_relabelled_as_configuration_or_separator_fails_sb2(etype):
    c = local(*own_key_boot(etype))
    idx = G.kernel_authority(GENUINE).index
    assert c["MB-2"].status == FAIL and c["K-1"].status == FAIL
    assert c["SB-2"].status == FAIL, c["SB-2"].detail
    assert f"#{idx} " in c["SB-2"].detail and "cannot evaluate" in c["SB-2"].detail, c["SB-2"].detail


@pytest.mark.parametrize("etype", [tcg.EV_EFI_VARIABLE_DRIVER_CONFIG, tcg.EV_SEPARATOR],
                         ids=["as-configuration-after-the-separator", "as-second-separator"])
@pytest.mark.usefixtures("vector")
def test_sb1_the_real_verifier_signs_an_sb2_failure_for_a_relabelled_authority(vfy, etype):
    checks, state, _ = remote(vfy, *own_key_boot(etype))
    assert state == "not_met"
    assert checks["SB-2"]["status"] == FAIL, checks["SB-2"]["detail"]


@pytest.mark.parametrize("etype", [tcg.EV_EFI_ACTION, tcg.EV_SEPARATOR], ids=["control-genuine-action", "as-separator"])
@pytest.mark.usefixtures("vector")
def test_sb1_firmware_debug_mode_relabelled_as_a_separator_fails_sb2(etype):
    """Firmware in debug mode measures EV_EFI_ACTION 'UEFI Debug Mode' first into PCR 7. Under its own type SB-2 fails
    (control, passes before the fix too); relabelled as EV_SEPARATOR (its data still hashes to its digest) it did not."""
    log = S.rewrite(GENUINE, insert_before={first7(None): S.tcg_event(7, etype, b"UEFI Debug Mode")})
    assert tcg.check_all(tcg.parse(log)) == []
    c = local(log)
    assert c["SB-2"].status == FAIL, c["SB-2"].detail


@pytest.mark.parametrize("etype", [tcg.EV_EFI_VARIABLE_AUTHORITY, tcg.EV_EFI_VARIABLE_DRIVER_CONFIG],
                         ids=["control-genuine-authority", "as-duplicate-configuration"])
@pytest.mark.usefixtures("vector")
def test_sb1_an_authority_before_the_separator_relabelled_as_a_duplicate_db_configuration_fails_sb2(etype):
    """A firmware 'db' authority logged before the PCR 7 separator (an option ROM verified during boot device selection)
    by a key that is not well-known. Under its own type SB-2 fails (control); relabelled as a second 'db' configuration
    event it was only an MB-2 anomaly before the fix."""
    rogue = G.crafted()[1]
    entry = uefi.guid_bytes(uefi.MICROSOFT_OWNER_GUID) + rogue
    event = S.tcg_event(7, etype, G.variable(uefi.EFI_IMAGE_SECURITY_DATABASE, "db", entry))
    log = S.rewrite(GENUINE, insert_before={first7(tcg.EV_SEPARATOR): event})
    assert tcg.check_all(tcg.parse(log)) == []
    c = local(log)
    assert c["SB-2"].status == FAIL, c["SB-2"].detail


@pytest.mark.parametrize("etype", [EV_SPDM_AUTHORITY, EV_SPDM_POLICY], ids=["control-genuine-authority", "as-late-policy"])
@pytest.mark.usefixtures("vector")
def test_sb1_a_device_authority_relabelled_as_a_late_device_policy_is_not_hidden(etype):
    """An SPDM device authority for 'devdb' after the separator: under its own type SB-2 names it with a WARN (control).
    Relabelled as a device policy (which firmware measures before the separator) it was skipped, and SB-2 passed without
    naming it. Now SB-2 fails: the event cannot be evaluated."""
    owner = uuid.UUID("11111111-2222-3333-4444-555555555555").bytes_le
    event = S.tcg_event(7, etype, B.var_data(DEVDB_GUID, "devdb", owner + B.device_cert_der()))
    log = S.rewrite(GENUINE, insert_before={firmware_db_authority().index: event})
    assert tcg.check_all(tcg.parse(log)) == []
    c = local(log)
    if etype == EV_SPDM_AUTHORITY:
        assert c["SB-2"].status == WARN and "TGOS test SPDM device CA" in c["SB-2"].detail, c["SB-2"].detail
    else:
        assert c["SB-2"].status == FAIL, c["SB-2"].detail


# === SB-2 (audit): K-1 accepted a firmware-db CA as the key that verified the kernel ======================================
def kernel_verified_by(entry: bytes, name: str = "db") -> bytes:
    """The genuine boot, but shim verified the kernel with `entry` (an EFI_SIGNATURE_DATA) from `name`, and logged it
    there in PCR 7 (shim's check_db_cert(L"db", ...) for 'db')."""
    auth = G.kernel_authority(GENUINE)
    guid = uefi.EFI_IMAGE_SECURITY_DATABASE if name == "db" else auth.decoded.vendor_guid
    log = S.rewrite(GENUINE, replace={auth.index: S.tcg_event(7, auth.type, G.variable(guid, name, entry))})
    assert tcg.check_all(tcg.parse(log)) == []
    return log


MS_OWNER = uefi.guid_bytes(uefi.MICROSOFT_OWNER_GUID)


@pytest.mark.parametrize("key_id", ["microsoft-uefi-ca-2011", "microsoft-uefi-ca-2023", "microsoft-option-rom-uefi-ca-2023"])
@pytest.mark.usefixtures("vector")
def test_sb2_k1_fails_when_shim_verified_the_kernel_with_a_firmware_db_ca(key_id):
    """Microsoft's UEFI CAs sign shims and third-party UEFI programs, the Option ROM CA signs option ROMs: none of them
    signs a Linux kernel. After shim's SbatLevel only a shim vendor certificate, a MOK or a kernel signer may verify."""
    c = local(kernel_verified_by(MS_OWNER + wk_der(key_id)))
    name = next(k.name for k in WK.keys if k.id == key_id)
    assert c["K-1"].status == FAIL, c["K-1"].detail
    assert name in c["K-1"].detail and "after shim" in c["K-1"].detail, c["K-1"].detail


@pytest.mark.usefixtures("vector")
def test_sb2_the_real_verifier_gives_not_met_for_a_kernel_verified_by_microsofts_uefi_ca(vfy):
    """The firmware's own 'db' authority event data, logged again by shim for the kernel (the auditors' case)."""
    log = kernel_verified_by(firmware_db_authority().decoded.data)
    checks, state, _ = remote(vfy, log)
    assert checks["K-1"]["status"] == FAIL and state == "not_met", (state, checks["K-1"]["detail"])


@pytest.mark.usefixtures("vector")
def test_sb2_the_real_verifier_gives_not_met_for_a_kernel_verified_by_the_option_rom_ca(vfy):
    """Before the fix this gave met_on_virtual_tpm: SB-2 only warned about an option-ROM authority, K-1 ignored it."""
    checks, state, _ = remote(vfy, kernel_verified_by(MS_OWNER + wk_der("microsoft-option-rom-uefi-ca-2023")))
    assert checks["K-1"]["status"] == FAIL and state == "not_met", (state, checks["K-1"]["detail"])


def test_sb2_the_kernel_path_roles_follow_the_index():
    """Every key of data/wellknown-keys: only a shim vendor certificate, a MOK or a kernel signer may verify after shim."""
    for k in WK.keys:
        want = bool({"shim-vendor", "mok", "kernel-signer"} & set(k.roles))
        assert WK.is_kernel_path_key(k.spki_sha256) is want, (k.id, k.roles)
    assert not WK.is_kernel_path_key("00" * 32)


# === SB-3 (audit): a bound MokListRT that the parser refuses stopped evaluate() ============================================
def trailing_bytes_boot() -> tuple[bytes, bytes]:
    moklist = GENUINE_MOKLIST + bytes(8)
    return with_moklist(moklist), moklist


@pytest.mark.usefixtures("vector")
def test_sb3_a_bound_moklist_with_trailing_bytes_fails_sb3_with_the_reason():
    c = local(*trailing_bytes_boot())
    assert c["SB-3"].status == FAIL, c["SB-3"].detail
    assert "truncated EFI_SIGNATURE_LIST header" in c["SB-3"].detail, c["SB-3"].detail


@pytest.mark.usefixtures("vector")
def test_sb3_the_real_verifier_signs_not_met_for_a_bound_moklist_it_cannot_read(vfy):
    checks, state, _ = remote(vfy, *trailing_bytes_boot())
    assert checks["SB-3"]["status"] == FAIL and state == "not_met", (state, checks["SB-3"]["detail"])


# === SB-4 (audit): a public shim-vendor-db leaf enrolled as a MOK passed SB-3 ==============================================
def leaf_enrolled(shim: str | None = None) -> tuple[bytes, bytes]:
    """The owner enrolled AlmaLinux's EV code-signing leaf with mokutil. `shim`: the Authenticode digest of the shim that
    ran (default: the vector's Fedora 45 shim)."""
    moklist = GENUINE_MOKLIST + G.esl(G.SHIM_OWNER, wk_der(ALMA_LEAF))
    log = with_moklist(moklist)
    if shim is not None:
        first4 = next(e for e in tcg.parse(log).by_pcr(4) if e.type == tcg.EV_EFI_BOOT_SERVICES_APPLICATION)
        log = S.rewrite(log, replace={first4.index: B.app(first4.data, shim)})
    return log, moklist


@pytest.mark.usefixtures("vector")
def test_sb4_a_vendor_db_leaf_that_the_shim_that_ran_does_not_carry_fails_sb3():
    c = local(*leaf_enrolled())
    assert c["SB-3"].status == FAIL, c["SB-3"].detail
    assert "Fedora 45" in c["SB-3"].detail and "does not carry" in c["SB-3"].detail, c["SB-3"].detail
    assert "shim built-in vendor_db entry" not in c["SB-3"].detail


@pytest.mark.usefixtures("vector")
def test_sb4_the_real_verifier_names_the_enrolled_vendor_db_leaf(vfy):
    checks, state, _ = remote(vfy, *leaf_enrolled())
    assert checks["SB-3"]["status"] == FAIL and state == "not_met", checks["SB-3"]["detail"]


@pytest.mark.usefixtures("vector")
def test_control_the_shim_that_carries_the_leaf_mirrors_it_and_sb3_accepts_it():
    """Control (passes before the fix too): AlmaLinux's shim carries the leaf in its vendor_db and mirrors it into
    MokListRT (shim mok.c, THEORETICAL), so with that shim first in PCR 4 the leaf is not a user's MOK."""
    c = local(*leaf_enrolled(ALMA_SHIM))
    assert c["SB-3"].status == PASS, c["SB-3"].detail
    assert "shim built-in vendor_db entry" in c["SB-3"].detail


@pytest.mark.parametrize("case", ["first application not an allowlisted shim", "no vendor certificates recorded"])
@pytest.mark.usefixtures("vector")
def test_sb4_without_data_that_ties_the_leaf_to_the_shim_that_ran_sb3_fails_closed(tmp_path, case):
    wk = WK
    if case.startswith("first"):
        log, moklist = leaf_enrolled("ab" * 32)
        want = "not an allowlisted shim"
    else:
        log, moklist = leaf_enrolled()
        doc = json.loads((ROOT / "data" / "reference" / "shim-allowlist.json").read_text())
        for e in doc["entries"]:
            e.pop("vendor_certs", None)
        (tmp_path / "shim-allowlist.json").write_text(json.dumps(doc))
        wk = type(WK).load(KEYS, shim_allowlist=tmp_path / "shim-allowlist.json")
        want = "records no vendor certificates"
    mb = B.interp(log)
    mv = {n: (VECTOR / "mok" / n).read_bytes() for n in S.MOK_NAMES} | {"MokListRT": moklist}
    ctx = EvalContext(mode="local", log_bound=True, mok_binding=measured.bind_mok_variables(mb, mv), mok_variables=mv,
                      boot_seal="ok")
    sb3 = next(c for c in evaluate(mb, RuntimeState(), wk, ctx) if c.id == "SB-3")
    assert sb3.status == FAIL and want in sb3.detail, sb3.detail


def test_sb4_the_shim_allowlist_records_each_builds_vendor_certificates():
    shims = WK.shims
    fedora, alma = shims.match(FEDORA_SHIM), shims.match(ALMA_SHIM)
    keys = {k.id: k.spki_sha256 for k in WK.keys}
    assert fedora.vendor_spki == (keys["fedora-secure-boot-ca-20200709"],)
    assert set(alma.vendor_spki) == {keys[ALMA_LEAF], keys["almalinux-ev-codesign-sslcom-2022"],
                                     keys["almalinux-secure-boot-ca"]}


@pytest.mark.parametrize("bad", [{"vendor_certs": "x"}, {"vendor_certs": [{"spki_sha256": "zz"}]},
                                 {"vendor_certs": [{"subject": "no key"}]}, "conflict"])
def test_sb4_the_loader_refuses_malformed_or_conflicting_vendor_certificates(tmp_path, bad):
    doc = json.loads((ROOT / "data" / "reference" / "shim-allowlist.json").read_text())
    entries = [e for e in doc["entries"] if e["authenticode_sha256"] == FEDORA_SHIM]
    assert len(entries) == 2                                     # the Fedora package and the Bazzite image
    if bad == "conflict":
        entries[1]["vendor_certs"] = [{"spki_sha256": "ab" * 32}]
    else:
        entries[0].update(bad)
    doc["entries"] = entries
    path = tmp_path / "shim-allowlist.json"
    path.write_text(json.dumps(doc))
    with pytest.raises(ValueError):
        ShimAllowlist.load(path)


# === LOG-1 (audit): a bound MokListRT of minimal entries was parsed without a limit ========================================
def test_log1_the_parser_reads_at_most_4096_entries_and_builds_none_beyond(monkeypatch):
    built = counted_entries(monkeypatch)
    assert sum(len(sl.entries) for sl in uefi.parse_signature_lists(minimal_entries(uefi.MAX_SIGNATURE_ENTRIES))) == 4096
    assert built[0] == 4096
    for raw in (minimal_entries(4097), minimal_entries(100_000), minimal_entries(4097, lists=4097)):
        built[0] = 0
        with pytest.raises(uefi.UEFIParseError):
            uefi.parse_signature_lists(raw)
        assert built[0] == 0


@pytest.mark.usefixtures("vector")
def test_log1_the_real_verifier_answers_a_huge_bound_moklist_with_a_short_signed_failure(vfy, monkeypatch):
    _, genuine_state, genuine = remote(vfy, GENUINE)
    assert genuine_state == "met_on_virtual_tpm"
    built = counted_entries(monkeypatch)
    moklist = minimal_entries(100_000)
    checks, state, res = remote(vfy, with_moklist(moklist), moklist)
    sb3 = checks["SB-3"]
    assert sb3["status"] == FAIL and state == "not_met"
    assert "100000 entries in MokListRT" in sb3["detail"] and len(sb3["detail"]) < 1024, sb3["detail"][:300]
    assert built[0] == READ_ENTRIES
    assert len(json.dumps(res)) < len(json.dumps(genuine)) + 4096


@pytest.mark.usefixtures("vector")
def test_log1_the_sb3_listing_names_the_first_32_entries_and_counts_the_rest():
    fedora = wk_der("fedora-secure-boot-ca-20200709")
    known = GENUINE_MOKLIST + G.esl(G.SHIM_OWNER, fedora) * 100
    c = local(with_moklist(known), known)
    assert c["SB-3"].status == PASS and "102 entries in MokListRT" in c["SB-3"].detail
    assert c["SB-3"].detail.count("Fedora Secure Boot CA") == 31 and "and 70 more" in c["SB-3"].detail   # + Universal Blue
    rogue = G.crafted()[1]
    unknown = GENUINE_MOKLIST + G.esl(G.SHIM_OWNER, rogue) * 100
    c = local(with_moklist(unknown), unknown)
    assert c["SB-3"].status == FAIL and c["SB-3"].detail.count(G.ATTACKER) == 30
    assert len(c["SB-3"].evidence["not_well_known"]) == 32 and c["SB-3"].evidence["not_well_known_count"] == 100


@pytest.mark.usefixtures("vector")
def test_log1_a_huge_devdb_policy_is_counted_without_building_its_entries(monkeypatch):
    built = counted_entries(monkeypatch)
    event = S.tcg_event(7, EV_SPDM_POLICY, B.var_data(DEVDB_GUID, "devdb", minimal_entries(100_000)))
    log = S.rewrite(GENUINE, insert_before={first7(tcg.EV_SEPARATOR): event})
    mb = B.interp(log)
    assert built[0] == READ_ENTRIES
    assert len(mb.spdm_device_policy) == 1 and "100000 signature entries" in mb.spdm_device_policy[0], mb.spdm_device_policy


# === CMD-3 (audit): the verdict counted every status other than fail and unknown as satisfied ==============================
def all_satisfied() -> list[Check]:
    return [Check(i, i, PASS if i != "PM-2" else NA, "measured", "") for i in VERDICT_CHECKS]


@pytest.mark.parametrize("status", ["error", "", None, "Fail", "PASS", "pass ", 0, "warning"])
def test_cmd3_only_pass_warn_and_na_satisfy_the_verdict(status):
    checks = all_satisfied()
    checks[VERDICT_CHECKS.index("K-6")].status = status
    v = eac_v2_verdict(checks)
    assert v["state"] == "not_met" and v["unverified"] == ["K-6"], v


@pytest.mark.parametrize("status,state", [(PASS, "met"), (WARN, "met"), (NA, "met"), (FAIL, "not_met"),
                                          (UNKNOWN, "not_met")])
def test_control_the_known_states_keep_their_meaning(status, state):
    """Control (passes before the fix too)."""
    checks = all_satisfied()
    checks[VERDICT_CHECKS.index("K-6")].status = status
    assert eac_v2_verdict(checks)["state"] == state
    checks[0].status = WARN                                       # TPM-1 WARN: a virtual TPM
    assert eac_v2_verdict(checks)["state"] == ("met_on_virtual_tpm" if state == "met" else "not_met")


# === honest inputs ========================================================================================================
@pytest.mark.usefixtures("vector")
def test_control_the_genuine_vector_keeps_its_signed_result(vfy):
    """Control (passes before the fix too): the genuine protected boot stays met_on_virtual_tpm with SB-2, SB-3 and K-1
    passing; the scan over every recorded log is evidence/audit-2026-12-15/fixes/scan-*.txt."""
    checks, state, _ = remote(vfy, GENUINE)
    assert state == "met_on_virtual_tpm"
    assert [checks[i]["status"] for i in ("MB-2", "SB-2", "SB-3", "K-1")] == [PASS] * 4


# === Independent review of the fixes (evidence/audit-2026-12-15/review/policy/) ==========================================
# test_rp1_* and test_rp2_* fail on the first round's code (2dd667d) and pass on the second round's. test_holds_* are the
# reviewer's attempts that the first round already stopped: they pass on both and catch planted faults that the tests
# above missed (the reviewer's mutants M4, M6, M10 and M15).
def separator7(raw: bytes) -> tcg.Event:
    return next(e for e in tcg.parse(raw).by_pcr(7) if e.type == tcg.EV_SEPARATOR)


def records(raw: bytes) -> dict[int, bytes]:
    return {i: raw[a:b] for i, a, b in S.records(raw)}


def move_separator_after(raw: bytes, after_index: int) -> bytes:
    """Firmware that measures the PCR 7 separator only after event `after_index` (the TCG PFP and EDK2 measure it before
    any boot application runs). The PCR 7 order changes; the simulated TPM extends the replay of this log."""
    sep = separator7(raw)
    nxt = next(e.index for e in tcg.parse(raw).events if e.index > after_index)
    return S.rewrite(raw, replace={sep.index: None}, insert_before={nxt: records(raw)[sep.index]})


def drop_separator(raw: bytes) -> bytes:
    """Firmware that never measures a PCR 7 separator."""
    return S.rewrite(raw, replace={separator7(raw).index: None})


def kernel_mok_authority_as(raw: bytes, etype: int, entry: bytes) -> bytes:
    """shim verified the kernel with `entry` from MokListRT; only the logged TYPE of that PCR 7 event is changed. `raw`
    must still have the genuine numbering (relabel first, then move or drop the separator)."""
    auth = G.kernel_authority(GENUINE)
    assert G.kernel_authority(raw).index == auth.index
    log = S.rewrite(raw, replace={auth.index: S.tcg_event(7, etype, G.variable(auth.decoded.vendor_guid, "MokListRT",
                                                                                entry))})
    assert tcg.check_all(tcg.parse(log)) == []
    return log


LATE = ["separator-after-the-kernel-authority", "no-pcr7-separator"]


def without_an_early_separator(log: bytes, where: str) -> bytes:
    sbat = next(e.index for e in tcg.parse(GENUINE).by_pcr(7) if getattr(e.decoded, "name", "") == "SbatLevel")
    return (drop_separator(log) if where == "no-pcr7-separator" else
            move_separator_after(log, sbat if where == "separator-after-sbatlevel" else G.kernel_authority(GENUINE).index))


@pytest.mark.parametrize("where", LATE)
@pytest.mark.usefixtures("vector")
def test_rp1_an_own_mok_relabelled_as_configuration_fails_sb2_without_an_early_separator(where):
    """Review RP-1. With the PCR 7 separator late or absent, the owner's own kernel key relabelled as a configuration
    event was the first configuration event named 'MokListRT': read, skipped and not reported. SB-2 passed and named
    only well-known authorities."""
    _guid, c, _key = G.crafted()
    moklist = GENUINE_MOKLIST + G.esl(G.SHIM_OWNER, c)

    def build(etype: int) -> bytes:
        return without_an_early_separator(kernel_mok_authority_as(with_moklist(moklist), etype, G.SHIM_OWNER + c), where)
    control = local(build(tcg.EV_EFI_VARIABLE_AUTHORITY), moklist)       # logged as what it is: named, SB-2 fails
    assert control["SB-2"].status == FAIL and G.ATTACKER in control["SB-2"].detail, control["SB-2"].detail
    checks = local(build(tcg.EV_EFI_VARIABLE_DRIVER_CONFIG), moklist)
    assert checks["SB-2"].status == FAIL and "cannot evaluate" in checks["SB-2"].detail, checks["SB-2"].detail
    assert checks["K-1"].status == FAIL, checks["K-1"].detail


@pytest.mark.parametrize("where", LATE)
@pytest.mark.usefixtures("vector")
def test_rp1_a_kernel_verified_by_microsofts_uefi_ca_as_a_mok_is_not_hidden_by_relabelling(where):
    """Review RP-1. Microsoft UEFI CA 2011 enrolled as a MOK verified the kernel (shim logs it under 'MokListRT'). Logged
    as what it is, K-1's role rule fails (control). Relabelled as a configuration event, SB-2, SB-3 and K-1 all passed."""
    moklist = GENUINE_MOKLIST + G.esl(MS_OWNER, wk_der("microsoft-uefi-ca-2011"))

    def build(etype: int) -> bytes:
        return without_an_early_separator(
            kernel_mok_authority_as(with_moklist(moklist), etype, MS_OWNER + wk_der("microsoft-uefi-ca-2011")), where)
    control = local(build(tcg.EV_EFI_VARIABLE_AUTHORITY), moklist)
    assert control["K-1"].status == FAIL and "after shim" in control["K-1"].detail, control["K-1"].detail
    checks = local(build(tcg.EV_EFI_VARIABLE_DRIVER_CONFIG), moklist)
    assert checks["SB-3"].status == PASS                 # Microsoft's CA is Epic-listed: SB-3 cannot see the problem
    assert checks["SB-2"].status == FAIL, checks["SB-2"].detail
    assert checks["K-1"].status == FAIL, checks["K-1"].detail


@pytest.mark.usefixtures("vector")
def test_rp1_the_real_verifier_signs_not_met_for_microsofts_uefi_ca_relabelled_before_a_late_separator(vfy):
    """Review RP-1 end to end (quote ok, IMA seal ok): before the second round the real Verifier signed
    met_on_virtual_tpm."""
    moklist = GENUINE_MOKLIST + G.esl(MS_OWNER, wk_der("microsoft-uefi-ca-2011"))

    def build(etype: int) -> bytes:
        return without_an_early_separator(
            kernel_mok_authority_as(with_moklist(moklist), etype, MS_OWNER + wk_der("microsoft-uefi-ca-2011")), LATE[0])
    _, control_state, _ = remote(vfy, build(tcg.EV_EFI_VARIABLE_AUTHORITY), moklist)
    assert control_state == "not_met"
    checks, state, _ = remote(vfy, build(tcg.EV_EFI_VARIABLE_DRIVER_CONFIG), moklist)
    assert state == "not_met", (state, {i: checks[i]["status"] for i in ("MB-2", "SB-2", "SB-3", "K-1")})
    assert checks["SB-2"]["status"] == FAIL and checks["K-1"]["status"] == FAIL


@pytest.mark.parametrize("name", ["MokListRT", "Shim", "vendor_db", "SbatLevel"])
@pytest.mark.usefixtures("vector")
def test_rp1_a_configuration_event_for_a_variable_firmware_does_not_measure_fails_sb2(name):
    """Review RP-1, the name rule alone (the separator stays where firmware put it). Firmware measures only SecureBoot,
    PK, KEK, db, dbx, dbt and dbr as PCR 7 configuration (TCG PFP; EDK2 Tcg2Dxe and U-Boot efi_tcg2.c); shim's
    authorities carry the names tested here. Such an event before the separator was read and skipped."""
    _guid, c, _key = G.crafted()
    event = S.tcg_event(7, tcg.EV_EFI_VARIABLE_DRIVER_CONFIG, G.variable(uefi.SHIM_LOCK_GUID, name, G.SHIM_OWNER + c))
    log = S.rewrite(GENUINE, insert_before={separator7(GENUINE).index: event})
    assert tcg.check_all(tcg.parse(log)) == []
    c7 = local(log)
    assert c7["SB-2"].status == FAIL and f"'{name}'" in c7["SB-2"].detail, c7["SB-2"].detail
    assert c7["K-1"].status == FAIL


@pytest.mark.usefixtures("vector")
def test_control_the_secure_boot_variables_that_firmware_measures_stay_configuration():
    """Control (passes before the second round too): 'dbt' and 'dbr', which firmware measures when they exist, are
    configuration before the separator; nothing is unexplained and the genuine results hold."""
    esl = G.esl(MS_OWNER, wk_der("microsoft-uefi-ca-2011"))
    events = b"".join(S.tcg_event(7, tcg.EV_EFI_VARIABLE_DRIVER_CONFIG,
                                  G.variable(uefi.EFI_IMAGE_SECURITY_DATABASE, n, esl)) for n in ("dbt", "dbr"))
    log = S.rewrite(GENUINE, insert_before={separator7(GENUINE).index: events})
    assert B.interp(log).pcr7_unexplained == []
    c = local(log)
    assert [c[i].status for i in ("MB-2", "SB-2", "SB-3", "K-1")] == [PASS] * 4


@pytest.mark.parametrize("where", ["separator-after-sbatlevel", *LATE])
@pytest.mark.usefixtures("vector")
def test_rp1_a_pcr7_separator_after_shims_sbatlevel_or_none_fails_sb2_and_k1(where):
    """Review RP-1, the separator rule alone (nothing relabelled). Firmware measures the PCR 7 separator before any boot
    application runs (TCG PFP; EDK2 right after the Secure Boot variables), so shim's SbatLevel follows it. Without that,
    configuration events cannot be told apart from authorities. An option ROM authority before the separator stays
    allowed (tests/test_boot_path.py, test_option_rom_authority_warns_and_is_excluded_from_k1)."""
    c = local(without_an_early_separator(GENUINE, where))
    assert c["SB-2"].status == FAIL and "separator" in c["SB-2"].detail, c["SB-2"].detail
    assert c["K-1"].status == FAIL and "separator" in c["K-1"].detail, c["K-1"].detail


@pytest.mark.usefixtures("vector")
def test_rp1_a_log_without_a_pcr7_separator_fails_sb2_also_without_shims_sbatlevel():
    """Review RP-1, the separator rule without shim's SbatLevel to place it (K-1 fails for the missing SbatLevel anyway):
    without a PCR 7 separator nothing marks the end of the configuration."""
    sbat = next(e.index for e in tcg.parse(GENUINE).by_pcr(7) if getattr(e.decoded, "name", "") == "SbatLevel")
    log = drop_separator(S.rewrite(GENUINE, replace={sbat: None}))
    c = local(log)
    assert c["SB-2"].status == FAIL and "no PCR 7 separator" in c["SB-2"].detail, c["SB-2"].detail


def big_subject_cert(attrs: int, width: int = 60, public_key=None) -> bytes:
    """A certificate whose subject has `attrs` OU attributes of `width` characters (about attrs * width bytes). With
    `public_key`, it carries that key (signed by another: SB-2, SB-3 and K-1 match keys, not signatures)."""
    import datetime

    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "TGOS test long subject")]
                     + [x509.NameAttribute(NameOID.ORGANIZATIONAL_UNIT_NAME, f"{i:08d}".ljust(width, "x"))
                        for i in range(attrs)])
    since = datetime.datetime(2025, 1, 1)
    return (x509.CertificateBuilder().subject_name(name)
            .issuer_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "TGOS test")]))
            .public_key(public_key or key.public_key()).serial_number(1).not_valid_before(since)
            .not_valid_after(since + datetime.timedelta(days=30)).sign(key, hashes.SHA256())
            .public_bytes(serialization.Encoding.DER))


def long_names_moklist() -> bytes:
    """MokListRT with 30 certificates whose subjects have about 190,000 characters each (6.4 MB)."""
    return GENUINE_MOKLIST + G.esl(G.SHIM_OWNER, big_subject_cert(3000)) * 30


@pytest.mark.usefixtures("vector")
def test_rp2_the_sb3_listing_cuts_each_name():
    """Review RP-2. SB-3 named at most 32 entries but each at full length: 30 such certificates gave a 5.8 MB detail and
    as much evidence."""
    moklist = long_names_moklist()
    sb3 = local(with_moklist(moklist), moklist)["SB-3"]
    assert sb3.status == FAIL and sb3.detail.count("OU=00002999x") == 30       # each still named by its start
    assert len(sb3.detail) < 16384, len(sb3.detail)
    assert len(json.dumps(sb3.evidence)) < 16384, len(json.dumps(sb3.evidence))
    assert sb3.evidence["not_well_known_count"] == 30
    assert all(len(n) < 300 for n in sb3.evidence["not_well_known"] + sb3.evidence["shim_vendor_db"])


@pytest.mark.usefixtures("vector")
def test_rp2_the_real_verifier_signs_a_short_result_for_a_moklist_of_long_names(vfy):
    """Review RP-2 end to end: before the second round the signed result was 11.5 MB, larger than the 6.4 MB list."""
    _, _, genuine = remote(vfy, GENUINE)
    moklist = long_names_moklist()
    checks, state, res = remote(vfy, with_moklist(moklist), moklist)
    assert state == "not_met" and checks["SB-3"]["status"] == FAIL
    assert len(json.dumps(res)) < len(json.dumps(genuine)) + 32768, len(json.dumps(res))


def _long_text_boots() -> dict[str, bytes]:
    ms = wk_der("microsoft-uefi-ca-2011")
    ms_key = x509.load_der_x509_certificate(ms).public_key()
    auth, db = G.kernel_authority(GENUINE), firmware_db_authority()
    owner = uuid.UUID("11111111-2222-3333-4444-555555555555").bytes_le
    return {
        "unknown certificate": S.rewrite(GENUINE, replace={auth.index: S.tcg_event(
            7, auth.type, G.variable(auth.decoded.vendor_guid, "MokListRT", G.SHIM_OWNER + big_subject_cert(3000)))}),
        "well-known key": S.rewrite(GENUINE, replace={db.index: S.tcg_event(
            7, db.type, G.variable(uefi.EFI_IMAGE_SECURITY_DATABASE, "db",
                                   MS_OWNER + big_subject_cert(3000, public_key=ms_key)))}),
        "SPDM device authority": S.rewrite(GENUINE, insert_before={auth.index: S.tcg_event(
            7, EV_SPDM_AUTHORITY, B.var_data(DEVDB_GUID, "devdb", owner + big_subject_cert(3000)))}),
    }


@pytest.mark.parametrize("case", list(_long_text_boots()))
@pytest.mark.usefixtures("vector")
def test_rp2_sb2_and_k1_cut_long_certificate_subjects(case):
    """Review RP-2: SB-2 and K-1 also named certificate subjects at full length (older code). A certificate with a
    subject of about 190,000 characters, in a PCR 7 authority. The key is still named by the start of its subject.
    (Variable names need no cut: the event log parser refuses names longer than 1024 characters.)"""
    log = _long_text_boots()[case]
    assert tcg.check_all(tcg.parse(log)) == []
    c = local(log)
    for i in ("SB-2", "K-1"):
        assert len(c[i].detail) < 8192, (i, len(c[i].detail))
        assert len(json.dumps(c[i].evidence)) < 8192, (i, len(json.dumps(c[i].evidence)))
    sb2_names = c["SB-2"].evidence["unknown"] + c["SB-2"].evidence["spdm_device_authorities"]
    if case == "well-known key":        # Microsoft's key: K-1 accepts it, names it by the index, keeps the subject's start
        assert c["K-1"].status == PASS and "Microsoft Corporation UEFI CA 2011" in c["K-1"].detail, c["K-1"].detail
        assert c["K-1"].evidence["db_authorities"][0].startswith("OU=00002999x")
    else:
        assert c["SB-2"].status == (FAIL if case == "unknown certificate" else WARN), c["SB-2"].detail[:300]
        assert "OU=00002999x" in c["SB-2"].detail and len(sb2_names) == 1 and sb2_names[0].startswith("OU=00002999x")


# --- the reviewer's attempts that the first round already stopped (they must keep failing) -------------------------------
@pytest.mark.parametrize("etype", [tcg.EV_NO_ACTION, tcg.EV_EFI_PLATFORM_FIRMWARE_BLOB, tcg.EV_EFI_ACTION, tcg.EV_ACTION,
                                   EV_SPDM_POLICY, EV_SPDM_AUTHORITY, tcg.EV_IPL, tcg.EV_EFI_VARIABLE_BOOT,
                                   tcg.EV_POST_CODE])
@pytest.mark.usefixtures("vector")
def test_holds_other_relabels_of_the_kernel_authority(etype):
    _guid, c, _key = G.crafted()
    moklist = GENUINE_MOKLIST + G.esl(G.SHIM_OWNER, c)
    auth = G.kernel_authority(GENUINE)
    log = S.rewrite(with_moklist(moklist), replace={auth.index: S.tcg_event(
        7, etype, G.variable(auth.decoded.vendor_guid, "MokListRT", G.SHIM_OWNER + c))})
    if etype == tcg.EV_NO_ACTION:      # never extended: PCR 7's replay no longer equals the TPM's, so MB-1 fails
        assert tcg.parse(log).replay("sha256")[7] != tcg.parse(with_moklist(moklist)).replay("sha256")[7]
        return
    checks = local(log, moklist)
    assert checks["SB-2"].status == FAIL and checks["K-1"].status == FAIL, checks["SB-2"].detail


@pytest.mark.usefixtures("vector")
def test_holds_the_genuine_separator_cannot_be_relabelled_away():
    """Relabelling the genuine PCR 7 separator, so that a later relabelled authority would count as 'before the
    separator'."""
    sep = separator7(GENUINE)
    for etype in (tcg.EV_EFI_ACTION, tcg.EV_EFI_VARIABLE_DRIVER_CONFIG, tcg.EV_EFI_VARIABLE_AUTHORITY, tcg.EV_ACTION,
                  tcg.EV_POST_CODE):
        checks = local(S.rewrite(GENUINE, replace={sep.index: S.tcg_event(7, etype, sep.data)}))
        assert checks["SB-2"].status == FAIL, (etype, checks["SB-2"].detail)


@pytest.mark.usefixtures("vector")
def test_holds_a_lone_pcr7_separator_with_data_other_than_zero_fails_sb2():
    """The only PCR 7 separator carries data other than zero (an error separator, or a relabelled event on firmware that
    measures none): it cannot mark the end of the configuration. Catches the reviewer's mutant M4."""
    sep = separator7(GENUINE)
    log = S.rewrite(GENUINE, replace={sep.index: S.tcg_event(7, tcg.EV_SEPARATOR, b"\x01\x00\x00\x00")})
    assert tcg.check_all(tcg.parse(log)) == []
    checks = local(log)
    assert checks["SB-2"].status == FAIL and "data other than zero" in checks["SB-2"].detail, checks["SB-2"].detail


@pytest.mark.usefixtures("vector")
def test_holds_microsoft_ca_enrolled_as_a_mok_fails_k1_by_role():
    """No relabelling: the kernel verified by Microsoft UEFI CA 2011 enrolled as a MOK, logged as 'MokListRT'. Catches
    the reviewer's mutant M10 (role rule only for authorities logged as 'db')."""
    ms = MS_OWNER + wk_der("microsoft-uefi-ca-2011")
    moklist = GENUINE_MOKLIST + G.esl(MS_OWNER, wk_der("microsoft-uefi-ca-2011"))
    checks = local(kernel_mok_authority_as(with_moklist(moklist), tcg.EV_EFI_VARIABLE_AUTHORITY, ms), moklist)
    assert checks["SB-3"].status == PASS            # Microsoft's CA is Epic-listed: SB-3 cannot see the problem
    assert checks["K-1"].status == FAIL and "role db" in checks["K-1"].detail, checks["K-1"].detail


@pytest.mark.parametrize("key_id", ["microsoft-uefi-ca-2011", "microsoft-uefi-ca-2023", "microsoft-option-rom-uefi-ca-2023"])
@pytest.mark.usefixtures("vector")
def test_holds_a_firmware_db_authority_appended_after_shim_fails_k1(key_id):
    """An extra 'db' authority after SbatLevel, next to the genuine kernel authority (firmware LoadImage of a
    Microsoft-signed program, or an option ROM dispatched after shim started): K-1 fails closed."""
    ev = S.tcg_event(7, tcg.EV_EFI_VARIABLE_AUTHORITY,
                     G.variable(uefi.EFI_IMAGE_SECURITY_DATABASE, "db", MS_OWNER + wk_der(key_id)))
    checks = local(S.rewrite(GENUINE, insert_before={G.kernel_authority(GENUINE).index: ev}))
    assert checks["K-1"].status == FAIL


@pytest.mark.usefixtures("vector")
def test_holds_a_second_sbatlevel_cannot_hide_a_db_authority():
    """A 'db' authority placed between two SbatLevel events still counts as after the (first) SbatLevel."""
    sbat = next(e for e in tcg.parse(GENUINE).by_pcr(7)
                if e.type == tcg.EV_EFI_VARIABLE_AUTHORITY and e.decoded.name == "SbatLevel")
    auth = G.kernel_authority(GENUINE)
    log = S.rewrite(GENUINE, replace={auth.index: S.tcg_event(7, tcg.EV_EFI_VARIABLE_AUTHORITY, G.variable(
        uefi.EFI_IMAGE_SECURITY_DATABASE, "db", MS_OWNER + wk_der("microsoft-uefi-ca-2011")))},
        insert_before={auth.index: records(GENUINE)[sbat.index]})
    assert local(log)["K-1"].status == FAIL


@pytest.mark.usefixtures("vector")
def test_holds_a_device_authority_relabelled_as_a_second_device_policy():
    """Firmware measures the 'devdb' policy once, before the separator. A device authority before the separator,
    relabelled as a second policy, must not be hidden. Catches the reviewer's mutant M6."""
    owner = uuid.UUID("11111111-2222-3333-4444-555555555555").bytes_le
    policy = S.tcg_event(7, EV_SPDM_POLICY, B.var_data(DEVDB_GUID, "devdb", B.esl(B.device_cert_der())))
    second = S.tcg_event(7, EV_SPDM_POLICY, B.var_data(DEVDB_GUID, "devdb", owner + B.device_cert_der()))
    log = S.rewrite(GENUINE, insert_before={separator7(GENUINE).index: policy + second})
    assert tcg.check_all(tcg.parse(log)) == []
    checks = local(log)
    assert checks["SB-2"].status == FAIL, checks["SB-2"].detail


def test_holds_4096_empty_lists_and_one_more():
    """Lists that hold no entry: the cap on lists, not the cap on entries, must stop them. Catches the reviewer's mutant
    M15."""
    empty = uefi.guid_bytes(uefi.EFI_CERT_X509_GUID) + struct.pack("<III", 28, 0, 16)
    assert len(uefi.parse_signature_lists(empty * 4096)) == 4096
    with pytest.raises(uefi.SignatureListTooLong):
        uefi.parse_signature_lists(empty * 4097)


@pytest.mark.usefixtures("vector")
def test_holds_4096_certificates_pass_sb3_and_one_more_fails():
    der = wk_der("fedora-secure-boot-ca-20200709")
    moklist = G.esl(G.SHIM_OWNER, der) * 4096
    c = local(with_moklist(moklist), moklist)
    assert c["SB-3"].status == PASS, c["SB-3"].detail[:300]
    over = moklist + G.esl(G.SHIM_OWNER, der)
    c = local(with_moklist(over), over)
    assert c["SB-3"].status == FAIL and "4096" in c["SB-3"].detail, c["SB-3"].detail[:300]


@pytest.mark.usefixtures("vector")
def test_holds_sb4_judges_by_the_first_shim_not_by_any_shim_in_pcr4():
    """AlmaLinux's shim measured as a later application, after Fedora's: SB-3 still judges by the first one."""
    log, moklist = leaf_enrolled()
    apps = [e for e in tcg.parse(log).by_pcr(4) if e.type == tcg.EV_EFI_BOOT_SERVICES_APPLICATION]
    log = S.rewrite(log, insert_before={apps[1].index: B.app(apps[0].data, ALMA_SHIM)})
    c = local(log, moklist)
    assert c["SB-3"].status == FAIL and "Fedora 45" in c["SB-3"].detail, c["SB-3"].detail


def test_holds_cmd3_a_missing_check_fails_and_tpm1_na_is_satisfied():
    checks = all_satisfied()
    checks[0].status = NA                                    # TPM-1 n/a counts as satisfied (the design before CMD-3)
    assert eac_v2_verdict(checks)["state"] == "met"
    del checks[VERDICT_CHECKS.index("K-6")]
    assert eac_v2_verdict(checks)["state"] == "not_met"
