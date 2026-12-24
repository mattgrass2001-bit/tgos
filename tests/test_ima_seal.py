"""IMA boot_aggregate seal (review eventlog-1 part 1, policy-2) and malformed-log handling (review eventlog-2).

Replaying the TCG event log proves WHICH digests PCRs 0-9 hold, not WHEN they were extended: root can extend PCRs after
boot and append matching events, also on boots whose PCR 8 is genuinely empty (shim -> UKI). IMA's first measurement,
boot_aggregate = SHA-256(PCR 0 || ... || PCR 9) read when the kernel started, is extended into PCR 10; binding PCR 10 by
replaying the IMA list (never by trusting the attester's value) seals PCRs 0-9 against post-boot extension.

Genuine data: tests/vectors/<vm>/{eventlog.bin, ima.bin, quote.*} from the lab VMs (swtpm vTPM, OVMF Secure Boot).
The end-to-end tests drive the REAL Verifier with a simulated TPM whose PCRs hold the genuine vectors' values plus what an
attacker with root extends; only key handling/signing is simulated, every verifier code path is real.
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import hmac
import json
import random
import struct
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest
import yaml
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms
from cryptography.x509.oid import NameOID

try:
    from cryptography.hazmat.decrepit.ciphers.modes import CFB
except ImportError:  # pragma: no cover - older cryptography
    from cryptography.hazmat.primitives.ciphers.modes import CFB

import keyproof_support as kp
from tgos.eventlog import ima, tcg, uefi
from tgos.evidence import QUOTE_PCRS, REQUIRED_BOUND_PCRS, Evidence, derive_nonce
from tgos.policy import cmdline as kcmd
from tgos.policy import measured
from tgos.policy.checks import FAIL, NA, PASS, UNKNOWN, WARN, EvalContext, RuntimeState, eac_v2_verdict, evaluate
from tgos.policy.wellknown import WellKnownKeys
from tgos.status import collectors
from tgos.tpm import credential as cred
from tgos.tpm import ekcert
from tgos.tpm import quote as q
from tgos.tpm import structures as s
from tgos.verifier import service
from tgos.verifier.service import Verifier

VEC = Path(__file__).parent / "vectors"
VMS = ("fc45-generic", "fc45-uki")
MOK_NAMES = ("MokListRT", "MokListXRT", "MokListTrustedRT")
LEGACY_QUOTE_PCRS = tuple(p for p in QUOTE_PCRS if p != 10)       # what agents quoted before the seal existed
WK = WellKnownKeys.load()
KERNEL_LSM = "lockdown,capability,yama,selinux,bpf,landlock,ipe,ima,evm"   # runtime.txt of both vectors
# What root writes into PCR 8 on the UKI machine (review eventlog-1 repro): the protected arguments, never booted.
FORGED_BODY = (b"(hd0,gpt3)/boot/vmlinuz-7.2.11-300.fc45.x86_64 root=UUID=89f8a76e-bfd7-4e60-89f8-b1769a33429a ro "
               b"console=tty0 console=ttyS0 lockdown=integrity module.sig_enforce=1 sysctl.kernel.kexec_load_disabled=1 "
               b"intel_iommu=on iommu.passthrough=0 iommu.strict=1 lsm=lockdown,capability,yama,selinux,bpf,landlock "
               b"tgos.mode=protected")
EAC_MEASURED = ("SB-1", "SB-2", "SB-3", "K-1", "K-2", "K-3", "K-4", "K-5", "IO-1")


# --- genuine vectors and log surgery ----------------------------------------------------------------------------
def raw_log(vm: str) -> bytes:
    return (VEC / vm / "eventlog.bin").read_bytes()


def raw_ima(vm: str) -> bytes:
    return (VEC / vm / "ima.bin").read_bytes()


def quoted_pcrs(vm: str) -> dict[int, bytes]:
    """SHA-256 PCR 0-15 as the vTPM quoted them (quote.yaml)."""
    vals = yaml.safe_load((VEC / vm / "quote.yaml").read_text())["pcrs"]["sha256"]
    return {int(k): int(v).to_bytes(32, "big") for k, v in vals.items()}


def extend(value: bytes, payload: bytes) -> bytes:
    return hashlib.sha256(value + hashlib.sha256(payload).digest()).digest()


def tcg_event(pcr: int, etype: int, data: bytes, payload: bytes | None = None) -> bytes:
    """A TCG_PCR_EVENT2 with SHA-1 + SHA-256 digests of `payload` (default: the data), as a measuring agent writes it."""
    payload = data if payload is None else payload
    digests = (struct.pack("<H", 0x0004) + hashlib.sha1(payload).digest() +
               struct.pack("<H", 0x000B) + hashlib.sha256(payload).digest())
    return struct.pack("<III", pcr, etype, 2) + digests + struct.pack("<I", len(data)) + data


def records(raw: bytes) -> list[tuple[int, int, int]]:
    """(index as numbered by tcg.parse, start, end) of every record after the Spec ID event."""
    out, pos, idx = [], 32 + struct.unpack_from("<I", raw, 28)[0], 0
    while pos + 12 <= len(raw):
        count = struct.unpack_from("<I", raw, pos + 8)[0]
        p = pos + 12
        for _ in range(count):
            p += 2 + {0x0004: 20, 0x000B: 32}[struct.unpack_from("<H", raw, p)[0]]
        end = p + 4 + struct.unpack_from("<I", raw, p)[0]
        idx += 1
        out.append((idx, pos, end))
        pos = end
    return out


def rewrite(raw: bytes, replace: dict[int, bytes | None] | None = None, insert_before: dict[int, bytes] | None = None) -> bytes:
    """Replace whole records (None drops one) and/or insert records before a given event index."""
    replace, insert_before = replace or {}, insert_before or {}
    head = 32 + struct.unpack_from("<I", raw, 28)[0]
    out = bytearray(raw[:head])
    for idx, start, end in records(raw):
        out += insert_before.get(idx, b"")
        rec = replace.get(idx, raw[start:end])
        out += rec or b""
    return bytes(out)


def ima_with_boot_aggregate(raw: bytes, digest: bytes) -> bytes:
    """The IMA list with entry 0 (ima-ng boot_aggregate) recomputed for another boot (template digest included)."""
    data = (struct.pack("<I", 40) + b"sha256:\x00" + digest + struct.pack("<I", 15) + b"boot_aggregate\x00")
    name_len = struct.unpack_from("<I", raw, 24)[0]
    end = 28 + name_len + 4 + struct.unpack_from("<I", raw, 28 + name_len)[0]
    entry = (struct.pack("<I", 10) + hashlib.sha1(data).digest() + struct.pack("<I", 6) + b"ima-ng" +
             struct.pack("<I", len(data)) + data)
    return entry + raw[end:]


def ima_entry(template: str, fields: list[bytes], pcr: int = 10, violation: bool = False) -> bytes:
    data = b"".join(struct.pack("<I", len(f)) + f for f in fields)
    digest = bytes(20) if violation else hashlib.sha1(data).digest()
    return (struct.pack("<I", pcr) + digest + struct.pack("<I", len(template)) + template.encode() +
            struct.pack("<I", len(data)) + data)


def aggregate(log_bytes: bytes) -> bytes:
    rep = tcg.parse(log_bytes).replay("sha256")
    return hashlib.sha256(b"".join(rep[p] for p in range(10))).digest()


def protected_args() -> str:
    lines = (VEC.parent.parent / "data" / "protected-kargs.conf").read_text().splitlines()
    args = " ".join(t for line in lines for t in line.split("#", 1)[0].split())
    return args.replace("@LSM@", KERNEL_LSM)


def protected_boot(drop_authorities: bool = False) -> tuple[bytes, bytes, dict[int, bytes], str]:
    """An honest, sealed Protected Gaming Mode boot built from the genuine GRUB vector: GRUB's `linux` command and
    kernel_cmdline carry the canonical protected arguments (digests recomputed), IMA's boot_aggregate and PCR 10 match
    that boot, and the TPM holds exactly its replay. `drop_authorities`: firmware that verifies nothing (Secure Boot
    'on', 'Always Execute') so PCR 7 has no authority events."""
    raw = raw_log("fc45-generic")
    log = tcg.parse(raw)
    edits: dict[int, bytes | None] = {}
    body = ""
    for e in log.by_pcr(8):
        text = e.data.rstrip(b"\x00").decode()
        prefix = "kernel_cmdline: " if text.startswith("kernel_cmdline: ") else "grub_cmd: "
        if text.startswith(("kernel_cmdline: ", "grub_cmd: linux ")):
            new = text[len(prefix):] + " " + protected_args()       # GRUB hashes the text after its prefix
            edits[e.index] = tcg_event(8, tcg.EV_IPL, (prefix + new).encode() + b"\x00", new.encode())
            if prefix == "kernel_cmdline: ":
                body = new
    if drop_authorities:
        edits.update({e.index: None for e in log.by_pcr(7) if e.type == tcg.EV_EFI_VARIABLE_AUTHORITY})
    log_bytes = rewrite(raw, edits)
    ima_bytes = ima_with_boot_aggregate(raw_ima("fc45-generic"), aggregate(log_bytes))
    pcrs = quoted_pcrs("fc45-generic")
    pcrs.update({p: v for p, v in tcg.parse(log_bytes).replay("sha256").items() if p in REQUIRED_BOUND_PCRS})
    pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
    return log_bytes, ima_bytes, pcrs, body


def authority_events(vm: str = "fc45-generic") -> list[bytes]:
    """Copies of the genuine PCR 7 authority records, as root would re-extend and append them."""
    raw = raw_log(vm)
    idx = {e.index for e in tcg.parse(raw).by_pcr(7) if e.type == tcg.EV_EFI_VARIABLE_AUTHORITY}
    return [raw[start:end] for i, start, end in records(raw) if i in idx]


def extended(pcrs: dict[int, bytes], recs: list[bytes], log_bytes: bytes) -> dict[int, bytes]:
    """The TPM's PCRs after root ran tpm2_pcrextend with each record's SHA-256 digest, in order."""
    pcrs = dict(pcrs)
    spec_id = log_bytes[:32 + struct.unpack_from("<I", log_bytes, 28)[0]]
    for rec in recs:
        e = tcg.parse(spec_id + rec).events[0]
        pcrs[e.pcr] = hashlib.sha256(pcrs[e.pcr] + e.digests["sha256"]).digest()
    return pcrs


def append_extended(log_bytes: bytes, pcrs: dict[int, bytes], recs: list[bytes]) -> tuple[bytes, dict[int, bytes]]:
    """Root after boot: extend the TPM with each record's SHA-256 digest and append the record to the uploaded log."""
    return log_bytes + b"".join(recs), extended(pcrs, recs, log_bytes)


