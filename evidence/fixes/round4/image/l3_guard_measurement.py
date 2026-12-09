#!/usr/bin/env python3
"""L3 (round 4): does the new custom.cfg layout - every General menuentry wrapped in `if [ -f <its kernel> ]; then ...
fi` - change anything for a genuine TGOS boot as the policy and the verifier see it?

What GRUB 2.12-83.fc45 does with the guard (grub_src_excerpts.txt): `[ -f FILE ]` lists FILE's directory through the
file system driver (commands/test.c get_fileinfo -> fs_dir), it never opens FILE, so no PCR 9 file measurement; the
command itself is measured into PCR 8 like every executed command, as "grub_cmd: [ -f (hdX,gptY)/... ]"
(script/execute.c -> grub_verify_string -> commands/tpm.c). The menuentry definition inside the `if` is executed (and
measured) exactly as before when the test is true, and not at all when it is false.

Method (as r1_mask_lock_unseen.py, round 3): the genuine 0.1.1 logs (tests/vectors/tgos-dev-protected and
tgos-dev-general) are re-measured with one "grub_cmd: [ -f <kernel> ]" event inserted before each General menuentry
event (case GUARDED), and with the second entry's kernel missing, i.e. its menuentry event replaced by the test alone
(case PRUNED). PCR 8 is replayed, the IMA boot_aggregate and PCR 10 recomputed, and the REAL Verifier appraises the
result (only the TPM signing is simulated: tests/test_ima_seal.SimTPM; the vTPM-derived trust label stays VIRTUAL).
The local measured-boot analysis (tgos.policy.measured) is compared as well. Control: re-measuring with nothing
inserted reproduces the genuine log and IMA list byte for byte.

Run in tgos-lab:  PYTHONPATH=<tree>/src:<tree>/tests python3 -B l3_guard_measurement.py  (<tree> = the repo, or the
isolated pre-round-4 tree + image changes, /srv/tgos-lab/fix4-image/r2/isolated)
"""
from __future__ import annotations

import re
import sys
import tempfile
from pathlib import Path

import test_ima_seal as S                     # tests/ (PYTHONPATH=src:tests)
from tgos.eventlog import ima, tcg
from tgos.evidence import REQUIRED_BOUND_PCRS
from tgos.policy import measured
from tgos.tpm import ekcert
from tgos.verifier.service import Verifier


def runtime_txt(vm: str) -> dict:
    kernel, cmdline, lockdown, lsm = (S.VEC / vm / "runtime.txt").read_text().splitlines()[:4]
    return {"kernel_release": kernel, "proc_cmdline": cmdline,
            "lockdown": lockdown.split("[", 1)[1].split("]", 1)[0], "lsm": lsm.split(","), "virtualization": "kvm"}


def guard_event(root: str, menuentry_text: str) -> bytes:
    linux = re.search(r"^\tlinux \(\$root\)(\S+)", menuentry_text, re.M).group(1)
    body = f"[ -f ({root}){linux} ]".encode()
    return S.tcg_event(8, tcg.EV_IPL, b"grub_cmd: " + body + b"\x00", body)


def remeasure(vm: str, case: str) -> tuple[bytes, bytes, dict[int, bytes], list[str]]:
    raw = S.raw_log(vm)
    log = tcg.parse(raw)
    root = next(e.data.rstrip(b"\x00").decode().split("=", 1)[1] for e in log.by_pcr(8)
                if e.data.startswith(b"grub_cmd: set root="))
    entries = [e for e in log.by_pcr(8) if e.data.startswith(b"grub_cmd: menuentry ") and b"--id tgos-general-" in e.data]
    inserts, replace, what = {}, {}, []
    if case in ("GUARDED", "PRUNED"):
        for n, e in enumerate(entries):
            ev = guard_event(root, e.data.decode())
            inserts[e.index] = ev
            what.append(f"inserted before #{e.index}: grub_cmd: {ev[ev.index(b'[ -f'):].rstrip(bytes(1)).decode()[:110]}...")
            if case == "PRUNED" and n == len(entries) - 1:
                replace[e.index] = None
                what.append(f"dropped #{e.index} (its kernel is gone, so the menuentry is never executed)")
    log_bytes = S.rewrite(raw, replace=replace, insert_before=inserts)
    ima_bytes = S.ima_with_boot_aggregate(S.raw_ima(vm), S.aggregate(log_bytes))
    pcrs = S.quoted_pcrs(vm)
    pcrs.update({p: v for p, v in tcg.parse(log_bytes).replay("sha256").items() if p in REQUIRED_BOUND_PCRS})
    pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
    return log_bytes, ima_bytes, pcrs, what


