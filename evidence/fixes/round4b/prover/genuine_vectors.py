"""Prover (round 4b): every genuine vector through the REAL Verifier (remote; SimTPM signs the genuine PCR values, VIRTUAL anchor) and
through evaluate() as `tgos status` runs it (local), on two trees, compared check by check. Independent of the engineers' scripts.
usage (tgos-lab): python3 -B genuine_vectors.py     (starts itself once per tree)"""
import json
import subprocess
import sys
from pathlib import Path

REPO = Path("/srv/tgos-lab/repo")
TREES = {"pre-r4b": Path("/srv/tgos-lab/snap/pre-r4b-20261204/src"), "current": REPO / "src"}
VMS = ["tgos-dev-protected", "tgos-dev-general", "fc45-generic", "fc45-uki", "fc45-mokmanager", "fc45-mokpolicy"]


def child():
    import tempfile
    sys.path.append(str(REPO / "tests"))
    import pm2_support as P
    import test_ima_seal as S
    from tgos.eventlog import ima, tcg
    from tgos.evidence import REQUIRED_BOUND_PCRS
    from tgos.policy import measured
    from tgos.policy.checks import EvalContext, RuntimeState, eac_v2_verdict, evaluate
    from tgos.policy.wellknown import WellKnownKeys
    from tgos.tpm import ekcert
    from tgos.verifier.service import Verifier
    work = Path(tempfile.mkdtemp(prefix="gvp-"))
    tpm = S.SimTPM(work)
    trust = ekcert.TrustStore()
    trust.add_file(tpm.ca_path, "virtual", label="prover")
    wk = WellKnownKeys.load()
    h = (tpm, Verifier(trust, wk, work / "state"))
    out = {}
    for vm in VMS:
        d = REPO / "tests" / "vectors" / vm
        kernel, cmdline, lockdown, lsm = (d / "runtime.txt").read_text().splitlines()[:4]
        rt = {"kernel_release": kernel, "proc_cmdline": cmdline, "lockdown": lockdown.split("[", 1)[1].split("]", 1)[0],
              "lsm": lsm.split(","), "virtualization": "kvm"}
        runs = {"remote, 0.1.1 agent": rt}
        if "tgos.mode=protected" in cmdline:
            runs["remote, 0.1.2 agent"] = dict(rt, **P.enforcement_ok(cmdline.removeprefix("BOOT_IMAGE=")))
        for label, r in runs.items():
            res = S.appraise(h, vm, S.raw_log(vm), S.quoted_pcrs(vm), S.raw_ima(vm), runtime=r)
            v = res["verdicts"]["eac_linux_v2_platform_requirements"]
            out[f"{vm} [{label}]"] = {"state": v["state"], "failing": v["failing"], "unverified": v["unverified"],
                                      "seal": res["boot"]["boot_seal"]["state"], "quote": res["quote"]["ok"],
                                      "checks": {c["id"]: c["status"] for c in res["checks"]}}
        # local: the genuine PCRs, the genuine IMA list
        log = tcg.parse(S.raw_log(vm))
        pcrs = S.quoted_pcrs(vm)
        bound = all(log.replay("sha256").get(p) == pcrs[p] for p in REQUIRED_BOUND_PCRS)
        mb = measured.interpret(log, bound_pcrs=set(REQUIRED_BOUND_PCRS))
        mok = {n: (d / "mok" / n).read_bytes() for n in S.MOK_NAMES}
        seal = "ok" if ima.parse(S.raw_ima(vm)).entries[0].event_digest()[1] == S.aggregate(S.raw_log(vm)) else "mismatch"
        lrt = dict(rt, tpm_present=True, tpm_version=2, **(P.enforcement_ok(cmdline.removeprefix("BOOT_IMAGE=")) if "tgos.mode=protected" in cmdline else {}))
        checks = evaluate(mb, RuntimeState(**lrt), wk, EvalContext(mode="local", log_bound=bound, boot_seal=seal, mok_variables=mok,
                                                                   mok_binding=measured.bind_mok_variables(mb, mok)))
        v = eac_v2_verdict(checks)
        out[f"{vm} [local]"] = {"state": v["state"], "failing": v["failing"], "unverified": v["unverified"], "seal": seal, "quote": bound,
                                "checks": {c.id: c.status for c in checks}}
    print(json.dumps(out))


if len(sys.argv) > 1:
    child()
else:
    res = {}
    for name, src in TREES.items():
        p = subprocess.run([sys.executable, "-B", __file__, "child"], env={"PYTHONPATH": str(src), "PATH": "/usr/bin"}, capture_output=True, text=True)
        if p.returncode:
            sys.exit(p.stderr[-3000:])
        res[name] = json.loads(p.stdout.strip().splitlines()[-1])
    same = True
    for key in res["current"]:
        a, b = res["pre-r4b"][key], res["current"][key]
        diff = {i: (a["checks"].get(i), b["checks"].get(i)) for i in sorted(set(a["checks"]) | set(b["checks"])) if a["checks"].get(i) != b["checks"].get(i)}
        same &= (a["state"], a["failing"], a["unverified"]) == (b["state"], b["failing"], b["unverified"]) and not diff or "fc45-mokpolicy" in key
        print(f"{key:42} pre-r4b {a['state']:19} now {b['state']:19} failing={b['failing']} unverified={b['unverified']} seal={b['seal']} quote/log bound={b['quote']}"
              + (f"\n      CHANGED: {diff}" if diff else ""))
    print(f"five older vectors identical on both trees (verdict, failing, unverified, every check status): {same}")
