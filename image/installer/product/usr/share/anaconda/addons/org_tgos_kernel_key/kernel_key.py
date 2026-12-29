"""TGOS's add-on for the installer: the question that a blue screen (shim's MokManager) asks after the restart, and the answers.

The question comes at a moment when nothing on the screen says what to do, and it wants a password that a person cannot know: the first person who installed TGOS on a real PC did not,
and TGOS did not start (2026-12-10, DEVELOPMENT.md E-063). So the installer says it while there is still time to write it down: the graphical one on a page after "Reboot System"
(gui/spokes/kernel_key.py), the text one before the installation starts (tui/spokes/kernel_key.py; nothing of ours can follow its last page).
When Secure Boot is off, no question comes; the same pages then say how to turn it on without locking TGOS out (OFF_*).

This file has the facts and the words for both, and needs nothing of Anaconda."""
import os

# image/installer/interactive.ks queues the key with this password. Universal Blue publishes it, it is not a secret.
PASSWORD = "universalblue"

# What the screens say, and the answer. On the first three the wrong answer is marked at first.
STEPS = (("Perform MOK management", "Enroll MOK"),
         ("[Enroll MOK]", "Continue"),
         ("Enroll the key(s)?", "Yes"),
         ("Password:", PASSWORD),
         ("Perform MOK management", "Reboot"))
HOW = ("Use the arrow keys and Enter. On the first three screens the wrong answer is marked at first: press the down arrow once, then Enter. "
       "The password does not appear while you type it. The keys are those of a US keyboard: on a French one, press Q for the letter a.")

EFIVARS = "/sys/firmware/efi/efivars"
MOK_NEW = "MokNew-605dab50-e046-4300-abb6-3dd810dd8b23"             # what shim will ask at the next start
SECURE_BOOT = "SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c"
KEY = "etc/pki/akmods/certs/akmods-ublue.der"                       # in the installed system


def read(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return b""


def key_is_queued(sysroot="/mnt/sysroot", efivars=EFIVARS):
    """Will the question come? Only if the key of the installed TGOS is in the request that the firmware has stored."""
    key = read(os.path.join(sysroot, KEY))
    return bool(key) and key in read(os.path.join(efivars, MOK_NEW))


def secure_boot(efivars=EFIVARS):
    """Is Secure Boot on? (four bytes of attributes, then the value)"""
    return read(os.path.join(efivars, SECURE_BOOT))[4:] == b"\x01"


def secure_boot_off(efivars=EFIVARS):
    """Does the firmware say that Secure Boot is off? Only a variable that can be read and says 0 counts: without it (an old PC without
    UEFI, or variables that cannot be read) nothing is said."""
    return read(os.path.join(efivars, SECURE_BOOT))[4:] == b"\x00"


# Secure Boot is off during the installation: no key is queued, so no blue screen comes, and TGOS starts with NOT_MET (SB-1). Turning
# Secure Boot on before the key is trusted makes TGOS fail to start. The order of docs/install-and-recovery.md section 7.2, steps 2 to 5.
OFF_TITLE = "SECURE BOOT IS OFF"
OFF_INTRO = ("Secure Boot is off on this PC. TGOS starts, but until Secure Boot is on, it does not meet the anti-cheat requirements of games such as Fortnite, "
             "and some drivers, such as NVIDIA's, load only in General mode (boot menu). Turn Secure Boot on in this order, or TGOS does not start:")
OFF_STEPS = ("After the first start, open Terminal from the start menu and type: ujust enroll-secure-boot-key (it asks for your password).",
             "Restart. A blue screen asks whether the PC may trust TGOS's key. Answer as below. (If it does not come, the PC trusts the key already.)",
             "Start TGOS, type in Terminal: systemctl reboot --firmware-setup. Turn Secure Boot on there, and save.")
OFF_BITLOCKER = "If Windows with BitLocker is on this PC, have its BitLocker recovery key ready before you change a firmware setting."
