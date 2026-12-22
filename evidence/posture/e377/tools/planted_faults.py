"""Planted faults for E-377 (D-180, TGOS-MB-4): each fault weakens the posture word that TGOS's initrd measures into
PCR 11, its reading in K-11, or K-13, and must make the E-377 tests fail. Each text to change must occur once in its file.
Run from the repository's root: python3 evidence/posture/e377/tools/planted_faults.py ."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
SH = "image/files/usr/lib/dracut/modules.d/99tgos-pin/tgos-measure-deployment.sh"
PS, DP, CHK = "src/tgos/policy/posture.py", "src/tgos/policy/deployment.py", "src/tgos/policy/checks.py"
FAULTS = [
    # the initrd's script
    (SH, "no posture measured", '"$PCREXTEND" ${GRACEFUL:+"$GRACEFUL"} "$posture" || exit 1', ': "$posture"'),
    (SH, "an empty posture word measured", '*) posture="tgos-posture:unreadable" ;;', "*) ;;"),
    (SH, "a failed posture measurement ignored", '"$posture" || exit 1', '"$posture" || true'),
    (SH, "the posture read before D-129's check",
     "set -f\n\n# E-377: no process holds CAP_SYS_RAWIO now", "set -f\n\nposture=$(posture_word); \"$PCREXTEND\" ${GRACEFUL:+\"$GRACEFUL\"} \"$posture\" || exit 1\n# E-377: no process holds CAP_SYS_RAWIO now"),
    (SH, "any bracketed word is integrity", '*"[integrity]"*) lockdown=integrity ;;', '*"["*) lockdown=integrity ;;'),
    (SH, "the security modules written unchecked", '""|*[!a-z0-9_,]*) ;;', '"") ;;'),
    (SH, "a long list of security modules written", '[ "${#v}" -le 200 ] && lsm=$v', "lsm=$v"),
    (SH, "any sig_enforce written", "Y|N) sig=$v ;;", "*) sig=$v ;;"),
    (SH, "any kexec value written", "0|1) kexec=$v ;;", "*) kexec=$v ;;"),
    (SH, "an unknown group type skipped", "*) groups='?'; break ;;", "*) ;;"),
    (SH, "an unreadable group type skipped", "then\n            groups='?'\n            break\n        fi\n        case",
     "then\n            continue\n        fi\n        case"),
    (SH, "devices without a group not counted", '[ -e "$d/iommu_group" ] && continue', "continue"),
    (SH, "an unreadable class skipped", "then\n            no_group='?'\n            break", "then\n            continue"),
    (SH, "a class read unchecked", "*) no_group='?'; break ;;", "*) c=${c:2:4} ;;"),
    (SH, "more classes than the word holds", 'if [ "$#" -gt "$MAX_CLASSES" ]; then', "if false; then"),
    (SH, "a missing directory read as empty", "[ -d \"$SYS/bus/pci/devices\" ] || no_group='?'", ":"),
    (SH, "an empty IOMMU list counted as one", '[ -e "$d" ] && iommus=$((iommus + 1))', "iommus=$((iommus + 1))"),
    # K-11's reading
    (DP, "the posture word left in the sequence", "posture, words = words[1], [words[0]] + words[2:]", "posture = words[1]"),
    (DP, "a sequence with any word after the posture", "    if m or u:\n        f.sequence_ok", "    if True:\n        f.sequence_ok"),
    # posture.py
    (PS, "a name counted twice", "            return False\n        table[name] = int(n)", "            pass\n        table[name] = int(n)"),
    (PS, "identity groups counted as translated", 'SAFE_GROUPS = ("DMA", "blocked")', 'SAFE_GROUPS = ("DMA", "blocked", "identity")'),
    (PS, "lazily flushed groups accepted", "        if lazy:\n", "        if False:\n"),
    (PS, "signatures enforced without lockdown", 'if p.sig_enforce == "Y" or p.lockdown in LOCKED_DOWN:', "if True:"),
    (PS, "no lockdown accepted", "elif p.lockdown not in LOCKED_DOWN:", "elif False:"),
    (PS, "no BPF LSM accepted", 'elif "bpf" not in p.lsm:', "elif False:"),
    (PS, "kexec enabled accepted", 'elif p.kexec_load_disabled != "1":', "elif False:"),
    (PS, "no IOMMU accepted", "elif p.iommus == 0:", "elif False:"),
    (PS, "devices without a group accepted", "if k not in UNGROUPED_ACCEPTED and n}", "if False}"),
    (PS, "a display controller may have no group", 'UNGROUPED_ACCEPTED = {"0806": "the IOMMU itself", "0600": "host bridge"}',
     'UNGROUPED_ACCEPTED = {"0806": "the IOMMU itself", "0600": "host bridge", "0300": "display"}'),
    (PS, "the lock not required", "if not rawio_locked:", "if False:"),
    (PS, "a word from before the check proves the lock", '"not-composefs", "init", "digest")', '"not-composefs", "init", "digest", "cmdline")'),
    # K-13 and K-11
    (CHK, "K-13 without K-11's preconditions", "    problems, finding = pcr11_reading(cmd, ctx, earlier, deployments_for(wk))\n",
     "    _, finding = pcr11_reading(cmd, ctx, earlier, deployments_for(wk))\n    problems = []\n"),
    (CHK, "a missing lock leaves K-13 open", "reason in LOCK_MISSING and finding.posture is None:", "reason in LOCK_MISSING and False:"),
    (CHK, "the lock always proven", "rawio_locked=reason is None or reason in AFTER_LOCK", "rawio_locked=True"),
    (CHK, "an unread field passes", '    if f.unread:\n        return Check("K-13"', '    if False:\n        return Check("K-13"'),
    (CHK, "a bad state passes", '    if f.bad:\n        return Check("K-13"', '    if False:\n        return Check("K-13"'),
    (CHK, "K-13 counted in the verdict", 'VERDICT_CHECKS = EPIC_EAC_V2_CHECKS + ("K-6", "PM-2", "K-10")',
     'VERDICT_CHECKS = EPIC_EAC_V2_CHECKS + ("K-6", "PM-2", "K-10", "K-13")'),
    (CHK, "K-11 drops the deployment's own problems", "    problems = problems + (finding.problems if finding else [])\n",
     "    problems = list(problems)\n"),
]
TESTS = ["tests/test_posture.py", "tests/test_pin_initrd_scripts.py", "tests/test_deployment_pin.py"]
caught = 0
for rel, name, old, new in FAULTS:
    path = ROOT / rel
    orig = path.read_text()
    assert orig.count(old) == 1, f"{name}: the text to change must occur once in {rel}"
    try:
        path.write_text(orig.replace(old, new, 1))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", *TESTS],
                           cwd=ROOT, env={"PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"},
                           capture_output=True, text=True)
    finally:
        path.write_text(orig)
    ok = r.returncode != 0
    caught += ok
    first = [line for line in r.stdout.splitlines() if line.startswith("FAILED")][:1]
    print(f"{'CAUGHT' if ok else 'MISSED'}: {name}  {first[0][:120] if first else ''}")
print(f"{caught}/{len(FAULTS)} planted faults caught")
