#!/usr/bin/env python3
"""Prover (round 4): decision D-008 end to end, independent of the engineers' own test helpers (tests/pm2_support.py
is NOT used).

Run from the repo root in tgos-lab:  PYTHONPATH=src:tests python3 evidence/fixes/round4/prover/d008_end_to_end.py

1. The verdict set is exactly Epic's 12 + K-6 + PM-2, and that one definition is what the dashboard uses.
2. LOCAL (`tgos status --json`, the unmodified tgos.cli.cmd_status; only the collectors' sources are redirected to a
   fake root that imitates a 0.1.2 protected boot, and the measured boot is the GENUINE tgos-dev-protected vector):
   an honest boot passes PM-2; every way the lock or the measured sysctls can be off fails it; facts that cannot be
   collected fail it (fail closed). The fake root's result files follow the schema the image's scripts write.
3. REMOTE (the real Verifier; only the TPM's signing is simulated, tests/test_ima_seal.SimTPM): an attester that
   reports nothing gets n/a (not unknown), a failing report fails, an OK report passes with basis attester-reported,
   junk gives unknown, and on non-protected boots a report can change nothing (n/a).
4. Robustness: attester-shaped junk inside protected_enforcement must not crash the appraisal.
"""
from __future__ import annotations

import argparse
import contextlib
import copy
import dataclasses
import io
import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

import test_ima_seal as S                     # tests/ (PYTHONPATH=src:tests): SimTPM, genuine vectors
from tgos import cli
from tgos.policy import checks as C
from tgos.status import collectors
from tgos.tpm import ekcert
from tgos.verifier.service import Verifier

VM = "tgos-dev-protected"
VEC = S.VEC / VM
BOOT_ID = "6f1c2d3e-0000-4000-8000-0123456789ab"
OTHER_BOOT = "11111111-2222-4333-8444-555555555555"
INIT_NS = "user:[4026531837]"
CHILD_NS = "user:[4026532999]"
NO_RAWIO = "000001fffffdffff"     # bit 17 clear
FULL = "000001ffffffffff"
ZERO = "0000000000000000"
PF_KTHREAD = 0x00200000
MEASURED = {"kernel/kexec_load_disabled": "1", "kernel/yama/ptrace_scope": "1", "kernel/kptr_restrict": "1",
            "kernel/dmesg_restrict": "1", "kernel/unprivileged_bpf_disabled": "1", "kernel/perf_event_paranoid": "2"}


def stat_line(pid: int, comm: str, flags: int, start: int) -> str:
    return f"{pid} ({comm}) S 1 1 1 0 -1 {flags} " + "0 " * 12 + f"{start} 0 0\n"


def status_text(comm: str, inh=ZERO, prm=ZERO, eff=ZERO, bnd=NO_RAWIO, amb=ZERO) -> str:
    return (f"Name:\t{comm}\nUmask:\t0022\nState:\tS (sleeping)\nCapInh:\t{inh}\nCapPrm:\t{prm}\nCapEff:\t{eff}\n"
            f"CapBnd:\t{bnd}\nCapAmb:\t{amb}\n")


def hardening_doc(boot_id=BOOT_ID, holders=(), active=True, result="ok") -> dict:
    """What image/files/usr/libexec/tgos/tgos-protected-hardening (round 4) writes."""
    hl = [{"pid": p, "comm": c, "starttime": s} for p, c, s in holders]
    doc = {"schema": "tgos-protected-hardening/2", "time": 1796400000, "result": result, "boot_id": boot_id,
           "rawio_holders": hl,
           "iommu_type_lock": {"mechanism": "...", "active": active, "pid1_capbnd_before": FULL,
                               "pid1_capbnd_after": NO_RAWIO, "daemon_reexec": "ok", "pid1_has_cap_sys_rawio": False,
                               "usermodehelper_bset": "4294836223 511", "usermodehelper_has_cap_sys_rawio": "no",
                               "self_test": {"new_process_capbnd": NO_RAWIO, "new_process_has_cap_sys_rawio": "no",
                                             "iommu_type_write": "refused group=1 error=Permission denied"},
                               "earlier_processes_with_cap_sys_rawio": [f"{p}:{c}" for p, c, _ in holders]},
           "dev.tty.ldisc_autoload": "0", "iommu_groups": 6, "iommu_group_types": ["DMA"], "identity_groups": [],
           "problems": [] if result == "ok" else ["something failed"]}
    if boot_id is None:
        del doc["boot_id"]
    return doc


