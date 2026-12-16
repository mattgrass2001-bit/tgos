"""Planted faults for E-262 (CrashAction=reboot in TGOS's initramfs): each must make tests/test_verity_migrate.py fail.
Run from the repository's root: python3 evidence/fixes/initrd-crash-reboot/tools/planted_faults.py ."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
PIN = "image/files/usr/lib/dracut/modules.d/99tgos-pin/"
CONF, SETUP, KARGS = PIN + "tgos-crash-reboot.conf", PIN + "module-setup.sh", "data/protected-kargs.conf"
FAULTS = [
    (CONF, "freeze kept", "CrashAction=reboot\n", "CrashAction=freeze\n"),
    (CONF, "no [Manager] section", "[Manager]\n", ""),
    (CONF, "the setting commented out", "CrashAction=reboot\n", "#CrashAction=reboot\n"),
    (SETUP, "not in the initramfs", '    inst_simple "$moddir/tgos-crash-reboot.conf" /usr/lib/systemd/system.conf.d/99-tgos-crash-reboot.conf\n', ""),
    (SETUP, "installed where systemd does not read it", "/usr/lib/systemd/system.conf.d/99-tgos-crash-reboot.conf",
     "/usr/lib/systemd/99-tgos-crash-reboot.conf"),
    (KARGS, "a kernel parameter instead", "tgos.mode=protected", "tgos.mode=protected systemd.crash_action=reboot"),
]
caught = 0
for rel, name, old, new in FAULTS:
    path = ROOT / rel
    orig = path.read_text()
    assert orig.count(old) >= 1, name
    try:
        path.write_text(orig.replace(old, new, 1))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", "tests/test_verity_migrate.py"],
                           cwd=ROOT, env={"PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"},
                           capture_output=True, text=True)
    finally:
        path.write_text(orig)
    ok = r.returncode != 0
    caught += ok
    first = [l for l in r.stdout.splitlines() if l.startswith("FAILED")][:1]
    print(f"{'CAUGHT' if ok else 'MISSED'}: {name}  {first[0][:120] if first else ''}")
print(f"{caught}/{len(FAULTS)} planted faults caught")