# --- simulated TPM (signing/credential side only) ------------------------------------------------------------------
EK_POLICY = bytes.fromhex("837197674484B3F81A90CC8D46A5D724FD52D76E06520B64F2A1DA1B331469AA")


def _tpm2b(b: bytes) -> bytes:
    return struct.pack(">H", len(b)) + b


def _public_area(key: rsa.RSAPrivateKey, ek: bool) -> bytes:
    n = key.public_key().public_numbers().n.to_bytes(256, "big")
    if ek:
        attrs = (s.OA_FIXED_TPM | s.OA_FIXED_PARENT | s.OA_SENSITIVE_DATA_ORIGIN | s.OA_ADMIN_WITH_POLICY |
                 s.OA_RESTRICTED | s.OA_DECRYPT)
        body = (struct.pack(">HHI", s.ALG_RSA, s.ALG_SHA256, attrs) + _tpm2b(EK_POLICY) +
                struct.pack(">HHH", s.ALG_AES, 128, s.ALG_CFB) + struct.pack(">H", s.ALG_NULL) +
                struct.pack(">HI", 2048, 0) + _tpm2b(n))
    else:
        attrs = (s.OA_FIXED_TPM | s.OA_FIXED_PARENT | s.OA_SENSITIVE_DATA_ORIGIN | s.OA_USER_WITH_AUTH |
                 s.OA_RESTRICTED | s.OA_SIGN_ENCRYPT)
        body = (struct.pack(">HHI", s.ALG_RSA, s.ALG_SHA256, attrs) + _tpm2b(b"") + struct.pack(">H", s.ALG_NULL) +
                struct.pack(">HH", s.ALG_RSASSA, s.ALG_SHA256) + struct.pack(">HI", 2048, 0) + _tpm2b(n))
    return _tpm2b(body)


