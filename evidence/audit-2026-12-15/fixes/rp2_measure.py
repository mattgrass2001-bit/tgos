"""Review RP-2: how long are the SB-2, SB-3 and K-1 texts, and the signed result, when certificates have very long subjects?

Usage, from the repository's root:  PYTHONPATH=src python3 evidence/audit-2026-12-15/fixes/rp2_measure.py
The boots are those of tests/test_audit_policy.py (long_names_moklist(), _long_text_boots()): the genuine
tgos-dev-protected vector with 30 MokListRT certificates whose subjects have about 190,000 characters each, or one PCR 7
authority with such a certificate. Local results come from the real evaluate(), the signed result from the real
Verifier (the harness of tests/test_ima_seal.py). Lengths are characters of the detail and bytes of json.dumps().
"""
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "tests"))
sys.dont_write_bytecode = True

import test_audit_policy as A  # noqa: E402
import test_ima_seal as S  # noqa: E402

from tgos.tpm import ekcert  # noqa: E402
from tgos.verifier.service import Verifier  # noqa: E402

moklist = A.long_names_moklist()
sb3 = A.local(A.with_moklist(moklist), moklist)["SB-3"]
print(f"30 long-subject certificates in MokListRT ({len(moklist)} bytes): SB-3 {sb3.status}, detail {len(sb3.detail)}, "
      f"evidence {len(json.dumps(sb3.evidence))}")
for case, log in A._long_text_boots().items():
    c = A.local(log)
    print(f"one PCR 7 authority, {case} with a long subject: "
          + "; ".join(f"{i} {c[i].status}, detail {len(c[i].detail)}, evidence {len(json.dumps(c[i].evidence))}"
                      for i in ("SB-2", "K-1")))

tmp = Path(tempfile.mkdtemp(prefix="tgos-rp2-"))
try:
    shutil.copytree(A.VECTOR, tmp / "vectors" / A.PROT)
    S.VEC = tmp / "vectors"
    tpm = S.SimTPM(tmp)
    trust = ekcert.TrustStore()
    trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
    vfy = (tpm, Verifier(trust, A.WK, tmp / "state"))
    _, state, genuine = A.remote(vfy, A.GENUINE)
    print(f"signed result, genuine boot: {len(json.dumps(genuine))} bytes, {state}")
    _, state, res = A.remote(vfy, A.with_moklist(moklist), moklist)
    print(f"signed result, 30 long-subject certificates in MokListRT: {len(json.dumps(res))} bytes, {state}")
finally:
    shutil.rmtree(tmp, ignore_errors=True)
