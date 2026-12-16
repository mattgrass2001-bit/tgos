"""Planted faults for E-236: copy src/ to a temp dir, apply one fault, run the ROCA tests against it.
Usage: python3 planted_faults.py REPO"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

REPO = Path(sys.argv[1]).resolve()
ST = "tgos/tpm/structures.py"
EK = "tgos/tpm/ekcert.py"
RO = "tgos/status/ekroca.py"
TESTS = ["tests/test_ek_roca_verifier.py", "tests/test_firmware_flaws.py"]
FAULTS = [
    ("EK not tested", EK, "    if rsa_key_has_roca_fingerprint(ek):\n", "    if False:\n"),
    ("AK not tested", ST, "    if rsa_key_has_roca_fingerprint(pub):\n        problems.append", "    if False:\n        problems.append"),
    ("EK finding only a warning", EK, '        res.problems.append("the TPM\'s RSA endorsement key " + ROCA_PROBLEM)',
     '        res.warnings.append("the TPM\'s RSA endorsement key " + ROCA_PROBLEM)'),
    ("certificate's key tested instead of the TPM's EK", EK, "    if rsa_key_has_roca_fingerprint(ek):\n",
     "    if isinstance(leaf.public_key(), rsa.RSAPublicKey) and __import__('tgos.tpm.structures', fromlist=['x']).roca_fingerprint(leaf.public_key().public_numbers().n):\n"),
    ("fingerprint never true", ST, "    return n > 1 and all((1 << (n % p)) & m for p, m in zip(ROCA_PRIMES, ROCA_MASKS))",
     "    return False"),
    ("any residue instead of all", ST, "    return n > 1 and all((1 << (n % p)) & m for p, m in zip(ROCA_PRIMES, ROCA_MASKS))",
     "    return n > 1 and any((1 << (n % p)) & m for p, m in zip(ROCA_PRIMES, ROCA_MASKS))"),
    ("one prime dropped", ST, "107, 109, 113, 127, 131, 137, 139, 149, 151, 157, 163, 167)", "107, 109, 113, 127, 131, 137, 139, 149, 151, 157, 163)"),
    ("wrong generator", ST, "def _roca_subgroup_mask(p: int, g: int = 65537) -> int:", "def _roca_subgroup_mask(p: int, g: int = 65539) -> int:"),
    ("modulus read little-endian", ST, 'roca_fingerprint(int.from_bytes(pub.rsa_modulus, "big"))', 'roca_fingerprint(int.from_bytes(pub.rsa_modulus, "little"))'),
    ("ECC keys tested as RSA", ST, "    return pub.type == ALG_RSA and roca_fingerprint(", "    return roca_fingerprint(int.from_bytes(pub.ecc_x, 'big')) or pub.type == ALG_RSA and roca_fingerprint("),
    ("status tool keeps its own copy, broken", RO, "    return roca_fingerprint(n)", "    return False"),
]
caught = 0
for name, rel, old, new in FAULTS:
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "src"
        shutil.copytree(REPO / "src", src)
        os.symlink(REPO / "data", Path(tmp) / "data")
        f = src / rel
        text = f.read_text()
        if text.count(old) != 1:
            print(f"STALE  {name}: pattern found {text.count(old)} times"); continue
        f.write_text(text.replace(old, new))
        env = dict(os.environ, PYTHONPATH=f"{src}{os.pathsep}{REPO / 'tests'}", PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *[str(REPO / t) for t in TESTS]],
                           cwd=REPO, env=env, capture_output=True, text=True, timeout=900)
        ok = r.returncode != 0
        caught += ok
        last = [l for l in r.stdout.splitlines() if l.startswith("FAILED")][:1]
        print(("CAUGHT " if ok else "MISSED ") + name + (f"  ({last[0][:110]})" if last else ""))
print(f"{caught} of {len(FAULTS)} caught")
