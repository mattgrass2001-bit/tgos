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

# Round 4 (bootpath engineer), minimal adaptation: import the path-adapted harness copy in evidence/fixes/round4/bootpath
# (the round-3 copy hardcodes the frozen pre-move repository); the tree under test is the one tgos is imported from.
REPO = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(REPO / "evidence/fixes/round4/bootpath"))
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
    # Round 4: the same place with the GENUINE MokManager of shim-x64 16.1-7 (Authenticode e451b44e..., measured by
    # shim on the genuine boot tests/vectors/fc45-mokmanager, PCR 4 #37)
    "P5g MokManager between shim and GRUB, genuine shim-x64 16.1-7 mmx64.efi digest": S.rewrite(M.RAW, insert_before={
        M.GRUB: H.digest_ev(4, H.EV_APP, H.file_app_event("\EFI\fedora\mmx64.efi"),
                            bytes.fromhex("e451b44e33891cbefa0fc09ce602f3b9a692c42933744779f34b134a9c91846c"))}),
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
        # Round 4: what measured.boot_problem_remediation() answers for each boot-path problem (absent before round 4)
        fn = getattr(H.tgos.policy.measured, "boot_problem_remediation", None) if hasattr(H.tgos, "policy") else None
        for p in c["K-1"].get("evidence", {}).get("boot_path", {}).get("problems", [])[:2]:
            print(f"       boot_problem_remediation({p[:70]!r}...) = {fn(p) if fn else 'n/a (no such function)'!r}"[:400])


if __name__ == "__main__":
    main()
