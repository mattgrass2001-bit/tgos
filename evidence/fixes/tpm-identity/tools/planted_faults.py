"""Planted faults for E-246 (D-123, KI-148): copy src/, tools/, tests/, data/ and image/ to a temp dir (evidence/, lab/
and release/ linked), apply one fault (one or more edits), run the tests of this change there. A fault is caught when the
run fails (or hangs past the time limit). Usage: python3 planted_faults.py REPO [FAULT-NAME-PREFIX...]"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

REPO = Path(sys.argv[1]).resolve()
ST = "src/tgos/tpm/structures.py"
SV = "src/tgos/verifier/service.py"
EC = "src/tgos/tpm/ekcert.py"
TESTS = ["tests/test_tpm_identity.py", "tests/test_audit_verifier.py"]
ROCA = "def rsa_key_has_roca_fingerprint(pub: PublicArea) -> bool:"
EARLY = """        # Audit A-2: the cheap shape checks come before the EK chain's signature checks, so a malformed request costs no
        # signature work.
        challenge = b""
        if req.get("challenge") is not None:
            if not isinstance(req["challenge"], str):
                raise VerifierError("challenge must be base64 text")
            challenge = unb64(req["challenge"])
            if not 8 <= len(challenge) <= 64:
                raise VerifierError("challenge must be 8..64 bytes")
"""
LATE = "        secret = secrets.token_bytes(32)\n"
FAULTS = [
    ("verifier does not check the EK template", [(SV, "s.check_endorsement_key(ek) + s.check_attestation_key(ak)",
                                                  "s.check_attestation_key(ak)")]),
    ("template check ignores the attributes", [(ST, "fields = (pub.type, pub.name_alg, pub.attributes, pub.auth_policy,",
                                               "fields = (pub.type, pub.name_alg, EK_L1_ATTRIBUTES, pub.auth_policy,")]),
    ("template check ignores the policy", [(ST, "fields = (pub.type, pub.name_alg, pub.attributes, pub.auth_policy,",
                                           "fields = (pub.type, pub.name_alg, pub.attributes, EK_L1_POLICY,")]),
    ("template check ignores the written exponent", [(ST, "or len(pub.raw) != 314 or pub.raw[52:56] != bytes(4)):",
                                                     "or len(pub.raw) != 314):")]),
    ("template check ignores the symmetric key", [(ST, "pub.sym_alg, pub.sym_bits, pub.sym_mode,",
                                                   "ALG_AES, 128, ALG_CFB,")]),
    ("template check ignores the name algorithm", [(ST, "fields = (pub.type, pub.name_alg,",
                                                    "fields = (pub.type, ALG_SHA256,")]),
    ("short modulus accepted", [(ST, "    if int.from_bytes(pub.rsa_modulus, \"big\").bit_length() != 2048:\n",
                                 "    if False:\n")]),
    ("challenge checked after the chain again", [(SV, EARLY, ""), (SV, LATE, EARLY + LATE)]),
    ("a certificate on the path is a candidate again", [(EC, "            if any(c is x or c == x for x in chain):\n"
                                                         "                continue\n", "")]),
    ("costly keys used", [(EC, "            slow = _slow_key(c)\n", "            slow = \"\"\n")]),
    ("exponent rule off", [(EC, "        if n.e != 65537:\n", "        if False:\n")]),
    ("size rule off", [(EC, "        if pk.key_size > 4096:\n", "        if False:\n")]),
    ("AK size read from keyBits again", [(ST, "    elif pub.rsa_bits < 2048 or int.from_bytes(pub.rsa_modulus, \"big\").bit_length() < 2048:\n",
                                          "    elif pub.rsa_bits < 2048:\n")]),
]
FAULTS.insert(0, ("control: no fault (must pass)", [(ST, ROCA, ROCA)]))
ONLY = sys.argv[2:]          # optional: names (or beginnings of names) of the faults to plant
FAULTS = [f for f in FAULTS if not ONLY or any(f[0].startswith(o) for o in ONLY)]
caught = 0
for name, edits in FAULTS:
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        for d in ("src", "tools", "tests", "data", "image"):
            shutil.copytree(REPO / d, t / d, symlinks=True)
        for d in ("evidence", "lab", "release"):
            os.symlink(REPO / d, t / d)
        stale = False
        for rel, old, new in edits:
            f = t / rel
            text = f.read_text()
            if text.count(old) != 1:
                print(f"STALE  {name}: pattern found {text.count(old)} times in {rel}", flush=True); stale = True; break
            f.write_text(text.replace(old, new))
        if stale:
            continue
        env = dict(os.environ, PYTHONPATH=str(t / "src"), PYTHONDONTWRITEBYTECODE="1")
        try:
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *TESTS],
                               cwd=t, env=env, capture_output=True, text=True, timeout=300)
            ok, out = r.returncode != 0, r.stdout
        except subprocess.TimeoutExpired:
            ok, out = True, "FAILED (hung past 300 s)"
        last = [l for l in out.splitlines() if l.startswith("FAILED")][:1]
        if name.startswith("control"):
            print(("CONTROL FAILED " if ok else "CONTROL PASSED ") + name + (f"  ({last[0][:110]})" if last else ""),
                  flush=True)
            continue
        caught += ok
        print(("CAUGHT " if ok else "MISSED ") + name + (f"  ({last[0][:110]})" if last else ""), flush=True)
print(f"{caught} of {len(FAULTS) - 1} caught")
