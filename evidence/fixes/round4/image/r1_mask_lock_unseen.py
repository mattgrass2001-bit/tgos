#!/usr/bin/env python3
"""r1 (image/runtime review, round 3): a systemd mask switches off Protected Gaming Mode's IOMMU type lock
(tgos-protected-hardening.service) and neither the remote verifier nor `tgos status` notices.

Run from the repo root in tgos-lab:  PYTHONPATH=src:tests python3 evidence/fixes/round4/image/r1_mask_lock_unseen.py

ROUND 4 COPY (image engineer), adapted minimally to the round-4 interface (lead-brief.md "Interfaces"): the lock-active
fake root's /run/tgos/protected-hardening.json carries "boot_id" (= the fake root's /proc/sys/kernel/random/boot_id)
and "rawio_holders", both roots carry /run/tgos/protected-sysctl.json with "boot_id" (the sysctl unit is not masked)
and the runtime facts PM-2 reads (boot_id, usermodehelper/bset: CAP_SYS_RAWIO cleared when the lock is active, kept
when the unit is masked; dmesg_restrict; ldisc_autoload). The rows printed include K-6 and PM-2.

A. MEASURED variant (root: `rpm-ostree kargs --append`, or anyone at an unpassworded GRUB menu 'e'): the genuine
   TGOS 0.1.1 protected vector (tests/vectors/tgos-dev-protected: shim 16.1-7 -> GRUB 2.12-83 -> kernel 7.3.5-ogc3.1)
   re-measured exactly as GRUB measures the edited entry (both PCR 8 events), with the IMA boot_aggregate and PCR 10
   recomputed for that boot = an honest boot of that command line. The REAL Verifier appraises it; only the TPM's
   key handling/signing is simulated (tests/test_ima_seal.SimTPM). Control: the unmodified vector, and the same
   method with nothing appended must reproduce the genuine PCR 8 / IMA list byte for byte.
B. UNMEASURED variant (root: `systemctl mask tgos-protected-hardening.service`, an /etc symlink -> /dev/null that no
   PCR covers): the UNMODIFIED `tgos status --json` code path (tgos.cli.cmd_status) on two fake roots that differ ONLY
   in what the hardening unit leaves behind: lock active (/run/tgos/protected-hardening.json result ok, PID 1 CapBnd
   without CAP_SYS_RAWIO) vs. unit masked (no result file, PID 1 CapBnd with CAP_SYS_RAWIO, /etc mask link).
   The measured boot is the genuine vector in both (a mask in /etc changes no measurement).
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import os
import sys
import tempfile
from pathlib import Path

import test_ima_seal as S                     # tests/ (PYTHONPATH=src:tests)
from tgos import cli
from tgos.eventlog import ima, tcg
from tgos.evidence import REQUIRED_BOUND_PCRS
from tgos.status import collectors
from tgos.tpm import ekcert
from tgos.verifier.service import Verifier

VM = "tgos-dev-protected"
VEC = S.VEC / VM
MASK_H = "systemd.mask=tgos-protected-hardening.service"
MASK_S = "systemd.mask=tgos-protected-sysctl.service"


def runtime_txt() -> dict:
    kernel, cmdline, lockdown, lsm = (VEC / "runtime.txt").read_text().splitlines()[:4]
    return {"kernel_release": kernel, "proc_cmdline": cmdline,
            "lockdown": lockdown.split("[", 1)[1].split("]", 1)[0], "lsm": lsm.split(","), "virtualization": "kvm"}


def remeasure(extra: str) -> tuple[bytes, bytes, dict[int, bytes], str]:
    """The genuine boot with `extra` appended to GRUB's linux line (PCR 8 'grub_cmd: linux' + 'kernel_cmdline')."""
    raw = S.raw_log(VM)
    edits, body = {}, ""
    for e in tcg.parse(raw).by_pcr(8):
        text = e.data.rstrip(b"\x00").decode()
        if not text.startswith(("kernel_cmdline: ", "grub_cmd: linux ")):
            continue
        prefix = "kernel_cmdline: " if text.startswith("kernel_cmdline: ") else "grub_cmd: "
        new = text[len(prefix):] + (" " + extra if extra else "")
        edits[e.index] = S.tcg_event(8, tcg.EV_IPL, (prefix + new).encode() + b"\x00", new.encode())
        if prefix == "kernel_cmdline: ":
            body = new
    log_bytes = S.rewrite(raw, edits)
    ima_bytes = S.ima_with_boot_aggregate(S.raw_ima(VM), S.aggregate(log_bytes))
    pcrs = S.quoted_pcrs(VM)
    pcrs.update({p: v for p, v in tcg.parse(log_bytes).replay("sha256").items() if p in REQUIRED_BOUND_PCRS})
    pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
    return log_bytes, ima_bytes, pcrs, body


