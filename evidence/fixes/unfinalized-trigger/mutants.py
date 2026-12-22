#!/usr/bin/python3 -I
"""Planted faults for `tgos-failed-updates unfinalized` and its drop-in (KI-116, D-089, E-178), and for the order of the echoed answer
(E-170's lab run, case 1). Each fault changes one place in a copy of image/files; tests/test_unfinalized_trigger.py (the last two:
tests/test_failed_updates.py) must then fail. Run from the repository's root:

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

# The clear and its message, as they stand in the program (read from it, so that the fault below moves the message in front).
_P = (REPO / "image/files" / PROGRAM).read_text()
_S = _P.index("    clear_trigger()\n    log(4, f\"greenboot's trigger names")
CLEAR_THEN_SAY = _P[_S:_P.index('KI-116, D-089)")\n    return 0', _S) + len('KI-116, D-089)")\n    return 0')]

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
     'found = "ro" not in parts[3].split(",")', 'found = "ro" not in parts[3]'),
    ("remounts /boot when it is not a mount of its own", PROGRAM, "    if was is False:\n        run([\"mount\", \"-o\", \"remount,rw\"",
     "    if not was:\n        run([\"mount\", \"-o\", \"remount,rw\""),
    ("runs on a system that is not ostree", PROGRAM, "    if not OSTREE_BOOTED.exists():\n        return 0",
     "    if False:\n        return 0"),
    ("takes an empty trigger for one", PROGRAM, 'expected = env.get(TRIGGER[0], "")\n    if not expected:',
     'expected = env.get(TRIGGER[0])\n    if expected is None:'),
    ("takes a missing running digest for one", PROGRAM,
     'return ("bootc", ident, (not queued) if isinstance(queued, bool) else None) if isinstance(ident, str) and ident else None',
     'return ("bootc", str(ident), (not queued) if isinstance(queued, bool) else None)'),
    ("says greenboot's own line in the journal", PROGRAM, "    log(4, f\"greenboot's trigger names {expected[:19]} as the next start, but {ident[:19]} runs",
     "    log(4, f\"FALLBACK BOOT DETECTED! greenboot's trigger names {expected[:19]} as the next start, but {ident[:19]} runs"),
    ("says nothing when it clears", PROGRAM, "    log(4, f\"greenboot's trigger names {expected[:19]} as the next start, but {ident[:19]} runs",
     "    (lambda *a: None)(4, f\"greenboot's trigger names {expected[:19]} as the next start, but {ident[:19]} runs"),
    ("is silent when bootc cannot tell the order", PROGRAM,
     '        if default is None:\n            log(4,', '        if default is None and False:\n            log(4,'),
    ("names deployments on the rpm-ostree path by image digest, not by checksum as greenboot does", PROGRAM,
     'return "rpm-ostree", me["checksum"], first is me', 'return "rpm-ostree", me.get("container-image-reference-digest"), first is me'),
    ("clears while greenboot counts failed starts", PROGRAM, '    if env.get("boot_counter", "") != "":', "    if False:"),
    ("takes the first /boot line of /proc/mounts, as greenboot 0.16.4 and 0.16.6 do", PROGRAM,
     '            found = "ro" not in parts[3].split(",")', '            found = "ro" not in parts[3].split(",") if found is None else found'),
    ("says it cleared before the write", PROGRAM, CLEAR_THEN_SAY, CLEAR_THEN_SAY.replace("    clear_trigger()\n", "", 1).replace(
        'KI-116, D-089)")\n    return 0', 'KI-116, D-089)")\n    clear_trigger()\n    return 0')),
    ("the drop-in is not ordered after tgos-bootentries.service", DROPIN, "After=tgos-bootentries.service", "After=local-fs.target"),
    ("the drop-in stops the health check when the program fails", DROPIN,
     "ExecStartPre=-/usr/libexec/tgos/tgos-failed-updates unfinalized", "ExecStartPre=/usr/libexec/tgos/tgos-failed-updates unfinalized"),
    ("the drop-in runs it after the check", DROPIN,
     "ExecStartPre=-/usr/libexec/tgos/tgos-failed-updates unfinalized", "ExecStartPost=-/usr/libexec/tgos/tgos-failed-updates unfinalized"),
    # E-170's lab run, case 1 (tests in tests/test_failed_updates.py)
    ("the echoed answer is not flushed", PROGRAM, "        print(answer, flush=True)", "        print(answer)"),
    ("back does not flush before pkexec", PROGRAM, "    sys.stdout.flush()                                      # what was said so far", "    pass  # what was said so far"),
]
LOG_ORDER = {"the echoed answer is not flushed", "back does not flush before pkexec"}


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
            tests = "tests/test_failed_updates.py" if what in LOG_ORDER else "tests/test_unfinalized_trigger.py"
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", tests],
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
