"""TGOS's add-on for the installer: the question that a blue screen (shim's MokManager) asks after the restart, and the answers.

The question comes at a moment when nothing on the screen says what to do, and it wants a password that a person cannot know: the first person who installed TGOS on a real PC did not,
and TGOS did not start (2026-12-10, DEVELOPMENT.md E-063). So the installer says it while there is still time to write it down: the graphical one on a page after "Reboot System"
(gui/spokes/kernel_key.py), the text one before the installation starts (tui/spokes/kernel_key.py; nothing of ours can follow its last page).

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
