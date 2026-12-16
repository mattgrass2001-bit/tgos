"""Planted faults for E-262 (CrashAction=reboot in TGOS's initramfs) and its review (RC-2: the system's init must open
before a pinned word; RC-7: what install() really installs). Each must make the tests fail.
Run from the repository's root: python3 evidence/fixes/initrd-crash-reboot/tools/planted_faults.py ."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
PIN = "image/files/usr/lib/dracut/modules.d/99tgos-pin/"
CONF, SETUP, KARGS = PIN + "tgos-crash-reboot.conf", PIN + "module-setup.sh", "data/protected-kargs.conf"
MEASURE = PIN + "tgos-measure-deployment.sh"
INSTALL_LINE = '    inst_simple "$moddir/tgos-crash-reboot.conf" /usr/lib/systemd/system.conf.d/99-tgos-crash-reboot.conf\n'
INIT_LOOP = "for init in /sysroot/usr/lib/systemd/systemd /sysroot/sbin/init; do\n"
FAULTS = [
    (CONF, "freeze kept", "CrashAction=reboot\n", "CrashAction=freeze\n"),
    (CONF, "no [Manager] section", "[Manager]\n", ""),
    (CONF, "the setting commented out", "CrashAction=reboot\n", "#CrashAction=reboot\n"),
    (CONF, "a second, freezing setting after it", "CrashAction=reboot\n", "CrashAction=reboot\nCrashAction=freeze\n"),
    (CONF, "the crash shell switched on", "CrashShell=no\n", "CrashShell=yes\n"),
    (CONF, "the crash shell left to earlier files", "CrashShell=no\n", ""),
    (SETUP, "not in the initramfs", INSTALL_LINE, ""),
    (SETUP, "installed where systemd does not read it", "/usr/lib/systemd/system.conf.d/99-tgos-crash-reboot.conf",
     "/usr/lib/systemd/99-tgos-crash-reboot.conf"),
    (SETUP, "install line commented out (RC-7)", INSTALL_LINE, "    #" + INSTALL_LINE.lstrip()),
    (SETUP, "install line never reached (RC-7)", INSTALL_LINE, "    return 0\n" + INSTALL_LINE),
    (SETUP, "installed without .conf (RC-7)", "system.conf.d/99-tgos-crash-reboot.conf", "system.conf.d/99-tgos-crash-reboot"),
    (KARGS, "a kernel parameter instead", "tgos.mode=protected", "tgos.mode=protected systemd.crash_action=reboot"),
    (KARGS, "the old kernel parameter instead (RC-8)", "tgos.mode=protected", "tgos.mode=protected systemd.crash_reboot=yes"),
    (MEASURE, "no init check (RC-2)", INIT_LOOP, "for init in; do\n"),
    (MEASURE, "only systemd's own path checked", INIT_LOOP, "for init in /sysroot/usr/lib/systemd/systemd; do\n"),
    (MEASURE, "only /sbin/init checked", INIT_LOOP, "for init in /sysroot/sbin/init; do\n"),
    (MEASURE, "no open, stat only", '! { : < "$init"; } 2> /dev/null', "false"),
    (MEASURE, "no stat, open only (a directory opens)", '! [ -f "$init" ] || ', ""),
    (MEASURE, "a failed open measured as pinned", 'measure "tgos-deployment:unpinned:init"', "true"),
    (MEASURE, "unpinned only when both stat and open fail", '! [ -f "$init" ] || ! {', '! [ -f "$init" ] && ! {'),
]
TESTS = ["tests/test_verity_migrate.py", "tests/test_pin_initrd_scripts.py"]
caught = 0
for rel, name, old, new in FAULTS:
    path = ROOT / rel
    orig = path.read_text()
    assert orig.count(old) >= 1, name
    try:
        path.write_text(orig.replace(old, new, 1))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", *TESTS],
                           cwd=ROOT, env={"PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"},
                           capture_output=True, text=True)
    finally:
        path.write_text(orig)
    ok = r.returncode != 0
    caught += ok
    first = [l for l in r.stdout.splitlines() if l.startswith("FAILED")][:1]
    print(f"{'CAUGHT' if ok else 'MISSED'}: {name}  {first[0][:120] if first else ''}")
print(f"{caught}/{len(FAULTS)} planted faults caught")
