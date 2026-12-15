"""Reviewer's attempts to break the SB-3, SB-4, LOG-1 and CMD-3 fixes (audit 2026-12-15)."""
from __future__ import annotations

import datetime
import json
import time

import pytest
import test_audit_policy as A
import test_mok_owner_guid as G
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from tgos.eventlog import tcg, uefi
from tgos.policy.checks import FAIL, NA, PASS, VERDICT_CHECKS, Check, eac_v2_verdict

vfy = A.vfy


def big_subject_cert(attrs: int, width: int = 60) -> bytes:
    """A self-signed certificate whose subject has `attrs` OU attributes of `width` characters (~attrs*width bytes)."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "reviewer big subject")]
                     + [x509.NameAttribute(NameOID.ORGANIZATIONAL_UNIT_NAME, f"{i:08d}".ljust(width, "x"))
                        for i in range(attrs)])
    issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "reviewer")])
    since = datetime.datetime(2025, 1, 1)
    return (x509.CertificateBuilder().subject_name(name).issuer_name(issuer).public_key(key.public_key())
            .serial_number(1).not_valid_before(since).not_valid_after(since + datetime.timedelta(days=30))
            .sign(key, hashes.SHA256()).public_bytes(serialization.Encoding.DER))


# --- RP-2: the SB-3 detail is bounded in names, not in bytes -------------------------------------------------------------
def test_rp2_local_sb3_detail_grows_with_the_size_of_32_names():
    der = big_subject_cert(3000)                  # ~200 KB certificate, ~190 KB subject
    moklist = A.GENUINE_MOKLIST + G.esl(G.SHIM_OWNER, der) * 30
    t = time.perf_counter()
    c = A.local(A.with_moklist(moklist), moklist)
    elapsed = time.perf_counter() - t
    sb3 = c["SB-3"]
    evidence = len(json.dumps(sb3.evidence))
    print(f"MokListRT {len(moklist)} bytes; SB-3 detail {len(sb3.detail)} bytes; evidence {evidence} bytes; "
          f"evaluate {elapsed:.2f} s")
    assert sb3.status == FAIL
    assert len(sb3.detail) > 0.85 * len(moklist) and evidence > 0.85 * len(moklist)   # 30 named + 2 genuine = the 32 SB3_LISTED


def test_rp2_the_real_verifier_signs_a_result_larger_than_the_moklist(vfy):
    der = big_subject_cert(3000)
    moklist = A.GENUINE_MOKLIST + G.esl(G.SHIM_OWNER, der) * 30
    _, _, genuine = A.remote(vfy, A.GENUINE)
    checks, state, res = A.remote(vfy, A.with_moklist(moklist), moklist)
    size = len(json.dumps(res))
    print(f"MokListRT {len(moklist)} bytes; signed result {size} bytes (genuine {len(json.dumps(genuine))}); "
          f"SB-3 detail {len(checks['SB-3']['detail'])} bytes")
    assert state == "not_met" and checks["SB-3"]["status"] == FAIL
    assert size > len(moklist)                     # LOG-1's own measure: the signed result outgrows the input


# --- LOG-1 edges ------------------------------------------------------------------------------------------------------------
def test_holds_4096_empty_lists_and_one_more():
    """Lists that hold no entry: the list cap, not the entry cap, must stop them (no test in the change covers it)."""
    empty = uefi.guid_bytes(uefi.EFI_CERT_X509_GUID) + (28).to_bytes(4, "little") + bytes(4) + (16).to_bytes(4, "little")
    assert uefi.parse_signature_lists(empty * 4096) and len(uefi.parse_signature_lists(empty * 4096)) == 4096
    with pytest.raises(uefi.SignatureListTooLong):
        uefi.parse_signature_lists(empty * 4097)


def test_holds_4096_certificates_are_read_in_reasonable_time():
    der = A.wk_der("fedora-secure-boot-ca-20200709")
    moklist = G.esl(G.SHIM_OWNER, der) * 4096
    t = time.perf_counter()
    c = A.local(A.with_moklist(moklist), moklist)
    elapsed = time.perf_counter() - t
    print(f"4096 certificate entries ({len(moklist)} bytes): evaluate {elapsed:.2f} s; SB-3 {c['SB-3'].status}; "
          f"detail {len(c['SB-3'].detail)} bytes")
    assert c["SB-3"].status == PASS and elapsed < 30
    over = moklist + G.esl(G.SHIM_OWNER, der)
    c = A.local(A.with_moklist(over), over)
    assert c["SB-3"].status == FAIL and "4096" in c["SB-3"].detail, c["SB-3"].detail


# --- SB-4: which shim is named ------------------------------------------------------------------------------------------
def test_holds_sb4_alma_leaf_needs_almas_shim_first_not_anywhere_in_pcr4():
    """AlmaLinux's shim measured as a LATER application (after Fedora's): SB-3 must still judge by the first one."""
    log, moklist = A.leaf_enrolled()
    apps = [e for e in tcg.parse(log).by_pcr(4) if e.type == tcg.EV_EFI_BOOT_SERVICES_APPLICATION]
    import test_bootpath_r4 as B
    import test_ima_seal as S
    log = S.rewrite(log, insert_before={apps[1].index: B.app(apps[0].data, A.ALMA_SHIM)})
    c = A.local(log, moklist)
    assert c["SB-3"].status == FAIL and "Fedora 45" in c["SB-3"].detail, c["SB-3"].detail


# --- CMD-3 ------------------------------------------------------------------------------------------------------------------
def test_holds_cmd3_missing_check_and_tpm1_na():
    checks = [Check(i, i, PASS if i != "PM-2" else NA, "measured", "") for i in VERDICT_CHECKS]
    checks[0].status = NA                                    # TPM-1 n/a is accepted as satisfied (pre-existing design)
    assert eac_v2_verdict(checks)["state"] == "met"
    del checks[VERDICT_CHECKS.index("K-6")]
    assert eac_v2_verdict(checks)["state"] == "not_met"
