"""Planted faults for E-238: copy src/, tools/ and tests/ to a temp dir (data/ and evidence/ linked), apply one fault,
run the AK tests there. A fault is caught when the run fails.
Usage: python3 planted_faults.py REPO"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

REPO = Path(sys.argv[1]).resolve()
ST = "src/tgos/tpm/structures.py"
QU = "src/tgos/tpm/quote.py"
SV = "src/tgos/verifier/service.py"
TESTS = ["tests/test_ak_ecc_refused.py", "tests/test_protocol_hardening.py", "tests/test_audit_verifier.py",
         "tests/test_round4_protocol.py", "tests/test_ek_roca_verifier.py"]
FAULTS = [
    ("elliptic-curve AK not refused", ST, "    if pub.type != ALG_RSA:\n", "    if False:\n"),
    ("only an ECDSA-scheme ECC AK refused", ST, "    if pub.type != ALG_RSA:\n",
     "    if pub.type != ALG_RSA and pub.scheme == ALG_ECDSA:\n"),
    ("ECDSA back among the fixed schemes, type check gone", ST,
     "    if pub.type != ALG_RSA:\n        problems.append(\"AK \" + ECC_AK_PROBLEM)       # E-238, D-120\n    elif pub.rsa_bits < 2048:",
     "    if pub.type == ALG_RSA and pub.rsa_bits < 2048:"),
    ("RSA length check lost with the new branch", ST, "    elif pub.rsa_bits < 2048:\n", "    elif False:\n"),
    ("quote check skips the key check", QU, "    problems = check_attestation_key(ak)\n", "    problems = []\n"),
    ("session check skips the key check", SV, "        problems = s.check_attestation_key(ak)\n",
     "        problems = []\n"),
    ("problem text without the reason", ST, "        problems.append(\"AK \" + ECC_AK_PROBLEM)",
     "        problems.append(\"AK type not accepted\")"),
]
caught = 0
for name, rel, old, new in FAULTS:
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        for d in ("src", "tools", "tests"):
            shutil.copytree(REPO / d, t / d)
        for d in ("data", "evidence", "lab", "image"):
            os.symlink(REPO / d, t / d)
        f = t / rel
        text = f.read_text()
        if text.count(old) != 1:
            print(f"STALE  {name}: pattern found {text.count(old)} times"); continue
        f.write_text(text.replace(old, new))
        env = dict(os.environ, PYTHONPATH=str(t / "src"), PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *TESTS],
                           cwd=t, env=env, capture_output=True, text=True, timeout=900)
        ok = r.returncode != 0
        caught += ok
        last = [l for l in r.stdout.splitlines() if l.startswith("FAILED")][:1]
        print(("CAUGHT " if ok else "MISSED ") + name + (f"  ({last[0][:110]})" if last else ""))
print(f"{caught} of {len(FAULTS)} caught")
