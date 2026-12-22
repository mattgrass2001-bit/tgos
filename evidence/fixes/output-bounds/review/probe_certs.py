"""Reviewer probe: one certificate with a long subject, logged many times as PCR 7 authority (the log of N events), in the
REAL appraisal. Prints the size of SB-2 and of the verifier's boot.authorities list.
Run: PYTHONPATH=src:tests python3 evidence/fixes/output-bounds/review/probe_certs.py"""
import datetime as dt, json, struct, sys
sys.path.insert(0, "tests")
import test_dbx_verdict as T, test_ima_seal as S
from tgos.eventlog import tcg
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

key = ec.generate_private_key(ec.SECP256R1())
name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "C" * 64) for _ in range(30)])
now = dt.datetime(2026, 1, 1)
cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(1)
        .not_valid_before(now).not_valid_after(now + dt.timedelta(days=9)).sign(key, hashes.SHA256()))
der = cert.public_bytes(serialization.Encoding.DER)
print("cert bytes", len(der))
guid = b"\x01" * 16
def varname(nm, data):
    n = nm.encode("utf-16-le"); return guid + struct.pack("<QQ", len(nm), len(data)) + n + data
ev = S.tcg_event(7, tcg.EV_EFI_VARIABLE_AUTHORITY, varname("db", b"\x02" * 16 + der))
base = T.protected_log()
for n in (10, 100, 1000, 3000):
    c, v = T.appraise(base + ev * n)
    d = c["SB-2"].to_dict()
    print(n, "events: SB-2 bytes", len(json.dumps(d)), "log bytes", len(base) + len(ev) * n, "status", c["SB-2"].status,
          "-> per event", (len(json.dumps(d)) - 1500) // n, "bytes; at 99,000 events ~", (len(json.dumps(d)) - 1500) // n * 99000 // 1_000_000, "MB")
