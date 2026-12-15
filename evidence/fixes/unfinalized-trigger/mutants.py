#!/usr/bin/python3 -I
"""Planted faults for `tgos-failed-updates unfinalized` and its drop-in (KI-116, D-089, E-178). Each fault changes one place in a copy of
image/files; tests/test_unfinalized_trigger.py must then fail. Run from the repository's root:

    python3 -I evidence/fixes/unfinalized-trigger/mutants.py > evidence/fixes/unfinalized-trigger/mutants.txt"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
PROGRAM = "usr/libexec/tgos/tgos-failed-updates"
DROPIN = "usr/lib/systemd/system/greenboot-healthcheck.service.d/20-tgos-unfinalized.conf"

FAULTS = [
    ("clears also when the running deployment is not the default one", PROGRAM,
     "    if default is not True:\n        if default is None:", "    if default is False and False:\n        if default is None:"),
    ("takes an order bootc cannot tell for the default one", PROGRAM,
     "(not queued) if isinstance(queued, bool) else None", "(not queued) if isinstance(queued, bool) else True"),
    ("reads bootc's rollbackQueued the wrong way round", PROGRAM,
     "(not queued) if isinstance(queued, bool) else None", "queued if isinstance(queued, bool) else None"),
    ("clears also when the update started", PROGRAM, "    if ident == expected:\n        return 0", "    if False:\n        return 0"),
    ("takes rpm-ostree's first entry for the default one even when it is a loaded update", PROGRAM,
     'first = next((d for d in deps if d.get("staged") is not True), None)', "first = deps[0] if deps else None"),
    ("clears only greenboot_next_deployment_id", PROGRAM,
     'run(["grub2-editenv", str(GRUBENV), "unset", *TRIGGER], EDITENV_WAIT)',
     'run(["grub2-editenv", str(GRUBENV), "unset", TRIGGER[0]], EDITENV_WAIT)'),
    ("clears boot_counter too", PROGRAM,
     'run(["grub2-editenv", str(GRUBENV), "unset", *TRIGGER], EDITENV_WAIT)',
     'run(["grub2-editenv", str(GRUBENV), "unset", *TRIGGER, "boot_counter"], EDITENV_WAIT)'),
    ("does not make a read-only /boot writable", PROGRAM,
     '        run(["mount", "-o", "remount,rw", "/boot"], EDITENV_WAIT)', "        pass"),
    ("does not make /boot read-only again after a failed write", PROGRAM,
     '    try:\n        run(["grub2-editenv", str(GRUBENV), "unset", *TRIGGER], EDITENV_WAIT)\n    finally:\n        if was is False:',
     '    if True:\n        run(["grub2-editenv", str(GRUBENV), "unset", *TRIGGER], EDITENV_WAIT)\n        if was is False:'),
    ("reads ro as a part of any option, as greenboot does", PROGRAM,
     'return "ro" not in parts[3].split(",")', 'return "ro" not in parts[3]'),
    ("remounts /boot when it is not a mount of its own", PROGRAM, "    if was is False:\n        run([\"mount\", \"-o\", \"remount,rw\"",
     "    if not was:\n        run([\"mount\", \"-o\", \"remount,rw\""),
    ("runs on a system that is not ostree", PROGRAM, "    if not OSTREE_BOOTED.exists():\n        return 0",
     "    if False:\n        return 0"),
    ("takes an empty trigger for one", PROGRAM, 'expected = grub_vars().get(TRIGGER[0], "")\n    if not expected:',
     'expected = grub_vars().get(TRIGGER[0])\n    if expected is None:'),
    ("takes a missing running digest for one", PROGRAM,
     'return ("bootc", ident, (not queued) if isinstance(queued, bool) else None) if isinstance(ident, str) and ident else None',
     'return ("bootc", str(ident), (not queued) if isinstance(queued, bool) else None)'),
    ("says greenboot's own line in the journal", PROGRAM, 'log(4, f"the update {expected[:19]} was not written',
     'log(4, f"FALLBACK BOOT DETECTED! the update {expected[:19]} was not written'),
    ("says nothing when it clears", PROGRAM, '    log(4, f"the update {expected[:19]} was not written',
     '    (lambda *a: None)(4, f"the update {expected[:19]} was not written'),
    ("is silent when bootc cannot tell the order", PROGRAM,
     '        if default is None:\n            log(4,', '        if default is None and False:\n            log(4,'),
    ("names deployments on the rpm-ostree path by image digest, not by checksum as greenboot does", PROGRAM,
     'return "rpm-ostree", me["checksum"], first is me', 'return "rpm-ostree", me.get("container-image-reference-digest"), first is me'),
    ("the drop-in stops the health check when the program fails", DROPIN,
     "ExecStartPre=-/usr/libexec/tgos/tgos-failed-updates unfinalized", "ExecStartPre=/usr/libexec/tgos/tgos-failed-updates unfinalized"),
    ("the drop-in runs it after the check", DROPIN,
     "ExecStartPre=-/usr/libexec/tgos/tgos-failed-updates unfinalized", "ExecStartPost=-/usr/libexec/tgos/tgos-failed-updates unfinalized"),
]


def main() -> int:
    ok = True
    for what, rel, old, new in FAULTS:
        with tempfile.TemporaryDirectory() as tmp:
            files = Path(tmp) / "files"
            shutil.copytree(REPO / "image/files", files)
            p = files / rel
            text = p.read_text()
            if text.count(old) != 1:
                print(f"{what}: the text to change is not in {rel} once")
                ok = False
                continue
            p.write_text(text.replace(old, new))
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_unfinalized_trigger.py"],
                               cwd=REPO, capture_output=True, text=True,
                               env=os.environ | {"TGOS_TEST_IMAGE_FILES": str(files), "PYTHONPATH": str(REPO / "src")})
            last = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr.strip()[-200:]
            caught = r.returncode == 1 and " failed" in last
            ok &= caught
            print(f"{'caught' if caught else 'NOT CAUGHT'}: {what} ({last})")
    print(f"{len(FAULTS)} planted faults: " + ("all caught" if ok else "NOT all caught"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
