"""Skeptic (falsefail FF3-1): rollback across a GRUB update, on the GENUINE tgos-dev-protected boot - no synthetic event.

The reviewer's G1 replaced PCR 4 app #2 with an invented digest. Here nothing in the boot is changed: the genuine log
(shim 16.1-7 -> the image's GRUB 2.12-83 -> kernel, VIRTUAL TPM) is appraised by the real code with two copies of
/usr/lib/tgos/data that differ ONLY in reference/grub-allowlist.json:
  * dep-N+1: the release whose image carried GRUB 2.12-83 (lists 2.12-81 and 2.12-83, as TGOS 0.1.1 does);
  * dep-N:   an older release whose image carried GRUB 2.12-81 (lists 2.12-81 only: 2.12-83 did not exist yet).
After `bootc rollback` from N+1 to N, the ESP still holds 2.12-83 (bootupd 0.3.2 never writes an older payload, see
sk_bootupd_downgrade.txt / sk_bootupd_source.txt) and the booted deployment N supplies the allowlist.
(1) local appraisal exactly as `tgos status` runs it (collect_local_measured_boot + evaluate with WellKnownKeys loaded
    from that deployment's data dir; PCRs = the genuine quoted values, MOK variables = the vector's);
(2) remote appraisal by the real Verifier whose data dir is that copy (a verifier whose allowlist lags).
Run inside tgos-lab:  cd <repo> && PYTHONPATH=src python3 evidence/fixes/round3/skeptic/falsefail/sk_ff1_rollback.py
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

# Round 4 (bootpath engineer), minimal adaptation: the tree under test is the one tgos is imported from (PYTHONPATH: the
# live repo, tree-mine or the pre-round-4 snapshot), and its tests/ and data/ are used (the round-3 copy inserted the
# script's own repository first). Section (3) is new: a booted ostree system with both deployments installed.
import tgos  # noqa: E402
REPO = Path(tgos.__file__).resolve().parents[2]
sys.path.append(str(REPO / "tests"))
import test_cmdline_semantics as CS  # noqa: E402
import test_ima_seal as S  # noqa: E402
from tgos.eventlog import tcg  # noqa: E402
from tgos.policy import measured  # noqa: E402
from tgos.policy.checks import RuntimeState, eac_v2_verdict, evaluate  # noqa: E402
from tgos.policy.wellknown import WellKnownKeys  # noqa: E402
from tgos.status import collectors  # noqa: E402
from tgos.tpm import ekcert  # noqa: E402
from tgos.verifier.service import Verifier  # noqa: E402

VM = "tgos-dev-protected"
VEC = REPO / "tests" / "vectors" / VM
REF = json.loads((REPO / "data" / "reference" / "grub-allowlist.json").read_text())


def deployment(tmp: Path, versions: tuple[str, ...]) -> WellKnownKeys:
    """A copy of /usr/lib/tgos/data as a TGOS release whose allowlist lists exactly `versions` would ship it."""
    d = tmp / ("dep-" + "+".join(versions))
    shutil.copytree(REPO / "data" / "wellknown-keys", d / "wellknown-keys")
    (d / "reference").mkdir(parents=True)
    shutil.copy(REPO / "data" / "reference" / "shim-allowlist.json", d / "reference" / "shim-allowlist.json")
    doc = dict(REF, entries=[e for e in REF["entries"] if e["version"] in versions])
    (d / "reference" / "grub-allowlist.json").write_text(json.dumps(doc, indent=1))
    return WellKnownKeys.load(d / "wellknown-keys")


def runtime() -> RuntimeState:
    """The vector's own runtime.txt on top of a clean protected runtime; it IS a VM (kvm), so TPM-1 is a WARN."""
    kernel, cmdline, lockdown, lsm = (VEC / "runtime.txt").read_text().splitlines()[:4]
    rt = dict(CS.CLEAN_RUNTIME, kernel_release=kernel, proc_cmdline=cmdline, lsm=lsm.split(","),
              lockdown=lockdown.split("[", 1)[1].split("]", 1)[0], virtualization="kvm")
    return RuntimeState(**rt)


def rows(checks) -> str:
    c = {x.id: x for x in checks}
    out = []
    for i in ("MB-2", "K-1"):
        x = c[i]
        out.append(f"    {i} {x.status}: {x.detail[:330]}")
        if x.remediation:
            out.append(f"       remediation: {x.remediation}")
    return "\n".join(out)


