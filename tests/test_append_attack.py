"""Post-boot PCR-extension ("append") attacks against the measured-boot policy (TGOS finding R1/M6).

Root on an UNPROTECTED boot can extend PCRs 0-15 through /dev/tpmrm0 and append matching events to the log it
submits; replay then still matches the quoted PCRs. These tests append forged events to the genuine Fedora 45 log
exactly as such an attacker would (digest = hash of the forged payload) and require the policy to fail closed.
"""
from __future__ import annotations

import copy
import hashlib
import struct
from pathlib import Path

from tgos.eventlog import tcg, uefi
from tgos.policy import measured
from tgos.policy.checks import FAIL, PASS, EvalContext, eac_v2_verdict, evaluate
from tgos.policy.wellknown import WellKnownKeys

VM = Path(__file__).parent / "vectors" / "fc45-generic"
WK = WellKnownKeys.load()
PROTECTED = ("lockdown=integrity module.sig_enforce=1 sysctl.kernel.kexec_load_disabled=1 intel_iommu=on "
             "iommu.passthrough=0 iommu.strict=1 tgos.mode=protected")


def event(pcr: int, etype: int, data: bytes, digest_payload: bytes | None = None) -> bytes:
    payload = data if digest_payload is None else digest_payload
    digests = struct.pack("<H", 0x0004) + hashlib.sha1(payload).digest() + struct.pack("<H", 0x000B) + hashlib.sha256(payload).digest()
    return struct.pack("<III", pcr, etype, 2) + digests + struct.pack("<I", len(data)) + data


def genuine() -> bytes:
    return (VM / "eventlog.bin").read_bytes()


def ctx_for(mb):
    mv = {n: (VM / "mok" / n).read_bytes() for n in ("MokListRT", "MokListXRT", "MokListTrustedRT")}
    return EvalContext(mode="local", log_bound=True, mok_binding=measured.bind_mok_variables(mb, mv), mok_variables=mv)


def test_genuine_log_has_no_anomalies():
    mb = measured.interpret(tcg.parse(genuine()))
    assert mb.anomalies == [] and mb.kernel_cmdline_events == 1


def test_appended_protected_cmdline_is_rejected():
    log = tcg.parse(genuine())
    original = next(e for e in log.by_pcr(8) if e.text().startswith("kernel_cmdline: ")).text()[len("kernel_cmdline: "):]
    forged_body = (original + " " + PROTECTED).encode()
    raw = genuine() + event(8, tcg.EV_IPL, b"kernel_cmdline: " + forged_body + b"\x00", digest_payload=forged_body)
    forged = tcg.parse(raw)
    assert tcg.check_all(forged) == []          # the forged event is self-consistent: data matches its digest
    mb = measured.interpret(forged)
    assert mb.kernel_cmdline.last("lockdown") is None          # first (genuine, general) command line is used
    assert any("additional kernel_cmdline" in a for a in mb.anomalies)
    checks = {c.id: c for c in evaluate(mb, None, WK, ctx_for(mb))}
    assert checks["MB-2"].status == FAIL and checks["K-3"].status == FAIL and checks["K-1"].status == FAIL
    assert eac_v2_verdict(list(checks.values()))["state"] == "not_met"


def _secure_boot_off_log() -> bytes:
    """The genuine log rewritten as if Secure Boot had been off (SecureBoot data 0x00, digests recomputed)."""
    log = tcg.parse(genuine())
    ev = next(e for e in log.by_pcr(7) if e.type == tcg.EV_EFI_VARIABLE_DRIVER_CONFIG and e.decoded.name == "SecureBoot")
    raw = bytearray(genuine())
    new_data = ev.data[:-1] + b"\x00"
    old = struct.pack("<H", 0x0004) + ev.digests["sha1"] + struct.pack("<H", 0x000B) + ev.digests["sha256"]
    new = struct.pack("<H", 0x0004) + hashlib.sha1(new_data).digest() + struct.pack("<H", 0x000B) + hashlib.sha256(new_data).digest()
    pos = bytes(raw).index(old + struct.pack("<I", len(ev.data)) + ev.data)
    raw[pos:pos + len(old) + 4 + len(ev.data)] = new + struct.pack("<I", len(new_data)) + new_data
    return bytes(raw)


def test_appended_secureboot_on_after_separator_is_rejected():
    base = _secure_boot_off_log()
    assert measured.interpret(tcg.parse(base)).secure_boot is False
    sb_on = uefi.guid_bytes(uefi.EFI_GLOBAL_VARIABLE) + struct.pack("<QQ", 10, 1) + "SecureBoot".encode("utf-16-le") + b"\x01"
    mb = measured.interpret(tcg.parse(base + event(7, tcg.EV_EFI_VARIABLE_DRIVER_CONFIG, sb_on)))
    assert mb.secure_boot is False
    assert any("after the PCR 7 separator" in a for a in mb.anomalies)
    checks = {c.id: c for c in evaluate(mb, None, WK, ctx_for(mb))}
    assert checks["SB-1"].status == FAIL and checks["MB-2"].status == FAIL


def test_appended_benign_moklist_is_rejected():
    benign = (VM / "mok" / "MokListRT").read_bytes()
    raw = genuine() + event(14, tcg.EV_IPL, b"MokList\x00", digest_payload=benign + b"x")
    mb = measured.interpret(tcg.parse(raw))
    assert any("duplicate PCR 14 'MokList'" in a for a in mb.anomalies)
    assert mb.mok_event_digests["MokList"] == hashlib.sha256(benign).hexdigest()  # genuine first event kept


def test_shim_raw_der_authority_is_parsed():
    der = uefi.parse_signature_lists((VM / "mok" / "MokListRT").read_bytes())[0].entries[0].data
    a = measured._cert_authority("Shim", der)
    assert a.kind == "x509" and WK.is_well_known(a.spki_sha256)


def test_unparseable_authority_fails_sb2():
    mb = measured.interpret(tcg.parse(genuine()))
    mb2 = copy.deepcopy(mb)
    mb2.authorities.append(measured._cert_authority("Shim", b"\x01\x02garbage"))
    assert {c.id: c for c in evaluate(mb, None, WK, ctx_for(mb))}["SB-2"].status == PASS
    checks = {c.id: c for c in evaluate(mb2, None, WK, ctx_for(mb2))}
    assert checks["SB-2"].status == FAIL and checks["K-1"].status == FAIL
