"""Planted faults for D-130 (a kernel panic restarts the PC until greenboot's check has passed) and the SATA reading's
`-n standby`: each must make the tests fail.
Run from the repository's root: python3 evidence/fixes/panic-restart/tools/planted_faults.py ."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
PIN = "image/files/usr/lib/dracut/modules.d/99tgos-pin/"
START, SUNIT, SETUP, COLL = PIN + "tgos-panic-restart.sh", PIN + "tgos-panic-restart.service", PIN + "module-setup.sh", PIN + "tgos-initrd-smart.sh"
END, EUNIT = "image/files/usr/libexec/tgos/tgos-panic-restart-end", "image/files/usr/lib/systemd/system/tgos-panic-restart-end.service"
BUILD, DH = "image/build/build.sh", "image/files/usr/libexec/tgos/tgos-disk-health"
FAULTS = [
    (START, "a timeout set before TGOS overwritten", 'if [ "$now" != 0 ]; then', "if false; then"),
    (START, "no note for the real root", 'echo "$WAIT" > "$MARK" ||', 'true ||'),
    (START, "a failed setting not reported", "    exit 1\nfi\necho \"$WAIT\" > \"$MARK\"", "    exit 0\nfi\necho \"$WAIT\" > \"$MARK\""),
    (START, "a note although nothing was set", 'if ! echo "$WAIT" > "$PANIC"; then', 'echo "$WAIT" > "$MARK"\nif ! echo "$WAIT" > "$PANIC"; then'),
    (START, "another wait than the note says", "WAIT=10\n", "WAIT=0\n"),
    (SUNIT, "a panic= parameter overruled", "ConditionKernelCommandLine=!panic\n", ""),
    (SUNIT, "protected starts only", "ConditionKernelCommandLine=!panic\n", "ConditionKernelCommandLine=!panic\nConditionKernelCommandLine=tgos.mode=protected\n"),
    (SUNIT, "after udev", "dracut-pre-udev.service systemd-udevd.service systemd-udev-trigger.service ",
     "dracut-pre-udev.service systemd-udev-trigger.service\nAfter=systemd-udevd.service\nBefore="),
    (SUNIT, "ordered before the lock", "Before=systemd-modules-load.service", "Before=tgos-rawio-lock.service systemd-modules-load.service"),
    (SUNIT, "in the real root too", "ConditionPathExists=/etc/initrd-release\n", ""),
    (SUNIT, "the kernel's sysctl parameter overruled (RP-4)", "ConditionKernelCommandLine=!sysctl.kernel.panic\n", ""),
    (SUNIT, "after modules-load (RP-5)", "Before=systemd-modules-load.service dracut-pre-udev.service ", "Before="),
    (END, "a note without a line end ignored (RP-3)", 'read -r noted < "$MARK" || true ', 'read -r noted < "$MARK" || exit 0 '),
    (EUNIT, "/proc/sys read-only (RP-6)", "ProtectHome=yes\n", "ProtectHome=yes\nProtectKernelTunables=yes\n"),
    (SETUP, "not in the initramfs", '    inst_simple "$moddir/tgos-panic-restart.sh" /usr/libexec/tgos-panic-restart\n', ""),
    (SETUP, "not started", '    $SYSTEMCTL -q --root "$initdir" add-wants sysinit.target tgos-panic-restart.service\n', ""),
    (END, "any value set back", 'if [ "$now" != "$noted" ]; then', "if false; then"),
    (END, "another value than 0 set back", 'echo 0 > "$PANIC" ||', 'echo 1 > "$PANIC" ||'),
    (END, "the system's own setting not applied again", '"$SYSCTL" --prefix=kernel.panic ||', 'true ||'),
    (END, "every sysctl applied again", '"$SYSCTL" --prefix=kernel.panic ||', '"$SYSCTL" ||'),
    (END, "the note kept", "rm -f \"$MARK\"\nread -r now", "read -r now"),
    (END, "any note trusted", "if ! [[ $noted =~ ^[1-9][0-9]{0,3}$ ]]; then", "if ! [[ $noted =~ ^.*$ ]]; then"),
    (END, "a note of 0 trusted", "if ! [[ $noted =~ ^[1-9][0-9]{0,3}$ ]]; then", "if ! [[ $noted =~ ^[0-9]{1,4}$ ]]; then"),
    (EUNIT, "after a failed check too", "Requisite=greenboot-success.target\n", ""),
    (EUNIT, "before the check", "After=greenboot-success.target\n", ""),
    (EUNIT, "at every start", "Requisite=greenboot-success.target\n", "Requisite=greenboot-success.target\nWantedBy=multi-user.target\n"),
    (EUNIT, "without the initramfs's note", "ConditionPathExists=/run/tgos-panic-restart\n", ""),
    (BUILD, "never linked", "ln -sfn ../tgos-panic-restart-end.service /usr/lib/systemd/system/greenboot-success.target.wants/tgos-panic-restart-end.service\n", ""),
    (BUILD, "no syntax check", "bash -n /usr/libexec/tgos/tgos-panic-restart-end\n", ""),
    (COLL, "a sleeping disk woken", 'smartctl --json=c -n standby -H -A -l error "/dev/$name"', 'smartctl --json=c -H -A -l error "/dev/$name"'),
    (DH, "a sleeping disk not named", "smartctl could not open or query the disk, or found it asleep", "smartctl could not open or query the disk"),
]
TESTS = ["tests/test_panic_restart.py", "tests/test_disk_health.py", "tests/test_pin_initrd_scripts.py"]
caught = 0
for rel, name, old, new in FAULTS:
    path = ROOT / rel
    orig = path.read_text()
    assert orig.count(old) == 1, (name, orig.count(old))
    try:
        path.write_text(orig.replace(old, new))
        try:
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", *TESTS], cwd=ROOT,
                               env={"PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"},
                               capture_output=True, text=True, timeout=120)
            ok, out = r.returncode != 0, r.stdout
        except subprocess.TimeoutExpired:            # the tests hang on the fault: they do not pass
            ok, out = True, "FAILED (the tests did not end within 120 s)"
    finally:
        path.write_text(orig)
    caught += ok
    first = [l for l in out.splitlines() if l.startswith("FAILED")][:1]
    print(f"{'CAUGHT' if ok else 'MISSED'}: {name}  {first[0][:120] if first else ''}")
print(f"{caught}/{len(FAULTS)} planted faults caught")