def show(res: dict, ids=("MB-1", "MB-2", "SB-1", "K-1", "K-3", "K-6", "IO-1", "PM-1", "PM-2", "TPM-1")) -> None:
    c = S.by_id(res)
    v = res["verdicts"]["eac_linux_v2_platform_requirements"]
    print(f"    verdict: {v['state']}  failing={v['failing']}  boot_seal={res['boot']['boot_seal']['state']}  "
          f"hardware_trust={res['verdicts'].get('hardware_trust')}")
    for i in ids:
        if i in c:
            print(f"    {i:6} {c[i]['status']:8} {c[i]['detail'][:150]}")


def part_a(harness) -> None:
    print("=" * 110)
    print("A. MEASURED systemd.mask on the protected line -> real Verifier (SimTPM signs; vTPM => VIRTUAL label)")
    print("=" * 110)
    raw, raw_ima, q = S.raw_log(VM), S.raw_ima(VM), S.quoted_pcrs(VM)
    log0, ima0, pcrs0, _ = remeasure("")
    print(f"method check: re-measuring with nothing appended reproduces the genuine log: {log0 == raw}; "
          f"IMA list: {ima0 == raw_ima}; PCR 8 = quoted PCR 8: {pcrs0[8] == q[8]}; PCR 10 = quoted: {pcrs0[10] == q[10]}")
    assert log0 == raw and ima0 == raw_ima and pcrs0[8] == q[8] and pcrs0[10] == q[10]
    print("\n[control] genuine tgos-dev-protected vector, unmodified")
    show(S.appraise(harness, VM, raw, q, raw_ima, runtime=runtime_txt()))
    for extra in (MASK_H, MASK_H + " " + MASK_S, "systemd.debug_shell=1"):
        log_bytes, ima_bytes, pcrs, body = remeasure(extra)
        rt = runtime_txt()
        rt["proc_cmdline"] = rt["proc_cmdline"] + " " + extra
        print(f"\n[{'attack' if 'mask' in extra else 'comparison: a systemd parameter K-6 does know'}] "
              f"protected line + '{extra}'")
        print(f"    measured kernel_cmdline ends: ...{body[-120:]}")
        print(f"    PCR 8 changed: {pcrs[8] != q[8]}, IMA boot_aggregate recomputed, PCR 10 = IMA replay")
        show(S.appraise(harness, VM, log_bytes, pcrs, ima_bytes, runtime=rt))


# --- B. local `tgos status --json` ---------------------------------------------------------------------------------
FAKE_BOOT_ID = "6c1e0e2a-9a51-4c43-8b07-5d3f2b1a9e77"
HARDENING_OK = {
    "schema": "tgos-protected-hardening/2", "time": 1796341152, "result": "ok",
    "boot_id": FAKE_BOOT_ID, "rawio_holders": [],                                      # round 4 (IMG-1, L4)
    "iommu_type_lock": {"active": True, "pid1_capbnd_before": "000001ffffffffff",
                        "pid1_capbnd_after": "000001fffffdffff", "daemon_reexec": "ok", "pid1_has_cap_sys_rawio": False,
                        "self_test": {"new_process_capbnd": "000001fffffdffff", "new_process_has_cap_sys_rawio": "no",
                                      "iommu_type_write": "refused group=1 error=Permission denied"},
                        "earlier_processes_with_cap_sys_rawio": []},
    "dev.tty.ldisc_autoload": "0", "iommu_groups": 6, "iommu_group_types": ["DMA"], "identity_groups": [],
    "problems": []}
