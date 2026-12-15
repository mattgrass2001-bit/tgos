"""Audit of src/tgos/policy/measured.py + checks.py (SB-1, SB-2, SB-3, K-1, MB-2): proof tests.

Run from the repository root:
    PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider evidence/audit-2026-12-15/proof-tests/measured/

Every test asserts the SECURE behaviour, so it fails on the current code because of the finding it names.
They reuse the genuine VIRTUAL vector tests/vectors/tgos-dev-protected (OVMF + swtpm) and the helpers of
tests/test_mok_owner_guid.py, tests/test_ima_seal.py and tests/test_bootpath_r4.py (rebuild a log, recompute the PCRs,
run the real evaluate() and the real Verifier).
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path.cwd() if (Path.cwd() / "src" / "tgos").is_dir() else Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tests"))

import test_bootpath_r4 as B          # noqa: E402
import test_ima_seal as S             # noqa: E402
import test_mok_owner_guid as G       # noqa: E402

from tgos.eventlog import tcg, uefi   # noqa: E402
from tgos.policy import measured      # noqa: E402
from tgos.policy.checks import FAIL, PASS, EvalContext, RuntimeState, eac_v2_verdict, evaluate   # noqa: E402
from tgos.tpm import ekcert           # noqa: E402
from tgos.verifier.service import Verifier   # noqa: E402

VECTOR = ROOT / "tests" / "vectors" / "tgos-dev-protected"
GENUINE = (VECTOR / "eventlog.bin").read_bytes()
GENUINE_MOKLIST = (VECTOR / "mok" / "MokListRT").read_bytes()


# --- helpers ------------------------------------------------------------------------------------------------------
def local(log: bytes, moklist: bytes = GENUINE_MOKLIST) -> tuple[dict, str]:
    """evaluate() as `tgos status` runs it (log bound to the TPM, MOK lists bound to PCR 14, IMA seal ok)."""
    mb = B.interp(log)
    mv = {n: (VECTOR / "mok" / n).read_bytes() for n in S.MOK_NAMES} | {"MokListRT": moklist}
    ctx = EvalContext(mode="local", log_bound=True, mok_binding=measured.bind_mok_variables(mb, mv), mok_variables=mv,
                      boot_seal="ok")
    checks = evaluate(mb, RuntimeState(), S.WK, ctx)
    return {c.id: (c.status, c.detail) for c in checks}, eac_v2_verdict(checks)["state"]


@pytest.fixture
def vfy(tmp_path, monkeypatch):
    """The real Verifier and a copy of the vector whose MokListRT a test may change."""
    shutil.copytree(VECTOR, tmp_path / "vectors" / VECTOR.name)
    monkeypatch.setattr(S, "VEC", tmp_path / "vectors")
    tpm = S.SimTPM(tmp_path)
    trust = ekcert.TrustStore()
    trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
    return tpm, Verifier(trust, S.WK, tmp_path / "state")


def remote(vfy, log: bytes, moklist: bytes = GENUINE_MOKLIST) -> tuple[dict, str]:
    (S.VEC / VECTOR.name / "mok" / "MokListRT").write_bytes(moklist)
    res = B.honest(vfy, VECTOR.name, log)          # quote ok, IMA sealed this log at boot
    return {i: (c["status"], c["detail"]) for i, c in S.by_id(res).items()}, S.state(res)


def kernel_authority() -> tcg.Event:
    return G.kernel_authority(GENUINE)


def moklist_event() -> tcg.Event:
    return next(e for e in tcg.parse(GENUINE).by_pcr(14) if e.data == b"MokList\x00")


def attacker_boot(etype: int) -> tuple[bytes, bytes]:
    """The genuine protected boot, but the kernel was signed with the owner's OWN key C, enrolled as a MOK with shim's
    owner GUID (a normal `mokutil --import`): shim measured C's EFI_SIGNATURE_DATA as a 'MokListRT' authority into PCR 7
    and the new MokListRT into PCR 14. The attacker then changed only the logged EVENT TYPE of the PCR 7 authority
    (event types are not covered by the digest) to `etype`. The digest, the data and every PCR stay genuine."""
    _guid, c, _key = G.crafted()
    entry = G.SHIM_OWNER + c
    auth, mok = kernel_authority(), moklist_event()
    moklist = GENUINE_MOKLIST + G.esl(entry[:16], entry[16:])
    log = S.rewrite(GENUINE, replace={
        auth.index: S.tcg_event(7, etype, G.variable(auth.decoded.vendor_guid, "MokListRT", entry)),
        mok.index: S.tcg_event(14, mok.type, mok.data, moklist)})
    assert tcg.check_all(tcg.parse(log)) == []     # every event's data still hashes to its digest
    return log, moklist


# =====================================================================================================================
# Finding SB-1: a PCR 7 event relabelled as EV_SEPARATOR or as a late EV_EFI_VARIABLE_DRIVER_CONFIG hides an authority
# (or the 'UEFI Debug Mode' action) from SB-2. interpret() records it as an MB-2 anomaly only, never in
# pcr7_unexplained, and SB-2 ignores anomalies, so SB-2 PASSES although shim verified the kernel with the owner's key.
# =====================================================================================================================
@pytest.mark.parametrize("etype", [tcg.EV_EFI_VARIABLE_DRIVER_CONFIG, tcg.EV_SEPARATOR],
                         ids=["as-driver-config", "as-separator"])
def test_finding_sb1_relabelled_mok_authority_must_fail_sb2_locally(etype):
    control, control_state = local(*attacker_boot(tcg.EV_EFI_VARIABLE_AUTHORITY))
    assert control["SB-2"][0] == FAIL and G.ATTACKER in control["SB-2"][1], control["SB-2"]
    attack, state = local(*attacker_boot(etype))
    assert state == "not_met"                                  # MB-2 and K-1 fail on the anomaly
    assert attack["SB-2"][0] == FAIL, ("SB-2 passes with the owner's own kernel key hidden: " + attack["SB-2"][1])


@pytest.mark.parametrize("etype", [tcg.EV_EFI_VARIABLE_DRIVER_CONFIG, tcg.EV_SEPARATOR],
                         ids=["as-driver-config", "as-separator"])
def test_finding_sb1_relabelled_mok_authority_must_fail_sb2_in_the_real_verifier(vfy, etype):
    attack, state = remote(vfy, *attacker_boot(etype))
    assert state == "not_met"
    assert attack["SB-2"][0] == FAIL, ("signed result: SB-2 " + attack["SB-2"][0] + ": " + attack["SB-2"][1])


@pytest.mark.parametrize("etype", [tcg.EV_EFI_ACTION, tcg.EV_SEPARATOR], ids=["genuine-action", "as-separator"])
def test_finding_sb1_firmware_debug_mode_relabelled_as_separator_must_fail_sb2(etype):
    """Firmware in debug mode measures EV_EFI_ACTION 'UEFI Debug Mode' as the first PCR 7 event (TCG PFP); measured.py
    puts it in pcr7_unexplained so SB-2 fails ('Secure Boot guarantees do not hold'). Relabelled as EV_SEPARATOR (its
    data still hashes to its digest) it is only an MB-2 anomaly and SB-2 passes."""
    first7 = next(e.index for e in tcg.parse(GENUINE).events if e.pcr == 7)
    log = S.rewrite(GENUINE, insert_before={first7: S.tcg_event(7, etype, b"UEFI Debug Mode")})
    assert tcg.check_all(tcg.parse(log)) == []
    checks, state = local(log)
    assert state == "not_met"
    assert checks["SB-2"][0] == FAIL, checks["SB-2"]


# =====================================================================================================================
# Finding SB-2: K-1 ('Kernel signed with a well-known key') and SB-2 accept a firmware-db CA (Microsoft UEFI CA 2011,
# role 'db') as the authority shim used for the image in the kernel's PCR 4 place. Microsoft's UEFI CA signs shims and
# third-party UEFI applications, never a Linux kernel. Key roles exist (index.json) but are not applied to authorities
# that shim logs after its SbatLevel (second stage / kernel).
# =====================================================================================================================
def test_finding_sb2_kernel_verified_by_microsoft_uefi_ca_via_db_must_fail_k1(vfy):
    raw = GENUINE
    db_auth = next(e for e in tcg.parse(raw).by_pcr(7) if e.type == tcg.EV_EFI_VARIABLE_AUTHORITY
                   and e.decoded.name == "db")                         # the firmware's MS UEFI CA 2011 'db' authority
    a = measured._cert_authority("db", db_auth.decoded.data)
    assert S.WK.is_boot_ca(a.spki_sha256) and "Microsoft" in S.WK.match(a.spki_sha256).name
    auth = kernel_authority()
    # shim verified the image GRUB handed it against the firmware 'db' (check_db_cert(L"db", ...)) and logged the same
    # EFI_SIGNATURE_DATA the firmware logged for shim (shim's own de-duplication list does not hold the firmware's).
    log = S.rewrite(raw, replace={auth.index: S.tcg_event(7, auth.type, db_auth.data)})
    checks, state = local(log)
    assert checks["K-1"][0] == FAIL, ("K-1 passes for a 'kernel' verified by Microsoft's UEFI CA: " + checks["K-1"][1])
    rchecks, rstate = remote(vfy, log)
    assert rstate == "not_met", (rstate, rchecks["K-1"])


# =====================================================================================================================
# Finding SB-3: a MokListRT that is bound to shim's PCR 14 measurement but that the strict ESL parser rejects (e.g. a few
# trailing bytes, which shim's and MokManager's list walkers skip) makes evaluate() raise UEFIParseError: `tgos status`
# crashes and the verifier answers 400 after consuming the session, with no signed not_met.
# =====================================================================================================================
def _trailing_junk_boot() -> tuple[bytes, bytes]:
    mok = moklist_event()
    moklist = GENUINE_MOKLIST + b"\x00" * 8
    return S.rewrite(GENUINE, replace={mok.index: S.tcg_event(14, mok.type, mok.data, moklist)}), moklist


def test_finding_sb3_unparseable_bound_moklist_fails_sb3_instead_of_raising():
    log, moklist = _trailing_junk_boot()
    try:
        checks, state = local(log, moklist)
    except uefi.UEFIParseError as exc:
        pytest.fail(f"evaluate() raised {type(exc).__name__}: {exc}")
    assert checks["SB-3"][0] == FAIL and state == "not_met"


def test_finding_sb3_unparseable_bound_moklist_gives_a_signed_not_met(vfy):
    log, moklist = _trailing_junk_boot()
    try:
        checks, state = remote(vfy, log, moklist)
    except uefi.UEFIParseError as exc:
        pytest.fail(f"Verifier.appraise raised {type(exc).__name__}: {exc} (HTTP 400, session consumed, no result)")
    assert checks["SB-3"][0] == FAIL and state == "not_met"


# =====================================================================================================================
# Finding SB-4: SB-3 accepts a 'shim-vendor-db' leaf (not Epic-listed) anywhere in MokListRT, also when the owner enrolled
# it with mokutil and the shim build that ran (Fedora 45 shim 16.1, PCR 4) has no such vendor_db. The leaf is then a
# user-enrolled MOK that is not well-known, yet SB-3 passes and calls it a "shim built-in vendor_db entry".
# =====================================================================================================================
def test_finding_sb4_enrolled_vendor_db_leaf_is_not_a_well_known_mok(vfy):
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization
    pem = ROOT / "data" / "wellknown-keys" / "almalinux-ev-codesign-sectigo-2022.pem"
    der = x509.load_pem_x509_certificate(pem.read_bytes()).public_bytes(serialization.Encoding.DER)
    mok = moklist_event()
    moklist = GENUINE_MOKLIST + G.esl(G.SHIM_OWNER, der)          # what `mokutil --import leaf.der` enrols
    log = S.rewrite(GENUINE, replace={mok.index: S.tcg_event(14, mok.type, mok.data, moklist)})
    checks, state = remote(vfy, log, moklist)
    assert checks["SB-3"][0] == FAIL, (state, checks["SB-3"])
