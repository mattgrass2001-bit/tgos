"""Round 3: appraise the lead's genuine TGOS image vectors (tests/vectors/tgos-dev-{protected,general}) through the REAL
Verifier (simulated signing TPM over the genuine PCR values; VIRTUAL EK anchor) and locally. Usage: python3 tgosdev_check.py REPO"""
import hashlib
import sys
import tempfile
from pathlib import Path

REPO = Path(sys.argv[1])
sys.path[:0] = [str(REPO / "src"), str(REPO / "tests")]

import test_ima_seal as seal  # noqa: E402
from tgos.eventlog import tcg  # noqa: E402
from tgos.evidence import REQUIRED_BOUND_PCRS  # noqa: E402
from tgos.policy import measured  # noqa: E402
from tgos.policy.checks import EvalContext, RuntimeState, eac_v2_verdict, evaluate  # noqa: E402
from tgos.tpm import ekcert  # noqa: E402
from tgos.verifier.service import Verifier  # noqa: E402

work = Path(tempfile.mkdtemp(prefix="r3-tgosdev-"))
tpm = seal.SimTPM(work)
trust = ekcert.TrustStore()
trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor (VIRTUAL)")
H = (tpm, Verifier(trust, seal.WK, work / "state"))
IDS = ("TPM-1", "MB-1", "MB-2", "SB-1", "SB-2", "SB-3", "K-1", "K-2", "K-3", "K-4", "K-5", "IO-1", "IO-2", "K-9",
       "PM-1", "VIRT-1", "MB-3")


def runtime(vm, **extra):
    lines = (seal.VEC / vm / "runtime.txt").read_text().splitlines()
    lock = next((w.strip("[]") for w in lines[2].split() if w.startswith("[")), None)
    rt = {"kernel_release": lines[0], "proc_cmdline": lines[1], "lockdown": lock, "lsm": lines[3].split(",")}
    rt.update(extra)
    return rt


for vm in ("tgos-dev-protected", "tgos-dev-general"):
    if not (seal.VEC / vm).is_dir():
        print(f"{vm}: not present")
        continue
    for label, rt in (("runtime.txt facts only (as captured)", runtime(vm)),
                      ("runtime.txt + virtualization 'none' claimed", runtime(vm, virtualization="none"))):
        res = seal.appraise(H, vm, seal.raw_log(vm), seal.quoted_pcrs(vm), seal.raw_ima(vm), runtime=rt)
        v = res["verdicts"]["eac_linux_v2_platform_requirements"]
        by = {c["id"]: c for c in res["checks"]}
        print(f"\n=== {vm} REMOTE ({label}): verdict={v['state']} failing={v['failing']} unverified={v['unverified']} "
              f"hardware_trust={res['verdicts']['hardware_trust']} quote_ok={res['quote']['ok']} "
              f"seal={res['boot']['boot_seal']['state']} mode={res['boot']['mode']}")
        for i in IDS:
            if i in by:
                print(f"  {i:6} {by[i]['status']:7} [{by[i]['basis']}] {by[i]['detail'][:260]}")
    # local appraisal: the genuine log bound to the genuine quoted PCRs, as `tgos status` would on that VM
    log = tcg.parse(seal.raw_log(vm))
    rep, q = log.replay("sha256"), seal.quoted_pcrs(vm)
    bound = {p for p in REQUIRED_BOUND_PCRS if rep.get(p) == q.get(p)}
    mb = measured.interpret(log, bound_pcrs=bound)
    mv = {n: (seal.VEC / vm / "mok" / n).read_bytes() for n in seal.MOK_NAMES}
    ctx = EvalContext(mode="local", log_bound=bound == set(REQUIRED_BOUND_PCRS), boot_seal="ok",
                      mok_binding=measured.bind_mok_variables(mb, mv), mok_variables=mv)
    rt = RuntimeState(**runtime(vm, virtualization="kvm", tpm_present=True, tpm_version=2))
    checks = evaluate(mb, rt, seal.WK, ctx)
    v = eac_v2_verdict(checks)
    print(f"\n=== {vm} LOCAL (log bound to quoted PCRs: {sorted(bound) == sorted(REQUIRED_BOUND_PCRS)}; runtime.txt + kvm): "
          f"verdict={v['state']} failing={v['failing']} unverified={v['unverified']}")
    for c in checks:
        if c.id in ("IO-1", "K-5", "VIRT-1", "PM-1"):
            print(f"  {c.id:6} {c.status:7} [{c.basis}] {c.detail[:200]}")
print("\n# source hashes: " + " ".join(f"{p}={hashlib.sha256((REPO / p).read_bytes()).hexdigest()[:12]}" for p in (
    "src/tgos/policy/checks.py", "src/tgos/policy/cmdline.py", "src/tgos/policy/measured.py", "src/tgos/verifier/service.py")))