def sysctl_doc(boot_id=BOOT_ID, result="ok") -> dict:
    return {"schema": "tgos-protected-sysctl/2", "time": 1796400001, "result": result, "boot_id": boot_id,
            "applied": [{"sysctl": "sysctl." + k.replace("/", "."), "measured": v, "before": v, "after": v}
                        for k, v in MEASURED.items()], "errors": [] if result == "ok" else ["write failed"]}


def build_root(base: Path, name: str, **o) -> Path:
    """A 0.1.2 Protected Gaming Mode boot as /proc, /sys and /run show it to `tgos status` (root)."""
    kernel, cmdline, lockdown, lsm = (VEC / "runtime.txt").read_text().splitlines()[:4]
    if o.get("cmdline_unprotected"):
        cmdline = cmdline.replace("tgos.mode=protected", "tgos.mode=general")
    files = {
        "proc/cmdline": cmdline + "\n", "proc/sys/kernel/osrelease": kernel + "\n",
        "etc/os-release": 'NAME="Bazzite"\nID=bazzite\nID_LIKE="fedora"\nVERSION_ID="45"\n',
        "sys/kernel/security/lockdown": lockdown + "\n", "sys/kernel/security/lsm": lsm,
        "sys/module/module/parameters/sig_enforce": "Y\n", "proc/sys/kernel/tainted": "0\n",
        "sys/fs/selinux/enforce": "1", "proc/sys/kernel/randomize_va_space": "2\n",
        "sys/firmware/acpi/tables/DMAR": "", "sys/class/tpm/tpm0/tpm_version_major": "2\n",
        "sys/kernel/security/tpm0/binary_bios_measurements": "",
        "proc/cpuinfo": "vendor_id\t: GenuineIntel\nflags\t\t: fpu smep smap umip hypervisor\n",
        "sys/class/dmi/id/chassis_type": "1\n",
        "proc/sys/kernel/random/boot_id": BOOT_ID + "\n",
        "proc/sys/kernel/usermodehelper/bset": o.get("umh", "4294836223\t511") + "\n",
        "proc/sys/dev/tty/ldisc_autoload": o.get("ldisc", "0") + "\n",
    }
    sysctls = dict(MEASURED)
    sysctls.update(o.get("sysctl_override", {}))
    for k, v in sysctls.items():
        files[f"proc/sys/{k}"] = v + "\n"
    for n in range(6):
        files[f"sys/kernel/iommu_groups/{n}/type"] = "DMA\n"
    if o.get("hardening", True) is not None:
        files["run/tgos/protected-hardening.json"] = json.dumps(o.get("hardening") or hardening_doc())
    if o.get("sysctl", True) is not None:
        files["run/tgos/protected-sysctl.json"] = json.dumps(o.get("sysctl") or sysctl_doc())
    # processes: (pid, comm, flags, starttime, status kwargs, user ns, threads)
    procs = [(1, "systemd", 0, 10, {"bnd": o.get("pid1_bnd", NO_RAWIO), "prm": NO_RAWIO, "eff": NO_RAWIO},
              INIT_NS, None),
             (2, "kthreadd", PF_KTHREAD, 10, {"bnd": FULL, "prm": FULL, "eff": FULL}, INIT_NS, None),
             (50, "kworker/0:1", PF_KTHREAD, 12, {"bnd": FULL, "prm": FULL, "eff": FULL}, INIT_NS, None),
             (700, "sddm", 0, 900, {"bnd": NO_RAWIO, "prm": NO_RAWIO, "eff": NO_RAWIO}, INIT_NS, None),
             (900, "steam", 0, 950, {"bnd": NO_RAWIO}, INIT_NS, [901, 902]),
             (1200, "bwrap-child", 0, 990, {"bnd": FULL, "prm": FULL, "eff": FULL}, CHILD_NS, None)]
    procs += o.get("extra_procs", [])
    root = base / name
    for rel, content in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
    for pid, comm, flags, start, caps, ns, threads in procs:
        d = root / "proc" / str(pid)
        d.mkdir(parents=True, exist_ok=True)
        (d / "stat").write_text(stat_line(pid, comm, flags, start))
        (d / "status").write_text(status_text(comm, **caps))
        (d / "ns").mkdir(exist_ok=True)
        if ns is not None:
            os.symlink(ns, d / "ns" / "user")
        for tid in threads or []:
            t = d / "task" / str(tid)
            (t / "ns").mkdir(parents=True, exist_ok=True)
            tcaps = o.get("thread_caps", {}).get(tid, caps)
            (t / "status").write_text(status_text(comm, **tcaps))
            os.symlink(ns, t / "ns" / "user")
    if o.get("no_pid1_ns"):
        os.unlink(root / "proc/1/ns/user")
    for m in o.get("masks", []):
        p = root / m
        p.parent.mkdir(parents=True, exist_ok=True)
        if m.endswith("#empty"):
            p = root / m[:-6]
            p.write_text("")
        else:
            os.symlink("/dev/null", p)
    return root


