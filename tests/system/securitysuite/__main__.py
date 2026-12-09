"""Entry point: python3 -m securitysuite --target fedora-grubby --vm fc45-generic [...]  (run as root in tgos-lab).

Normally invoked through lab/suite/run-suite.sh, which sets PYTHONPATH. See tests/system/README.md.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from . import cases, report
from .lab import Lab, log
from .targets import TARGETS


def main(argv=None) -> int:
    repo = Path(__file__).resolve().parents[3]
    p = argparse.ArgumentParser(prog="securitysuite", description="TGOS M6 security validation suite")
    p.add_argument("--target", choices=sorted(TARGETS), default="fedora-grubby")
    p.add_argument("--vm", default="fc45-generic")
    p.add_argument("--phases", default="all", help="comma list of phase ids, or none (default all): " +
                   ",".join(ph.id for ph in cases.PHASES))
    p.add_argument("--only", default="", help="comma list of test ids to run inside the selected phases")
    p.add_argument("--out", default=str(repo / "evidence" / "M6"))
    p.add_argument("--guest-verifier", default="http://10.0.2.2:8080", help="verifier URL as seen from the guest")
    p.add_argument("--host-verifier", default="http://127.0.0.1:8080", help="the same verifier as seen from the lab")
    p.add_argument("--deploy", choices=("auto", "yes", "no"), default="auto",
                   help="copy the repo's tgos into the guest (auto: yes for fedora-grubby, no for tgos-bootc)")
    p.add_argument("--skip-setup", action="store_true", help="do not (re)deploy tgos / suite scripts / modules")
    p.add_argument("--no-restore", action="store_true", help="do not return the VM to its default boot at the end")
    p.add_argument("--revert-to", metavar="TAG", help="at the end, roll the VM back to this lab/vm-snapshot.sh snapshot "
                   "(disk + UEFI vars + vTPM) and boot its default entry (removes the suite's guest-side artifacts)")
    p.add_argument("--report-only", action="store_true", help="only rebuild security-report.{json,md} from results/")
    a = p.parse_args(argv)

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    meta_file = out / "run-meta.json"
    if a.report_only:
        meta = json.loads(meta_file.read_text()) if meta_file.exists() else {}
        rep = report.build(out, meta)
        print(json.dumps(rep["summary"]))
        return 0

    lab = Lab(repo, a.vm)
    deploy = {"yes": True, "no": False}.get(a.deploy, a.target == "fedora-grubby")
    target = TARGETS[a.target](lab, deploy=deploy)
    ctx = cases.Ctx(repo, lab, target, out, a.guest_verifier, a.host_verifier)
    log(f"target {a.target} on VM {a.vm}; verifier key {ctx.pubkey}")
    meta = json.loads(meta_file.read_text()) if meta_file.exists() else {}
    meta.update({"target": {"adapter": a.target, "vm": a.vm}, "verifier": {"url": a.guest_verifier, "public_key": ctx.pubkey,
                                                                           "name": ctx.verifier_info.get("name"),
                                                                           "version": ctx.verifier_info.get("version")}})
    t0 = time.time()
    try:
        if not lab.running():
            cases.restore_vars(ctx)
            lab.start("on", "on", "on")
        if not a.skip_setup:
            info = cases.setup_guest(ctx)
            meta["setup"] = info
            ctx.write("phases/setup", "setup.json", info)
        else:
            rc, o, _ = lab.ssh("uname -r")
            ctx.krel = o.strip()
        meta["target"]["kernel"] = ctx.krel
        phases = (cases.PHASES if a.phases == "all" else [] if a.phases == "none"
                  else [cases.PHASE_BY_ID[x] for x in a.phases.split(",")])
        only = set(x for x in a.only.split(",") if x) or None
        for ph in phases:
            if only and not any(t.meta["id"] in only for t in ph.tests):
                continue
            cases.run_phase(ctx, ph, only)
        for r in cases.not_executable_results(ctx):
            cases.save_result(ctx, r)
    finally:
        if not a.no_restore:
            try:
                meta["final_state"] = cases.restore_default(ctx)
                log(f"final state: {meta['final_state']}")
            except Exception as exc:  # noqa: BLE001
                meta["final_state"] = {"ok": False, "error": str(exc)}
                log(f"restore failed: {exc}")
        if a.revert_to:
            try:
                meta["final_state_after_revert"] = cases.revert_snapshot(ctx, a.revert_to)
                log(f"after revert: {meta['final_state_after_revert']}")
            except Exception as exc:  # noqa: BLE001
                meta["final_state_after_revert"] = {"ok": False, "error": str(exc)}
                log(f"revert failed: {exc}")
        meta.setdefault("runs", []).append({"phases": a.phases, "only": a.only, "seconds": round(time.time() - t0)})
        meta_file.write_text(json.dumps(meta, indent=2) + "\n")
        rep = report.build(out, meta)
        log(f"report: {out / 'security-report.md'}  summary {rep['summary']}")
    return 0 if not any(r["outcome"] in ("FAIL", "ERROR") for r in rep["tests"]) else 1


if __name__ == "__main__":
    sys.exit(main())
