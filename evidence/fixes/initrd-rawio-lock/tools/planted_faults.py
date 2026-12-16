"""Planted faults for E-264 (D-129, the IOMMU domain type lock in TGOS's initramfs): each must make
tests/test_pin_initrd_scripts.py fail. Run from the repository's root:
python3 evidence/fixes/initrd-rawio-lock/tools/planted_faults.py ."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
PIN = "image/files/usr/lib/dracut/modules.d/99tgos-pin/"
LOCK, UNIT, MEASURE, MUNIT, SETUP = (PIN + "tgos-rawio-lock.sh", PIN + "tgos-rawio-lock.service", PIN + "tgos-measure-deployment.sh",
                                     PIN + "tgos-measure-deployment.service", PIN + "module-setup.sh")
FAULTS = [
    (LOCK, "the lock reads another bit", "(( (16#$1 >> CAP_SYS_RAWIO) & 1 ))", "(( (16#$1 >> 16) & 1 ))"),
    (LOCK, "the lock trusts an unreadable value", '        ""|*[!0-9a-fA-F]*) return 0 ;;          # unreadable: treated as still there',
     '        ""|*[!0-9a-fA-F]*) return 1 ;;'),
    (LOCK, "the drop-in keeps the capability", '"CapabilityBoundingSet=~CAP_SYS_RAWIO" > "$DROPIN.tmp"', '"CapabilityBoundingSet=CAP_SYS_RAWIO" > "$DROPIN.tmp"'),
    (LOCK, "no re-execution", "if ! systemctl daemon-reexec; then", "if ! true; then"),
    (LOCK, "a failed re-execution ignored", 'echo "tgos-rawio-lock: systemctl daemon-reexec failed"\n    exit 1', 'echo "tgos-rawio-lock: systemctl daemon-reexec failed"'),
    (LOCK, "the result not checked", 'if has_rawio "$after"; then', "if false; then"),
    (MEASURE, "PID 1 not checked", 'if holds_rawio "$PROC/1/status"; then', "if false; then"),
    (MEASURE, "the usermode helpers not checked", "if (( (umh_lo >> CAP_SYS_RAWIO) & 1 )); then", "if false; then"),
    (MEASURE, "an unreadable helpers' set accepted", '    ""|*[!0-9]*) echo "tgos-measure-deployment: the usermode helpers\' set cannot be read"\n                 measure "tgos-deployment:unpinned:rawio" ;;',
     '    ""|*[!0-9]*) umh_lo=0 ;;'),
    (MEASURE, "no process scan", "if scan || scan; then", "if false; then"),
    (MEASURE, "every process taken for a kernel thread", "*) (( fields[6] & PF_KTHREAD )) && continue ;;", "*) continue ;;"),
    (MEASURE, "kernel threads counted", "*) (( fields[6] & PF_KTHREAD )) && continue ;;", "*) : ;;"),
    (MEASURE, "ended threads counted", "                Z|X) continue ;;\n", "                Q) continue ;;\n"),
    (MEASURE, "a zombie leader skips its threads", '        tasks=("$d"/task/[0-9]*)', '        case "${fields[0]:-}" in Z) continue ;; esac\n        tasks=("$d"/task/[0-9]*)'),
    (MEASURE, "only the leader is read", '        tasks=("$d"/task/[0-9]*)\n        [ -e "${tasks[0]}" ] || tasks=("$d")', '        tasks=("$d")'),
    (MEASURE, "only the bounding set is read", "            CapInh:|CapPrm:|CapEff:|CapBnd:|CapAmb:) ;;", "            CapBnd:) ;;"),
    (MEASURE, "missing sets accepted", '    [ "$seen" = 5 ] && return 1\n    return 0\n}', '    return 1\n}'),
    (MEASURE, "an unreadable value accepted", '            ""|*[!0-9a-fA-F]*) return 0 ;;\n        esac\n        (( (16#$value', '            ""|*[!0-9a-fA-F]*) continue ;;\n        esac\n        (( (16#$value'),
    (MEASURE, "an unreadable status file skipped", '    [ -r "$1" ] || return 0\n', '    [ -r "$1" ] || return 1\n'),
    (MEASURE, "the holder not named", 'echo "tgos-measure-deployment: CAP_SYS_RAWIO held by pid ${d##*/}, thread ${t##*/} ($(name_of "$t"))"', "true"),
    (UNIT, "the lock after udev", "Before=sysinit.target systemd-udevd.service systemd-udev-trigger.service", "Before=sysinit.target systemd-udev-trigger.service"),
    (UNIT, "the lock after the splash", "Before=plymouth-start.service initrd-switch-root.target", "Before=initrd-switch-root.target"),
    (UNIT, "the lock waits for the TPM", "After=systemd-journald.socket", "After=systemd-journald.socket tpm2.target"),
    (UNIT, "the lock on General starts too", "ConditionKernelCommandLine=tgos.mode=protected\n", ""),
    (UNIT, "the lock stops the start", "Conflicts=shutdown.target\n", "Conflicts=shutdown.target\nFailureAction=reboot-force\n"),
    (MUNIT, "the measurement before the lock", " tpm2.target tgos-rawio-lock.service", " tpm2.target"),
    (SETUP, "the lock not in the initrd", '    $SYSTEMCTL -q --root "$initdir" add-wants sysinit.target tgos-rawio-lock.service\n', ""),
    (SETUP, "no sleep in the initrd", "inst_multiple sha256sum readlink lsattr sleep systemctl", "inst_multiple sha256sum readlink lsattr systemctl"),
]
caught = 0
for rel, name, old, new in FAULTS:
    path = ROOT / rel
    orig = path.read_text()
    assert orig.count(old) == 1, (name, orig.count(old))
    try:
        path.write_text(orig.replace(old, new))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x",
                            "tests/test_pin_initrd_scripts.py"], cwd=ROOT,
                           env={"PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"},
                           capture_output=True, text=True)
    finally:
        path.write_text(orig)
    ok = r.returncode != 0
    caught += ok
    first = [l for l in r.stdout.splitlines() if l.startswith("FAILED")][:1]
    print(f"{'CAUGHT' if ok else 'MISSED'}: {name}  {first[0][:120] if first else ''}")
print(f"{caught}/{len(FAULTS)} planted faults caught")