def main() -> None:
    h = {n: hashlib.sha256((REPO / "src/tgos/policy" / n).read_bytes()).hexdigest()[:12] for n in ("checks.py", "measured.py")}
    print(f"tgos {tgos.__version__} from {Path(tgos.__file__).parent} (checks.py {h['checks.py']}, measured.py {h['measured.py']})")
    log = tcg.parse(S.raw_log(VM))
    mb = measured.interpret(log)
    grub_app = mb.boot_apps[1]
    listed = {e["authenticode_sha256"]: e["version"] for e in REF["entries"]}
    print(f"genuine {VM}: PCR 4 app #2 = #{grub_app.index} '{grub_app.path}' Authenticode {grub_app.sha256[:16]}... "
          f"= GRUB {listed.get(grub_app.sha256, 'NOT IN REPO ALLOWLIST')} (the ESP GRUB of this boot)")
    tmp = Path(tempfile.mkdtemp(prefix="sk-ff1-"))
    deps = {"dep-N+1 (lists 2.12-81, 2.12-83: the release that put 2.12-83 on the ESP)": ("2.12-81.fc45", "2.12-83.fc45"),
            "dep-N   (lists 2.12-81 only: the release rolled back to)": ("2.12-81.fc45",)}

    # (1) local: what `tgos status` computes (cli.py cmd_status: collect_local_measured_boot + evaluate + verdict)
    pcrs = S.quoted_pcrs(VM)
    collectors.read_pcrs_sysfs = lambda bank="sha256", pcrs_range=None: dict(pcrs)
    collectors.MOK_DIR = str(VEC / "mok")
    local = collectors.collect_local_measured_boot(str(VEC / "eventlog.bin"), str(VEC / "ima.bin"))
    print(f"\n== (1) LOCAL appraisal (tgos status path): log_bound={local.context.log_bound} seal={local.context.boot_seal}")
    for label, versions in deps.items():
        wk = deployment(tmp, versions)
        g = measured.grub_allowlist_for(wk)
        checks = evaluate(local.measured, runtime(), wk, local.context)
        print(f"--- {label}: allowlist {g.source} = {[b.version for b in g.builds]}")
        print(f"    VERDICT {eac_v2_verdict(checks)['state']}  failing={eac_v2_verdict(checks)['failing']}")
        print(rows(checks))

    # (2) remote: the real Verifier with that data dir (an operator's copy that lags the release)
    print("\n== (2) REMOTE appraisal (real Verifier; simulated TPM keys sign a quote over the genuine PCR values)")
    rt = {"kernel_release": runtime().kernel_release, "proc_cmdline": runtime().proc_cmdline, "lockdown": "integrity",
          "lsm": runtime().lsm, "virtualization": "kvm"}
    for label, versions in deps.items():
        work = Path(tempfile.mkdtemp(prefix="sk-ff1-v-"))
        tpm = S.SimTPM(work)
        trust = ekcert.TrustStore()
        trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
        v = Verifier(trust, deployment(work, versions), work / "state")
        res = S.appraise((tpm, v), VM, S.raw_log(VM), S.quoted_pcrs(VM), S.raw_ima(VM), runtime=rt)
        c = S.by_id(res)
        verdict = res["verdicts"]["eac_linux_v2_platform_requirements"]
        print(f"--- {label}\n    VERDICT {verdict['state']} failing={verdict['failing']} seal={res['boot']['boot_seal']['state']} "
              f"MB-2={c['MB-2']['status']} K-1={c['K-1']['status']}")


def main_ostree() -> None:
    """(3) Round 4 (FF3-1): LOCAL appraisal on a booted ostree/bootc system right after `bootc rollback`: the booted
    deployment N's code and installed data (GRUB allowlist: 2.12-81 only), deployment N+1 (2.12-81, 2.12-83) still
    installed under /ostree/deploy, /run/ostree-booted present. Simulated by pointing measured's ostree paths at a
    temporary root; the boot is the genuine tgos-dev-protected one (ESP GRUB 2.12-83)."""
    print()
    print("== (3) LOCAL appraisal on a booted ostree system: deployments N (booted) and N+1 installed (round 4)")
    if not hasattr(measured, "local_grub_allowlist_sources"):
        print("    this tree has no union of the installed deployments' allowlists (pre-round-4): as dep-N in (1)")
        return
    root = Path(tempfile.mkdtemp(prefix="sk-ff1-ostree-"))
    deploy = root / "ostree" / "deploy" / "default" / "deploy"
    for name, versions in (("1111aaaa.0", ("2.12-81.fc45",)), ("2222bbbb.0", ("2.12-81.fc45", "2.12-83.fc45"))):
        d = deploy / name / "usr" / "lib" / "tgos" / "data"
        shutil.copytree(REPO / "data" / "wellknown-keys", d / "wellknown-keys")
        (d / "reference").mkdir(parents=True)
        shutil.copy(REPO / "data" / "reference" / "shim-allowlist.json", d / "reference" / "shim-allowlist.json")
        (d / "reference" / "grub-allowlist.json").write_text(
            json.dumps(dict(REF, entries=[e for e in REF["entries"] if e["version"] in versions]), indent=1))
    (root / "run").mkdir()
    (root / "run" / "ostree-booted").write_text("")
    booted = deploy / "1111aaaa.0" / "usr" / "lib" / "tgos" / "data"
    measured.DEFAULT_GRUB_ALLOWLIST = booted / "reference" / "grub-allowlist.json"     # the booted deployment's copy
    measured.OSTREE_BOOTED, measured.OSTREE_DEPLOY_ROOT = root / "run" / "ostree-booted", root / "ostree" / "deploy"
    measured.GRUB_ALLOWLIST_DROPIN_DIR = root / "etc" / "tgos" / "grub-allowlist.d"
    wk = WellKnownKeys.load(booted / "wellknown-keys")
    pcrs = S.quoted_pcrs(VM)
    collectors.read_pcrs_sysfs = lambda bank="sha256", pcrs_range=None: dict(pcrs)
    collectors.MOK_DIR = str(VEC / "mok")
    local = collectors.collect_local_measured_boot(str(VEC / "eventlog.bin"), str(VEC / "ima.bin"))
    g = measured.grub_allowlist_for(wk)
    grub = g.match(local.measured.boot_apps[1].sha256)
    checks = evaluate(local.measured, runtime(), wk, local.context)
    print(f"--- booted dep-N (lists 2.12-81 only) + installed dep-N+1: ESP GRUB 2.12-83 "
          f"{'accepted as ' + grub.label if grub else 'NOT LISTED'}")
    print(f"    VERDICT {eac_v2_verdict(checks)['state']}  failing={eac_v2_verdict(checks)['failing']} (PM-2 needs the "
          "runtime enforcement facts of a real protected boot, which this offline replay does not have)")
    print(rows(checks))


if __name__ == "__main__":
    main()
    main_ostree()
