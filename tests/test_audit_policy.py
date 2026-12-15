"""The policy findings of the audit of 2026-12-15 (evidence/audit-2026-12-15/README.md): SB-1, SB-2, SB-3, SB-4, LOG-1 and
CMD-3. The fixes and their record: evidence/audit-2026-12-15/fixes/policy.md.

Most tests rebuild the genuine VIRTUAL vector tests/vectors/tgos-dev-protected (OVMF + swtpm) with one changed event, keep
every event's data bound to its digest, and run the real evaluate() as `tgos status` runs it (the log and the MOK lists
bound, the IMA seal ok) and the real Verifier (quote ok, IMA seal ok). Every test fails on the code before the fix, except
the ones whose docstring starts with "Control", which check an attack's premise or that an honest input keeps its result.
Ported from the auditors' proof tests in evidence/audit-2026-12-15/proof-tests/ (measured/, eventlog/, checks/ CMD-3).
"""
from __future__ import annotations

import json
import shutil
import struct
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
PROT = "tgos-dev-protected"
VECTOR = ROOT / "tests" / "vectors" / PROT               # the genuine files, never changed here
GENUINE = (VECTOR / "eventlog.bin").read_bytes()
GENUINE_MOKLIST = (VECTOR / "mok" / "MokListRT").read_bytes()
KEYS = ROOT / "data" / "wellknown-keys"
WK = S.WK
FEDORA_SHIM = "9d5c8223265f3119cbc44155abbb58717e998338f41a4edeacb4b0b94357821f"   # Fedora 45 shim-x64 16.1-7 (the vector's)
ALMA_SHIM = "c84e8605b1b2f69d7f09dbc09aebffba0fa4beb1a50f87f60b08876be05cd884"     # AlmaLinux 8/9/10 shim-x64 16.1
ALMA_LEAF = "almalinux-ev-codesign-sectigo-2022"        # role shim-vendor-db, not Epic-listed
DEVDB_GUID = uefi.EFI_DEVICE_SIGNATURE_DATABASE_GUID
EV_SPDM_POLICY, EV_SPDM_AUTHORITY = tcg.EV_EFI_SPDM_DEVICE_POLICY, tcg.EV_EFI_SPDM_DEVICE_AUTHORITY


# --- helpers ------------------------------------------------------------------------------------------------------------
def local(log: bytes, moklist: bytes = GENUINE_MOKLIST) -> dict[str, Check]:
    """evaluate() as `tgos status` runs it: the log bound to the TPM, the MOK lists bound to PCR 14, the IMA seal ok."""
    mb = B.interp(log)
    mv = {n: (VECTOR / "mok" / n).read_bytes() for n in S.MOK_NAMES} | {"MokListRT": moklist}
    ctx = EvalContext(mode="local", log_bound=True, mok_binding=measured.bind_mok_variables(mb, mv), mok_variables=mv,
                      boot_seal="ok")
    return {c.id: c for c in evaluate(mb, RuntimeState(), WK, ctx)}


@pytest.fixture
def vfy(tmp_path, monkeypatch):
    """The real Verifier, and a copy of the vector whose MokListRT a test may change (test_ima_seal reads its VEC)."""
    shutil.copytree(VECTOR, tmp_path / "vectors" / PROT)
    monkeypatch.setattr(S, "VEC", tmp_path / "vectors")
    tpm = S.SimTPM(tmp_path)
    trust = ekcert.TrustStore()
    trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
    return tpm, Verifier(trust, WK, tmp_path / "state")


def remote(vfy, log: bytes, moklist: bytes = GENUINE_MOKLIST) -> tuple[dict[str, dict], str, dict]:
    """The real Verifier on this boot: (checks by id, verdict state, the signed result)."""
    (S.VEC / PROT / "mok" / "MokListRT").write_bytes(moklist)
    res = B.honest(vfy, PROT, log)
    return S.by_id(res), S.state(res), res


def wk_der(key_id: str) -> bytes:
    entry = next(k for k in json.loads((KEYS / "index.json").read_text())["keys"] if k["id"] == key_id)
    return x509.load_pem_x509_certificate((KEYS / entry["file"]).read_bytes()).public_bytes(serialization.Encoding.DER)


def mok_measurement() -> tcg.Event:
    return next(e for e in tcg.parse(GENUINE).by_pcr(14) if e.data == b"MokList\x00")


def with_moklist(moklist: bytes, log: bytes = GENUINE) -> bytes:
    """`log` with shim's PCR 14 MokList measurement of `moklist` (what shim measured on that boot)."""
    mok = mok_measurement()
    return S.rewrite(log, replace={mok.index: S.tcg_event(14, mok.type, mok.data, moklist)})


