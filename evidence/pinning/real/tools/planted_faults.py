#!/usr/bin/env python3
"""Planted faults for the real D-115 change (E-258): each fault weakens one file of the change in place, the tests named
for it must then fail, and the file is restored. Run from the repository's root on a clean tree:
python3 -I evidence/pinning/real/tools/planted_faults.py
"""
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
PIN = "image/files/usr/lib/dracut/modules.d/99tgos-pin/"
SCRIPTS = ["tests/test_pin_initrd_scripts.py"]
OWN = ["tests/test_own_initramfs.py"]
MIGRATE = ["tests/test_verity_migrate.py"]
JUDGE = ["tests/test_release_judge.py"]

FAULTS = [
    ("measurement always graceful", PIN + "tgos-measure-deployment.sh", '[ -e "$TPM2_TABLE" ] && GRACEFUL=\n', "\n", SCRIPTS),
    ("measurement never graceful", PIN + "tgos-measure-deployment.sh", "GRACEFUL=--graceful\n", "GRACEFUL=\n", SCRIPTS),
    ("cap never strict", PIN + "tgos-pcr-cap.sh", 'if [ "$strict" = 1 ] && [ -e "$TPM2_TABLE" ]; then', "if false; then", SCRIPTS),
    ("cap strict without a TPM", PIN + "tgos-pcr-cap.sh", 'if [ "$strict" = 1 ] && [ -e "$TPM2_TABLE" ]; then',
     'if [ "$strict" = 1 ]; then', SCRIPTS),
    ("cap reads only systemd's usual spelling (RP-2)", PIN + "tgos-pcr-cap.sh", "    *tpm2[-_]measured[-_]os*) strict=1 ;;\n",
     "    *systemd.tpm2_measured_os=1*|*systemd.tpm2_measured_os\\ *) strict=1 ;;\n", SCRIPTS),
    ("cap reads only the first line of /proc/cmdline", PIN + "tgos-pcr-cap.sh",
     'while IFS= read -r line || [ -n "$line" ]; do cmdline="$cmdline $line"; done < /proc/cmdline',
     "IFS= read -r cmdline < /proc/cmdline || :", SCRIPTS),
    ("cap failure ignored again", PIN + "tgos-pcr-cap.conf", "ExecStartPre=/usr/libexec/tgos-pcr-cap",
     "ExecStartPre=-/usr/libexec/tgos-pcr-cap", SCRIPTS),
    ("verity required before the image has it", PIN + "tgos-pin-config.sh", 'if ! fsverity measure "$cfs"',
     'if false && ! fsverity measure "$cfs"', MIGRATE),
    ("build entry for an unlisted kernel", "src/tgos/policy/bootfiles.py", "        if (not kernel or any(e.withdrawn",
     "        if (False or any(e.withdrawn", OWN),
    ("build entry for a withdrawn kernel", "src/tgos/policy/bootfiles.py",
     'any(e.withdrawn for e in reference.kernels(b["vmlinuz_authenticode_sha256"]))', "False", OWN),
    ("build entry although the list holds the initramfs", "src/tgos/policy/bootfiles.py",
     "                or any(e.initrd_sha256 == initrd for e in kernel)):", "                or False):", OWN),
    ("build entry named like a release", "src/tgos/policy/bootfiles.py", 'BUILD_RELEASE_PREFIX = "image build "',
     'BUILD_RELEASE_PREFIX = ""', OWN),
    ("dracut log kept in the image", "image/build/build.sh",
     'bash "$CTX/image/build/build-initramfs.sh" 2>/var/tmp/tgos-initramfs/dracut.log',
     'bash "$CTX/image/build/build-initramfs.sh" 2>"$REPORT_DIR/initramfs-tgos.log"', OWN),
    ("judge accepts an initramfs the build did not record", "lab/release_judge.py",
     'if set(found) != {"image", "record"} or found["image"] != found["record"]:', 'if "image" not in found:', JUDGE),
    ("judge lets the last of several lines win (RP-5)", "lab/release_judge.py",
     "    if len(lines) != 2 or not all(matched):", "    if not all(matched):", JUDGE),
    ("judge skips lines it cannot read (RP-5)", "lab/release_judge.py",
     "    if len(lines) != 2 or not all(matched):", "    matched = [x for x in matched if x]\n    if len(matched) != 2:", JUDGE),
    ("migration repeats post-copy at every start (RP-3)", "image/files/usr/libexec/tgos/tgos-verity-migrate",
     '    if before == "missing" and _read(tried) == target:', "    if False:", MIGRATE),
    ("migration never writes the deployment down (RP-3)", "image/files/usr/libexec/tgos/tgos-verity-migrate",
     "    _write(tried, target)\n", "", MIGRATE),
    ("the note also stops putting the setting back (RP-3)", "image/files/usr/libexec/tgos/tgos-verity-migrate",
     '    if before == "missing" and _read(tried) == target:', "    if _read(tried) == target:", MIGRATE),
    ("the note is kept for every deployment (RP-3)", "image/files/usr/libexec/tgos/tgos-verity-migrate",
     '    if before == "missing" and _read(tried) == target:', '    if before == "missing" and _read(tried):', MIGRATE),
]


def main() -> int:
    caught = 0
    env = dict(os.environ, PYTHONPATH=str(REPO / "src"), PYTHONDONTWRITEBYTECODE="1")
    for name, rel, old, new, tests in FAULTS:
        path = REPO / rel
        orig = path.read_text(encoding="utf-8")
        if orig.count(old) != 1:
            print(f"BROKEN  {name}: the text to change is found {orig.count(old)} times in {rel}")
            continue
        try:
            path.write_text(orig.replace(old, new), encoding="utf-8")
            run = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *tests], cwd=REPO,
                                 capture_output=True, text=True, env=env)
        finally:
            path.write_text(orig, encoding="utf-8")
        tail = [ln for ln in run.stdout.splitlines() if " passed" in ln or " failed" in ln]
        ok = run.returncode == 1
        caught += ok
        print(f"{'CAUGHT' if ok else 'MISSED'}  {name}: exit {run.returncode}; " + "; ".join(tail[-1:]))
    print(f"{caught}/{len(FAULTS)} planted faults caught")
    return 0 if caught == len(FAULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
