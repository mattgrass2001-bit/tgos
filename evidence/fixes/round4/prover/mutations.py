#!/usr/bin/env python3
"""Prover (round 4): mutation check of the round-4 regression tests.

Each mutation restores ONE pre-fix behaviour in a PRIVATE COPY of the tree (never the shared repo), runs the round-4
tests that should catch it, records whether they fail, and restores the file byte for byte (sha256 checked).

usage (tgos-lab): python3 mutations.py /srv/tgos-lab/prover4/tree [ID ...]
"""
from __future__ import annotations

import hashlib
import subprocess
import sys
import time
from pathlib import Path

V = "tests/test_verdict_r4.py"
B = "tests/test_bootpath_r4.py"
P = "tests/test_round4_protocol.py"
I = "tests/test_image_runtime.py"
BE = "tests/test_bootentries.py"
DM = "tests/test_dashboard_model.py"
CS = "tests/test_cmdline_semantics.py"
PH = "tests/test_protocol_hardening.py"
MO = "tests/test_mode.py"

CK = "src/tgos/policy/checks.py"
CL = "src/tgos/policy/cmdline.py"
CO = "src/tgos/status/collectors.py"
ME = "src/tgos/policy/measured.py"
SV = "src/tgos/verifier/service.py"
EK = "src/tgos/tpm/ekcert.py"
SO = "src/tgos/dashboard/sources.py"
MD = "src/tgos/dashboard/model.py"
BT = "src/tgos/bootentries.py"
SYS = "image/files/usr/libexec/tgos/tgos-protected-sysctl"
HRD = "image/files/usr/libexec/tgos/tgos-protected-hardening"
SYSU = "image/files/usr/lib/systemd/system/tgos-protected-sysctl.service"

