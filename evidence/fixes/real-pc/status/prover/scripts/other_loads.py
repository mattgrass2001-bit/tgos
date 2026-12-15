"""Does the serial-number warning still come from agent.py (online EK certificate) and ekcert.py (verifier)?
And what happens when the library raises instead of warning (mode 'raise': a stand-in for the announced release)."""
import sys, warnings, types, json
from pathlib import Path
sys.path.insert(0, sys.argv[1] + "/src"); sys.dont_write_bytecode = True
mode = sys.argv[2]
from cryptography import x509
from cryptography.hazmat.primitives.serialization import Encoding
der0 = Path("certs/serial0.der").read_bytes()
pem0 = x509.load_der_x509_certificate(der0).public_bytes(Encoding.PEM) if False else None
with warnings.catch_warnings():
    warnings.simplefilter("ignore"); pem0 = x509.load_der_x509_certificate(der0).public_bytes(Encoding.PEM)
if mode == "raise":
    real = {n: getattr(x509, n) for n in ("load_der_x509_certificate", "load_pem_x509_certificate", "load_pem_x509_certificates")}
    def strict(name):
        def f(data, *a, **k):
            with warnings.catch_warnings():
                warnings.simplefilter("error", category=Warning)
                try:
                    return real[name](data, *a, **k)
                except Warning as w:
                    raise ValueError(f"(stand-in for a future release) {w}") from None
        return f
    for n in real:
        setattr(x509, n, strict(n))
warnings.simplefilter("default")
def run(label, fn):
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        try:
            r = fn(); out = f"returned {r}"
        except Exception as e:
            out = f"RAISED {type(e).__name__}: {str(e)[:120]}"
    print(f"{label}: {out}; warnings: {[str(x.message)[:45] + ' @ ' + Path(x.filename).name + ':' + str(x.lineno) for x in w]}")

# 1. agent.py: the online EK certificate (fTPM vendor service), PEM
from tgos.agent import agent
import tempfile
w = Path(tempfile.mkdtemp())
agent._config = lambda: {}
def fake_run(cmd, wd):
    (wd / "ek-online.crt").write_bytes(pem0)
agent._run = fake_run
run("agent._online_ek_certificate", lambda: (lambda b: f"{len(b)} bytes DER" if b else b)(agent._online_ek_certificate(w)))

# 2. ekcert.py: the verifier checks the EK certificate the agent sent
from tgos.tpm import ekcert
store = ekcert.TrustStore()
ek = types.SimpleNamespace(public_key=lambda: (_ for _ in ()).throw(ValueError("no EK in this test")))
def val():
    r = ekcert.validate_ek_certificate(der0, ek, store)
    return f"problems={r.problems[:2]} trust={r.trust}"
run("ekcert.validate_ek_certificate (leaf)", val)
def chain():
    r = ekcert.validate_ek_certificate(der0, ek, store, extra_intermediates=[der0])
    return f"warnings={[x[:60] for x in r.warnings]}"
run("ekcert.validate_ek_certificate (TPM-supplied chain certificate)", chain)
# 3. ekcert.py: a trust anchor or intermediate file with such a serial, at verifier start
p = w / "anchor.der"; p.write_bytes(der0)
def anchor():
    s = ekcert.TrustStore(); s.add_file(p, "physical"); return f"anchors={len(s.anchors)} type={type(s.anchors[0]).__name__ if s.anchors else None}"
run("ekcert.TrustStore.add_file (anchor)", anchor)
def inter():
    s = ekcert.TrustStore(); s.add_file(p, "physical", as_intermediate=True); return f"intermediates={len(s.intermediates)}"
run("ekcert.TrustStore.add_file (intermediate)", inter)
# 4. measured.py: an authority and an enrolled key (the 0.1.8 change)
from tgos.policy import measured
run("measured._cert_authority (db authority)", lambda: measured._cert_authority("db", b"\x11" * 16 + der0).kind)
