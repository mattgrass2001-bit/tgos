"""RG-1 and RG-6 on the code before and after D-107. RG-1: the attester leaves a failure-carrying PCR 5 event out of
the log. RG-6: root extends PCR 5 after boot and the whole log is sent (TPM-1 and quote.ok).

Run from the repository root, once with the change and once with the code before it (a read-only export of HEAD's src/,
for example `git archive HEAD src | tar -x -C <dir>`):
  PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 evidence/fixes/firmware-log-gap/review/rg1_old_vs_new.py
  PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=<dir>/src python3 evidence/fixes/firmware-log-gap/review/rg1_old_vs_new.py
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3] / "tests"))
sys.path.insert(0, str(HERE))

from tgos.tpm import ekcert  # noqa: E402
from tgos.verifier.service import Verifier  # noqa: E402

import test_ima_seal as T  # noqa: E402
from test_review_firmware_log_gap import HIDDEN, remote, truth  # noqa: E402


def main() -> None:
    import tgos.policy.checks as checks
    print(f"code under test: {Path(checks.__file__).resolve().parents[2].name}/tgos "
          f"(gap_excused present: {hasattr(checks, 'gap_excused')})")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        tpm = T.SimTPM(work)
        trust = ekcert.TrustStore()
        trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
        harness = (tpm, Verifier(trust, T.WK, work / "state"))
        for name, edit, _problem, ids in HIDDEN:
            true_log, sent, ima_bytes, pcrs, body = truth(edit)
            whole_res = remote(harness, true_log, pcrs, ima_bytes, body)
            whole = T.by_id(whole_res)
            res = remote(harness, sent, pcrs, ima_bytes, body)
            c = T.by_id(res)
            print(f"{name}:")
            print(f"  whole log sent: MB-1 {whole['MB-1']['status']}, " + ", ".join(f"{i} {whole[i]['status']}" for i in ids)
                  + f", verdict {T.state(whole_res)}")
            print(f"  event left out: MB-1 {c['MB-1']['status']}, " + ", ".join(f"{i} {c[i]['status']}" for i in ids)
                  + f", verdict {T.state(res)}, quote ok {res['quote']['ok']}, seal {res['boot']['boot_seal']['state']}")
        log_bytes, ima_bytes, pcrs, body = T.protected_boot()
        for pcr in (5, 8):
            later = dict(pcrs)
            later[pcr] = T.extend(pcrs[pcr], b"root, after the kernel started")
            res = remote(harness, log_bytes, later, ima_bytes, body)
            c = T.by_id(res)
            print(f"root extends PCR {pcr} after boot, the whole log is sent (RG-6):")
            print(f"  TPM-1 {c['TPM-1']['status']}, quote ok {res['quote']['ok']}, MB-1 {c['MB-1']['status']}, "
                  f"seal {res['boot']['boot_seal']['state']}, verdict {T.state(res)}")
            print(f"  TPM-1 detail: {c['TPM-1']['detail'][:110]}")


if __name__ == "__main__":
    main()