def tgos_status(root: Path) -> dict:
    """tgos.cli.cmd_status unmodified; collectors read the fake root and the genuine vector's log/PCRs/MOK files."""
    orig_rt, orig_local = collectors.collect_runtime, collectors.collect_local_measured_boot

    def rt_from_fake_root():
        rt = orig_rt(root=str(root))
        rt.virtualization = "kvm"
        rt.secure_boot_efivar, rt.setup_mode_efivar = 1, 0
        return rt

    collectors.collect_runtime = rt_from_fake_root
    collectors.collect_local_measured_boot = lambda: orig_local(str(VEC / "eventlog.bin"), str(VEC / "ima.bin"))
    old = (collectors.read_pcrs_sysfs, collectors.MOK_DIR)
    collectors.read_pcrs_sysfs = lambda bank="sha256", pcrs=range(24): dict(S.quoted_pcrs(VM))
    collectors.MOK_DIR = str(VEC / "mok")
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            cli.cmd_status(argparse.Namespace(json=True))
    finally:
        collectors.collect_runtime, collectors.collect_local_measured_boot = orig_rt, orig_local
        collectors.read_pcrs_sysfs, collectors.MOK_DIR = old
    return json.loads(out.getvalue())


def row(doc: dict, cid: str) -> dict:
    return next((c for c in doc["checks"] if c["id"] == cid), {"status": "ABSENT", "detail": "", "basis": ""})


def show(label: str, doc: dict, expect_state: str, expect_pm2: str) -> bool:
    v = doc["verdicts"]["eac_linux_v2_platform_requirements"] if "verdicts" in doc else doc["verdict"]
    pm2 = row(doc, "PM-2")
    ok = v["state"] == expect_state and pm2["status"] == expect_pm2
    print(f"  [{'OK ' if ok else 'BAD'}] {label:62} verdict={v['state']:19} failing={v['failing']} "
          f"unverified={v['unverified']} PM-2={pm2['status']}/{pm2.get('basis')}")
    if pm2["status"] not in ("pass",) or not ok:
        print(f"        PM-2: {pm2['detail'][:330]}")
    return ok


def part1() -> bool:
    print("== 1. verdict set (one definition)")
    epic = ("TPM-1", "MB-1", "MB-2", "SB-1", "SB-2", "SB-3", "K-1", "K-2", "K-3", "K-4", "K-5", "IO-1")
    from tgos.dashboard import model
    dash = getattr(model, "VERDICT_CHECKS", None) or getattr(model, "EAC_V2_CHECKS", None)
    src = Path(model.__file__).read_text()
    ok = C.VERDICT_CHECKS == epic + ("K-6", "PM-2") and C.EPIC_EAC_V2_CHECKS == epic
    own_literal = any(f'{n} = ("TPM-1"' in src for n in ("EAC_V2_CHECKS", "VERDICT_CHECKS"))
    derived = "getattr(policy_checks, \"VERDICT_CHECKS\"" in src
    attr = "VERDICT_CHECKS" if hasattr(model, "VERDICT_CHECKS") else "EAC_V2_CHECKS"
    print(f"  checks.VERDICT_CHECKS = {C.VERDICT_CHECKS}  (== Epic 12 + K-6 + PM-2: {ok})")
    print(f"  dashboard/model.py: module attribute {attr} = {dash}; equal to checks.VERDICT_CHECKS: "
          f"{dash == C.VERDICT_CHECKS}; derived from policy_checks.VERDICT_CHECKS: {derived}; own literal copy "
          f"(EAC_V2_CHECKS/VERDICT_CHECKS = (\"TPM-1\", ...)) in model.py: {own_literal}")
    v = C.eac_v2_verdict([])
    print(f"  empty check list -> {v['state']}, not_evaluated={v['not_evaluated']}")
    print(f"  note: {v['note']}")
    return ok and dash == C.VERDICT_CHECKS and v["state"] == "not_met"