# (id, finding, what the mutation restores, file, old, new, tests)
MUTATIONS = [
    ("V1", "F1", "K-6 not counted in the verdict", CK,
     'VERDICT_CHECKS = EPIC_EAC_V2_CHECKS + ("K-6", "PM-2")', 'VERDICT_CHECKS = EPIC_EAC_V2_CHECKS + ("PM-2",)', [V]),
    ("V2", "IMG-1/D-008", "PM-2 not counted in the verdict", CK,
     'VERDICT_CHECKS = EPIC_EAC_V2_CHECKS + ("K-6", "PM-2")', 'VERDICT_CHECKS = EPIC_EAC_V2_CHECKS + ("K-6",)', [V]),
    ("V3", "D-008", "remote 'not reported' gives UNKNOWN instead of n/a (attester silence would fail)", CK,
     'return Check("PM-2", title, NA, basis, "Protected Gaming Mode runtime enforcement not reported; cannot be "',
     'return Check("PM-2", title, UNKNOWN, basis, "Protected Gaming Mode runtime enforcement not reported; cannot be "',
     [V, P]),
    ("V4", "D-008", "local facts not collected count as PASS (fail open)", CK,
     "status = UNKNOWN if remote else FAIL", "status = UNKNOWN if remote else PASS", [V]),
    ("V5", "D-008", "local: no PM-2 facts at all passes", CK,
     'return Check("PM-2", title, FAIL, basis, "The runtime enforcement facts were not collected',
     'return Check("PM-2", title, PASS, basis, "The runtime enforcement facts were not collected', [V]),
    ("V6", "IMG-1", "unit-control words not judged on protected lines", CL,
     "out.gating += unit_control_params(cmd)", "out.gating += []", [V]),
    ("V7", "IMG-1", "SysV runlevel words (emergency, rescue, single, 1, -s, -b) not judged", CL,
     'RUNLEVEL_WORDS = ("emergency", "rescue", "single", "s", "S", "1", "_s", "_b", "rd.emergency", "rd.rescue")',
     "RUNLEVEL_WORDS = ()", [V]),
    ("V8", "IMG-1", "SYSTEMD_*/LD_* init-environment words not judged", CL,
     'elif k.startswith("SYSTEMD_"):', 'elif False:', [V]),
    ("V9", "F1", "kgdb*/kdb.* wildcard removed (only kgdboc/kgdbwait)", CL,
     'return k.startswith(("kgdb", "kdb.")) or k == "ekgdboc"', "return False", [V]),
    ("V10", "F1", "rd.shell=false read as 'off' (dracut getargbool reads only 0/no/off as false)", CL,
     'DRACUT_FALSE = ("0", "no", "off")', 'DRACUT_FALSE = ("0", "no", "off", "false")', [V]),
    ("V11", "IMG-3", "sysctl_path returns the absolute path again ('sysctl..run.x' -> '/run/x')", CL,
     '    parts = name[7:].replace(".", "/").split("/")\n',
     '    return name[7:].replace(".", "/")\n    parts = name[7:].replace(".", "/").split("/")\n', [V, I]),
    ("V12", "IMG-3", "non-canonical sysctl words not a clean-line problem", CL,
     "out += [p for p in (sysctl_word_problem(k) for k, _ in cmd.params) if p]", "out += []", [V]),
    ("V13", "FF3-7", "amd_iommu=on not accepted on protected lines", CL,
     'IOMMU_NOOPS = (("amd_iommu", "on"),)', "IOMMU_NOOPS = ()", [V, CS]),
    ("V14", "IMG-2", "measured sysctl drift ignored", CK, "if not haves or bad:", "if False:", [V]),
    ("V15", "IMG-1", "result file boot_id not compared with this boot", CK,
     "elif boot_id and fb != boot_id:", "elif False:", [V]),
    ("V16", "IMG-2", "K-9 does not require dmesg_restrict", CK,
     '"dmesg_restrict": (_num(rt.dmesg_restrict), 1)}', '"dmesg_restrict": (_num(rt.dmesg_restrict), 0)}', [V]),
    ("V17", "L4", "holders in child user namespaces counted", CO,
     'if ns == init_ns or ns == "unreadable":', "if True:", [V]),
    ("V18", "L4", "kernel threads counted as holders", CO, "if _is_kernel_thread(stat):", "if False:", [V]),
    ("V19", "IMG-1", "mask links not detected", CO, "if p.is_symlink():", "if False:", [V]),
    ("V20", "FF3-2", "TPM-1 says 'Enable the TPM' for a trust-store gap", CK,
     "tpm_works = bool(ctx.ak_bound and ctx.quote_ok and not ctx.ek_ok)", "tpm_works = False", [V]),
    ("V21", "FF3-5", "IO-1 firmware DMA event gets the generic IOMMU remediation", CK,
     'io_remedies.append(REMEDIATION["fw_dma"])', 'io_remedies.append(REMEDIATION["iommu"])', [V]),
    ("V22", "FF3-9", "REMEDIATION['measured'] recommends systemd-boot again", CK,
     '"measured": "Boot through the distribution\'s Microsoft-signed shim and an allowlisted GRUB build, with TPM "',
     '"measured": "Boot through shim + GRUB or systemd-boot with TPM measurements enabled; "',
     [V, B]),
    ("V23", "FF3-9", "MB-2/K-1 ignore measured.boot_problem_remediation()", CK,
     'fn = getattr(measured, "boot_problem_remediation", None)', "fn = None", [V, B]),
    ("B1", "FF3-1", "no union of the deployments' GRUB allowlists", ME,
     "extras = local_grub_allowlist_sources() if is_default else []", "extras = []", [B]),
    ("B2", "FF3-1", "union takes drop-in/deployment entries without the verify-grub checks", ME,
     "extra = cls.load(p, vendor_cas=vendor_cas, source_label=_local_source_label(p))",
     "extra = cls.load(p, vendor_cas=None, source_label=_local_source_label(p))", [B]),
    ("B3", "FF3-3", "no harmless initcalls", ME,
     'HARMLESS_INITCALLS = frozenset({"acpi_cpufreq_init",', 'HARMLESS_INITCALLS = frozenset() and frozenset({"acpi_cpufreq_init",',
     [B]),
    ("B4", "FF3-3", "an ima_hash= value the kernel rejects counts as a weakening again", ME,
     "def _ima_hash_accepted(value: str) -> bool:\n", "def _ima_hash_accepted(value: str) -> bool:\n    return True\n", [B]),
    ("B5", "FF3-4", "MokManager not accepted between shim and GRUB", ME,
     "if len(rest) > 1 and rest[1].sha256 in mokmanagers:", "if False:", [B]),
    ("B6", "FF3-6", "markers before shim become post-boot anomalies again", ME,
     "if shim is not None and idx < shim.index:\n            preshim.append(",
     "if False:\n            preshim.append(", [B]),
    ("B7", "FF3-8", "SPDM device policy/authority events not allowed in PCR 7", ME,
     "_SPDM_TYPES = (tcg.EV_EFI_SPDM_DEVICE_POLICY, tcg.EV_EFI_SPDM_DEVICE_AUTHORITY)", "_SPDM_TYPES = ()", [B]),
    ("B8", "FF3-1/3/4/6/9", "boot_problem_remediation() answers nothing", ME,
     "def boot_problem_remediation(problem: str) -> str | None:\n",
     "def boot_problem_remediation(problem: str) -> str | None:\n    return None\n", [B, V]),
    ("P1", "PROTO-1", "no JSON pre-scan before json.loads", SV,
     "problem = json_body_problem(raw, limits)", "problem = None", [P, PH]),
    ("P2", "PROTO-1", "session requests get the 32 MiB evidence limit", SV,
     'SESSION_LIMITS = JsonLimits("session request", MAX_SESSION_BODY,', 'SESSION_LIMITS = JsonLimits("session request", MAX_BODY,',
     [P, PH]),
    ("P3", "PROTO-2", "a result without expires_at is 'valid forever'", SV,
     "    if expires is None:\n", '    if expires is None:\n        return "valid", "no expires_at"\n    if expires is None:\n',
     [P, PH, DM]),
    ("P4", "PROTO-2", "no cap on the signed lifetime", SV,
     "if not 0 < expires - issued <= RESULT_MAX_LIFETIME:", "if not 0 < expires - issued:", [P, PH, DM]),
    ("P5", "PROTO-3", "status snapshot not checked for root ownership", SO,
     "inp.status, err, refusal = read_root_json(STATUS_SNAPSHOT)",
     "(inp.status, err), refusal = read_json(STATUS_SNAPSHOT), ''", [P, DM]),
    ("P6", "PROTO-3", "status location taken from $TGOS_RUN_DIR again", SO,
     'RUN_DIR = Path("/run/tgos")', 'RUN_DIR = Path(os.environ.get("TGOS_RUN_DIR", "/run/tgos"))', [P, DM]),
    ("P7", "FF3-2", "pinned non-strict intermediate used without verifying its signature", EK,
     "if a.subject_der == li.issuer_der and li.signed_by(a.public_key)), None)",
     "if a.subject_der == li.issuer_der), None)", [P, "tests/test_ekcert_intel_odca.py"]),
    ("P8", "L1", "any VIRT-1 row means a virtual platform", MD,
     'if virt is not None and virt.status in ("warn", "fail"):', "if virt is not None:", [P, DM]),
    ("I1", "L3", "General entries for every deployment, TGOS or not", BT,
     "return (root / KARGS_DIR_REL / KARGS_FILE_NAME).is_file()", "return True", [BE, MO]),
    ("I2", "L3", "no '[ -f <kernel> ]' guard around General menuentries", BT,
     'lines.append(f"if [ -f ($root){g.linux} ]; then")', 'lines.append("if true; then")', [BE]),
    ("I3", "IMG-3", "tgos-protected-sysctl writes targets outside /proc/sys", SYS,
     "if resolved == root or not resolved.is_relative_to(root):", "if False:", [I]),
    ("I4", "IMG-2", "no /run/sysctl.d drop-in", SYS,
     'doc["sysctl_d"] = write_dropin(dropin_entries(items), dropin)',
     'doc["sysctl_d"] = {"path": str(dropin), "written": True, "keys": [], "error": None}', [I]),
    ("I5", "IMG-2", "no PartOf=systemd-sysctl.service", SYSU, "PartOf=systemd-sysctl.service\n", "\n", [I]),
    ("I6", "IMG-1", "hardening result file without boot_id", HRD,
     '"boot_id": boot_id.strip() or None,', '"boot_id": None,', [I]),
    # --- second pass: further fail-closed properties of D-008 --------------------------------------------------------
    ("V24", "D-008", "K-6 without a measured command line passes instead of UNKNOWN", CK,
     'add(Check("K-6", "No integrity-weakening or boot-control kernel parameters", UNKNOWN, "measured",',
     'add(Check("K-6", "No integrity-weakening or boot-control kernel parameters", PASS, "measured",', [V]),
    ("V25", "D-008", "remote incomplete PM-2 report passes", CK,
     "    status = UNKNOWN if remote else FAIL", "    status = PASS if remote else FAIL", [V, P]),
    ("V26", "IMG-1", "a failed enforcement unit is not a PM-2 failure", CK,
     'if st.get("active_state") == "failed" or st.get("result") not in (None, "", "success"):', "if False:", [V]),
    ("V27", "IMG-1", "usermodehelper/bset with CAP_SYS_RAWIO ignored", CK, "    elif umh:", "    elif False:", [V]),
    ("V28", "IMG-1", "PID 1 CapBnd with CAP_SYS_RAWIO ignored", CK, "    elif pid1:", "    elif False:", [V]),
    ("V29", "IMG-1", "hardening file need not report the lock active", CK,
     'if not (isinstance(lock, dict) and lock.get("active") is True):', "if False:", [V]),
    ("V30", "F1", "a bare systemd.debug_shell (no value) is read as off", CL,
     "    return v is not None and v.lower() not in SYSTEMD_FALSE",
     "    return bool(v) and v.lower() not in SYSTEMD_FALSE", [V]),
    ("B9", "FF3-1", "the union also applies off a booted ostree system (e.g. a verifier host)", ME,
     "        if not OSTREE_BOOTED.exists():\n", "        if False:\n", [B]),
    ("P9", "L2", "no label for the attester-reported basis", MD,
     '    "attester-reported": ("attester", "ATTESTER-REPORTED",', '    "attester-reported-x": ("attester", "ATTESTER-REPORTED",',
     [P, DM]),
]


