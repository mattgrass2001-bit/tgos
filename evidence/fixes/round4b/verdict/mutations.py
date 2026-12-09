#!/usr/bin/env python3
"""Round 4b verdict: mutation check in a PRIVATE COPY of the tree (never the shared repo).

  P-*   the round-4 prover's survivors V16, V23, V24, V29 (evidence/fixes/round4/prover/mutations.py, same edits): killed now
  M-*   one mutation per round-4b fix, restoring the old behaviour: each fix must be held by at least one test
Each mutation edits one file, runs the targeted tests, and restores the file byte for byte (sha256 checked).

usage (tgos-lab): python3 -B mutations.py /srv/tgos-lab/r4b-verdict/tree [ID ...]
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import time
from pathlib import Path

T4, T4B, CS = "tests/test_verdict_r4.py", "tests/test_verdict_r4b.py", "tests/test_cmdline_semantics.py"
CK, CL, CO = "src/tgos/policy/checks.py", "src/tgos/policy/cmdline.py", "src/tgos/status/collectors.py"
# (id, finding, what the mutation restores, file, old, new, tests)
MUTATIONS = [
    ("P-V16", "P-MUT", "K-9 does not require dmesg_restrict", CK,
     '"dmesg_restrict": (_num(rt.dmesg_restrict), 1)}', '"dmesg_restrict": (_num(rt.dmesg_restrict), 0)}', [T4, T4B]),
    ("P-V23", "P-MUT", "MB-2/K-1 ignore measured.boot_problem_remediation()", CK,
     'fn = getattr(measured, "boot_problem_remediation", None)', "fn = None", [T4, T4B]),
    ("P-V24", "P-MUT", "K-6 without a measured command line passes instead of UNKNOWN", CK,
     'add(Check("K-6", "No integrity-weakening or boot-control kernel parameters", UNKNOWN, "measured",',
     'add(Check("K-6", "No integrity-weakening or boot-control kernel parameters", PASS, "measured",', [T4, T4B]),
    ("P-V29", "P-MUT", "hardening file need not report the lock active", CK,
     'if not (isinstance(lock, dict) and lock.get("active") is True):', "if False:", [T4, T4B]),
    ("M-R02a", "DV-R02", "initcall_blacklist findings count in K-6 on protected lines only", CK,
     'if cmd.protected or f in always or "initcall_blacklist" in f]', "if cmd.protected or f in "
     '(set(lists["disables"]) | set(lists["weakens"]))]', [T4B]),
    ("M-R02b", "DV-R02", "only initcalls known as security-relevant count in K-6 off protected lines", CK,
     'if cmd.protected or f in always or "initcall_blacklist" in f]', "if cmd.protected or f in always]", [T4B]),
    ("M-R02c", "DV-R02", "K-4 ignores the blacklisted registration of kexec_load_disabled", CK,
     "and not cmd_malformed and not blocked", "and not cmd_malformed", [T4B]),
    ("M-R02d", "DV-R02", "IO-1 ignores words that keep the IOMMU from starting", CK,
     "measured_r += kcmd.iommu_prevented(cmd)", "measured_r += []", [T4B]),
    ("M-R04a", "DV-R04", "PID 1 option words not judged", CL, "        elif word in options:", "        elif False:", [T4B]),
    ("M-R04b", "DV-R04", "only '--' words, not '-x', are option words", CL,
     'if raw.startswith("-") and "." not in raw]', 'if raw.startswith("--") and "." not in raw]', [T4B]),
    ("M-R04c", "DV-R04", "init environment words ($container ...) not judged", CL,
     "elif v is not None and k in INIT_ENVIRONMENT:", "elif False:", [T4B]),
    ("M-R04b1", "DV-R04b", "mitigations= compared by exact value again", CL,
     'if low.startswith("off"):\n                whys', 'if low == "off":\n                whys', [T4B]),
    ("M-R04b2", "DV-R04b", "attack-vector opt-outs ignored", CL,
     "if e in ATTACK_VECTORS]", "if False]", [T4B]),
    ("M-R04b3", "DV-R04b", "per-mitigation =off switches ignored", CL,
     '"off" in low.split(",") if k in _LIST_VALUED else low == "off"):', "False):", [T4B]),
    ("M-R04b4", "DV-R04b", "nopti / nospectre_* / nospec_store_bypass_disable ignored", CL,
     "elif k in CPU_MITIGATION_FLAGS:", "elif False:", [T4B]),
    ("M-R04b5", "DV-R04b", "values the kernel itself reports as (partly) vulnerable ignored", CL,
     "elif (k, low) in CPU_MITIGATION_PARTIAL:", "elif False:", [T4B]),
    ("M-R04b6", "DV-R04b", "noefi ignored", CL, 'if "noruntime" in els or k == "noefi":', 'if "noruntime" in els:', [T4B]),
    ("M-R04b7", "DV-R04b", "norandmaps / randomize_va_space ignored in K-6", CL,
     "cpu_mitigation_findings(cmd) + user_aslr_findings(cmd)", "cpu_mitigation_findings(cmd)", [T4B]),
    ("M-R04b8", "DV-R04b", "K-6 judges only the last value of a parameter", CL,
     "        for word in dict.fromkeys(hits):\n", "        hits = [w for w in hits if w == [x for k, _, x in words if k == key][-1:][0]]"
     " if key not in _PREFIX_SETUP else hits\n        for word in dict.fromkeys(hits):\n", [T4B]),
    ("M-R04b9", "DV-R04b", "efi=no_disable_early_pci_dma,disable_early_pci_dma read by list order", CL,
     'if "no_disable_early_pci_dma" in els:', 'if els and els[-1] == "no_disable_early_pci_dma":', [T4B]),
    ("M-R04b10", "DV-R04b", "interrupt remapping switches ignored", CL,
     'elif k == "nointremap" or (k == "intremap" and v):', "elif False:", [T4B]),
    ("M-R04b11", "DV-R04b", "K-8 passes with measured user-space ASLR switches", CK,
     "FAIL if kaslr_off or user_aslr or aslr_bad else PASS", "FAIL if kaslr_off or aslr_bad else PASS", [T4B]),
    ("M-R05a", "DV-R05", "unhashable holder pid reaches the set", CK,
     "    if not usable(pid) or not (start is None or usable(start)):\n        return None\n", "", [T4B]),
    ("M-R05b", "DV-R05", "a malformed recorded holder is ignored", CK,
     "if any(_holder_key(h) is None for h in listed):", "if False:", [T4B]),
    ("M-R05c", "DV-R05", "an unreadable taint mask counts as clear", CK,
     "(taint is None or bool(taint & (1 << 13)))", "(taint is not None and bool(taint & (1 << 13)))", [T4B]),
    ("M-R05d", "DV-R05", "a unit record without mask_files passes", CK,
     'if not isinstance(st.get("mask_files"), list):      #', "if False:      #", [T4B]),
    ("M-R05e", "DV-R05", "a deeply nested result file aborts the collector", CO,
     "except (ValueError, RecursionError) as exc:", "except ValueError as exc:", [T4B]),
    ("M-R08a", "DV-R08", "iGPU exemption also on force_isolation lines of Linux 7.3", CK,
     "return not force_isolation or (m is not None and", "return True or (m is not None and", [T4B, CS]),
    ("M-R08b", "DV-R08", "no iGPU exemption on force_isolation lines of Linux 7.4+ (honest AMD APUs fail)", CK,
     ">= (7, 4))", ">= (9999, 0))", [T4B, CS]),
    ("M-MM", "P-MM", "the second PCR 4 application is called GRUB", CK,
     '    s = getattr(bp, "summary", None)\n', '    s = (f"shim (PCR 4 #{bp.shim_app.index}) -> {bp.grub.label} '
     '(#{(bp.mokmanager or bp.grub_app).index}) -> kernel (#{bp.kernel.index})")\n', [T4B]),
    ("M-FF6", "FF3-6", "MB-2 frames every unaccepted boot path as post-boot extension", CK,
     "\"the boot path is not the one TGOS accepts for PCR 8's GRUB kernel load (shim -> [a listed \"",
     '"PCR 8 holds a GRUB kernel load that the boot path does not back (extended after (shim -> [a listed "', [T4B]),
    ("M-FF8", "FF3-8", "SB-2 does not mention SPDM device authorities", CK,
     "device_warn = _device_authority_warning(mb, wk)", "device_warn = None", [T4B]),
    ("M-R01", "DV-R01", "PM-2 claims every measured value is in force", CK,
     '"are unchanged since boot (as measured; see K-9 for TGOS\'s baseline).")', '"are in force.")', [T4B]),
]


def run_tests(tree: Path, targets: list[str]) -> tuple[str, list[str]]:
    env = dict(os.environ, PYTHONPATH="src", PYTHONDONTWRITEBYTECODE="1")
    p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rfE", "--tb=no", *targets],
                       cwd=tree, env=env, capture_output=True, text=True, timeout=900)
    lines = p.stdout.strip().splitlines()
    failed = [ln.split(" ", 1)[1].split(" - ")[0] for ln in lines if ln.startswith(("FAILED ", "ERROR "))]
    return (lines[-1] if lines else p.stderr.strip()[-200:]), failed


def main() -> int:
    tree = Path(sys.argv[1]).resolve()
    if tree == Path("/srv/tgos-lab/repo").resolve():
        sys.exit("refusing to mutate the shared repo")
    only = set(sys.argv[2:])
    print(f"# {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} mutation check on the private copy {tree}")
    print("# unmutated: " + " | ".join(run_tests(tree, [t])[0] for t in (T4, T4B, CS)))
    bad = 0
    for mid, finding, what, rel, old, new, targets in MUTATIONS:
        if only and mid not in only:
            continue
        f = tree / rel
        orig = f.read_bytes()
        n = orig.decode().count(old)
        if n != 1:
            print(f"{mid:9} {finding:8} ANCHOR NOT UNIQUE ({n}x) in {rel}: {what}")
            bad += 1
            continue
        f.write_bytes(orig.decode().replace(old, new).encode())
        try:
            summary, failed = run_tests(tree, targets)
        finally:
            f.write_bytes(orig)
            assert hashlib.sha256(f.read_bytes()).digest() == hashlib.sha256(orig).digest()
        bad += not failed
        print(f"{mid:9} {finding:8} {'KILLED  ' if failed else 'SURVIVED'} {what} :: {summary}")
        for t in failed[:2]:
            print(f"            {t}")
    print(f"# survivors/anchor problems: {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