def part2(base: Path) -> bool:
    print("\n== 2. LOCAL tgos status --json on fake 0.1.2 roots + the GENUINE tgos-dev-protected measured boot")
    H = hardening_doc
    cases = [
        ("L0 honest 0.1.2 protected boot", {}, "met_on_virtual_tpm", "pass"),
        ("L1 holder recorded at the drop, exited since (plymouthd gone)",
         {"hardening": H(holders=[(400, "plymouthd", 77)])}, "met_on_virtual_tpm", "pass"),
        ("L2 child-userns process with full caps (sandbox)", {}, "met_on_virtual_tpm", "pass"),
        ("L3 systemctl mask (/etc link to /dev/null), lock absent",
         {"masks": ["etc/systemd/system/tgos-protected-hardening.service"], "hardening": None, "pid1_bnd": FULL},
         "not_met", "fail"),
        ("L4 /etc mask of the sysctl unit only (empty file)",
         {"masks": ["etc/systemd/system/tgos-protected-sysctl.service#empty"]}, "not_met", "fail"),
        ("L5 runtime mask (/run/systemd/system)", {"masks": ["run/systemd/system/tgos-protected-hardening.service"]},
         "not_met", "fail"),
        ("L6 generator.early mask (systemd.mask= after the fact)",
         {"masks": ["run/systemd/generator.early/tgos-protected-hardening.service"]}, "not_met", "fail"),
        ("L7 hardening file missing", {"hardening": None}, "not_met", "fail"),
        ("L8 hardening file from another boot", {"hardening": H(boot_id=OTHER_BOOT)}, "not_met", "fail"),
        ("L9 hardening file without boot_id (0.1.1 writer)", {"hardening": H(boot_id=None)}, "not_met", "fail"),
        ("L10 hardening result degraded", {"hardening": H(result="degraded")}, "not_met", "fail"),
        ("L11 hardening says lock not active", {"hardening": H(active=False)}, "not_met", "fail"),
        ("L12 PID 1 CapBnd still has CAP_SYS_RAWIO", {"pid1_bnd": FULL}, "not_met", "fail"),
        ("L13 usermodehelper/bset still has CAP_SYS_RAWIO", {"umh": "4294967295\t511"}, "not_met", "fail"),
        ("L14 live pre-drop holder still running (plymouthd)",
         {"hardening": H(holders=[(400, "plymouthd", 77)]),
          "extra_procs": [(400, "plymouthd", 0, 77, {"bnd": FULL, "prm": FULL, "eff": FULL}, INIT_NS, None)]},
         "not_met", "fail"),
        ("L15 live holder via CapInh only (not in bounding set)",
         {"extra_procs": [(410, "odd", 0, 80, {"inh": "0000000000020000", "bnd": NO_RAWIO}, INIT_NS, None)]},
         "not_met", "fail"),
        ("L16 thread of a normal process holds it (CapBnd)",
         {"thread_caps": {902: {"bnd": FULL}}}, "not_met", "fail"),
        ("L17 holder whose user ns cannot be read (fail closed)",
         {"extra_procs": [(420, "mystery", 0, 81, {"bnd": FULL}, None, None)]}, "not_met", "fail"),
        ("L18 /proc/1/ns/user unreadable", {"no_pid1_ns": True}, "not_met", "fail"),
        ("L19 measured ptrace_scope drifted 1 -> 0 (ujust reisub)",
         {"sysctl_override": {"kernel/yama/ptrace_scope": "0"}}, "not_met", "fail"),
        ("L20 measured sysctl drifted to a STRICTER value (1 -> 2)",
         {"sysctl_override": {"kernel/yama/ptrace_scope": "2"}}, "not_met", "fail"),
        ("L21 dmesg_restrict lowered", {"sysctl_override": {"kernel/dmesg_restrict": "0"}}, "not_met", "fail"),
        ("L22 sysctl result file missing", {"sysctl": None}, "not_met", "fail"),
        ("L23 sysctl result error", {"sysctl": sysctl_doc(result="error")}, "not_met", "fail"),
        ("L24 running /proc/cmdline not protected (facts not collected)", {"cmdline_unprotected": True},
         "not_met", "fail"),
        ("L25 ldisc_autoload=1 (K-9 only; informational)", {"ldisc": "1"}, "met_on_virtual_tpm", "pass"),
    ]
    good = True
    for label, opts, want_state, want_pm2 in cases:
        root = build_root(base, label.split()[0], **opts)
        doc = tgos_status(root)
        good &= show(label, doc, want_state, want_pm2)
        if label.startswith(("L19", "L21", "L25")):
            k9 = row(doc, "K-9")
            print(f"        K-9 {k9['status']}: {k9['detail'][:220]}")
    return good


