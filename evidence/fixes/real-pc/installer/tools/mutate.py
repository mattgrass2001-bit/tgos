#!/usr/bin/env python3
"""mutate.py TREE SCRATCH: would the tests notice? Puts one fault at a time into a copy of the installer's files and runs the tests on it. Every line must say "noticed"."""
import pathlib
import shutil
import subprocess
import sys

tree, scratch = map(pathlib.Path, sys.argv[1:])
KS, PAGE = "image/installer/", "image/installer/product/usr/share/anaconda/addons/org_tgos_kernel_key/"
PASSWORD = "image/installer/product/usr/share/anaconda/addons/org_tgos_user_password/tui/spokes/user_password.py"
CONF = KS + "product/etc/anaconda/conf.d/90-tgos.conf"
T1, T2 = "tests/test_installer.py", "tests/test_interactive_iso.py"
FAULTS = [
    ("chronyd keeps rtcsync", KS + "clock.ks", "s/^[[:space:]]*rtcsync/#&/; ", "", T1),
    ("chronyd may step only three times", KS + "clock.ks", "/makestep 1.0 -1/' /etc", "/&/' /etc", T1),
    ("the kernel's sync mode is not ended", KS + "clock.ks", 'date -s "@$(date +%s.%N)" >/dev/null\n', ":\n", T1),
    ("chronyd is not stopped", KS + "clock.ks", "\nsystemctl stop chronyd\n", "\n", T1),
    ("a program that the installer does not have", KS + "clock.ks", "\nsystemctl stop chronyd\n", "\ntimeout 30 systemctl stop chronyd\n", T1),
    ("hwclock without the time zone (as Anaconda does it)", KS + "clock.ks", "  TZ=$ZONE hwclock", "  hwclock", T1),
    ("nobody knows the time, and the chip is written as if somebody did", KS + "clock.ks", 'if [[ "$MODE" == LOCAL && -z "$by" ]]', 'if false', T1),
    ("nobody knows the time, and the chip goes back to the start of the installer", KS + "clock.ks", 'date -s "@$(( start + $(up) ))"', 'date -s "@$start"', T1),
    ("a clock that Anaconda has put forward counts as set by somebody", KS + "clock.ks", " && (( boot < made - 900 || boot > made ))", "", T1),
    ("network time is not looked at", KS + "clock.ks", '&& by="it comes from the network"', "", T1),
    ("a clock set by hand is not noticed", KS + "clock.ks", 'then by="somebody has set it"; fi', 'then :; fi', T1),
    ("a PC without Windows gets local time too", KS + "clock.ks", '[[ "$MODE" == LOCAL ]] || { MODE=UTC; ZONE=UTC0; }', ':', T1),
    ("a chip that cannot be written stops the installation", KS + "clock.ks", "%post --nochroot --log", "%post --nochroot --erroronfail --log", T1),
    ("the unattended ISO does not get the clock section", "lab/image-iso.sh", '$(cat "$KS/clock.ks" ', '$(cat ', T1),
    ("a later TGOS section can stop the installation before the clock is right", "lab/image-iso.sh", '"$KS/clock.ks" "$KS/shared-efi.ks" "$KS/protected-kargs.ks"', '"$KS/shared-efi.ks" "$KS/protected-kargs.ks" "$KS/clock.ks"', T1),
    ("the key file lands below an EFI partition that is not mounted", KS + "interactive.ks", "if ! mountpoint -q /boot/efi; then", "if false; then", T1),
    ("another name for the key file", KS + "interactive.ks", "FILE=/boot/efi/TGOS-KERNEL-KEY.cer", "FILE=/boot/efi/TGOS-KERNEL-KEY.der", T1),
    ("an older key file stays", KS + "interactive.ks", 'cmp -s "$KEY" "$FILE" ||', '[ -e "$FILE" ] ||', T1),
    ("a missing key file stops the installation", KS + "interactive.ks", "%post --log=/root/tgos-ks-key-file.log", "%post --erroronfail --log=/root/tgos-ks-key-file.log", T1),
    ("another password in the installer than on the page", KS + "interactive.ks", r"printf 'universalblue\nuniversalblue\n'", r"printf 'bazzite\nbazzite\n'", T1),
    ("no desktop after an installation in text mode", KS + "interactive.ks", "\nxconfig --startxonboot\n", "\n", T1),
    ("a TGOS fragment answers a question in the interactive installer", KS + "clock.ks", "\n%pre\n", "\ntimezone Europe/Berlin\n%pre\n", T1),
    ("users may have no password again", CONF, "user (quality 1, length 6)", "user (quality 1, length 6, empty)", T1),
    ("no rule for the passphrase of the disk", CONF, "    luks (quality 1, length 6)\n", "", T1),
    ("the page comes for any key", PAGE + "kernel_key.py", "return bool(key) and key in read(", "return bool(key) and b'' != read(", T1),
    ("the page comes without a key in the system", PAGE + "kernel_key.py", "return bool(key) and key in", "return key in", T1),
    ("a wrong answer on the page", PAGE + "kernel_key.py", '("Enroll the key(s)?", "Yes")', '("Enroll the key(s)?", "No")', T1),
    ("a fault of the page is not caught", PAGE + "gui/spokes/kernel_key.py", "except Exception:", "except KeyError:", T1),
    ("the page waits for ever", PAGE + "gui/spokes/kernel_key.py", "            GLib.timeout_add_seconds(MINUTES * 60, self._leave)\n", "", T1),
    ("the button works at once (double click)", PAGE + "gui/spokes/kernel_key.py", "        self.window.set_may_continue(False)\n", "", T1),
    ("without a question the page stays", PAGE + "gui/spokes/kernel_key.py", "GLib.idle_add(self._leave)", "pass", T1),
    ("the page comes in an automatic installation", PAGE + "gui/spokes/kernel_key.py", "None if flags.automatedInstall else SummaryHub", "SummaryHub", T1),
    ("the page comes before the installation", PAGE + "gui/spokes/kernel_key.py", "priority = 100", "priority = -100", T1),
    ("the layout file has another name for the box", PAGE + "gui/spokes/kernel_key.glade", 'id="kernelKey-action_area"', 'id="kernelKey-area"', T1),
    ("text mode: after the last page, where nobody sees it", PAGE + "tui/spokes/kernel_key.py", "priority = -1 ", "priority = 1 ", T1),
    ("text mode: waits in an automatic installation", PAGE + "tui/spokes/kernel_key.py", "return flags.automatedInstall or not flags.ksprompt or not", "return not", T1),
    ("text mode: any word starts the installation", PAGE + "tui/spokes/kernel_key.py", "        if key:\n            return key if key == Prompt.QUIT else InputState.DISCARDED\n", "", T1),
    ("text mode: nobody is asked for the missing password", PASSWORD, "self.input_required = bool(names)", "self.input_required = names = False", T1),
    ("text mode: one can go on without a password", PASSWORD, "return key if key == Prompt.QUIT else InputState.DISCARDED", "return key", T1),
    ("text mode: an empty password is taken", PASSWORD, "if user.name and not user.password]", "if user.name and user.password is None]", T1),
    ("text mode: the password is not saved", PASSWORD, "        set_user_list(USERS.get_proxy(), self._users)\n", "", T1),
    ("text mode: the page about the password shows up without a reason", PASSWORD, "        if self.input_required:\n            super().show_all()", "        super().show_all()", T1),
    ("text mode: the password page comes after the installation has started", PASSWORD, "priority = -2 ", "priority = 2 ", T1),
    ("text mode: the password page waits in an automatic installation", PASSWORD, "return flags.automatedInstall or not flags.ksprompt", "return False", T1),
    ("the files do not reach the medium", "lab/iso-interactive-finish.sh", 'cp -r "$PRODUCT/." "$W/product/"\n', "", T2),
    ("the files keep the rights of the checkout", "lab/iso-interactive-finish.sh", 'find "$W/product" -type f -exec chmod 0644 {} +', "true", T2),
    ("leftovers of a test run reach the medium", "lab/iso-interactive-finish.sh", "-name __pycache__ -prune -exec rm -rf {} +", "-name __pycache__ -prune", T2),
    ("a link reaches the medium", "lab/iso-interactive-finish.sh", '[[ -z "$(find "$W/product" ! -type d ! -type f)" ]]', "true", T2),
]
bad = 0
for name, file, old, new, test in FAULTS:
    copy = scratch / "mutant"
    if copy.exists():
        shutil.rmtree(copy)
    for part in ("image/installer", "lab", "tests", "docs"):
        shutil.copytree(tree / part, copy / part, symlinks=True, ignore=shutil.ignore_patterns("__pycache__", "host-container"))
    p = copy / file
    text = p.read_text()
    assert old in text, (name, file, old)
    p.write_text(text.replace(old, new))
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "--tb=no", test], cwd=copy, capture_output=True, text=True,
                       env={"PATH": "/usr/bin:/bin:/usr/sbin", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(tree / "src"), "HOME": "/root"})
    noticed = r.returncode == 1
    bad += not noticed
    who = next((line.split("::")[1].split(" ")[0] for line in r.stdout.splitlines() if line.startswith(("FAILED", "ERROR"))), "")
    print(f"{'noticed    ' if noticed else 'NOT NOTICED'}  {name}  [{who}]", flush=True)
print(f"{len(FAULTS)} faults, {bad} not noticed")
sys.exit(bool(bad))
