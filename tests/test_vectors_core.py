"""Core verifier tests against GENUINE TPM output captured from lab VMs (swtpm vTPM + OVMF Secure Boot).

Vectors: tests/vectors/<vm>/ produced by lab/guest/capture-vectors.sh. They are virtual-TPM evidence: they prove
the parsing/verification logic against a real TPM 2.0 implementation, not physical platform trust.
"""
from __future__ import annotations

import copy
from pathlib import Path

import pytest
import yaml

from tgos.eventlog import tcg
from tgos.tpm import quote as q
from tgos.tpm import structures as s

VEC = Path(__file__).parent / "vectors"
VMS = [d.name for d in sorted(VEC.iterdir()) if (d / "eventlog.bin").exists()] if VEC.exists() else []
FIRMWARE_LOG_PCRS = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 14]  # PCRs extended only by pre-OS components


def _yaml_banks(doc: dict) -> dict[str, dict[int, bytes]]:
    out = {}
    for bank, vals in doc.items():
        if bank not in s.HASH_ALG_IDS:
            continue
        size = s.DIGEST_SIZES[s.HASH_ALG_IDS[bank]]
        out[bank] = {int(k): int(v).to_bytes(size, "big") for k, v in vals.items()}
    return out


def quoted_pcrs(vm: str) -> dict[str, dict[int, bytes]]:
    """SHA-256 PCR values tpm2_quote printed right after quoting (diagnostic; the verifier uses replay)."""
    return _yaml_banks(yaml.safe_load((VEC / vm / "quote.yaml").read_text())["pcrs"])


def read_pcrs(vm: str) -> dict[str, dict[int, bytes]]:
    """Both banks from tpm2_pcrread taken after the quote (PCRs 0-9/14 cannot change after boot)."""
    return _yaml_banks(yaml.safe_load((VEC / vm / "pcrs.yaml").read_text()))


@pytest.fixture(params=VMS)
def vm(request):
    return request.param


def load(vm):
    d = VEC / vm
    return dict(log=tcg.parse((d / "eventlog.bin").read_bytes()), ak=s.parse_public((d / "ak.pub").read_bytes()),
                msg=(d / "quote.msg").read_bytes(), sig=(d / "quote.sig").read_bytes(),
                nonce=(d / "nonce.bin").read_bytes())


def test_vectors_present():
    assert VMS, "no captured vectors found"


def test_eventlog_parses_and_has_both_banks(vm):
    log = load(vm)["log"]
    assert {"sha1", "sha256"} <= set(log.algorithms)
    assert len(log.events) > 20
    assert all(set(e.digests) == {"sha1", "sha256"} for e in log.events if e.type != tcg.EV_NO_ACTION)


def test_replay_matches_tpm_for_firmware_pcrs(vm):
    log = load(vm)["log"]
    tpm = read_pcrs(vm)
    for bank in ("sha1", "sha256"):
        replayed = log.replay(bank)
        for p in FIRMWARE_LOG_PCRS:
            assert replayed[p] == tpm[bank][p], f"{bank} PCR {p} replay mismatch"


def test_event_data_is_bound_to_digests(vm):
    log = load(vm)["log"]
    assert tcg.check_all(log) == []
    pcr7 = [e for e in log.by_pcr(7) if e.type in (tcg.EV_EFI_VARIABLE_DRIVER_CONFIG, tcg.EV_EFI_VARIABLE_AUTHORITY)]
    assert pcr7 and all(e.data_check == "bound" for e in pcr7)


def test_grub_kernel_cmdline_is_bound(vm):
    log = load(vm)["log"]
    cmd = [e for e in log.by_pcr(8) if e.text().startswith("kernel_cmdline: ")]
    if vm.endswith("uki"):
        assert cmd == []  # shim -> UKI direct boot: no GRUB, command line lives in the signed UKI (PCR 11)
        return
    assert len(cmd) == 1
    assert tcg.check_event_data(cmd[0]) == "bound"
    assert "root=UUID=" in cmd[0].text()


def test_secure_boot_enabled_in_pcr7(vm):
    log = load(vm)["log"]
    sb = [e for e in log.by_pcr(7) if e.type == tcg.EV_EFI_VARIABLE_DRIVER_CONFIG and e.decoded.name == "SecureBoot"]
    assert len(sb) == 1 and sb[0].decoded.data == b"\x01"


def test_quote_verifies_with_replayed_and_quoted_pcrs(vm):
    v = load(vm)
    assert s.check_attestation_key(v["ak"]) == []
    pcrs = quoted_pcrs(vm)
    replayed = v["log"].replay("sha256")
    for p in FIRMWARE_LOG_PCRS:  # the verifier trusts replayed values, never attester-supplied ones
        pcrs["sha256"][p] = replayed[p]
    res = q.verify_quote(v["msg"], v["sig"], v["ak"], v["nonce"], pcrs,
                         required_pcrs={"sha256": set(FIRMWARE_LOG_PCRS)})
    assert res.ok, res.problems
    assert res.attest.clock_info.safe


# --- Negative tests: every tampering must be detected ----------------------------------------------------------
def test_wrong_nonce_rejected(vm):
    v = load(vm)
    res = q.verify_quote(v["msg"], v["sig"], v["ak"], b"\x00" * 32)
    assert not res.ok and "nonce" in res.problems[0]


def test_modified_quote_rejected(vm):
    v = load(vm)
    msg = bytearray(v["msg"])
    msg[-1] ^= 0x01  # flip one bit of the PCR digest
    res = q.verify_quote(bytes(msg), v["sig"], v["ak"], v["nonce"])
    assert not res.ok and not res.signature_valid


def test_forged_cmdline_text_detected(vm):
    if vm.endswith("uki"):
        pytest.skip("no GRUB command line in UKI boots")
    log = load(vm)["log"]
    ev = copy.deepcopy(next(e for e in log.by_pcr(8) if e.text().startswith("kernel_cmdline: ")))
    # Rewrite the measured text while keeping its digest: overwrite the first "root" parameter (present in every
    # vector: rootflags=subvol=root on Fedora Cloud, root=UUID=... on TGOS) with a same-length forged parameter.
    i = ev.data.index(b"root")
    forged = b"lockdown=integrity"
    ev.data = ev.data[:i] + forged + ev.data[i + len(forged):]
    assert ev.data != copy.deepcopy(next(e for e in log.by_pcr(8) if e.text().startswith("kernel_cmdline: "))).data
    assert tcg.check_event_data(ev) == "mismatch"


def test_forged_event_digest_breaks_quote_binding(vm):
    v = load(vm)
    log = v["log"]
    ev = next(e for e in log.by_pcr(4) if e.type == tcg.EV_EFI_BOOT_SERVICES_APPLICATION)
    ev.digests["sha256"] = bytes(32)  # attacker claims a different boot application was loaded
    pcrs = quoted_pcrs(vm)
    pcrs["sha256"].update({p: val for p, val in log.replay("sha256").items() if p in FIRMWARE_LOG_PCRS})
    res = q.verify_quote(v["msg"], v["sig"], v["ak"], v["nonce"], pcrs)
    assert not res.ok and res.pcr_digest_matches is False


def test_non_restricted_key_rejected(vm):
    ak = load(vm)["ak"]
    weak = copy.copy(ak)
    weak.attributes &= ~s.OA_RESTRICTED
    assert "AK lacks restricted" in s.check_attestation_key(weak)