def remote_runtime(root: Path) -> dict:
    """What the 0.1.2 agent sends: asdict(collect_runtime()) on that machine (here the fake root)."""
    rt = collectors.collect_runtime(root=str(root))
    rt.virtualization = "kvm"
    return dataclasses.asdict(rt)


def part3(base: Path) -> bool:
    print("\n== 3. REMOTE: the real Verifier on the genuine vectors (SimTPM signs the genuine PCRs)")
    work = Path(tempfile.mkdtemp(prefix="d008-"))
    tpm = S.SimTPM(work)
    trust = ekcert.TrustStore()
    trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
    harness = (tpm, Verifier(trust, S.WK, work / "state"))
    honest = remote_runtime(build_root(base, "R-honest"))
    masked = remote_runtime(build_root(base, "R-masked", masks=["etc/systemd/system/tgos-protected-hardening.service"],
                                       hardening=None, pid1_bnd=FULL))
    drift = remote_runtime(build_root(base, "R-drift", sysctl_override={"kernel/yama/ptrace_scope": "0"}))
    old_agent = {k: v for k, v in honest.items() if k not in ("protected_enforcement", "sysctl_values",
                                                                "dmesg_restrict", "ldisc_autoload")}
    partial = copy.deepcopy(honest)
    del partial["protected_enforcement"]["units"]
    del partial["protected_enforcement"]["pid1_capbnd"]
    good = True

    def run(vm, rt, label, want_state, want_pm2):
        res = S.appraise(harness, vm, S.raw_log(vm), S.quoted_pcrs(vm), S.raw_ima(vm), runtime=rt)
        return show(f"{vm}: {label}", res, want_state, want_pm2)

    good &= run(VM, old_agent, "R0 0.1.1 agent: nothing reported", "met_on_virtual_tpm", "n/a")
    good &= run(VM, honest, "R1 0.1.2 agent, honest facts", "met_on_virtual_tpm", "pass")
    good &= run(VM, masked, "R2 0.1.2 agent reports the /etc mask", "not_met", "fail")
    good &= run(VM, drift, "R3 0.1.2 agent reports sysctl drift", "not_met", "fail")
    good &= run(VM, dict(honest, protected_enforcement=[]), "R4 protected_enforcement is a list (junk)",
                "not_met", "unknown")
    good &= run(VM, dict(honest, protected_enforcement="ok"), "R5 protected_enforcement is a string (junk)",
                "not_met", "unknown")
    good &= run(VM, partial, "R6 report without units/pid1_capbnd (incomplete)", "not_met", "unknown")
    good &= run(VM, dict(honest, protected_enforcement={}), "R7 empty object", "not_met", "fail")
    for vm in ("fc45-generic", "fc45-uki", "tgos-dev-general", "fc45-mokmanager"):
        want = "met_on_virtual_tpm" if vm == "fc45-mokmanager" else "not_met"
        if vm == "fc45-mokmanager":
            want = None
        res_old = S.appraise(harness, vm, S.raw_log(vm), S.quoted_pcrs(vm), S.raw_ima(vm), runtime=old_agent)
        res_bad = S.appraise(harness, vm, S.raw_log(vm), S.quoted_pcrs(vm), S.raw_ima(vm), runtime=masked)
        a = res_old["verdicts"]["eac_linux_v2_platform_requirements"]
        b = res_bad["verdicts"]["eac_linux_v2_platform_requirements"]
        same = a["state"] == b["state"] and a["failing"] == b["failing"]
        pm2a, pm2b = row(res_old, "PM-2")["status"], row(res_bad, "PM-2")["status"]
        ok = same and pm2a == pm2b == "n/a" and (want is None or a["state"] == want)
        good &= ok
        print(f"  [{'OK ' if ok else 'BAD'}] {vm}: non-protected boot, failing PM-2 report changes nothing: "
              f"{a['state']} {a['failing']} unverified={a['unverified']} / with report {b['state']} {b['failing']}; "
              f"PM-2 {pm2a}/{pm2b}")
    return good