class SimTPM:
    """EK/AK with an EK certificate under a test anchor; ActivateCredential and Quote over the PCRs it is given."""

    def __init__(self, workdir: Path):
        self.ek = rsa.generate_private_key(65537, 2048)
        self.ak = rsa.generate_private_key(65537, 2048)
        self.ek_public, self.ak_public = _public_area(self.ek, True), _public_area(self.ak, False)
        self.ak_area = s.parse_public(self.ak_public)
        ca_key = rsa.generate_private_key(65537, 2048)
        now = dt.datetime.now(dt.timezone.utc)
        ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "tgos test EK CA (virtual)")])
        ca = (x509.CertificateBuilder().subject_name(ca_name).issuer_name(ca_name).public_key(ca_key.public_key())
              .serial_number(1).not_valid_before(now - dt.timedelta(days=1)).not_valid_after(now + dt.timedelta(days=30))
              .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True).sign(ca_key, hashes.SHA256()))
        self.ca_path = workdir / "test-ek-ca.pem"
        self.ca_path.write_bytes(ca.public_bytes(serialization.Encoding.PEM))
        ek_cert = (x509.CertificateBuilder().subject_name(x509.Name([])).issuer_name(ca_name)
                   .public_key(self.ek.public_key()).serial_number(2)
                   .not_valid_before(now - dt.timedelta(days=1)).not_valid_after(now + dt.timedelta(days=30))
                   .add_extension(x509.SubjectAlternativeName([x509.DirectoryName(x509.Name([
                       x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.1"), "id:494E5443"),
                       x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.2"), "tgos-sim"),
                       x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.3"), "id:00010000")]))]), critical=True)
                   .add_extension(x509.ExtendedKeyUsage([x509.ObjectIdentifier("2.23.133.8.1")]), critical=False)
                   .sign(ca_key, hashes.SHA256()))
        self.ek_cert_der = ek_cert.public_bytes(serialization.Encoding.DER)

    def activate_credential(self, cred_file: bytes) -> bytes:
        p = 8
        n = struct.unpack(">H", cred_file[p:p + 2])[0]
        id_obj = cred_file[p + 2:p + 2 + n]
        p += 2 + n
        m = struct.unpack(">H", cred_file[p:p + 2])[0]
        seed = self.ek.decrypt(cred_file[p + 2:p + 2 + m], padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),
                                                                       algorithm=hashes.SHA256(), label=b"IDENTITY\x00"))
        hl = struct.unpack(">H", id_obj[:2])[0]
        integrity, enc_identity = id_obj[2:2 + hl], id_obj[2 + hl:]
        name = self.ak_area.name
        hmac_key = cred.kdfa(s.ALG_SHA256, seed, "INTEGRITY", b"", b"", 256)
        assert hmac.compare_digest(hmac.new(hmac_key, enc_identity + name, "sha256").digest(), integrity)
        sym = cred.kdfa(s.ALG_SHA256, seed, "STORAGE", name, b"", 128)
        dec = Cipher(algorithms.AES(sym), CFB(bytes(16))).decryptor()
        plain = dec.update(enc_identity) + dec.finalize()
        return plain[2:2 + struct.unpack(">H", plain[:2])[0]]

    def quote(self, nonce: bytes, pcrs: dict[int, bytes], selection: tuple[int, ...]) -> tuple[bytes, bytes]:
        digest = hashlib.sha256(b"".join(pcrs[p] for p in sorted(selection))).digest()
        att = (struct.pack(">IH", s.TPM_GENERATED_VALUE, s.TPM_ST_ATTEST_QUOTE) + _tpm2b(b"\x00\x0b" + bytes(32)) +
               _tpm2b(nonce) + struct.pack(">QIIB", 123456789, 7, 0, 1) + struct.pack(">Q", 0x2024012500120000) +
               s.marshal_pcr_selection_list([s.PCRSelection(s.ALG_SHA256, tuple(sorted(selection)))]) + _tpm2b(digest))
        sig = self.ak.sign(att, padding.PKCS1v15(), hashes.SHA256())
        return att, struct.pack(">HH", s.ALG_RSASSA, s.ALG_SHA256) + _tpm2b(sig)


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    work = tmp_path_factory.mktemp("imaseal")
    tpm = SimTPM(work)
    trust = ekcert.TrustStore()
    trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
    return tpm, Verifier(trust, WK, work / "state")


def evidence_body(harness, vm: str, log_bytes: bytes, pcrs: dict[int, bytes], ima_bytes: bytes | None,
                  runtime: dict | None = None, selection: tuple[int, ...] = QUOTE_PCRS,
                  claimed: dict[int, bytes] | None = None, certify: bool = False) -> tuple[str, dict]:
    tpm, v = harness
    sess = v.create_session({"ek_public": _b64(tpm.ek_public), "ak_public": _b64(tpm.ak_public),
                             "ek_certificate": _b64(tpm.ek_cert_der)})
    assert sess["ek_certificate"]["ok"], sess["ek_certificate"]
    secret = tpm.activate_credential(base64.b64decode(sess["credential"]))
    msg, sig = tpm.quote(derive_nonce(sess["session_id"], secret), pcrs, selection)
    reported = {p: pcrs[p] for p in selection}
    reported.update(claimed or {})
    ev = Evidence(session_id=sess["session_id"], ek_public=tpm.ek_public, ek_certificate=tpm.ek_cert_der,
                  ak_public=tpm.ak_public, quote_message=msg, quote_signature=sig, quoted_pcrs={"sha256": reported},
                  event_log=log_bytes, uefi_variables={n: (VEC / vm / "mok" / n).read_bytes() for n in MOK_NAMES},
                  runtime=runtime or {}, ima_log=ima_bytes)
    if certify:                                                 # the TPM certifies its AK too (D-365)
        ev.key_proof = [kp.answer(tpm, f) for f in kp.files_of(sess)]
    return sess["session_id"], json.loads(ev.to_json())


def appraise(harness, vm, log_bytes, pcrs, ima_bytes, **kw) -> dict:
    sid, body = evidence_body(harness, vm, log_bytes, pcrs, ima_bytes, **kw)
    return harness[1].appraise(sid, body)["result"]


def by_id(result: dict) -> dict[str, dict]:
    return {c["id"]: c for c in result["checks"]}


def state(result: dict) -> str:
    return result["verdicts"]["eac_linux_v2_platform_requirements"]["state"]


def protected_runtime(body: str) -> dict:
    """Honest runtime of a protected boot (remote mode: attester data can only add failures)."""
    return {"kernel_release": "7.2.11-300.fc45.x86_64", "os_id": "fedora", "os_version": "45",
            "proc_cmdline": "BOOT_IMAGE=" + body, "lockdown": "integrity", "lsm": KERNEL_LSM.split(","),
            "sig_enforce": True, "kexec_load_disabled": 1, "tainted": 0, "iommu_groups": 6,
            "iommu_domain_types": ["DMA-FQ"] * 6, "dmar_or_ivrs_present": True, "virtualization": "kvm",
            "cpu_vendor": "GenuineIntel", "cpu_flags": ["smap", "smep", "umip"]}


# === 1. IMA list parsing and replay on the genuine vectors ========================================================
@pytest.mark.parametrize("vm", VMS)
def test_genuine_ima_list_replays_to_the_quoted_pcr10(vm):
    log = ima.parse(raw_ima(vm))
    assert log.entries and {e.template for e in log.entries} == {"ima-ng"} and {e.pcr for e in log.entries} == {10}
    # SHA-256 bank: recomputed from template data (the binary list only carries SHA-1 digests)
    assert log.bound_prefix(quoted_pcrs(vm)[10]) == len(log.entries)
    # SHA-1 bank, independently read with tpm2_pcrread: the same recomputation rule reproduces it
    sha1 = yaml.safe_load((VEC / vm / "pcrs.yaml").read_text())["sha1"]
    assert log.replay_prefixes("sha1")[-1] == int(sha1[10]).to_bytes(20, "big")


@pytest.mark.parametrize("vm", VMS)
def test_genuine_boot_aggregate_seals_the_replayed_event_log(vm):
    ilog = ima.parse(raw_ima(vm))
    assert ilog.entries[0].name == "boot_aggregate" and ilog.entries[0].event_digest()[0] == "sha256"
    seal = ima.check_boot_aggregate(ilog, len(ilog.entries), tcg.parse(raw_log(vm)))
    assert seal.state == ima.SEAL_OK, seal.detail
    assert seal.boot_aggregate == aggregate(raw_log(vm)).hex() == seal.replayed_pcr0_9


@pytest.mark.parametrize("vm", VMS)
def test_genuine_vtpm_quote_binds_pcr10_only_through_ima_replay(vm):
    """The vTPM-signed quote of each vector verifies with PCR 10 derived from ima.bin; the attester's PCR 10 claim is
    discarded, and without the list the quote cannot verify (PCR 10 is never taken from the attester)."""
    d = VEC / vm
    ak, msg, sig, nonce = (s.parse_public((d / "ak.pub").read_bytes()), (d / "quote.msg").read_bytes(),
                           (d / "quote.sig").read_bytes(), (d / "nonce.bin").read_bytes())
    log = tcg.parse(raw_log(vm))

    def values(claimed10: bytes) -> dict:
        vals = quoted_pcrs(vm)
        vals.update({p: v for p, v in log.replay("sha256").items() if p in REQUIRED_BOUND_PCRS})
        vals[10] = claimed10
        return {"sha256": vals}

    pcr_values = values(b"\x5a" * 32)               # a lying attester
    seal, note = service.bind_ima_pcr10(msg, sig, pcr_values, raw_ima(vm), log)
    assert seal.state == ima.SEAL_OK and seal.ima_entries_bound == len(ima.parse(raw_ima(vm)).entries), seal
    assert pcr_values["sha256"][10] == quoted_pcrs(vm)[10] and "IMA measurements" in note
    assert q.verify_quote(msg, sig, ak, nonce, pcr_values, required_pcrs={"sha256": set(REQUIRED_BOUND_PCRS)}).ok
    # entries IMA added after the quote are not bound: the shortest reproducing prefix is used
    later = raw_ima(vm) + ima_entry("ima-ng", [b"sha256:\x00" + bytes(range(32)), b"/usr/bin/late\x00"])
    pcr_values = values(quoted_pcrs(vm)[10])
    seal, _ = service.bind_ima_pcr10(msg, sig, pcr_values, later, log)
    assert seal.state == ima.SEAL_OK and seal.ima_entries_bound == len(ima.parse(raw_ima(vm)).entries)
    # no list: the honest attester's value is NOT used either, so the quote cannot verify
    pcr_values = values(quoted_pcrs(vm)[10])
    seal, note = service.bind_ima_pcr10(msg, sig, pcr_values, None, log)
    assert seal.state == ima.SEAL_NO_EVIDENCE and "no IMA measurement list" in note
    assert not q.verify_quote(msg, sig, ak, nonce, pcr_values).ok
    # a list that lacks quoted entries cannot be bound
    pcr_values = values(quoted_pcrs(vm)[10])
    seal, _ = service.bind_ima_pcr10(msg, sig, pcr_values, _drop_last_entry(raw_ima(vm)), log)
    assert seal.state == ima.SEAL_MISSING
    assert not q.verify_quote(msg, sig, ak, nonce, pcr_values).ok


def _drop_last_entry(raw: bytes) -> bytes:
    offsets, pos = [], 0
    while pos < len(raw):
        offsets.append(pos)
        nl = struct.unpack_from("<I", raw, pos + 24)[0]
        pos += 28 + nl + 4 + struct.unpack_from("<I", raw, pos + 28 + nl)[0]
    return raw[:offsets[-1]]


# === 2. End to end through the real Verifier: genuine boots stay sealed ==========================================
@pytest.mark.parametrize("vm", VMS)
def test_e2e_genuine_vectors_are_sealed(harness, vm):
    # the attester's own PCR 10 claim is irrelevant: the verifier derives PCR 10 from the IMA list
    res = appraise(harness, vm, raw_log(vm), quoted_pcrs(vm), raw_ima(vm), claimed={10: bytes(32)})
    c = by_id(res)
    assert res["quote"]["ok"] and c["MB-1"]["status"] == PASS, c["MB-1"]["detail"]
    assert res["boot"]["boot_seal"]["state"] == "ok" and "IMA measurements" in c["MB-1"]["detail"]
    assert "boot_aggregate seal" not in json.dumps([x["detail"] for x in res["checks"] if x["status"] != PASS])
    if vm == "fc45-generic":   # stock general-purpose GRUB boot: the seal withholds nothing
        assert c["MB-2"]["status"] == PASS and "seal verified" in c["MB-2"]["detail"]
        assert c["SB-1"]["status"] == c["SB-2"]["status"] == PASS


def test_e2e_sealed_protected_boot_is_met(harness):
    """Positive control: an honest Protected Gaming Mode boot with a matching seal still reaches the best verdict."""
    log_bytes, ima_bytes, pcrs, body = protected_boot()
    res = appraise(harness, "fc45-generic", log_bytes, pcrs, ima_bytes, runtime=protected_runtime(body))
    assert res["boot"]["boot_seal"]["state"] == "ok"
    assert state(res) == "met_on_virtual_tpm", [(x["id"], x["status"], x["detail"][:120]) for x in res["checks"]]


# === 3. eventlog-1 / policy-2: empty-PCR-8 UKI boot + injected kernel_cmdline ======================================
def _uki_injection(where: str) -> tuple[bytes, dict[int, bytes]]:
    raw = raw_log("fc45-uki")
    forged = tcg_event(8, tcg.EV_IPL, b"kernel_cmdline: " + FORGED_BODY + b"\x00", FORGED_BODY)
    if where == "appended":
        log_bytes = raw + forged
    else:  # before 'Exit Boot Services Invocation': cross-PCR order is attacker-chosen
        ebs = next(e for e in tcg.parse(raw).events if e.pcr == 5 and e.text().startswith("Exit Boot Services Invocation"))
        log_bytes = rewrite(raw, insert_before={ebs.index: forged})
    pcrs = quoted_pcrs("fc45-uki")
    assert pcrs[8] == bytes(32)                                   # genuinely empty PCR 8
    pcrs[8] = extend(pcrs[8], FORGED_BODY)                        # root: tpm2_pcrextend 8:sha256=H(body)
    assert tcg.parse(log_bytes).replay("sha256")[8] == pcrs[8]    # replay still matches the TPM
    return log_bytes, pcrs


@pytest.mark.parametrize("where", ["appended", "before-exit-boot-services"])
def test_e2e_uki_injected_kernel_cmdline_fails_the_seal(harness, where):
    log_bytes, pcrs = _uki_injection(where)
    res = appraise(harness, "fc45-uki", log_bytes, pcrs, raw_ima("fc45-uki"),
                   runtime=protected_runtime(FORGED_BODY.decode()))
    c = by_id(res)
    assert res["quote"]["ok"] and c["MB-1"]["status"] == PASS          # the log IS bound - it is just post-boot
    assert res["boot"]["boot_seal"]["state"] == "mismatch"
    assert c["MB-2"]["status"] == FAIL and "IMA boot_aggregate seal mismatch" in c["MB-2"]["detail"]
    for i in EAC_MEASURED:          # before the seal: all of these passed and the verdict was met_on_virtual_tpm
        assert c[i]["status"] in (FAIL, UNKNOWN), (i, c[i]["status"], c[i]["detail"])
        if c[i]["status"] == UNKNOWN and c[i]["basis"].startswith("measured"):
            assert "boot_aggregate seal mismatch" in c[i]["detail"], (i, c[i]["detail"])
    assert state(res) == "not_met" and "MB-2" in res["verdicts"]["eac_linux_v2_platform_requirements"]["failing"]


def test_e2e_uki_injection_without_ima_list_cannot_pass(harness):
    """Withholding the IMA list does not help: with PCR 10 quoted the quote cannot verify; with the pre-seal PCR
    selection the seal is 'no-ima-evidence' and every PCR 7/8/9/14-derived row is unverified."""
    log_bytes, pcrs = _uki_injection("appended")
    rt = protected_runtime(FORGED_BODY.decode())
    res = appraise(harness, "fc45-uki", log_bytes, pcrs, None, runtime=rt)
    c = by_id(res)
    assert not res["quote"]["ok"] and c["MB-1"]["status"] == FAIL and "no IMA measurement list" in c["MB-1"]["detail"]
    assert res["boot"]["boot_seal"]["state"] == "no-ima-evidence" and state(res) == "not_met"
    res = appraise(harness, "fc45-uki", log_bytes, pcrs, None, runtime=rt, selection=LEGACY_QUOTE_PCRS)
    c = by_id(res)
    assert res["quote"]["ok"] and c["MB-1"]["status"] == PASS and res["boot"]["boot_seal"]["state"] == "no-ima-evidence"
    for i in ("MB-2",) + EAC_MEASURED:
        assert c[i]["status"] in (FAIL, UNKNOWN), (i, c[i]["status"])
        if c[i]["status"] == UNKNOWN and c[i]["basis"].startswith("measured"):
            assert "without the IMA boot_aggregate seal" in c[i]["detail"], (i, c[i]["detail"])
    assert state(res) == "not_met"
    # ... and an IMA list next to a quote that does not cover PCR 10 is not bindable
    res = appraise(harness, "fc45-uki", log_bytes, pcrs, raw_ima("fc45-uki"), runtime=rt, selection=LEGACY_QUOTE_PCRS)
    assert res["boot"]["boot_seal"]["state"] == "missing" and by_id(res)["MB-2"]["status"] == FAIL


def test_e2e_uki_injection_with_forged_ima_list_is_not_bound(harness):
    """A list whose boot_aggregate matches the forged PCRs cannot reproduce the TPM's PCR 10 (the genuine
    boot_aggregate is the first extension since TPM reset); appending a second boot_aggregate does not move entry 0."""
    log_bytes, pcrs = _uki_injection("appended")
    rt = protected_runtime(FORGED_BODY.decode())
    forged_list = ima_with_boot_aggregate(raw_ima("fc45-uki"), aggregate(log_bytes))
    res = appraise(harness, "fc45-uki", log_bytes, pcrs, forged_list, runtime=rt)
    assert not res["quote"]["ok"] and by_id(res)["MB-1"]["status"] == FAIL
    assert res["boot"]["boot_seal"]["state"] == "missing" and state(res) == "not_met"
    # root also extends PCR 10 with a second, matching boot_aggregate entry and appends it to the genuine list
    extra = ima_entry("ima-ng", [b"sha256:\x00" + aggregate(log_bytes), b"boot_aggregate\x00"])
    pcrs10 = dict(pcrs)
    pcrs10[10] = hashlib.sha256(pcrs[10] + hashlib.sha256(ima.parse(extra).entries[0].hash_input).digest()).digest()
    res = appraise(harness, "fc45-uki", log_bytes, pcrs10, raw_ima("fc45-uki") + extra, runtime=rt)
    assert res["quote"]["ok"] and res["boot"]["boot_seal"]["state"] == "mismatch" and state(res) == "not_met"


def test_e2e_uki_forged_full_grub_chain_fails_the_seal(harness):
    """policy-2 verification: requiring the mere PRESENCE of a GRUB chain (PCR 4 GRUB image, PCR 9 kernel/initrd files,
    'linux' before the kernel_cmdline) is bypassed by extending those PCRs too - here with copies of the genuine GRUB
    vector's records - and inserting the events before Exit Boot Services. Whatever the labels say, PCRs 0-9 moved after
    the kernel started, so the seal fails. Round 3 adds a second, IMA-independent layer: PCR 4's second application is
    the UKI shim started, not an allowlisted GRUB build (tests/test_bootpath_anchor.py covers the IMA-off case)."""
    uki, gen = raw_log("fc45-uki"), raw_log("fc45-generic")
    glog = tcg.parse(gen)
    recs = {i: gen[start:end] for i, start, end in records(gen)}
    apps = [recs[e.index] for e in glog.by_pcr(4) if e.type == tcg.EV_EFI_BOOT_SERVICES_APPLICATION][1:]  # after shim
    files = [recs[e.index] for e in glog.by_pcr(9) if e.text().startswith(("(hd0,gpt3)/boot/vmlinuz", "(hd0,gpt3)/boot/initramfs"))]
    linux = b"linux " + FORGED_BODY
    forged = apps + [tcg_event(8, tcg.EV_IPL, b"grub_cmd: " + linux + b"\x00", linux),
                     tcg_event(8, tcg.EV_IPL, b"kernel_cmdline: " + FORGED_BODY + b"\x00", FORGED_BODY)] + files
    assert len(apps) >= 1 and len(files) == 2
    ebs = next(e for e in tcg.parse(uki).events if e.pcr == 5 and e.text().startswith("Exit Boot Services Invocation"))
    log_bytes = rewrite(uki, insert_before={ebs.index: b"".join(forged)})
    pcrs = extended(quoted_pcrs("fc45-uki"), forged, uki)
    assert all(tcg.parse(log_bytes).replay("sha256")[p] == pcrs[p] for p in REQUIRED_BOUND_PCRS)
    res = appraise(harness, "fc45-uki", log_bytes, pcrs, raw_ima("fc45-uki"), runtime=protected_runtime(FORGED_BODY.decode()))
    c = by_id(res)
    assert res["quote"]["ok"] and c["MB-1"]["status"] == PASS and res["boot"]["boot_seal"]["state"] == "mismatch"
    assert c["MB-2"]["status"] == FAIL and "IMA boot_aggregate seal mismatch" in c["MB-2"]["detail"]
    assert "is not an allowlisted GRUB build" in c["MB-2"]["detail"]          # round 3: rejected without the seal too
    assert all(c[i]["status"] in (FAIL, UNKNOWN) for i in EAC_MEASURED) and state(res) == "not_met"


# === 4. PCR 7 appends on the GRUB vector ===========================================================================
def test_e2e_grub_pcr7_secureboot_append_fails_via_seal(harness):
    sb_on = uefi.guid_bytes(uefi.EFI_GLOBAL_VARIABLE) + struct.pack("<QQ", 10, 1) + "SecureBoot".encode("utf-16-le") + b"\x01"
    log_bytes, pcrs = append_extended(raw_log("fc45-generic"), quoted_pcrs("fc45-generic"),
                                      [tcg_event(7, tcg.EV_EFI_VARIABLE_DRIVER_CONFIG, sb_on)])
    res = appraise(harness, "fc45-generic", log_bytes, pcrs, raw_ima("fc45-generic"))
    c = by_id(res)
    assert res["quote"]["ok"] and res["boot"]["boot_seal"]["state"] == "mismatch"
    assert c["MB-2"]["status"] == FAIL and "IMA boot_aggregate seal mismatch" in c["MB-2"]["detail"]
    assert c["SB-1"]["status"] != PASS and state(res) == "not_met"


def test_e2e_grub_pcr7_authority_append_fails_via_seal(harness):
    """Re-extending a copy of a genuine authority event is self-consistent (data matches digest, replay matches the
    TPM) and is not a configuration event after the separator; the seal catches it regardless of event grammar."""
    log_bytes, pcrs = append_extended(raw_log("fc45-generic"), quoted_pcrs("fc45-generic"), authority_events()[:1])
    assert tcg.check_all(tcg.parse(log_bytes)) == []
    res = appraise(harness, "fc45-generic", log_bytes, pcrs, raw_ima("fc45-generic"))
    c = by_id(res)
    assert res["quote"]["ok"] and res["boot"]["boot_seal"]["state"] == "mismatch"
    assert c["MB-2"]["status"] == FAIL and "IMA boot_aggregate seal mismatch" in c["MB-2"]["detail"]
    assert c["SB-2"]["status"] != PASS and state(res) == "not_met"


def test_e2e_always_execute_firmware_authority_append_is_rejected(harness):
    """verifier-2 residual: firmware that measures SecureBoot=1 but verifies nothing (no authority events). Root
    appends copied authority events after boot. Without the seal this was 'met'; now the seal fails."""
    log_bytes, ima_bytes, pcrs, body = protected_boot(drop_authorities=True)
    rt = protected_runtime(body)
    control = appraise(harness, "fc45-generic", log_bytes, pcrs, ima_bytes, runtime=rt)
    assert control["boot"]["boot_seal"]["state"] == "ok" and state(control) == "not_met"
    assert by_id(control)["SB-2"]["status"] == FAIL
    attacked_log, attacked_pcrs = append_extended(log_bytes, pcrs, authority_events())
    res = appraise(harness, "fc45-generic", attacked_log, attacked_pcrs, ima_bytes, runtime=rt)
    c = by_id(res)
    assert res["quote"]["ok"] and res["boot"]["boot_seal"]["state"] == "mismatch"
    assert c["MB-2"]["status"] == FAIL and c["SB-2"]["status"] != PASS and c["K-1"]["status"] != PASS
    assert state(res) == "not_met"


# === 5. Local collector ==============================================================================================
def _local(monkeypatch, workdir: Path, log_bytes: bytes, pcrs: dict[int, bytes], ima_bytes: bytes | None):
    """collect_local_measured_boot with the TPM's sysfs PCRs replaced by `pcrs` and the logs read from files."""
    workdir.mkdir(parents=True, exist_ok=True)
    (workdir / "eventlog.bin").write_bytes(log_bytes)
    ima_path = workdir / "ima.bin"
    if ima_bytes is not None:
        ima_path.write_bytes(ima_bytes)
    monkeypatch.setattr(collectors, "read_pcrs_sysfs", lambda bank="sha256", pcrs_=None: dict(pcrs))
    return collectors.collect_local_measured_boot(str(workdir / "eventlog.bin"), str(ima_path))


@pytest.mark.parametrize("vm", VMS)
def test_local_collector_seal_ok_with_prefix(monkeypatch, tmp_path, vm):
    later = raw_ima(vm) + ima_entry("ima-ng", [b"sha256:\x00" + bytes(32), b"/usr/bin/after-pcr-read\x00"])
    out = _local(monkeypatch, tmp_path, raw_log(vm), quoted_pcrs(vm), later)
    assert out.context.log_bound and out.context.boot_seal == "ok", out.context.boot_seal_detail


def test_local_collector_seal_mismatch_and_missing(monkeypatch, tmp_path):
    # a kernel log that (impossibly for user space) carries a post-boot PCR 8 event matching the extended TPM
    log_bytes, pcrs = _uki_injection("appended")
    out = _local(monkeypatch, tmp_path / "mismatch", log_bytes, pcrs, raw_ima("fc45-uki"))
    assert out.context.log_bound and out.context.boot_seal == "mismatch"
    checks = {c.id: c for c in evaluate(out.measured, None, WK, out.context)}
    assert checks["MB-2"].status == FAIL and "IMA boot_aggregate seal mismatch" in checks["MB-2"].detail
    assert checks["SB-1"].status == UNKNOWN and "seal mismatch" in checks["SB-1"].detail   # a contradiction downgrades
    # IMA present but it never extended the TPM (TPM-bypass): PCR 10 still in reset state
    pcrs = quoted_pcrs("fc45-generic")
    pcrs[10] = bytes(32)
    out = _local(monkeypatch, tmp_path / "bypass", raw_log("fc45-generic"), pcrs, raw_ima("fc45-generic"))
    assert out.context.boot_seal == "missing" and "holds no IMA measurement" in out.context.boot_seal_detail
    checks = {c.id: c for c in evaluate(out.measured, None, WK, out.context)}
    assert checks["MB-2"].status == FAIL and checks["SB-1"].status == PASS   # local: missing fails MB-2 only
    # IMA disabled/unreadable: the kernel-held log cannot be appended to from user space - informational locally
    out = _local(monkeypatch, tmp_path / "no-ima", raw_log("fc45-generic"), quoted_pcrs("fc45-generic"), None)
    assert out.context.boot_seal == "no-ima-evidence"
    assert {c.id: c for c in evaluate(out.measured, None, WK, out.context)}["MB-2"].status == PASS


# === 6. Policy final pass ============================================================================================
def _stock_remote(seal: str | None):
    log = tcg.parse(raw_log("fc45-generic"))
    mb = measured.interpret(log)
    mb.kernel_cmdline = kcmd.parse(mb.kernel_cmdline.raw + " " + protected_args())
    mv = {n: (VEC / "fc45-generic" / "mok" / n).read_bytes() for n in MOK_NAMES}
    ctx = EvalContext(mode="remote", tpm_trust="virtual", ek_ok=True, ak_bound=True, quote_ok=True, log_bound=True,
                      mok_binding=measured.bind_mok_variables(mb, mv), mok_variables=mv, boot_seal=seal,
                      boot_seal_detail=f"test seal {seal}")
    rt = RuntimeState(**{k: v for k, v in protected_runtime(mb.kernel_cmdline.raw).items()
                         if k in RuntimeState.__dataclass_fields__})
    return mb, rt, ctx


def test_policy_remote_seal_states():
    mb, rt, ctx = _stock_remote("ok")
    assert eac_v2_verdict(evaluate(mb, rt, WK, ctx))["state"] == "met_on_virtual_tpm"
    for seal in ("no-ima-evidence", None, "missing", "mismatch"):
        mb, rt, ctx = _stock_remote(seal)
        checks = {c.id: c for c in evaluate(mb, rt, WK, ctx)}
        assert checks["MB-1"].status == PASS and checks["TPM-1"].status == WARN
        assert checks["MB-2"].status == (UNKNOWN if seal in ("no-ima-evidence", None) else FAIL), seal
        for c in checks.values():
            if c.id not in ("MB-1", "MB-2") and c.basis.startswith("measured"):
                assert c.status not in (PASS, WARN, NA), (seal, c.id, c.status)
        v = eac_v2_verdict(list(checks.values()))
        assert v["state"] == "not_met" and "K-3" in v["unverified"], (seal, v)


def test_policy_local_seal_states():
    def local(seal):
        mb, rt, ctx = _stock_remote(seal)
        ctx.mode = "local"
        return {c.id: c for c in evaluate(mb, rt, WK, ctx)}
    for seal in ("ok", "no-ima-evidence", None):
        assert local(seal)["MB-2"].status == PASS and local(seal)["K-3"].status == PASS, seal
    assert local("missing")["MB-2"].status == FAIL and local("missing")["K-3"].status == PASS
    assert local("mismatch")["MB-2"].status == FAIL and local("mismatch")["K-3"].status == UNKNOWN
    assert local("ok")["MB-2"].evidence["boot_seal"] == "ok"


def test_policy_failures_survive_the_seal_pass():
    mb, rt, ctx = _stock_remote(None)
    mb.kernel_cmdline = kcmd.parse(mb.kernel_cmdline.raw.replace("lockdown=integrity", "lockdown=none"))
    checks = {c.id: c for c in evaluate(mb, rt, WK, ctx)}
    assert checks["K-3"].status == FAIL          # the pass only withholds passes; it never hides a failure


# === 7. IMA parser rules and malformed lists ========================================================================
def test_ima_violation_legacy_template_and_other_pcrs():
    base = raw_ima("fc45-generic")
    start = ima.parse(base).replay_prefixes()[-1]
    viol = ima_entry("ima-ng", [b"sha256:\x00" + bytes(32), b"/tmp/tomtou\x00"], violation=True)
    other = ima_entry("ima-ng", [b"sha256:\x00" + bytes(range(32)), b"/etc/pcr11-file\x00"], pcr=11)
    d, name = hashlib.sha1(b"x").digest(), b"/usr/bin/legacy"
    hashed = d + name.ljust(256, b"\x00")              # ima_calc_field_array_hash_tfm: 'n' padded to 256 bytes
    legacy = (struct.pack("<I", 10) + hashlib.sha1(hashed).digest() + struct.pack("<I", 3) + b"ima" + d +
              struct.pack("<I", len(name)) + name)
    log = ima.parse(base + viol + other + legacy)
    assert log.entries[-3].violation and log.entries[-1].template == "ima" and log.entries[-1].name == "/usr/bin/legacy"
    v = hashlib.sha256(start + b"\xff" * 32).digest()                  # violation: all-ones in every bank
    v = hashlib.sha256(v + hashlib.sha256(hashed).digest()).digest()     # PCR 11 entry skipped
    assert log.replay_prefixes()[-1] == v and log.replay_prefixes("sha256", 11)[-1] != bytes(32)


def test_ima_sha1_or_legacy_boot_aggregate_is_not_a_seal():
    log = tcg.parse(raw_log("fc45-generic"))
    rep1 = log.replay("sha1")
    agg1 = hashlib.sha1(b"".join(rep1[p] for p in range(8))).digest()
    for entry in (ima_entry("ima-ng", [b"sha1:\x00" + agg1, b"boot_aggregate\x00"]),
                  struct.pack("<I", 10) + hashlib.sha1(agg1 + b"boot_aggregate".ljust(256, b"\x00")).digest() +
                  struct.pack("<I", 3) + b"ima" + agg1 + struct.pack("<I", 14) + b"boot_aggregate"):
        seal = ima.check_boot_aggregate(ima.parse(entry), 1, log)
        assert seal.state == "missing" and "PCR 0-7 only" in seal.detail
    zero = ima.parse(ima_entry("ima-ng", [b"sha256:\x00" + bytes(32), b"boot_aggregate\x00"]))
    assert ima.check_boot_aggregate(zero, 1, log).state == "missing"
    first_not_aggregate = ima.parse(ima_entry("ima-ng", [b"sha256:\x00" + bytes(range(32)), b"/sbin/init\x00"]))
    assert ima.check_boot_aggregate(first_not_aggregate, 1, log).state == "missing"
    assert ima.check_boot_aggregate(ima.parse(raw_ima("fc45-generic")), None, log).state == "missing"


def test_ima_malformed_lists_raise_imalogerror():
    good = raw_ima("fc45-uki")
    entry0 = good[:28 + 6 + 4 + 63]
    bad = {
        "truncated header": good[:20],
        "truncated data": good[:len(entry0) - 1],
        "zero-length name": struct.pack("<I", 10) + bytes(20) + struct.pack("<I", 0),
        "field framing": entry0[:38] + struct.pack("<I", 200) + entry0[42:],
        "wrong field count": ima_entry("ima-sig", [b"sha256:\x00" + bytes(32), b"x\x00"]),
        "digest mismatch": entry0[:4] + b"\x01" * 20 + entry0[24:],
        "non-ascii template": struct.pack("<I", 10) + bytes(20) + struct.pack("<I", 2) + b"\xff\xfe" + bytes(8),
        "legacy name too long": (struct.pack("<I", 10) + bytes(20) + struct.pack("<I", 3) + b"ima" + bytes(20) +
                                 struct.pack("<I", 300) + b"a" * 300),
    }
    for name, raw in bad.items():
        with pytest.raises(ima.ImaLogError):
            ima.parse(raw)
            pytest.fail(name)
    for cut in range(0, len(good), 7):                      # every truncation: parse or ImaLogError, nothing else
        try:
            ima.parse(good[:cut])
        except ima.ImaLogError:
            pass


def test_e2e_malformed_ima_list_fails_closed(harness):
    res = appraise(harness, "fc45-generic", raw_log("fc45-generic"), quoted_pcrs("fc45-generic"),
                   raw_ima("fc45-generic")[:-5])
    assert res["boot"]["boot_seal"]["state"] == "missing" and "rejected" in res["boot"]["boot_seal"]["detail"]
    assert by_id(res)["MB-1"]["status"] == FAIL and state(res) == "not_met"


# === 8. eventlog-2: malformed TCG logs raise EventLogError, also over HTTP ==========================================
def crafted_logs() -> dict[str, bytes]:
    """The review's repro inputs (scratchpad/review/elverify/repro_eventlog2.py)."""
    g = raw_log("fc45-uki")
    spec_len = 32 + struct.unpack_from("<I", g, 28)[0]
    first = g[spec_len:records(g)[0][2]]
    hdr = struct.pack("<III", 7, tcg.EV_SEPARATOR, 1)
    spec = tcg.SPEC_ID_SIGNATURE
    legacy = lambda d: struct.pack("<II", 0, tcg.EV_NO_ACTION) + bytes(20) + struct.pack("<I", len(d)) + d  # noqa: E731
    return {
        "cut inside digest": g[:spec_len] + first + hdr + b"\x0b\x00" + b"\xaa\xbb",
        "cut before alg id": g[:spec_len] + first + hdr + b"\x0b",
        "cut before eventSize": g[:spec_len] + first + hdr + b"\x0b\x00" + b"\x11" * 32 + b"\x00\x00",
        "spec id only signature": legacy(spec),
        "spec id nalg=3, one entry": legacy(spec + struct.pack("<IBBBBI", 0, 0, 2, 0, 2, 3) + struct.pack("<HH", 0x000B, 32)),
        "spec id longer than log": g[:28] + struct.pack("<I", 10_000) + g[32:200],
        "spec id wrong sha256 size": legacy(spec + struct.pack("<IBBBBI", 0, 0, 2, 0, 2, 1) + struct.pack("<HH", 0x000B, 20) + b"\x00"),
        "duplicate digest": g[:spec_len] + struct.pack("<III", 7, tcg.EV_SEPARATOR, 2) +
                            (struct.pack("<H", 0x000B) + bytes(32)) * 2 + struct.pack("<I", 4) + bytes(4),
    }


def test_tcg_parse_raises_eventlogerror_for_malformed_logs():
    for name, raw in crafted_logs().items():
        with pytest.raises(tcg.EventLogError):
            tcg.parse(raw)
            pytest.fail(name)


@pytest.mark.parametrize("vm", VMS)
def test_tcg_parse_truncation_and_mutation_fuzz(vm):
    raw = raw_log(vm)
    cuts = list(range(0, 700)) + list(range(700, len(raw), 53)) + [end - d for _, _, end in records(raw)[:40] for d in (1, 2, 5)]
    rng = random.Random(0x7605)
    mutants = []
    for _ in range(300):
        b = bytearray(raw)
        for _ in range(rng.randint(1, 4)):
            b[rng.randrange(len(b))] = rng.randrange(256)
        mutants.append(bytes(b))
    for data in [raw[:c] for c in cuts] + mutants:
        try:
            tcg.parse(data).replay("sha256")
        except tcg.EventLogError:
            pass                                    # anything else (struct.error, IndexError, ...) fails the test


def test_http_malformed_event_log_yields_signed_not_met(harness):
    """Over the real HTTP handler a truncated log used to escape as struct.error -> HTTP 500; it must take the
    'event log rejected' path: HTTP 200 with a signed not_met result."""
    tpm, v = harness
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), service.make_handler(v))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        for name in ("cut inside digest", "spec id only signature"):
            sid, body = evidence_body(harness, "fc45-uki", crafted_logs()[name], quoted_pcrs("fc45-uki"), raw_ima("fc45-uki"))
            req = urllib.request.Request(f"http://127.0.0.1:{httpd.server_address[1]}/v1/sessions/{sid}/evidence",
                                         data=json.dumps(body).encode(), headers={"Content-Type": "application/json"},
                                         method="POST")
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    code, signed = r.status, json.loads(r.read())
            except urllib.error.HTTPError as exc:  # pragma: no cover - the regression
                code, signed = exc.code, {}
            assert code == 200, (name, code)
            assert service.verify_result_signature(signed, v.public_key_b64)
            res = signed["result"]
            assert state(res) == "not_met" and "event log rejected" in by_id(res)["MB-1"]["detail"], name
    finally:
        httpd.shutdown()
