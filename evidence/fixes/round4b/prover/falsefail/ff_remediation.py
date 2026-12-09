"""What the user is told (detail + remediation) for the honest variants that round 3 newly rejects.

Run inside tgos-lab: cd <repo> && PYTHONPATH=src python3 evidence/fixes/round3/review/falsefail/ff_remediation.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ff_harness as H  # noqa: E402
import ff_matrix as M  # noqa: E402

WANT = {"P1", "P5", "S4", "G1", "K1", "K2"}


def main():
    print(H.code_label())
    for label, log, extra in M.cases():
        key = label.split(" ", 1)[0]
        if key not in WANT:
            continue
        rt = H.runtime_with(M.VM, extra) if extra not in (None, "general") else None
        res = H.honest(M.VM, log, rt=rt)
        print(f"=== {key}: verdict {res['verdicts']['eac_linux_v2_platform_requirements']['state']}")
        for c in res["checks"]:
            if c["id"] in ("MB-2", "K-1", "IO-1") and c["status"] == "fail":
                print(f"  {c['id']} remediation: {c.get('remediation', '')!r}")
                print(f"  {c['id']} detail (first 300): {c['detail'][:300]!r}")


if __name__ == "__main__":
    main()