def part4(base: Path) -> bool:
    print("\n== 4. attester-shaped junk in protected_enforcement (must give a result, never an exception)")
    work = Path(tempfile.mkdtemp(prefix="d008j-"))
    tpm = S.SimTPM(work)
    trust = ekcert.TrustStore()
    trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
    harness = (tpm, Verifier(trust, S.WK, work / "state"))
    honest = remote_runtime(build_root(base, "J-honest"))
    junk_cases = {
        "holder pid is a list (unhashable)": lambda pe: pe.update(
            rawio_holders=[{"pid": [1], "comm": "x", "starttime": 5}],
            hardening=dict(pe["hardening"], rawio_holders=[{"pid": [1], "comm": "x", "starttime": 5}])),
        "holder starttime is a dict": lambda pe: pe.update(
            rawio_holders=[{"pid": 1, "comm": "x", "starttime": {"a": 1}}],
            hardening=dict(pe["hardening"], rawio_holders=[{"pid": 1, "starttime": {"a": 1}}])),
        "recorded holder pid is a dict, live list empty": lambda pe: pe.update(
            rawio_holders=[], hardening=dict(pe["hardening"], rawio_holders=[{"pid": {"x": 1}, "comm": "y"}])),
        "units entries are lists": lambda pe: pe.update(units={u: [] for u in C.PM2_UNITS}),
        "mask_files contains objects": lambda pe: pe.update(
            units={u: {"mask_files": [{"a": 1}], "result": ["x"]} for u in C.PM2_UNITS}),
        "pid1_capbnd is a huge string": lambda pe: pe.update(pid1_capbnd="f" * 60000),
        "usermodehelper_bset is a huge decimal": lambda pe: pe.update(usermodehelper_bset="9" * 5000),
        "rawio_holders_total is a float": lambda pe: pe.update(rawio_holders=[{"pid": 3, "comm": "z"}],
                                                               rawio_holders_total=1e308),
        "boot_id is a number": lambda pe: pe.update(boot_id=12345),
        "sysctl_values has list values": None,
    }
    good = True
    for label, mut in junk_cases.items():
        rt = copy.deepcopy(honest)
        if mut is None:
            rt["sysctl_values"] = {k: [1, 2] for k in rt["sysctl_values"]}
        else:
            mut(rt["protected_enforcement"])
        try:
            res = S.appraise(harness, VM, S.raw_log(VM), S.quoted_pcrs(VM), S.raw_ima(VM), runtime=rt)
            v = res["verdicts"]["eac_linux_v2_platform_requirements"]
            pm2 = row(res, "PM-2")
            print(f"  [OK ] {label:48} -> {v['state']} PM-2 {pm2['status']}: {pm2['detail'][:120]}")
        except Exception as exc:  # noqa: BLE001
            good = False
            tb = traceback.extract_tb(exc.__traceback__)[-1]
            print(f"  [BAD] {label:48} -> EXCEPTION {type(exc).__name__}: {exc} (at {Path(tb.filename).name}:{tb.lineno}"
                  f" {tb.line}); over HTTP the handler maps TypeError/ValueError/KeyError to 400, others to 500")
    return good


def main() -> int:
    print(f"# checks.py {C.__file__}")
    with tempfile.TemporaryDirectory() as d:
        base = Path(d)
        r = [part1(), part2(base), part3(base), part4(base)]
    print(f"\nSUMMARY: part1 {r[0]}, part2 (local) {r[1]}, part3 (remote) {r[2]}, part4 (junk) {r[3]}")
    return 0 if all(r) else 1


if __name__ == "__main__":
    sys.exit(main())
