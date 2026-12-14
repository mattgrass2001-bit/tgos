"""Breaks src/tgos/bootentries.py (and one unit) in one place at a time and runs tests/test_bootentries.py: every line of the output should name a failed test.
usage: mutations.py TREE_COPY   (a scratch copy, never the work tree)"""
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
SRC = ROOT / "src/tgos/bootentries.py"
UNIT = ROOT / "image/files/usr/lib/systemd/system/tgos-bootentries-finalize.service"
M = [
    ("the entry is --unrestricted (open in spite of a GRUB password)", "--id {KEY_ENTRY_ID} {{\"", "--id {KEY_ENTRY_ID} --unrestricted {{\""),
    ("offered without Secure Boot", 'if [ "${{lockdown}}" = "y" -a -f', 'if [ -f'),
    ("offered without the key file", ' -a -f "{here}/../../{KEY_FILE_NAME}" ]', ' ]'),
    ("offered without MokManager", ' -a -f "{here}/mmx64.efi" -a -f', ' -a -f'),
    ("only upstream's variable (empty in Fedora's GRUB)", 'here = "${fw_path}${cmdpath}"', 'here = "${cmdpath}"'),
    ("somebody's own fallback is overwritten", "'if [ -z \"${fallback}\" ]; then',", "'if [ -z \"\" ]; then',"),
    ("no restart after MokManager", "if boot; then reboot; fi", "boot"),
    ("restart although MokManager could not be started", "if boot; then reboot; fi", "boot; reboot"),
    ("a second Esc is not waited for", "\"\\t\\tuntil sleep --interruptible 1; do echo -n '.'; done\",", "\"\\t\\tsleep --interruptible 1\","),
    ("time over starts MokManager", "if ! sleep --interruptible {KEY_WAIT_SECONDS}; then", "if sleep --interruptible {KEY_WAIT_SECONDS} || true; then"),
    ("a text line is too long", "without a password. Take a photo of the steps:\",", "without a password. Take a photo of the steps, please:\","),
    ("two more lines: GRUB's error scrolls off an 80x25 screen", "    \"choose another entry in the boot menu.\",\n", "    \"choose another entry in the boot menu.\",\n    \"\",\n    \"\",\n"),
    ("the steps in another order", "    \"  1. Blue screen: press any key within 10 seconds\",\n    \"  2. Enroll key from disk\",\n", "    \"  1. Enroll key from disk\",\n    \"  2. Blue screen: press any key within 10 seconds\",\n"),
    ("the file is written into /boot without an EFI partition", "if not os.path.ismount(esp):", "if False:"),
    ("a read-only partition is not respected", "if is_readonly(esp):", "if False:"),
    ("the temporary file stays after an error", "                tmp.unlink()", "                pass"),
    ("written again although equal", "if have == want:", "if False:"),
    ("the old file is lost when the disk is full", "with open(tmp, \"wb\") as f:", "with open(path, \"wb\") as f:"),
    ("an error fails the service", "    except (OSError, BootEntriesError) as exc:\n        return result(\"failed\", str(exc))", "    except ZeroDivisionError as exc:\n        return result(\"failed\", str(exc))"),
    ("/etc before the image's own copy", "(Path(\"usr\") / KEY_SOURCE_REL, KEY_SOURCE_REL)", "(KEY_SOURCE_REL, Path(\"usr\") / KEY_SOURCE_REL)"),
    ("anything counts as a certificate", "if data[:2] == b\"\\x30\\x82\" and int.from_bytes(data[2:4], \"big\") == len(data) - 4:", "if True:"),
    ("the running image's key instead of the next start's", "[Path(d.root) for d in deps[:1] if d.root] + [running_root]", "[running_root] + [Path(d.root) for d in deps[1:2] if d.root]"),
    ("the key file is written without a TGOS block", "    if block:\n        res.key_file", "    if True:\n        res.key_file"),
    ("dry run writes", "        if dry_run:\n            return result(\"missing\"", "        if False:\n            return result(\"missing\""),
    ("the key entry counts as a General entry", "[e for e in held if e[\"id\"].startswith(ENTRY_ID_PREFIX)]", "held"),
    ("nothing in the journal when it was not written", "k[\"state\"] in (\"written\", \"failed\")", "k[\"state\"] in (\"written\",)"),
    ("unit: Requires instead of Wants", "WantsMountsFor=/boot/efi", "RequiresMountsFor=/boot/efi"),
]
ok = True
for name, old, new in M:
    f = UNIT if name.startswith("unit") else SRC
    text = f.read_text()
    assert text.count(old) == 1, (name, text.count(old))
    f.write_text(text.replace(old, new))
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_bootentries.py"], cwd=ROOT, capture_output=True, text=True,
                           env={**os.environ, "PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1"})
    finally:
        f.write_text(text)
    failed = sorted(set(re.findall(r"^FAILED tests/test_bootentries\.py::([\w]+)", r.stdout, re.M)))
    ok &= bool(failed)
    print(f"{'caught ' if failed else 'MISSED '} {name}: {', '.join(failed)}", flush=True)
r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_bootentries.py"], cwd=ROOT, capture_output=True, text=True,
                   env={**os.environ, "PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1"})
print("unchanged copy:", r.stdout.strip().splitlines()[-1])
sys.exit(0 if ok else 1)