def norm(text: str) -> str:
    return re.sub(r"#\d+", "#N", text)          # event numbers shift by the inserted events


def summary(res: dict) -> dict:
    return {c["id"]: (c["status"], norm(c["detail"])) for c in res["checks"]}


def local(log_bytes: bytes) -> dict:
    mb = measured.interpret(tcg.parse(log_bytes))
    return {"kernel_cmdline": mb.kernel_cmdline.raw if mb.kernel_cmdline else None, "kernel_loads": mb.kernel_loads,
            "kernel_cmdline_events": mb.kernel_cmdline_events, "anomalies": [norm(a) for a in mb.anomalies],
            "bootloader": mb.bootloader, "kernel_image": mb.kernel_image, "initrd_images": mb.initrd_images}


def main() -> int:
    work = Path(tempfile.mkdtemp(prefix="l3-guard-"))
    tpm = S.SimTPM(work)
    trust = ekcert.TrustStore()
    trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
    harness = (tpm, Verifier(trust, S.WK, work / "state"))
    bad = 0
    for vm in ("tgos-dev-protected", "tgos-dev-general"):
        print("=" * 110)
        print(f"{vm}")
        print("=" * 110)
        log0, ima0, pcrs0, _ = remeasure(vm, "NONE")
        q = S.quoted_pcrs(vm)
        ok = log0 == S.raw_log(vm) and ima0 == S.raw_ima(vm) and pcrs0[8] == q[8] and pcrs0[10] == q[10]
        print(f"method check (nothing inserted reproduces the genuine log, IMA list, quoted PCR 8 and PCR 10): {ok}")
        bad += not ok
        base = S.appraise(harness, vm, log0, pcrs0, ima0, runtime=runtime_txt(vm))
        base_local = local(log0)
        v = base["verdicts"]["eac_linux_v2_platform_requirements"]
        print(f"[genuine] verdict {v['state']}  failing={v['failing']}  seal={base['boot']['boot_seal']['state']}  "
              f"trust={base['verdicts'].get('hardware_trust')}  mode={base['boot'].get('mode')}")
        for case in ("GUARDED", "PRUNED"):
            log_bytes, ima_bytes, pcrs, what = remeasure(vm, case)
            res = S.appraise(harness, vm, log_bytes, pcrs, ima_bytes, runtime=runtime_txt(vm))
            v2 = res["verdicts"]["eac_linux_v2_platform_requirements"]
            print(f"\n[{case}]")
            for w in what:
                print(f"    {w}")
            pcr9 = [e for e in tcg.parse(log_bytes).by_pcr(9)]
            print(f"    PCR 8 changed: {pcrs[8] != q[8]}; PCR 9 events: {len(pcr9)} (genuine: "
                  f"{len(tcg.parse(S.raw_log(vm)).by_pcr(9))}); seal={res['boot']['boot_seal']['state']}")
            print(f"    verdict {v2['state']}  failing={v2['failing']}  trust={res['verdicts'].get('hardware_trust')}  "
                  f"mode={res['boot'].get('mode')}")
            same_checks = summary(res) == summary(base)
            same_verdict = (v2["state"], v2["failing"]) == (v["state"], v["failing"])
            same_cmdline = res["boot"].get("measured_kernel_cmdline") == base["boot"].get("measured_kernel_cmdline")
            same_local = local(log_bytes) == base_local
            print(f"    same verdict: {same_verdict}; every check same status and detail (event numbers aside): "
                  f"{same_checks}; same measured kernel command line: {same_cmdline}; same local measured-boot "
                  f"analysis (kernel load, command line, initrd, anomalies): {same_local}")
            if not same_checks:
                a, b = summary(base), summary(res)
                for k in sorted(set(a) | set(b)):
                    if a.get(k) != b.get(k):
                        print(f"      {k}: genuine {a.get(k)} -> {case} {b.get(k)}")
            bad += not (same_verdict and same_checks and same_cmdline and same_local)
    print(f"\n{'ALL SAME' if not bad else f'{bad} DIFFERENCE(S)'}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
