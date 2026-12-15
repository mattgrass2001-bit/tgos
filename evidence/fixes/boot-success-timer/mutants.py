#!/usr/bin/env python3
"""Planted faults in TGOS's drop-in for Fedora's grub-boot-success.service and in build.sh's check of it (KI-117, D-113, E-227): each one in a
copy of image/ and the tests (evidence/ is linked, read only), then tests/test_boot_success_timer.py, which must fail. A copy without a fault
runs first and must pass. A fault whose text is not found exactly once counts as not applied. Usage, from the repository's root:
python3 evidence/fixes/boot-success-timer/mutants.py > evidence/fixes/boot-success-timer/mutants.txt"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
DROPIN = "image/files/usr/lib/systemd/user/grub-boot-success.service.d/20-tgos-greenboot.conf"
BUILD = "image/build/build.sh"
TEST = "tests/test_boot_success_timer.py"
COND = "[Unit]\nConditionPathExists=!/usr/libexec/greenboot/greenboot\n"
# (name, file, text, replacement); file None: the drop-in is removed (the code before the change)
MUTANTS = [
    ("no drop-in (the code before the change)", None, "", ""),
    ("the condition is turned round: Fedora's service runs only where greenboot is", DROPIN, "ConditionPathExists=!", "ConditionPathExists="),
    ("another path for greenboot's program", DROPIN, "=!/usr/libexec/greenboot/greenboot\n", "=!/usr/libexec/greenboot/greenboot-rs\n"),
    ("the condition in [Service], where systemd ignores it", DROPIN, COND, "[Service]\nConditionPathExists=!/usr/libexec/greenboot/greenboot\n"),
    ("an assertion: the service fails at every login instead of being skipped", DROPIN, "ConditionPathExists=!", "AssertPathExists=!"),
    ("the condition on a path that is always there", DROPIN, "=!/usr/libexec/greenboot/greenboot\n", "=!/usr\n"),
    ("the build does not look for greenboot's program", BUILD,
     '[[ -x /usr/libexec/greenboot/greenboot ]] || { echo "greenboot\'s program', ': || { echo "greenboot\'s program'),
    ("the build takes a file that cannot run for greenboot's program", BUILD, "[[ -x /usr/libexec/greenboot/greenboot ]]", "[[ -e /usr/libexec/greenboot/greenboot ]]"),
    ("the build looks only at lines that begin with Exec (the first regex, review F5)", BUILD, "grep -rlsIE '^[[:space:]]*([^#;[:space:]].*)?grub2-set-bootflag'", "grep -rlsIE '^Exec[A-Za-z]*=.*grub2-set-bootflag'"),
    ("the build misses the program as the first word of a line", BUILD, "grep -rlsIE '^[[:space:]]*([^#;[:space:]].*)?grub2-set-bootflag'", "grep -rlsIE '^[[:space:]]*[^#;[:space:]].*grub2-set-bootflag'"),
    ("the build looks only at the user units of /usr", BUILD,
     " /usr/lib/systemd /usr/local/lib/systemd /etc/systemd || true;", " /usr/lib/systemd/user || true;"),
    ("the build does not look in /usr/local", BUILD, " /usr/lib/systemd /usr/local/lib/systemd /etc/systemd || true;", " /usr/lib/systemd /etc/systemd || true;"),
    ("the build stops when no unit runs grub2-set-bootflag (no `|| true`)", BUILD, "/etc/systemd || true; }", "/etc/systemd; }"),
    ("the build stops when Fedora drops its units", BUILD, '[[ -z "$bf" || "$bf" == ', '[[ "$bf" == '),
    ("the build takes any list with Fedora's unit in it", BUILD,
     '"$bf" == "/usr/lib/systemd/user/grub-boot-success.service " ]]', '"$bf" == *"/usr/lib/systemd/user/grub-boot-success.service "* ]]'),
    ("the build counts a comment as a unit that runs it", BUILD, "grep -rlsIE '^[[:space:]]*([^#;[:space:]].*)?grub2-set-bootflag'", "grep -rlsIE 'grub2-set-bootflag'"),
    ("the build does not check that greenboot's check is enabled", BUILD,
     '[[ "$(systemctl --root=/ is-enabled greenboot-healthcheck.service 2>&1)" == enabled ]] ||', ': ||'),
    ("the build takes a masked check for an enabled one", BUILD, 'is-enabled greenboot-healthcheck.service 2>&1)" == enabled ]]',
     'is-enabled greenboot-healthcheck.service 2>&1)" != disabled ]]'),
    ("the build lets other drop-ins in", BUILD, '[[ "$(ls -A "$u.d")" == "20-tgos-greenboot.conf" &&', '[[ "$(ls -A "$u.d")" == *"20-tgos-greenboot.conf"* &&'),
    ("the build does not look in /etc for drop-ins", BUILD, ' && ! -e "/etc/systemd/user/${u##*/}.d" ]] || { echo "another drop-in changes ${u##*/}: read it for 20-tgos-greenboot.conf',
     ' ]] || { echo "another drop-in changes ${u##*/}: read it for 20-tgos-greenboot.conf'),
]


def copy(tmp: str) -> Path:
    w = Path(tmp) / "w"
    shutil.copytree(REPO / "image", w / "image", symlinks=True)
    (w / "tests").mkdir()
    for name in ("test_boot_success_timer.py", "test_unfinalized_trigger.py"):
        shutil.copy2(REPO / "tests" / name, w / "tests" / name)
    os.symlink(REPO / "evidence", w / "evidence")
    return w


def run(w: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", TEST], cwd=w, capture_output=True, text=True, timeout=600,
                          env=os.environ | {"PYTHONPATH": str(REPO / "src")})


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="tgos-mutant-") as tmp:
        r = run(copy(tmp))
        print(f"without a fault: {(r.stdout.strip().splitlines() or ['?'])[-1]}")
        if r.returncode:
            print("the copy without a fault fails: no planted fault can be judged")
            print(r.stdout[-3000:])
            return 1
    caught = 0
    for name, f, a, b in MUTANTS:
        with tempfile.TemporaryDirectory(prefix="tgos-mutant-") as tmp:
            w = copy(tmp)
            if f is None:
                (w / DROPIN).unlink()
            else:
                s = (w / f).read_text()
                if s.count(a) != 1:
                    print(f"NOT APPLIED  {name} ({s.count(a)} matches)")
                    continue
                (w / f).write_text(s.replace(a, b))
            r = run(w)
            last = (r.stdout.strip().splitlines() or ["?"])[-1]
            ok = r.returncode != 0
            caught += ok
            print(f"{'caught' if ok else 'MISSED'}  {name}: {last}")
    print(f"{caught} of {len(MUTANTS)} caught")
    return 0 if caught == len(MUTANTS) else 1


if __name__ == "__main__":
    sys.exit(main())
