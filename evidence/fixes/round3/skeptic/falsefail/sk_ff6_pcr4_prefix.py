"""Skeptic (falsefail FF3-6, FF3-4): what MB-2 says, and advises, for PCR 4 events before shim / before GRUB.

The reviewer's P4 kept 'Calling EFI Application from Boot Option' AFTER the EV_OMIT_BOOT_DEVICE_EVENTS record, although
PFP firmware logs EV_OMIT_BOOT_DEVICE_EVENTS *instead of* the boot-attempt actions. P4b below replaces the action, as
such firmware would; P1/P3/P5 are the reviewer's cases, re-built here from the same harness (honest platform: PCRs are
the replay, IMA sealed it). Run on the current tree and on the round-2 snapshot:
  cd <repo> && PYTHONPATH=src python3 evidence/fixes/round3/skeptic/falsefail/sk_ff6_pcr4_prefix.py
  cd <repo> && PYTHONPATH=/srv/tgos-lab/snap/r2-20261203/src python3 evidence/fixes/round3/skeptic/falsefail/sk_ff6_pcr4_prefix.py
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(REPO / "evidence/fixes/round3/review/falsefail"))
import ff_harness as H  # noqa: E402
import ff_matrix as M  # noqa: E402
from ff_harness import S  # noqa: E402

omit = H.ev(4, 0x00000012, b"BOOT ATTEMPTS OMITTED")


def case(prefix: str) -> bytes:
    return next(log for label, log, _ in M.cases() if label.startswith(prefix))


CASES = {
    "P1 (reviewer) UiApp before 'Calling'": case("P1 "),
    "P3 (reviewer) app ran and returned, then TGOS": case("P3 "),
    "P4 (reviewer) EV_OMIT_BOOT_DEVICE_EVENTS inserted before 'Calling'": case("P4 "),
    "P4b EV_OMIT_BOOT_DEVICE_EVENTS replacing 'Calling' (as PFP firmware logs it)": S.rewrite(M.RAW, replace={M.CALLING: omit}),
    "P5 (reviewer) MokManager between shim and GRUB": case("P5 "),
}


def main() -> None:
    print(H.code_label())
    for label, log in CASES.items():
        if log is None:
            continue
        res = H.honest(M.VM, log)
        v = res["verdicts"]["eac_linux_v2_platform_requirements"]
        c = {x["id"]: x for x in res["checks"]}
        print(f"--- {label}\n    VERDICT {v['state']} failing={v['failing']} seal={res['boot']['boot_seal']['state']}")
        for i in ("MB-2", "K-1"):
            if c[i]["status"] != "pass":
                print(f"    {i} {c[i]['status']}: {c[i]['detail'][:240]}")
                print(f"       remediation: {c[i].get('remediation', '')}")


if __name__ == "__main__":
    main()