SYSCTL_OK = {"schema": "tgos-protected-sysctl/1", "time": 1796341152, "boot_id": FAKE_BOOT_ID, "result": "ok",
             "errors": [], "applied": [{"sysctl": k, "measured": v, "before": v, "after": v} for k, v in (
                 ("kernel.kexec_load_disabled", "1"), ("kernel.yama.ptrace_scope", "1"), ("kernel.kptr_restrict", "1"),
                 ("kernel.dmesg_restrict", "1"), ("kernel.unprivileged_bpf_disabled", "1"),
                 ("kernel.perf_event_paranoid", "2"))],
             "sysctl_d": {"path": "/run/sysctl.d/99-tgos-protected.conf", "written": True, "error": None,
                          "keys": ["kernel.kexec_load_disabled", "kernel.yama.ptrace_scope", "kernel.kptr_restrict",
                                   "kernel.dmesg_restrict", "kernel.unprivileged_bpf_disabled", "kernel.perf_event_paranoid"]}}


def fake_root(base: Path, lock_active: bool) -> Path:
    kernel, cmdline, lockdown, lsm = (VEC / "runtime.txt").read_text().splitlines()[:4]
    files = {
        "proc/cmdline": cmdline + "\n", "proc/sys/kernel/osrelease": kernel + "\n",
        "etc/os-release": 'NAME="Bazzite"\nID=bazzite\nID_LIKE="fedora"\nVERSION_ID="45"\n',
        "sys/kernel/security/lockdown": lockdown + "\n", "sys/kernel/security/lsm": lsm,
        "sys/module/module/parameters/sig_enforce": "Y\n", "proc/sys/kernel/kexec_load_disabled": "1\n",
        "proc/sys/kernel/tainted": "0\n", "sys/fs/selinux/enforce": "1",
        "proc/sys/kernel/yama/ptrace_scope": "1\n", "proc/sys/kernel/unprivileged_bpf_disabled": "1\n",
        "proc/sys/kernel/kptr_restrict": "1\n", "proc/sys/kernel/perf_event_paranoid": "2\n",
        "proc/sys/kernel/randomize_va_space": "2\n", "sys/firmware/acpi/tables/DMAR": "",
        "sys/class/tpm/tpm0/tpm_version_major": "2\n", "sys/kernel/security/tpm0/binary_bios_measurements": "",
        "proc/cpuinfo": "vendor_id\t: GenuineIntel\nflags\t\t: fpu smep smap umip hypervisor\n",
        "sys/class/dmi/id/chassis_type": "1\n",
        # what tgos-protected-hardening leaves behind (or not):
        "proc/1/status": "Name:\tsystemd\nCapBnd:\t" + ("000001fffffdffff" if lock_active else "000001ffffffffff") + "\n",
        # round 4: facts PM-2 reads (the sysctl unit ran in both cases; only the hardening unit is masked)
        "proc/sys/kernel/random/boot_id": FAKE_BOOT_ID + "\n",
        "proc/sys/kernel/usermodehelper/bset": ("4294836223\t511" if lock_active else "4294967295\t511") + "\n",
        "proc/sys/kernel/dmesg_restrict": "1\n", "proc/sys/dev/tty/ldisc_autoload": ("0" if lock_active else "1") + "\n",
        "run/tgos/protected-sysctl.json": json.dumps(SYSCTL_OK, indent=2),
        # PID 1 as the live CAP_SYS_RAWIO scan sees it (stat flags without PF_KTHREAD; ns/user added below)
        "proc/1/stat": "1 (systemd) S 0 1 1 0 -1 4194560 0 0 0 0 0 0 0 0 20 0 1 0 5 0 0 18446744073709551615\n",
    }
    if lock_active:
        files["run/tgos/protected-hardening.json"] = json.dumps(HARDENING_OK, indent=2)
        files["run/systemd/system.conf.d/50-tgos-protected-mode.conf"] = "[Manager]\nCapabilityBoundingSet=~CAP_SYS_RAWIO\n"
    for n in range(6):
        files[f"sys/kernel/iommu_groups/{n}/type"] = "DMA\n"
    root = base / ("lock-active" if lock_active else "unit-masked")
    for rel, content in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
    (root / "proc/1/ns").mkdir(parents=True, exist_ok=True)
    os.symlink("user:[4026531837]", root / "proc/1/ns/user")
    if not lock_active:
        (root / "etc/systemd/system").mkdir(parents=True, exist_ok=True)
        os.symlink("/dev/null", root / "etc/systemd/system/tgos-protected-hardening.service")
    return root