def run_tests(tree: Path, targets: list[str]) -> tuple[str, list[str]]:
    import os
    env = dict(os.environ, PYTHONPATH="src", PYTHONDONTWRITEBYTECODE="1")
    p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rfE", "--tb=no", *targets],
                       cwd=tree, env=env, capture_output=True, text=True, timeout=900)
    lines = p.stdout.strip().splitlines()
    summary = lines[-1] if lines else p.stderr.strip()[-200:]
    failed = [ln.split(" ", 1)[1].split(" - ")[0] for ln in lines if ln.startswith(("FAILED ", "ERROR "))]
    return summary, failed


def main() -> int:
    tree = Path(sys.argv[1]).resolve()
    if tree == Path("/srv/tgos-lab/repo").resolve():
        sys.exit("refusing to mutate the shared repo")
    only = set(sys.argv[2:])
    print(f"# {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} mutation check on the private copy {tree}")
    print("# KILLED = at least one targeted round-4 test fails with the mutation; SURVIVED = all pass (a test gap)")
    bad = 0
    for mid, finding, what, rel, old, new, targets in MUTATIONS:
        if only and mid not in only:
            continue
        f = tree / rel
        orig = f.read_bytes()
        h0 = hashlib.sha256(orig).hexdigest()
        text = orig.decode()
        n = text.count(old)
        if n != 1:
            print(f"{mid:4} {finding:13} ANCHOR NOT UNIQUE ({n}x) in {rel}: {what}")
            bad += 1
            continue
        f.write_bytes(text.replace(old, new).encode())
        try:
            summary, failed = run_tests(tree, targets)
        finally:
            f.write_bytes(orig)
            assert hashlib.sha256(f.read_bytes()).hexdigest() == h0, f"{rel} not restored"
        killed = bool(failed)
        bad += not killed
        print(f"{mid:4} {finding:13} {'KILLED  ' if killed else 'SURVIVED'} {what} [{rel}] :: {summary}")
        for t in failed[:4]:
            print(f"        {t}")
        if len(failed) > 4:
            print(f"        ... {len(failed) - 4} more")
    print(f"# survivors/anchor problems: {bad}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