def firmware_db_authority() -> tcg.Event:
    """PCR 7: the firmware's 'db' authority for shim (Microsoft Corporation UEFI CA 2011)."""
    return next(e for e in tcg.parse(GENUINE).by_pcr(7) if e.type == tcg.EV_EFI_VARIABLE_AUTHORITY and e.decoded.name == "db")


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


def minimal_entries(n: int, lists: int = 1) -> bytes:
    """`lists` EFI_SIGNATURE_LISTs of type X.509 that hold `n` entries in all, each entry only an owner GUID (16 bytes,
    the smallest SignatureSize the parser accepts)."""
    per = [n // lists + (1 if i < n % lists else 0) for i in range(lists)]
    return b"".join(uefi.guid_bytes(uefi.EFI_CERT_X509_GUID) + struct.pack("<III", 28 + 16 * k, 0, 16) + bytes(16 * k)
                    for k in per)


# === SB-1: a PCR 7 event whose logged type was changed hides an authority from SB-2 ======================================
def test_control_the_owners_own_kernel_key_fails_sb2_under_its_genuine_type():
    """Control (passes before the fix too): logged as what it is, the owner's own key fails SB-2 and is named."""
    c = local(*own_key_boot(tcg.EV_EFI_VARIABLE_AUTHORITY))
    assert c["SB-2"].status == FAIL and G.ATTACKER in c["SB-2"].detail, c["SB-2"].detail


@pytest.mark.parametrize("etype", [tcg.EV_EFI_VARIABLE_DRIVER_CONFIG, tcg.EV_SEPARATOR],
                         ids=["as-configuration-after-the-separator", "as-second-separator"])
def test_sb1_an_authority_relabelled_as_configuration_or_separator_fails_sb2(etype):
    c = local(*own_key_boot(etype))
    idx = G.kernel_authority(GENUINE).index
    assert c["MB-2"].status == FAIL and c["K-1"].status == FAIL
    assert c["SB-2"].status == FAIL, c["SB-2"].detail
    assert f"#{idx} " in c["SB-2"].detail and "cannot evaluate" in c["SB-2"].detail, c["SB-2"].detail


@pytest.mark.parametrize("etype", [tcg.EV_EFI_VARIABLE_DRIVER_CONFIG, tcg.EV_SEPARATOR],
                         ids=["as-configuration-after-the-separator", "as-second-separator"])
def test_sb1_the_real_verifier_signs_an_sb2_failure_for_a_relabelled_authority(vfy, etype):
    checks, state, _ = remote(vfy, *own_key_boot(etype))
    assert state == "not_met"
    assert checks["SB-2"]["status"] == FAIL, checks["SB-2"]["detail"]


@pytest.mark.parametrize("etype", [tcg.EV_EFI_ACTION, tcg.EV_SEPARATOR], ids=["control-genuine-action", "as-separator"])
def test_sb1_firmware_debug_mode_relabelled_as_a_separator_fails_sb2(etype):
    """Firmware in debug mode measures EV_EFI_ACTION 'UEFI Debug Mode' first into PCR 7. Under its own type SB-2 fails
    (control, passes before the fix too); relabelled as EV_SEPARATOR (its data still hashes to its digest) it did not."""
    log = S.rewrite(GENUINE, insert_before={first7(None): S.tcg_event(7, etype, b"UEFI Debug Mode")})
    assert tcg.check_all(tcg.parse(log)) == []
    c = local(log)
    assert c["SB-2"].status == FAIL, c["SB-2"].detail


@pytest.mark.parametrize("etype", [tcg.EV_EFI_VARIABLE_AUTHORITY, tcg.EV_EFI_VARIABLE_DRIVER_CONFIG],
                         ids=["control-genuine-authority", "as-duplicate-configuration"])
def test_sb1_an_authority_before_the_separator_relabelled_as_a_duplicate_db_configuration_fails_sb2(etype):
    """A firmware 'db' authority logged before the PCR 7 separator (an option ROM verified during boot device selection)
    by a key that is not well-known. Under its own type SB-2 fails (control); relabelled as a second 'db' configuration
    event it was only an MB-2 anomaly before the fix."""
    rogue = G.crafted()[1]
    event = S.tcg_event(7, etype, G.variable(uefi.EFI_IMAGE_SECURITY_DATABASE, "db", uefi.guid_bytes(uefi.MICROSOFT_OWNER_GUID)
                                             + rogue))
    log = S.rewrite(GENUINE, insert_before={first7(tcg.EV_SEPARATOR): event})
    assert tcg.check_all(tcg.parse(log)) == []
    c = local(log)
    assert c["SB-2"].status == FAIL, c["SB-2"].detail


@pytest.mark.parametrize("etype", [EV_SPDM_AUTHORITY, EV_SPDM_POLICY], ids=["control-genuine-authority", "as-late-policy"])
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
def test_sb2_k1_fails_when_shim_verified_the_kernel_with_a_firmware_db_ca(key_id):
    """Microsoft's UEFI CAs sign shims and third-party UEFI programs, the Option ROM CA signs option ROMs: none of them
    signs a Linux kernel. After shim's SbatLevel only a shim vendor certificate, a MOK or a kernel signer may verify."""
    c = local(kernel_verified_by(MS_OWNER + wk_der(key_id)))
    name = next(k.name for k in WK.keys if k.id == key_id)
    assert c["K-1"].status == FAIL, c["K-1"].detail
    assert name in c["K-1"].detail and "after shim" in c["K-1"].detail, c["K-1"].detail


def test_sb2_the_real_verifier_gives_not_met_for_a_kernel_verified_by_microsofts_uefi_ca(vfy):
    """The firmware's own 'db' authority event data, logged again by shim for the kernel (the auditors' case)."""
    log = kernel_verified_by(firmware_db_authority().decoded.data)
    checks, state, _ = remote(vfy, log)
    assert checks["K-1"]["status"] == FAIL and state == "not_met", (state, checks["K-1"]["detail"])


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


def test_sb3_a_bound_moklist_with_trailing_bytes_fails_sb3_with_the_reason():
    c = local(*trailing_bytes_boot())
    assert c["SB-3"].status == FAIL, c["SB-3"].detail
    assert "truncated EFI_SIGNATURE_LIST header" in c["SB-3"].detail, c["SB-3"].detail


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


def test_sb4_a_vendor_db_leaf_that_the_shim_that_ran_does_not_carry_fails_sb3():
    c = local(*leaf_enrolled())
    assert c["SB-3"].status == FAIL, c["SB-3"].detail
    assert "Fedora 45" in c["SB-3"].detail and "does not carry" in c["SB-3"].detail, c["SB-3"].detail
    assert "shim built-in vendor_db entry" not in c["SB-3"].detail


def test_sb4_the_real_verifier_names_the_enrolled_vendor_db_leaf(vfy):
    checks, state, _ = remote(vfy, *leaf_enrolled())
    assert checks["SB-3"]["status"] == FAIL and state == "not_met", checks["SB-3"]["detail"]


def test_control_the_shim_that_carries_the_leaf_mirrors_it_and_sb3_accepts_it():
    """Control (passes before the fix too): AlmaLinux's shim carries the leaf in its vendor_db and mirrors it into
    MokListRT (shim mok.c, THEORETICAL), so with that shim first in PCR 4 the leaf is not a user's MOK."""
    c = local(*leaf_enrolled(ALMA_SHIM))
    assert c["SB-3"].status == PASS, c["SB-3"].detail
    assert "shim built-in vendor_db entry" in c["SB-3"].detail


@pytest.mark.parametrize("case", ["first application not an allowlisted shim", "no vendor certificates recorded"])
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


def test_log1_the_real_verifier_answers_a_huge_bound_moklist_with_a_short_signed_failure(vfy, monkeypatch):
    _, genuine_state, genuine = remote(vfy, GENUINE)
    assert genuine_state == "met_on_virtual_tpm"
    built = counted_entries(monkeypatch)
    moklist = minimal_entries(100_000)
    checks, state, res = remote(vfy, with_moklist(moklist), moklist)
    sb3 = checks["SB-3"]
    assert sb3["status"] == FAIL and state == "not_met"
    assert "100000 entries in MokListRT" in sb3["detail"] and len(sb3["detail"]) < 1024, sb3["detail"][:300]
    assert built[0] == 0
    assert len(json.dumps(res)) < len(json.dumps(genuine)) + 4096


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


def test_log1_a_huge_devdb_policy_is_counted_without_building_its_entries(monkeypatch):
    built = counted_entries(monkeypatch)
    event = S.tcg_event(7, EV_SPDM_POLICY, B.var_data(DEVDB_GUID, "devdb", minimal_entries(100_000)))
    log = S.rewrite(GENUINE, insert_before={first7(tcg.EV_SEPARATOR): event})
    mb = B.interp(log)
    assert built[0] == 0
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
def test_control_the_genuine_vector_keeps_its_signed_result(vfy):
    """Control (passes before the fix too): the genuine protected boot stays met_on_virtual_tpm with SB-2, SB-3 and K-1
    passing; the scan over every recorded log is evidence/audit-2026-12-15/fixes/scan-*.txt."""
    checks, state, _ = remote(vfy, GENUINE)
    assert state == "met_on_virtual_tpm"
    assert [checks[i]["status"] for i in ("MB-2", "SB-2", "SB-3", "K-1")] == [PASS] * 4
