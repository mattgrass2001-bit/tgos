"""Planted faults for E-372 (KI-152): a Protected Gaming Mode start whose system init does not open is measured as
unpinned and then restarted by the measuring unit's FailureAction. Each fault must make the tests fail.
Run from the repository's root: python3 evidence/fixes/init-restart/tools/planted_faults.py ."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
PIN = "image/files/usr/lib/dracut/modules.d/99tgos-pin/"
MEASURE, UNIT = PIN + "tgos-measure-deployment.sh", PIN + "tgos-measure-deployment.service"
SETUP = PIN + "module-setup.sh"
BRANCH = ('        "$PCREXTEND" ${GRACEFUL:+"$GRACEFUL"} "$1"\n'
          '        exit 1\n')
CHECK = '    if ! [ -f "$init" ] || ! { : < "$init"; } 2> /dev/null; then\n'
LOOP = "for init in /sysroot/usr/lib/systemd/systemd /sysroot/sbin/init; do\n"
WORD = '[ -z "$init_missing" ] || measure "tgos-deployment:unpinned:init"\n'
FAULTS = [
    (MEASURE, "no restart: the unit succeeds", BRANCH, BRANCH.replace("exit 1", "exit 0")),
    (MEASURE, "no restart: measure goes on to its exec", BRANCH, BRANCH.replace("        exit 1\n", "")),
    (MEASURE, "restart without the word", BRANCH, "        exit 1\n"),
    (MEASURE, "restart before the word", BRANCH, '        exit 1\n        "$PCREXTEND" ${GRACEFUL:+"$GRACEFUL"} "$1"\n'),
    (MEASURE, "the word without --graceful where the firmware has no TPM", BRANCH,
     BRANCH.replace('${GRACEFUL:+"$GRACEFUL"} "$1"', '"$1"')),
    (MEASURE, "only the init's own word restarts (the first version, RE372-1)", '    if [ -n "$init_missing" ]; then\n',
     '    if [ -n "$init_missing" ] && [ "$1" = tgos-deployment:unpinned:init ]; then\n'),
    (MEASURE, "a pinned word measured for a missing init", WORD, ""),
    (MEASURE, "another word for a missing init", WORD, WORD.replace("unpinned:init", "unpinned:no-init")),
    (MEASURE, "only systemd's own file checked", LOOP, "for init in /sysroot/usr/lib/systemd/systemd; do\n"),
    (MEASURE, "a directory taken for the init", CHECK, '    if ! { : < "$init"; } 2> /dev/null; then\n'),
    (MEASURE, "only the file type checked, not the open", CHECK, '    if ! [ -f "$init" ]; then\n'),
    (MEASURE, "the reason not in the kernel's log", '        { echo "<3>$msg" > /dev/kmsg; } 2> /dev/null || true\n', ""),
    (MEASURE, "the reason at a level 'quiet' hides", 'echo "<3>$msg"', 'echo "<6>$msg"'),
    (UNIT, "no FailureAction", "FailureAction=reboot-force\n", ""),
    (UNIT, "a FailureAction that does not restart", "FailureAction=reboot-force\n", "FailureAction=none\n"),
    (UNIT, "the unit runs on General starts too", "ConditionKernelCommandLine=tgos.mode=protected\n", ""),
    (UNIT, "the program's failure ignored", "ExecStart=/usr/libexec/tgos-measure-deployment\n",
     "ExecStart=-/usr/libexec/tgos-measure-deployment\n"),
    (UNIT, "not a oneshot", "Type=oneshot\n", "Type=simple\n"),
    (UNIT, "the switch does not wait for it", "Before=initrd-switch-root.target initrd.target\n", ""),
    (SETUP, "nothing starts it", '    $SYSTEMCTL -q --root "$initdir" add-wants initrd.target tgos-measure-deployment.service\n', ""),
]
TESTS = ["tests/test_pin_initrd_scripts.py"]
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
