"""Review A: a boot whose shim logged one extra, unknown PCR 7 authority (a custom key), uploaded with that event's TYPE
changed (the type is not covered by the digest). PCR values and IMA's boot_aggregate are those of the real boot. Every
label must end not_met; only a label the policy reads would show the key. Also: relabel each genuine PCR 7 event of the
honest protected boot. Runs the real Verifier on the genuine fc45-generic vector (virtual test anchor)."""
import sys, struct, hashlib, datetime as dt
sys.path[:0] = ["/tmp/review-A/src", "/tmp/review-A/tests"]
import test_ima_seal as T
from tgos.eventlog import tcg, ima
from tgos.evidence import REQUIRED_BOUND_PCRS
from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from pathlib import Path
import tempfile

TYPES = [v for k, v in vars(tcg).items() if k.startswith("EV_") and isinstance(v, int)] + [0x12345678]
work = Path(tempfile.mkdtemp(prefix="relabel-"))
tpm = T.SimTPM(work)
from tgos.tpm import ekcert
from tgos.verifier.service import Verifier
trust = ekcert.TrustStore(); trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
H = (tpm, Verifier(trust, T.WK, work / "state"))

def relabel(raw, idx, etype):
    for i, start, end in T.records(raw):
        if i == idx:
            return raw[:start + 4] + struct.pack("<I", etype) + raw[start + 8:]
    raise KeyError(idx)

def judge(log_bytes, body, true_log=None):
    # The TPM's PCRs and IMA's boot_aggregate come from the boot as it happened (true_log: the event with its real
    # label); the uploaded log is log_bytes.
    true_log = true_log or log_bytes
    ima_bytes = T.ima_with_boot_aggregate(T.raw_ima("fc45-generic"), T.aggregate(true_log))
    pcrs = T.quoted_pcrs("fc45-generic")
    pcrs.update({p: v for p, v in tcg.parse(true_log).replay("sha256").items() if p in REQUIRED_BOUND_PCRS})
    pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
    try:
        res = T.appraise(H, "fc45-generic", log_bytes, pcrs, ima_bytes, runtime=T.protected_runtime(body))
    except Exception as exc:
        return f"EXC {type(exc).__name__}: {exc}"[:120], None
    c = T.by_id(res)
    return T.state(res), {k: c[k]["status"] for k in ("MB-1", "SB-1", "SB-2", "SB-3", "K-1")}

log_bytes, _, _, body = T.protected_boot()
base_state, base = judge(log_bytes, body)
print("honest protected boot:", base_state, base)
log = tcg.parse(log_bytes)

# 1. relabel each genuine PCR 7 event
bad = 0
for e in log.by_pcr(7):
    for t in TYPES:
        if t == e.type:
            continue
        st, rows = judge(relabel(log_bytes, e.index, t), body, log_bytes)
        if st != "not_met":
            bad += 1
            print("NOT REFUSED: genuine #%d %s relabelled 0x%x -> %s %s" % (e.index, e.type_name, t, st, rows))
print("genuine PCR 7 relabels tried:", len(log.by_pcr(7)) * (len(TYPES) - 1), "not refused:", bad)

# 2. an extra unknown authority after the last genuine authority, under every label
auth = [e for e in log.by_pcr(7) if e.type == tcg.EV_EFI_VARIABLE_AUTHORITY]
last = auth[-1]
k = rsa.generate_private_key(65537, 2048)
now = dt.datetime.now(dt.timezone.utc)
name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "custom kernel key")])
cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(k.public_key()).serial_number(7)
        .not_valid_before(now).not_valid_after(now + dt.timedelta(days=9)).sign(k, hashes.SHA256()))
der = cert.public_bytes(serialization.Encoding.DER)
# UEFI_VARIABLE_DATA as shim logs a MokListRT authority: GUID, name length, data length, name UTF-16, data (owner GUID + cert)
v = last.decoded
guid = last.data[:16]
nm = "MokListRT".encode("utf-16-le")
data = bytes(16) + der
vd = guid + struct.pack("<QQ", len(nm) // 2, len(data)) + nm + data
bad = 0
nxt = next(e.index for e in log.events if e.index > last.index)
for t in TYPES:
    rec = T.tcg_event(7, t, vd)
    lb = T.rewrite(log_bytes, insert_before={nxt: rec})
    true_lb = T.rewrite(log_bytes, insert_before={nxt: T.tcg_event(7, tcg.EV_EFI_VARIABLE_AUTHORITY, vd)})
    st, rows = judge(lb, body, true_lb)
    flag = "" if st == "not_met" else "   <-- NOT REFUSED"
    if t in (tcg.EV_EFI_VARIABLE_AUTHORITY, tcg.EV_EFI_VARIABLE_DRIVER_CONFIG, tcg.EV_SEPARATOR, tcg.EV_EFI_ACTION, tcg.EV_NO_ACTION) or flag:
        print("extra authority labelled 0x%08x: %s %s%s" % (t, st, rows, flag))
    bad += bool(flag)
print("extra-authority labels tried:", len(TYPES), "not refused:", bad)