def tgos_status_json(root: Path) -> tuple[int, str]:
    """tgos.cli.cmd_status, unmodified; only the collectors' sources are redirected (fake root, vector logs/PCRs)."""
    orig_rt, orig_local = collectors.collect_runtime, collectors.collect_local_measured_boot

    def rt_from_fake_root():
        rt = orig_rt(root=str(root))
        rt.virtualization = "kvm"                 # what systemd-detect-virt says on the vTPM VM (root="/" only)
        rt.secure_boot_efivar, rt.setup_mode_efivar = 1, 0
        return rt

    collectors.collect_runtime = rt_from_fake_root
    collectors.collect_local_measured_boot = lambda: orig_local(str(VEC / "eventlog.bin"), str(VEC / "ima.bin"))
    old = (collectors.read_pcrs_sysfs, collectors.MOK_DIR)
    collectors.read_pcrs_sysfs = lambda bank="sha256", pcrs=range(24): {p: v for p, v in S.quoted_pcrs(VM).items()}
    collectors.MOK_DIR = str(VEC / "mok")
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            code = cli.cmd_status(argparse.Namespace(json=True))
    finally:
        collectors.collect_runtime, collectors.collect_local_measured_boot = orig_rt, orig_local
        collectors.read_pcrs_sysfs, collectors.MOK_DIR = old
    return code, out.getvalue()


def part_b() -> None:
    print("\n" + "=" * 110)
    print("B. UNMEASURED `systemctl mask tgos-protected-hardening.service` -> unmodified `tgos status --json` (local)")
    print("=" * 110)
    with tempfile.TemporaryDirectory() as d:
        outs = {}
        for active in (True, False):
            root = fake_root(Path(d), active)
            code, text = tgos_status_json(root)
            doc = json.loads(text)
            v = doc["verdict"]
            label = "lock ACTIVE (hardening ran)" if active else "unit MASKED (no lock, PID 1 keeps CAP_SYS_RAWIO)"
            print(f"\n[{label}] fake root {root.name}: "
                  f"run/tgos/protected-hardening.json present={(root / 'run/tgos/protected-hardening.json').exists()}, "
                  f"PID 1 {(root / 'proc/1/status').read_text().split(chr(10))[1]}")
            print(f"    exit code {code}, verdict {v['state']}, failing {v['failing']}, unverified {v['unverified']}")
            for c in doc["checks"]:
                if c["id"] in ("IO-1", "K-3", "K-6", "K-9", "PM-1", "PM-2", "TPM-1"):
                    print(f"    {c['id']:6} {c['status']:8} {c['detail'][:300]}")
            outs[active] = text
        same = outs[True] == outs[False]
        print(f"\n`tgos status --json` output byte-identical for lock active vs. unit masked: {same} "
              f"(sha256 {hashlib.sha256(outs[True].encode()).hexdigest()[:16]} / "
              f"{hashlib.sha256(outs[False].encode()).hexdigest()[:16]})")
        readers = [str(p) for p in Path("src").rglob("*.py")
                   if "protected-hardening" in p.read_text() or "CapBnd" in p.read_text()]
        print(f"src/ files that read protected-hardening.json or CapBnd at all: {readers}")


def main() -> None:
    work = Path(tempfile.mkdtemp(prefix="r1-"))
    tpm = S.SimTPM(work)
    trust = ekcert.TrustStore()
    trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
    harness = (tpm, Verifier(trust, S.WK, work / "state"))
    part_a(harness)
    part_b()


if __name__ == "__main__":
    sys.exit(main())
