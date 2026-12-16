"""Planted faults for the SATA health reading in TGOS's initramfs (D-129's consequence, the release thread's review of
PR 178) and the build check of the init links (KI-152): each must make the tests fail.
Run from the repository's root: python3 evidence/fixes/initrd-rawio-lock/tools/planted_faults_smart.py ."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
PIN = "image/files/usr/lib/dracut/modules.d/99tgos-pin/"
COLL, CUNIT, SETUP = PIN + "tgos-initrd-smart.sh", PIN + "tgos-initrd-smart.service", PIN + "module-setup.sh"
DH = "image/files/usr/libexec/tgos/tgos-disk-health"
DEP, BUILD = "src/tgos/policy/deployment.py", "image/build/build.sh"
FAULTS = [
    (COLL, "USB disks read too", "        [[ /$path/ == */usb* ]] && continue\n", ""),
    (COLL, "partitions read too", "        [[ $name =~ ^sd[a-z]+$ ]] || continue\n", ""),
    (COLL, "SAS disks read too", "        [[ /$path/ =~ /ata[0-9]+/ ]] || continue\n", ""),
    (COLL, "a write command", 'smartctl --json=c -H -A -l error "/dev/$name"', 'smartctl --json=c -H -A -l error -s on "/dev/$name"'),
    (COLL, "waits for every disk's whole limit", "    while kill -0 \"$pid\" 2> /dev/null && (( $(now_us) < end )); do",
     "    while (( $(now_us) < end )); do"),
    (COLL, "no limit for one disk", "    (( left > PER_DISK_US )) && left=$PER_DISK_US\n", ""),
    (COLL, "no limit for all disks", "    if (( left <= 500000 )); then", "    if false; then"),
    (COLL, "a stuck smartctl waited for", '        kill -KILL "$pid" 2> /dev/null\n        sleep 0.5\n', '        wait "$pid"\n'),
    (COLL, "a timeout written as an exit status", "        echo timeout > \"$OUT/$name.status\"", "        echo 0 > \"$OUT/$name.status\""),
    (COLL, "nothing marks the start", 'printf \'%s\\n\' $disks > "$OUT/started"', "true"),
    (CUNIT, "the reading after the lock", "Before=tgos-rawio-lock.service ", "After=tgos-rawio-lock.service\nBefore="),
    (CUNIT, "the reading on General starts", "ConditionKernelCommandLine=tgos.mode=protected\n", ""),
    (CUNIT, "every capability", "CapabilityBoundingSet=CAP_SYS_RAWIO\n", ""),
    (CUNIT, "/sys writable", "ProtectKernelTunables=yes\n", ""),
    (CUNIT, "the answers removed at the switch", "RuntimeDirectoryPreserve=yes\n", ""),
    (CUNIT, "a stuck smartctl waited for at stop", "KillMode=process\n", ""),
    (SETUP, "smartctl not in the initramfs", "inst_multiple sha256sum readlink lsattr sleep systemctl smartctl",
     "inst_multiple sha256sum readlink lsattr sleep systemctl"),
    (SETUP, "the reading not started", '    $SYSTEMCTL -q --root "$initdir" add-wants sysinit.target tgos-initrd-smart.service\n', ""),
    (DH, "the real root ignores the initramfs", "        collected = initrd_answers(initrd)\n", "        collected = None\n"),
    (DH, "a timeout read as ok", '            answers[name] = (None, "")', '            answers[name] = (0, "{}")'),
    (DH, "an exit status without a report trusted", '            answers[name] = (1, "")            # an exit status without', '            answers[name] = (0, "{}")            # an exit status without'),
    (DH, "links followed", "os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK", "os.O_RDONLY | os.O_NONBLOCK"),
    (DH, "a disk the initramfs missed read as ok", '                doc["disks"][i]["reasons"] = ["not read at the start: the initramfs did not see the disk in time, or its time had run out"]',
     '                doc["disks"][i].update(verdict="ok", reasons=[])'),
    (DH, "smartctl run without the capability", "        if collected is not None:\n            if n not in collected:",
     "        if False:\n            if n not in collected:"),
    (DH, "a FIFO opened blocking", "os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK", "os.O_RDONLY | os.O_NOFOLLOW"),
    (DH, "a deep report crashes the initramfs path (RS-1)", "        except (OSError, ValueError, RecursionError):\n            answers[name] = (1, \"\")",
     "        except (OSError, ValueError):\n            answers[name] = (1, \"\")"),
    (DH, "an unreadable report read as ok (RS-1)", "    if not isinstance(report, dict):          # no report", "    if False:          # no report"),
    (DH, "any Unicode digit taken (RS-2)", 're.fullmatch(r"[0-9]{1,3}", status)', 're.fullmatch(r"\\d{1,3}", status)'),
    (DH, "the report's own exit status ignored (RS-2)", "            if isinstance(said, int) and said != int(status):", "            if False:"),
    (CUNIT, "port I/O allowed (RS-5)", "SystemCallFilter=~@raw-io\n", ""),
    (DEP, "absolute links accepted", '            if target.startswith("/"):\n                raise', '            if False:\n                raise'),
    (DEP, "only one init name checked", 'INIT_NAMES = (SYSTEM_INIT, "sbin/init")', "INIT_NAMES = (SYSTEM_INIT,)"),
    (DEP, "no loop limit", "            if hops > _LINK_LIMIT:", "            if hops > 10 ** 9:"),
    (BUILD, "the build skips the init check", ' + init_link_problems(Path("/"))', ""),
]
TESTS = ["tests/test_disk_health.py", "tests/test_pin_initrd_scripts.py"]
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
