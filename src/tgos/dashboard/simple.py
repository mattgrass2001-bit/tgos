"""The simple view of the dashboard: the same results as the Advanced view, in everyday words (D-325). GTK-free; app.py draws it.

It computes no status. Everything comes from the view-model that the Advanced view shows, and it keeps three promises, each with a test:
 * it is never milder than the verdict: green only where the verdict is green, and every failed or unclear check that counts is named or counted here;
 * an advice is never cut: a sentence of the policy engine that this module has no plain words for is shown as it is;
 * a check, note or message that it does not know is shown in its technical words, not left out.
The words for the checks that count are those of `tgos why` (tgos.whygame), the words for K-11, K-12, K-13, K-14, K-15 and SB-5 those of plain.py."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from .. import games as _games
from .. import whygame
from ..policy import measured
from ..policy.checks import BITLOCKER_NOTE, IMA_NEEDED, KEPT_BESIDE, KEPT_BLOCKED, PART_OF_THE_KERNEL, REMEDIATION, REMOVE_OTHERS, SB5_NO_UEFI_CA_2023, STATE_NOT_IN_EFFECT
from ..status import accounts
from . import plain
from .model import CheckRow, DashboardModel, SourceView, fmt_age, not_green
from .updates import PROJECT

PAGES = ("overview", "games", "updates", "problems")       # the pages of this view; the others are for the Advanced view
ADVANCED_MARK = Path("tgos/dashboard-advanced")            # below the settings folder: this person chose the Advanced view

AGAIN = "Check now"
TO_PROTECTED = "Restart into Protected Gaming Mode..."
BITLOCKER = "If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too."
BITLOCKER_AGAIN = "If this PC also has Windows, get its BitLocker recovery key first here too, and keep an encrypted disk's passphrase ready."
BIOS_HELP = ("The BIOS settings", "Also called firmware setup. Restart the PC and keep tapping Del or F2 as soon as it starts. "
                                  "Some PCs use a different key: check the manual.")
BLUE_HELP = ("The blue screen", "It's the key setup screen, and it shows up once, right after the restart. Take a photo of these lines before you restart. On each of its first three screens, press the down "
                                "arrow once, then Enter: that picks Enroll MOK, Continue and Yes. Then type universalblue and press Enter, and press Enter once more for "
                                "Reboot. You won't see what you type, and the keys are those of a US keyboard: on a French one, press Q for the letter a. If no blue screen shows up, the key is "
                                "usually there already. If you left the blue screen without choosing Enroll MOK, run the command again first.")
BLUE_CHECKS = ("The blue screen", "It's the key setup screen, and it shows up once, right after the restart. The command asks for a password of 8 to 16 characters first: pick one and write it down. Nothing shows while you type it. When the "
                                  "blue screen shows up, press a key within 10 seconds, or the request is dropped. Choose \"Change Secure Boot state\" with the arrow keys. It asks for three "
                                  "characters of your password by their numbers: type each one and press Enter. When it asks \"Enable Secure Boot\" press the down arrow once for Yes, then Enter, and "
                                  "Enter once more for Reboot. The keys are those of a US keyboard.")
TERMINAL_HELP = ("The commands", "Run them in Terminal, which is in the start menu. If sudo asks for your "
                                "password, each character shows as a star. "
                                "If it says that you aren't in the sudoers file, somebody with an administrator's account on this PC has to do it.")
REPORT_HELP = ("Reporting it", f"Go to {PROJECT}/issues and press \"New issue\". Write what happened and what it says here. You need a free GitHub account, and everyone can read what you write.")


MODE_NAMES = {"protected": "Protected Gaming Mode", "general": "General mode"}
UNTIL_NEXT = "It only lasts until the next restart, which takes you back to Protected Gaming Mode."
MODE_WORDS = {
    "protected": "Your PC will start in Protected Gaming Mode, the mode for games that check its security.",
    "general": f"General mode is for working on the system itself. Games that check your PC's security may refuse to start in it. {UNTIL_NEXT}",
}
STAYS_GENERAL = "TGOS stays in it until the security chip (TPM) answers."          # instead of that, when it isn't answering now (KI-535)
ABOUT = ("It shows whether this PC meets the security requirements: what Epic publishes for Easy Anti-Cheat on Linux, plus a few things that only TGOS asks for. TGOS checks this itself. "
         "Whether a game lets you play is up to its publisher and its anti-cheat.")


def advanced_on(home: Path, env=os.environ) -> bool:
    return os.path.lexists(whygame.settings_dir(home, env) / ADVANCED_MARK)


def set_advanced(home: Path, on: bool, env=os.environ) -> None:
    mark = whygame.settings_dir(home, env) / ADVANCED_MARK
    if on:
        mark.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        mark.touch(mode=0o600)
    else:
        mark.unlink(missing_ok=True)


# --- what to do, in plain words (`...`: a command to type; app.py draws it in another letter) ---------------------------------------------------------------------------------------------------------------

RESTART = "Restart into Protected Gaming Mode, the normal start of TGOS."
GUIDE = f"{PROJECT}/blob/main/docs/install-and-recovery.md"
MBR2GPT = "https://learn.microsoft.com/windows/deployment/mbr-to-gpt"
RESTORE = ("The normal start of TGOS has lost a protection setting, and a restart alone doesn't bring it back. In Terminal, run `ujust tgos-restore-parameters`. "
           "Then restart.")
BOOT_PROGRAM_NEWER = ("The service that checked this PC doesn't know this boot program. If your TGOS version is new, it may not know that version yet: have the PC checked "
                      "again later. If it does know your version:")
RESTORE_IF = ("Restart the PC normally. If this comes back, the normal start of TGOS has lost a protection setting: in Terminal, run `ujust tgos-restore-parameters`. Then "
              "restart.")
IOMMU_BIOS = "Turn on the memory protection in the BIOS settings: it's called VT-d, AMD-Vi or IOMMU."
START_FILES = "Start TGOS normally, without a boot menu or boot program of your own. If that doesn't help, run `sudo bootupctl update` in Terminal, then restart."
START_AGAIN = "Restart the PC normally."
REPORT = "If this comes back, report it to TGOS."
PRINTED = "Include what `sudo tgos status --json` prints in Terminal."
AFTER = f"{START_AGAIN} If this comes back, a program may have changed the record after the start. Report it to TGOS. {PRINTED}"
NO_RECORD = "TGOS can only check this once the problem with the record of the PC's start is fixed."
NO_CHIP = "TGOS can only check this once the security chip (TPM) works."                  # ... when that is the reason why there is no record
OLD_START = ("This PC started the old way, which the BIOS settings call CSM or Legacy. Secure Boot needs the new way, UEFI, and a TGOS that was installed the old way can't start with it. So TGOS has to be "
             "installed again. First save your files on another disk, those of Windows too. If a Windows on this PC was installed the old way as well, leave CSM on for now: that Windows doesn't start without "
             f"it. If it has a disk of its own, convert it with Microsoft's tool mbr2gpt. Microsoft shows how: {MBR2GPT}. If it's on the same disk as TGOS, the tool refuses: change nothing, and ask for help "
             f"first at {PROJECT}/issues. If there's no such Windows, or once it's converted, turn off CSM in the BIOS settings, start the PC from your TGOS stick and choose its entry with UEFI in its name. "
             f"The guide shows how to install: {GUIDE}#2-install-from-the-iso")
BOOT_ORDER = "Restart. If this comes back, run `sudo bootupctl update` in Terminal, and make sure in the BIOS settings that TGOS comes first in the boot order."

ENFORCE = "The PC's firmware has to enforce it."

# The policy engine's fixed sentences. The key is the sentence itself: when it changes there, it is shown as it is until somebody gives it plain words here.
SENTENCES = {
    REMEDIATION["lockdown"]: RESTART,
    REMEDIATION["kexec"]: RESTART,
    REMEDIATION["iommu_restart"]: RESTART,
    REMEDIATION["iommu"]: f"{IOMMU_BIOS} Then restart into Protected Gaming Mode, the normal start of TGOS.",
    REMEDIATION["iommu_fw"]: f"{IOMMU_BIOS} Then restart.",
    REMEDIATION["fw_dma"]: "The PC's firmware says that its own memory protection is off. Turn on \"Kernel DMA Protection\" or \"Pre-boot DMA Protection\" in the BIOS "
                           "settings, and VT-d or AMD-Vi.",
    REMEDIATION["no_cmdline"]: NO_RECORD,
    REMEDIATION["sha256_bank"]: "The security chip works, but the PC's firmware doesn't record the start in the form that's needed. Turn on the \"SHA-256 PCR bank\" in the "
                                "BIOS settings (under TPM, Security Device or Trusted Computing), or install the newest BIOS.",
    REMEDIATION["key_proof_missing"]: "Update TGOS to version 0.9 or newer on the PC that's being checked. You don't need to change anything else.",
    REMEDIATION["key_proof_failed"]: "Check this PC again. If it fails again, update TGOS, and install the newest BIOS from the maker of the board or PC. If it still fails, "
                                     "tell the people who run the check the name of the security chip and what's written here.",
    REMEDIATION["no_log"]: "Shut the PC down completely and start it again. If that doesn't help, make sure in the BIOS settings that the TPM is on and that the PC starts in UEFI mode, not CSM "
                           "or Legacy. Then install the newest BIOS.",
    REMEDIATION["log_mismatch"]: "Restart once, without opening the BIOS settings or a boot menu. If this comes back after every restart, there's a fault in the PC's own firmware: "
                                 "install the newest BIOS. On an AMD PC that offers both, choose \"AMD fTPM\" and not \"Pluton\" in the BIOS settings.",
    REMEDIATION["log_gap"]: "Restart once, without opening the BIOS settings or a boot menu. If this comes back after every restart, the PC's own firmware most likely leaves "
                            "something out of the record. Install the newest BIOS. On an AMD PC that offers both, choose \"AMD fTPM\" and not \"Pluton\" in the BIOS settings. "
                            "Report it to the PC's maker.",
    REMEDIATION["pcrs_unreadable"]: "Make sure in the BIOS settings that the TPM is on, and its \"SHA-256 PCR bank\" too. Then restart.",
    REMEDIATION["unsigned_module"]: "Find out which driver was loaded without a valid signature: think about what you installed lately that comes with its own driver. In Terminal, "
                                    "`grep -l E /sys/module/*/taint` names such a driver while it's loaded. Remove it, or the program that loads it. Then restart.",
    REMEDIATION["secureboot"]: "In Terminal, run `ujust enroll-secure-boot-key`. Restart, and confirm the key on the blue screen. Without this step TGOS won't start with "
                               "Secure Boot on. Only then turn on Secure Boot in the BIOS settings, with the standard (Microsoft) keys. Until it's on, Protected Gaming Mode doesn't load "
                               "some drivers, such as NVIDIA's and the Xbox wireless adapter's. General mode does.",
    REMEDIATION["bios_start"]: OLD_START,
    REMEDIATION["bios_start_too"]: OLD_START,                        # the same words, so that the page says "same step as above"
    REMEDIATION["pk_test_key"]: "The main key of this PC's Secure Boot is a test key that's publicly known. With it, someone who has administrator rights on this PC could add Secure Boot "
                                "keys of their own. Install the newest BIOS from the board's maker, or ask the maker for one that replaces this key. Until then the result stays the same: TGOS would notice a start with a key like that.",
    REMEDIATION["tpm"]: "Turn on the TPM 2.0 in the BIOS settings. It's also called Intel PTT or AMD fTPM.",
    REMEDIATION["tpm_silent"]: "The BIOS says this PC has a security chip (TPM), but it isn't answering. Shut the PC down completely, then start it again. If that doesn't help, make sure in the BIOS "
                               "settings that the TPM 2.0 is on (it's also called Intel PTT or AMD fTPM), and install the newest BIOS. If the chip worked until the last TGOS update, "
                               "go back to the version before it, on the Updates page. If the PC has no TPM 2.0 chip, General mode is the way to use TGOS on it.",
    REMEDIATION["sbat"]: "Install TGOS updates, and run `fwupdmgr update` in Terminal.",
    REMEDIATION["no_mark_general"]: RESTART,
    REMEDIATION["no_mark"]: RESTORE_IF,
    REMEDIATION["files_withdrawn"]: "Install TGOS updates, then restart. If you went back to this version from a newer one, `ujust tgos-updates status` in Terminal shows the command that loads the newer one again.",
    REMEDIATION["files_unreadable"]: "This says nothing about the files on this PC: the list of TGOS versions that they're compared with is damaged. Install TGOS updates, then restart. "
                                     "If this comes back, the next update after that one replaces the damaged list. If you pinned an older version, the damaged list can be that one's.",
    REMEDIATION["files_not_reached"]: "This says nothing about the start files themselves. What to do stands at the other failed checks: once they pass, TGOS compares the files.",
    REMEDIATION["verifier_files_unreadable"]: "This says nothing about the files on this PC: the service's list of TGOS versions is damaged. Whoever runs the service has to replace it. "
                                              "Check again later.",
    REMEDIATION["verifier_files_part_unreadable"]: "The service's list of TGOS versions is damaged in one place. Whoever runs the service has to replace it. If this comes back after that:",
    REMEDIATION["files_part_unreadable"]: "The list of TGOS versions that this check compares with is damaged in one place. Install TGOS updates, then restart. If this comes back:",
    REMEDIATION["files_not_listed"]: "The service that checked this PC doesn't know these start files. If your TGOS version is new, it may not know that version yet: have the PC checked again "
                                     "later. If it does know your version:",
    REMEDIATION["grub_not_listed"]: BOOT_PROGRAM_NEWER,
    REMEDIATION["shim_not_listed"]: BOOT_PROGRAM_NEWER,
    REMEDIATION["shim_newer"]: "This can happen after you go back to an older version. Start the newest installed version again, or install TGOS's updates. If you didn't go back: in "
                              "Terminal, `sudo bootupctl update` puts this version's boot program where the PC starts from, and `sudo bootupctl status` shows which one is there. Then restart. "
                              "If this comes back after that:",
    REMEDIATION["no_record"]: "Install TGOS updates and restart normally. Then have the PC checked again. If that doesn't help, report it to TGOS.",
    REMEDIATION["no_import_word"]: RESTORE,
    REMEDIATION["old_grub"]: "In Terminal, `sudo bootupctl update` puts the newer boot program where the PC starts from, and `sudo bootupctl status` shows which one is there. Then restart.",
    SB5_NO_UEFI_CA_2023.strip(): "If that changes nothing: this PC's firmware lacks a newer Secure Boot certificate, and the new boot program may need it. On many PCs that also run Windows, "
                                 "Windows Update installs it. In TGOS, `fwupdmgr refresh` and then `fwupdmgr update` in Terminal can install it, and a newer BIOS can include it.",
    REMEDIATION["mok"]: "Remove the key that TGOS doesn't know, and only that one: without the keys of Fedora and Universal Blue, TGOS won't start with Secure Boot on. You, or a program "
                        "such as a driver's installer, added it. In Terminal, `mokutil --export` saves all added keys as files, and `sudo mokutil --delete FILE` marks one for removal. "
                        "If this PC's disk is encrypted, have its passphrase ready first: the next start may ask for it. "
                        f"The guide shows how to find the right file, and what to do on the blue screen: {GUIDE}#73-removing-an-extra-secure-boot-key-sb-3",
    REMEDIATION["mok_unread"]: f"{START_AGAIN} {REPORT} {PRINTED} Don't delete a key because of this.",
    KEPT_BLOCKED: "",                                             # the note itself says so
    PART_OF_THE_KERNEL: "",                                       # the same
    KEPT_BESIDE: "",
    REMOVE_OTHERS.strip(): "Another start option was added too, and the Advanced view names it. If you don't need it, `sudo rpm-ostree kargs --delete=NAME` in Terminal removes it. Then restart.",
    REMEDIATION["bpf"]: "Use TGOS's own kernel. If you added the start option lsm= yourself, remove it.",
    REMEDIATION["measured"]: START_FILES,
    REMEDIATION["tamper"]: AFTER,
    REMEDIATION["tamper"] + IMA_NEEDED: f"{START_AGAIN} If this comes back, TGOS can't seal the record when the system starts. A start option that was added can be the reason: "
                                        f"`sudo rpm-ostree kargs --delete=NAME` in Terminal removes it, with the option in place of NAME. Then restart. If that doesn't help, report it to TGOS. {PRINTED}",
    STATE_NOT_IN_EFFECT: f"{START_AGAIN} It's nothing you changed. {REPORT}",
    BITLOCKER_NOTE: BITLOCKER,
    measured._R_ACTION_ON_PATH: BOOT_ORDER,
    measured._R_BOOT_ATTEMPT: BOOT_ORDER,
    measured._R_AFTER_KERNEL: AFTER,
    measured._R_ANOMALY: f"{START_AGAIN} {REPORT} {PRINTED}",
    measured._R_MOK_MISSING: f"{START_AGAIN} {REPORT}",
    measured._R_PCR9: f"{START_AGAIN} {REPORT}",
    measured._R_DEBUG_MODE: "Turn off the debug mode in the BIOS settings. While it's on, Secure Boot protects nothing.",
    measured._R_PATH: START_FILES,
    measured._R_DIRECT: START_FILES,
    measured._R_NO_LIST: "This says nothing about this PC: the list of accepted boot programs is missing where it was checked. Install TGOS updates, then restart. If a service checked this PC, "
                         "whoever runs the service has to put the list back.",
    measured._R_NOT_GRUB: "Start TGOS through its own boot menu.",
    measured._R_GRUB_UNLISTED: "This can happen after you go back to an older version. Start the newest installed version again, or install TGOS's updates.",
    measured._R_MOKMANAGER: "Restart once. If this comes back at every start, there's still a request waiting to change the Secure Boot keys. In Terminal, `sudo mokutil --revoke-import` and "
                            "`sudo mokutil --revoke-delete` cancel it.",
    measured._R_PRESHIM: "Restart once, without opening the BIOS settings or a boot menu. If this comes back at every start, another program starts before TGOS, for example from a USB "
                         "stick or the network. Remove it, or put TGOS first in the boot order. On some business laptops the PC's own firmware starts one (Absolute or "
                         "Computrace): turn it off in the BIOS settings, under Security. If you can't, this PC can't meet the requirements.",
    measured._R_REVOKED: "A boot program or driver that Microsoft has blocked was part of this start. The Advanced view names it. Take it out of the boot order, or remove the device "
                         "that brings it. Then run `sudo bootupctl update` and `fwupdmgr update` in Terminal, and restart.",
    measured._R_SHIM_VALIDATION: "If this PC's disk is encrypted, have its passphrase ready first: the next start may ask for it. In Terminal, run `sudo mokutil --enable-validation`. "
                                 "Then restart and confirm it on the blue screen.",
    "Boot the distribution-signed kernel through the distribution's Microsoft-signed shim and TGOS's GRUB (the boot menu entries) with Secure Boot enabled and enforced by "
    "the firmware; a kernel or UKI started from a firmware boot entry is not accepted.":
        f"Start TGOS through its own boot menu, with Secure Boot on. {ENFORCE}",
    "Boot only components signed by well-known keys (see Epic's list); custom-signed boot paths are fine for the general boot entry but not for protected play.":
        "Start TGOS with its own start files. Files you signed with your own key don't count here.",
    "Use exactly lockdown=integrity (not confidentiality) on the protected entry.":
        "The start option lockdown=confidentiality was added to TGOS. It has to be lockdown=integrity.",
    "Remove the listed parameters from the default (Protected Gaming Mode) boot entry with sudo rpm-ostree kargs --delete=<parameter>, then reboot.":
        "A start option was added to TGOS that weakens the protection. The Advanced view names it. In Terminal, `sudo rpm-ostree kargs --delete=NAME` removes it. Then restart.",
    "Boot an unchanged TGOS release in Protected Gaming Mode. An initramfs built on this PC is not the release's: `rpm-ostree initramfs --disable` (and `rpm-ostree "
    "initramfs-etc --untrack-all`), then reboot. An encrypted disk that opens with the TPM needs none (KI-135); have its passphrase ready all the same. Name the root file "
    "system by UUID (root=UUID=..., as TGOS's installer does) and leave out initrd=, initrdmem= and a rootfstype= other than btrfs, xfs or ext4 (D-125). A verifier must "
    "know the release: update its TGOS package (data/reference/boot-files.json).":
        "Use an unchanged TGOS version. If this PC builds start files of its own, stop that in Terminal: run `rpm-ostree initramfs --disable`, then "
        "`rpm-ostree initramfs-etc --untrack-all`, then restart. If your disk is encrypted, have its passphrase ready first. The Advanced view says more.",
    "plymouthd (the boot splash) started before the capability drop and normally exits when the login screen appears: run tgos status again after logging in.":
        f"The PC hadn't finished starting yet. Press \"{AGAIN}\".",
    "Restore the measured sysctl values: sudo systemctl restart tgos-protected-sysctl.service, or reboot.":
        "A program changed a protection setting after the start. Restart the PC to set it back.",
    "Update TGOS: tgos 0.1.2 or later writes the boot_id this check needs, then reboot.": "Install TGOS updates, then restart.",
}
# Sentences with something of this PC in them: a pattern and its plain words. What a person has to type is always kept.
NOT_ENFORCED = ("If you already do that, the firmware may say that Secure Boot is on without checking anything, like some MSI boards do. On an MSI board, choose \"Image Execution Policy: Deny Execute\" or "
                "\"Secure Boot Preset: Maximum Security\" in the BIOS settings, whichever it has.")
PATTERNS = tuple((re.compile(p, re.S), to) for p, to in (
    (r"The default boot entry has lost [^\n]+?, and a restart does not bring it back: run ujust tgos-restore-parameters \(or sudo rpm-ostree kargs [^()]*\), then restart\.", RESTORE),
    (r"The boot entry that was started does not have [^\n]+?\. If it was the default start of TGOS: run ujust tgos-restore-parameters \(or sudo rpm-ostree kargs [^()]*\), then "
     r"restart\. On another distribution, add [^\n]+? to the kernel command line\.", RESTORE_IF),
    (r"This start carries no TGOS marker\. If it was the default start of TGOS, its boot entry has lost the protected parameters: run ujust tgos-restore-parameters, then restart\.",
     RESTORE_IF),
    (r"Once an update of this system carries a GRUB with these fixes \(the list names [^()\n]+\), install it\.", "Install TGOS updates."),
    (r"Remove [^\n:]+? from the default boot entry: (?P<cmd>sudo rpm-ostree kargs [^\n]+?), then reboot\.", None),
    (r"Remove [^\n:]+? from TGOS's boot entries: (?P<cmd>sudo rpm-ostree kargs [^\n]+?) \(spelled as 'rpm-ostree kargs' lists it\), then reboot\. TGOS never sets these parameters and "
     r"the protected entry needs none of them\.", None),
    (r"The kernel reads only the last list of blocked drivers\. Add one that names them all: (?P<cmd>sudo rpm-ostree kargs [^\n]+?), then reboot\.",
     "In Terminal, run `{cmd}`. Then restart."),
    (r"The parameter [^\n]+? needs quotes, and a protected start must not have any: [^\n]+? Remove it with (?P<cmd>sudo rpm-ostree kargs [^\n]+?), then reboot\. What it was for, such as "
     r"a laptop workaround, then does not work in Protected Gaming Mode\.",
     "A start option with quotation marks was added to TGOS, and Protected Gaming Mode doesn't allow those. In Terminal, run `{cmd}`. Then restart. If you needed the option to make something work on this PC, that "
     "won't work in Protected Gaming Mode anymore."),
    (r"Unmask the units \((?P<cmd>sudo systemctl unmask [^;)\n]+); remove any systemd\.mask= from the kernel command line\) and reboot into Protected Gaming Mode\.",
     "A part of Protected Gaming Mode was switched off on this PC. In Terminal, run `{cmd}`. If the start option systemd.mask= was added, remove it. Then restart."),
    (r"Reboot into Protected Gaming Mode and check `systemctl status [^`\n]+` and `journalctl -b -u tgos-protected-hardening\.service`\.",
     f"{START_AGAIN} {REPORT}"),
))
OPTION = "A start option was added to TGOS that weakens the protection. In Terminal, run `{cmd}`. Then restart."
_BY_LENGTH = sorted(SENTENCES, key=len, reverse=True)          # one sentence can stand inside a longer one


def advice(text: str) -> tuple[str, bool]:
    """(what to do, whether all of it is in plain words). The parts without plain words stay where they are, in full."""
    parts: list[tuple[str, bool]] = [(text or "", False)]          # (text, it is plain already)

    def swap(find, plain_words):
        out = []
        for s, done in parts:
            if done:
                out.append((s, done))
                continue
            at = 0
            for start, end, m in find(s):
                out += [(s[at:start], False), (plain_words(m), True)]
                at = end
            out.append((s[at:], False))
        return [p for p in out if p[0]]

    def exactly(sentence):
        def find(s):
            i = s.find(sentence)
            while i >= 0:
                yield i, i + len(sentence), None
                i = s.find(sentence, i + len(sentence))
        return find
    for rx, to in PATTERNS:
        parts = swap(lambda s, rx=rx: ((m.start(), m.end(), m) for m in rx.finditer(s)), lambda m, to=to: (to or OPTION).replace("{cmd}", m.groupdict().get("cmd") or ""))
    for sentence in _BY_LENGTH:
        parts = swap(exactly(sentence), lambda _m, sentence=sentence: SENTENCES[sentence])
    all_plain = all(done or not s.strip() for s, done in parts)
    said: list[str] = []
    for s, _done in parts:
        s = s.strip()
        if s and s not in said:                                      # two checks' worth of advice can end in the same step
            said.append(s)
    out = " ".join(said)
    if BITLOCKER in said or needs_the_key(out):                      # once, and before the steps: the page cannot be read in the BIOS
        out = " ".join([BITLOCKER, *(s for s in said if s != BITLOCKER)])
    return out, all_plain


def needs_the_key(do: str) -> bool:
    """A change that can make Windows ask for its BitLocker recovery key: in the BIOS settings, or of the PC's or the TPM's firmware."""
    return "BIOS" in do or "fwupdmgr" in do or "TPM's firmware" in do


# --- what is good to know: checks and notes that do not change the result ---------------------------------------------------------------------

NEWEST_BIOS = "Install the newest BIOS from your PC or board maker's support page."
FWUPD = ("On {} PCs that also run Windows, Windows Update installs it. In TGOS, run `fwupdmgr refresh` and then `fwupdmgr update` in Terminal. If that finds nothing, there's no such "
         "update for this PC yet. A newer BIOS can include it too.")
FWUPD, FWUPD_KEK = FWUPD.format("most"), FWUPD.format("many")
# (check, status): (title, what it means, what to do). A status that is missing here is shown in the check's own words.
CHECKS = {
    ("SB-4", "warn"): ("The PC's list of withdrawn boot programs is old", "Boot programs with known flaws may still run.", "Install TGOS updates, and run `fwupdmgr update` in Terminal."),
    ("IO-2", "warn"): ("The memory protection isn't in its strictest setting", "For a brief moment, a device could still reach memory that it already gave back.", ""),
    ("K-7", "fail"): ("SELinux isn't active", "SELinux limits what each program can access, and someone switched it off. If a program gets taken over, it could do more harm.",
                      "If the start option selinux=0 or enforcing=0 was added to TGOS, `sudo rpm-ostree kargs --delete=NAME` in Terminal removes it. If not, write "
                      "`SELINUX=enforcing` in the file /etc/selinux/config. Then restart. Files that were written while it was off may need new labels."),
    ("K-8", "fail"): ("Programs sit in predictable places in memory", "That makes them easier to attack.",
                      "If you added the start options nokaslr or norandmaps, or changed kernel.randomize_va_space, undo that. Then restart."),
    ("K-9", "warn"): ("Programs can see more of each other than they should", "A limit on what programs can read from each other and from the system isn't set.",
                      "Protected Gaming Mode sets these limits. If you're in it, restart."),
    ("CPU-1", "fail"): ("A protection of the processor is missing", "The processor doesn't have it, or it's switched off.", "If you added the start options nosmep, nosmap or clearcpuid, remove them."),
    ("CPU-1", "warn"): ("This processor doesn't have one newer protection", "It hides where a few of the system's tables are in memory, and many processors from before "
                        "2020 don't have it. TGOS doesn't need it: the two protections that count are on.", ""),
    ("SB-2", "warn"): ("A device was checked with a different kind of key", "While starting up, the PC checked a device, for example a graphics card, with a key that isn't meant for operating systems. "
                       "TGOS itself started the right way. Epic hasn't said whether it accepts that key.", ""),
    ("K-6", "warn"): ("A start option was added to TGOS", "The Advanced view names it and says what it does.",
                      "If you don't need it, `sudo rpm-ostree kargs --delete=NAME` in Terminal removes it. Then restart."),
}
REF_CODE = ("The security chip is missing a security fix", "Two flaws in the chip's software came out in August 2026. Someone with administrator rights on this PC could make the chip "
            "vouch for a key that's not in it, so an anti-cheat may turn this PC away.")
KERNEL_GUARDS = ("Programs may reach parts of the system that TGOS closes", "TGOS keeps parts of the kernel (the core of the system) that no game needs away from ordinary programs.")
LOCKED_PC = ("New devices may not wait while the PC is locked", "When the PC is locked, TGOS holds back most of what someone plugs in, until you unlock it.")
SWITCHED_OFF = "If you did that on purpose, nothing. If not, run `sudo {}.service` in Terminal, then restart."
LIMITS = {f"sysctl.kernel.{n}" for n in ("yama.ptrace_scope", "unprivileged_bpf_disabled", "perf_event_paranoid", "kptr_restrict", "dmesg_restrict")}     # the settings of Protected Gaming Mode that K-9 reads
UNMASK, OPTION_AWAY = "systemctl unmask ", "rpm-ostree kargs --delete-if-present=systemd.mask="
# The warnings about TGOS's own guards, the TPM, the board and its certificates, by the id of the note (guards, tpminfo, ekroca, boardinfo, sbcerts).
NOTES = {
    "KERNEL-GUARDS": (KERNEL_GUARDS[0], f"{KERNEL_GUARDS[1]} Right now, some of that may not work.", f"{START_AGAIN} {REPORT}"),
    "KERNEL-GUARDS-MASKED": (KERNEL_GUARDS[0], f"{KERNEL_GUARDS[1]} Someone switched that off on this PC.", SWITCHED_OFF.format(UNMASK + "tgos-kernel-guards")),
    "KERNEL-GUARDS-MASKED-AT-START": (KERNEL_GUARDS[0], f"{KERNEL_GUARDS[1]} Something switched that off for this start of the PC.", SWITCHED_OFF.format(OPTION_AWAY + "tgos-kernel-guards")),
    "LOCKED-PC": (LOCKED_PC[0], f"{LOCKED_PC[1]} Right now, that may not work.", f"Restart the PC normally, into the desktop. {REPORT}"),
    "LOCKED-PC-MASKED": (LOCKED_PC[0], f"{LOCKED_PC[1]} Someone switched that off on this PC.", SWITCHED_OFF.format(UNMASK + "tgos-devices-while-locked")),
    "LOCKED-PC-MASKED-AT-START": (LOCKED_PC[0], f"{LOCKED_PC[1]} Something switched that off for this start of the PC.", SWITCHED_OFF.format(OPTION_AWAY + "tgos-devices-while-locked")),
    "SOFTWARE-TPM": ("The security chip looks like a software one", "It names a maker (IBM) whose code imitated chips use. That's a sign of a virtual machine, so TGOS doesn't count "
                     "it as a real chip.", ""),
    "AMD-FTPM-ATTEST": ("The security chip's firmware has a known problem", "On Windows it can fail when a game checks it, and the game may then turn off features such as ranked play.", NEWEST_BIOS),
    "INTC-302-303": ("The security chip's firmware may be too old for a game", "Activision says it may need an update for Call of Duty.", NEWEST_BIOS),
    "ST-TPM-FAIL": ("The security chip's firmware has a known flaw", "It can give away a secret key by how long it takes to answer (TPM-Fail).", "Get the TPM's firmware update from the PC's maker."),
    "TPM-REF-CODE": (*REF_CODE, f"{NEWEST_BIOS} If there isn't a newer one yet, check again later."),
    "TPM-REF-CODE-ME": (*REF_CODE, "On your PC or board maker's support page, look for the newest BIOS and for an update of \"Intel ME\" or \"CSME\", and install what's newer than what "
                                   "the PC has. If there's nothing yet, check again later."),
    "TPM-REF-CODE-CHIP": (*REF_CODE, "Get the TPM's firmware update from your PC or board maker. If there isn't one yet, check again later."),
    "ROCA": ("The security chip has a weak key", "With enough computing power, someone could make software pass as this chip (ROCA), so an anti-cheat may refuse it. No update can fix a key that was "
             "made at the factory.", "Ask the maker of the PC or of the chip for a replacement."),
    "PREBOOT-DMA": ("This BIOS is missing a security fix", "The maker lists this kind of board: a device in the PC could read and change memory before the system starts. Riot's Vanguard may ask for "
                    "the update before VALORANT starts.", f"{NEWEST_BIOS} Then turn on the setting that the Advanced view names."),
    "THIRD-PARTY-CA": ("This PC lets only Windows start with Secure Boot on", "With that setting, TGOS wouldn't start.", "In the BIOS settings, look for \"Allow Microsoft 3rd Party UEFI CA\" or a similar name, and turn it "
                       "on."),
    "UEFI-CA-2023": ("A newer Secure Boot certificate is missing", "TGOS starts without it, but a future version may not start on this PC while Secure Boot is on.", FWUPD),
    "KEK-2023": ("A newer key for Secure Boot updates is missing", "Without it, this PC may no longer get security updates for Secure Boot.", FWUPD_KEK),
    "DBX-UEFI-CA": ("This PC's firmware may refuse to start TGOS", "Its list of blocked programs names a certificate that TGOS's start is signed with. With Secure Boot on, TGOS may not start.",
                    "The Advanced view says what you can do, and what the downsides are."),
    "DBX-PCA-2011": ("Windows may not start on this PC with Secure Boot on", "The PC blocks the old signature of Windows' boot program and doesn't know the new one. TGOS isn't affected.",
                     "The Advanced view says more."),
    "DBX-OLD": ("The PC's list of blocked boot programs is out of date", "Old boot programs with known flaws can still run here with Secure Boot on, and malware could use them.", FWUPD),
}
NOT_OUT_YET = "was not out yet"                                                       # boardinfo.flaw_note: no update for this board when the maker was last asked
ADD_STRICT = "Add iommu.strict=1 (Protected Gaming Mode sets it)."                 # the policy engine's advice for IO-2; what it means depends on the mode
STRICT_IN_GENERAL = "Restart into Protected Gaming Mode: it uses the strictest setting."
STRICT_LATER = "Protected Gaming Mode uses the strictest setting."
DETAILS = re.compile(r"\b([Tt])he details\b")                                          # plain.py stands above the Advanced view's own details; here they are one switch away
SEE_DETAILS = re.compile(r" The details (?:say (?:why|what was missing)|name it)\.")
CODES = re.compile(r" \((?:[A-Z]+-\d+(?:, | and |))+\)")                              # " (K-3, K-5 and IO-1)"
ATTENTION_ANYWAY = ("SB-1", "TPM-1")      # a warning about a check that counts and holds, and that somebody should do something about


@dataclass
class Item:
    """One line of the page."""
    look: str                    # pass | fail | warn | unknown | n/a: the icon
    title: str
    text: str = ""
    do: str = ""                 # what to do about it
    code: str = ""               # the check's name in the Advanced view and in the help pages
    counts: str = ""             # a note about something that does change the result: what the line above the notes makes an exception for

    @property
    def said(self) -> str:
        return "\n".join(x for x in (self.text, self.do) if x)


@dataclass
class SimpleView:
    look: str
    title: str
    text: str
    button: str = ""                                          # "" | "refresh" | "protected"
    attention: list[Item] = field(default_factory=list)       # what is wrong or unclear, and what to do
    help: list[tuple[str, str]] = field(default_factory=list)       # how to do it: (what, how)
    parts: list[Item] = field(default_factory=list)           # what was checked, in five lines
    notes: list[Item] = field(default_factory=list)           # what does not change the result
    virtual: str = ""                                         # the line above the page in a virtual machine
    old: str = ""                                             # ... when the result is missing or old
    mode: str = ""                                            # protected | general | unmarked | unknown: see mode_of


def rows_of(m: DashboardModel) -> dict[str, CheckRow]:
    out: dict[str, CheckRow] = {}
    for g in m.groups:
        for r in g.rows:
            out.setdefault(r.id, r)
    return out


def checks_of(m: DashboardModel) -> whygame.Checks:
    """The checks that count, as `tgos why` groups them, from the rows on the page and the verdict: what either calls failed or open is so here."""
    v, by, c = m.verdict, rows_of(m), whygame.Checks()
    failing, unclear = {f["id"] for f in v.failing}, {*v.not_evaluated, *v.unknown}
    for i in dict.fromkeys([*v.gating, *failing, *v.not_evaluated, *v.unknown]):
        r = by.get(i)
        st = "unknown" if r is None else r.status
        if i in failing or st == "fail":
            c.failed.append(i)
        elif i in unclear or st == "unknown":
            c.open.append(i)
        elif st in ("pass", "warn"):
            c.passed.append(i)
            if st == "warn":
                c.warned.append(i)
        if r is not None and r.remediation and st != "pass":
            c.fixes[i] = r.remediation
            if i in c.failed and r.basis != "runtime" and REMEDIATION["no_cmdline"] in r.remediation and REMEDIATION["unsigned_module"] not in r.remediation:
                c.blind.append(i)
        if r is not None and i in c.open and (rests := whygame.RESTS_ON.match(r.detail)):
            c.rests[i] = rests[1]
    c.mode, c.virtual, c.by_signs = mode_of(m), bool(v.virtual or v.state == "met_on_virtual_tpm"), m.platform.by_signs
    c.refused = m.mode.not_recorded
    return c


def mode_of(m: DashboardModel) -> str:
    """The mode of this start. "unknown" when the record is not proven and its mark is not General mode's: the Advanced view then says "Unmarked", and a page of plain words
    must not turn that into "this PC did not start in Protected Gaming Mode". A mark of General mode is believed: it promises nothing."""
    return "unknown" if m.mode.current == "unmarked" and m.mode.status == "unknown" else m.mode.current


def todo(fix: str) -> str:
    said, all_plain = advice(fix)
    return "" if not said else f"What to do: {said}" if all_plain else f"What to do, in technical words: {said}"


def _technical(detail: str) -> str:
    return f"In technical words: {detail}" if detail else ""


def _short(text: str) -> str:
    """plain.py's words without what the heading "Good to know" says once for all lines."""
    for left_out in (f" {plain.NO_EFFECT}.", f" {plain.NOTHING_TO_DO}"):
        text = text.replace(left_out, "")
    text = text.replace("This is a real gap: someone", "Someone")
    return SEE_DETAILS.sub("", text)


def about_notes(found: list[Item]) -> str:
    """The line under "Good to know"."""
    counts = [x.counts for x in found if x.counts]
    return (f"None of this changes the result above{f', except {whygame.words(counts)}' if counts else ''}. "
            "If there's something for you to do, the note says so.")


def _bare(name: str) -> str:
    return re.sub(r" \([^()]*\)", "", name)                          # without the technical name in parentheses


def _named(i: str, by: dict[str, CheckRow], good: bool) -> str:
    if i in whygame.PLAIN:
        return _bare(whygame.PLAIN[i][0 if good else 1])
    return by[i].title if i in by else f"The check {i}"


# Titles that say more than the check's own, by the advice that goes with them.
BY_ADVICE = {
    REMEDIATION["unsigned_module"]: "A driver without a valid signature was loaded",
    REMEDIATION["mok_unread"]: "The keys that were added to Secure Boot couldn't be read",
    REMEDIATION["old_grub"]: whygame.OLD_LOADER,
    REMEDIATION["files_withdrawn"]: whygame.WITHDRAWN,
    REMEDIATION["files_unreadable"]: whygame.LIST_DAMAGED,
    REMEDIATION["files_part_unreadable"]: whygame.FILES_UNKNOWN,
    REMEDIATION["verifier_files_unreadable"]: whygame.LIST_DAMAGED,
    REMEDIATION["verifier_files_part_unreadable"]: whygame.FILES_UNKNOWN,
    REMEDIATION["files_not_listed"]: whygame.FILES_UNKNOWN,
    REMEDIATION["files_not_reached"]: whygame.FILES_NOT_REACHED,
    REMEDIATION["grub_not_listed"]: whygame.LOADER_UNKNOWN,
    REMEDIATION["shim_not_listed"]: whygame.LOADER_UNKNOWN,
    REMEDIATION["shim_newer"]: whygame.LOADER_UNKNOWN,
    measured._R_GRUB_UNLISTED: whygame.LOADER_UNKNOWN,
    measured._R_NO_LIST: whygame.NO_LIST,
}


ONE_KEY = ("Remove the key that TGOS doesn't know, and only that one:", "added it.", "the right file,")
KEYS = ("Remove the keys that are named here, and only those:", "added them.", "the right files,")
TOO_MANY_KEYS = ("Remove added keys that you don't need, but never those of Fedora and Universal Blue:", "added them.", "the right files,")


def _keys(r: CheckRow, do: str) -> tuple[str, str, str]:
    """(title, text, what to do) for unknown Secure Boot keys (SB-3): a person has to find the ones to remove among those that must stay."""
    names = r.evidence.get("not_well_known") if isinstance(r.evidence, dict) else None
    names = [whygame.clean(n, 120) for n in names if isinstance(n, str)] if isinstance(names, list) else []
    if len(names) == 1:
        return "A key was added to Secure Boot that TGOS doesn't know", f"Its name: {names[0]}.", do
    for one, more in zip(ONE_KEY, KEYS if names else TOO_MANY_KEYS):
        do = do.replace(one, more)
    if names:
        total = r.evidence.get("not_well_known_count")
        left = total - len(names) if isinstance(total, int) else 0
        return "Keys were added to Secure Boot that TGOS doesn't know", f"Their names: {'; '.join(names)}{f'; and {left} more' if left > 0 else ''}.", do
    return "TGOS couldn't judge the keys that were added to Secure Boot", _technical(r.detail), do


def _finding(i: str, c: whygame.Checks, by: dict[str, CheckRow]) -> Item:
    fix = c.fixes.get(i, "")
    do, detail = todo(fix), _technical(by[i].detail) if i in by else ""
    if i in c.failed:
        said = "Only TGOS asks for this." if i in c.own else "" if do and i in whygame.PLAIN else detail
        title = next((t for sentence, t in BY_ADVICE.items() if sentence in fix), _named(i, by, False))
        if i in by and ENFORCE in do and (by[i].evidence or {}).get("db_authority_before_shim") is False:         # the firmware did not check TGOS's first program
            do = f"What to do: {BITLOCKER} {do.removeprefix('What to do: ')} {NOT_ENFORCED}"
        if i in by and REMEDIATION["mok"] in fix:
            title, said, do = _keys(by[i], do)
        return Item("fail", title, said, do, i)
    if i in c.warned:
        return Item("warn", whygame.WARNED.get(i, _named(i, by, True)), "" if do else detail, do, i)
    return Item("unknown", f"Couldn't be checked: \"{_named(i, by, True)}\"", "" if do else detail, do or f"What to do: Press \"{AGAIN}\". If that doesn't help, restart the PC.", i)


def _in_order(ids: list[str]) -> list[str]:
    first = [i for i in whygame.SHORT if i in ids]                   # what a person can know and change comes first
    return first + [i for i in ids if i not in first]


def _off(i: str, c: whygame.Checks) -> bool:
    """General mode itself switched this protection off, and a restart into Protected Gaming Mode is all that it needs. A start option that somebody added, or a
    driver without a signature, is not that: it needs its own line, because the restart would not help. The start files (K-10) are not compared in General mode (D-330)."""
    if i in c.open:
        return c.mode == "general" and c.fixes.get(i) == REMEDIATION["no_mark_general"]
    return c.mode == "general" and i in c.failed and i in whygame.OF_THE_MODE and bool(c.fixes.get(i)) and not whygame._more_than_a_restart(c, i)


def _here(text: str) -> str:
    """A text of the Advanced view that names its button "Refresh"."""
    return re.sub(r"\bRefresh\b", f"\"{AGAIN}\"", text)


def _message(n, here: bool) -> Item:
    """One of the model's messages. `here`: the page is about this PC, so there is a button to check it."""
    look, again = {"error": "fail", "warning": "warn"}.get(n.level, "unknown"), f"What to do: Press \"{AGAIN}\". If this comes back, restart the PC." if here else ""
    if n.kind == "refused":
        return Item(look, "TGOS found a result that it doesn't trust", f"The system didn't write it, so it's not shown. {_technical(_here(n.text))}", again)
    if n.kind == "broken":
        return Item(look, "The last check broke off", _technical(_here(n.text.removeprefix("The last check broke off: "))), again)
    if n.kind == "unreadable":
        return Item(look, "The saved result can't be read", _technical(_here(n.text)), again)
    if n.kind.startswith("account "):
        title, do = accounts.ADVICE[n.kind.removeprefix("account ")]
        return Item(look, title, accounts.MEANS, f"What to do: {do}" + (f" Then press \"{AGAIN}\"." if here else ""))
    return Item(look, _here(n.text))


def attention(m: DashboardModel, c: whygame.Checks, by: dict[str, CheckRow]) -> tuple[list[Item], int, int]:
    """(the lines, how many of them are findings about this PC's checks, how many protections General mode has switched off)."""
    out = [_message(n, m.source.kind not in ("file", "testing")) for n in m.notices if n.kind not in ("stale", "no_status") and not n.kind.startswith("account ")]
    last = [_message(n, True) for n in m.notices if n.kind.startswith("account ")]
    unproven = c.unproven
    roots = [i for i in _in_order(c.failed + c.open) if i not in unproven]
    off = [i for i in roots if _off(i, c)]
    absent = [i for i in roots if i not in by and i not in c.failed]
    found = [_finding(i, c, by) for i in roots if i not in off and i not in absent]
    if absent and (by or m.verdict.available):                       # nothing measured yet: the page says that once, at its top
        found.append(Item("unknown", f"{counted(len(absent), 'check has', 'checks have')} no result",
                          f"The last check says nothing about {whygame.words(whygame.short(absent, 99) or absent)}.", f"What to do: Press \"{AGAIN}\"."))
    found += [_finding(i, c, by) for i in _in_order(c.warned) if i in ATTENTION_ANYWAY and not (i == "TPM-1" and c.virtual)]
    pm = by.get("PM-1")
    if c.mode == "unmarked" and pm is not None and "PM-2" not in roots:                 # not "unknown": then the line about the record says it
        found.insert(0, Item("warn", "The PC didn't start in Protected Gaming Mode", "" if pm.remediation else _technical(pm.detail), todo(pm.remediation), "PM-1"))
    count, seen, key = len(found), set(), False
    for x in found:                                                  # one step often helps with several of them
        if "TPM-1" in c.failed:
            x.do = x.do.replace(NO_RECORD, NO_CHIP)
        if x.do and x.do in seen:
            x.do = "What to do: same step as above."
            continue
        seen.add(x.do)
        if key:
            x.do = x.do.replace(BITLOCKER, BITLOCKER_AGAIN)
        key = key or BITLOCKER in x.do
    for why in dict.fromkeys(unproven.values()):
        ids = [i for i, w in unproven.items() if w == why]
        found.append(Item("unknown", f"{len(ids)} more {'check has' if len(ids) == 1 else 'checks have'} no proof yet",
                          f"That's because {why if len(ids) == 1 else why.replace('prove it', 'prove them')}. Fix that first, then check again. The Advanced view names {'it' if len(ids) == 1 else 'them'}."))
    return out + found + last, count, sum(i in c.failed for i in off)            # K-10 is not compared there, and nothing of it is off


PARTS = (
    ("Secure Boot", ("SB-1", "SB-2", "SB-3"), "It's on, and this PC booted using only properly signed software."),
    ("Security chip (TPM)", ("TPM-1", "MB-1", "MB-2"), "It's working, and it recorded how this PC started."),
    ("The system's core (kernel)", ("K-1", "K-2", "K-3", "K-4", "K-5", "K-6", "K-10"), "It's signed and locked against changes."),
    ("Memory protection", ("IO-1",), "It's on, so devices can't freely read the PC's memory."),
    ("Protected Gaming Mode", ("PM-2",), "It's on."),
)


MODE_OFF = {"general": "It's off: this is General mode.", "unmarked": "It's off: the PC didn't start in it."}


def parts(m: DashboardModel, c: whygame.Checks, by: dict[str, CheckRow]) -> list[Item]:
    if not by:
        return []
    out, unproven, then = [], c.unproven, "At the last check: " if m.source.stale else ""
    for title, ids, good in PARTS:
        if "SB-1" in ids and "K-1" not in c.passed:                  # a firmware can show Secure Boot as on and check nothing: K-1 notices that
            good = "It's on."
        failed, unclear = [i for i in ids if i in c.failed and i not in unproven], [i for i in ids if i in c.open or i in unproven]
        if ids == ("PM-2",) and not failed and all(i in unproven for i in unclear) and c.mode != "protected":
            off = "It's off: it can't start without the security chip (TPM)." if c.chip_silent else MODE_OFF.get(c.mode, "")
            out.append(Item("warn" if off else "unknown", title, off or "TGOS can't tell whether it's on."))
        elif failed:
            off = all(_off(i, c) for i in failed)
            out.append(Item("fail", title, "It's not fully protected in General mode." if off else "It needs your attention: see above."))
        elif unclear and all(_off(i, c) for i in unclear):
            out.append(Item("unknown", title, "It's not fully protected in General mode."))
        elif unclear:
            out.append(Item("unknown", title, "It couldn't be checked: see above."))
        elif not any(i in c.passed for i in ids):
            out.append(Item("n/a", title, "This kind of PC doesn't need it."))
        elif ids == ("PM-2",) and (missing := lacks(by)):
            out.append(Item("warn", title, f"{then}{good} But {'a protection setting is' if len(missing) == 1 else f'{len(missing)} protection settings are'} missing. There's a note about it on this page."))
        elif any(i in c.warned for i in ids):
            virtual = "TPM-1" in ids and c.virtual
            out.append(Item("warn", title, f"{c.vm}." if virtual and c.by_signs else
                            "It belongs to a virtual machine." if virtual else f"{then}{good} There's a note about it on this page."))
        else:
            out.append(Item(not_green("pass", m.source.stale), title, then + good))
    return out


def lacks(by: dict[str, CheckRow]) -> list[str]:
    """The kernel parameters that this start in Protected Gaming Mode lacks although its version has them (PM-1, KI-552)."""
    row = by.get("PM-1")
    found = row.evidence.get("missing") if row is not None and row.status == "warn" and isinstance(row.evidence, dict) else None
    return [w for w in found if isinstance(w, str)] if isinstance(found, list) else []


def missing_title(missing: list[str]) -> str:
    return "A protection setting is missing" if len(missing) == 1 else f"{len(missing)} protection settings are missing"


def _known(entry: tuple[str, str, str], look: str, code: str = "", bitlocker: bool = False) -> Item:
    title, text, do = entry
    if bitlocker or needs_the_key(do):
        do = f"{BITLOCKER} {do}".strip()
    return Item(look, title, text, f"What to do: {do}" if do else "", code)


def told_once(found: list[Item], above: list[Item]) -> list[Item]:
    """The notes without the one about the boot loader's missing fixes, once TGOS refuses that boot loader and the page says so further up (D-332)."""
    return [x for x in found if x.code != "SB-5" or not any(a.code == "K-1" and a.title == whygame.OLD_LOADER for a in above)]


def notes(m: DashboardModel, c: whygame.Checks, by: dict[str, CheckRow]) -> list[Item]:
    out, taken_back, no_answer = [], 0, []
    counting = {*c.passed, *c.failed, *c.open}
    for r in by.values():
        look = r.shown or r.status
        coming = r.shown_label in plain.ON_ITS_WAY             # calm, and never left out (D-381, D-383)
        if r.id == "PM-1" and (missing := lacks(by)):
            out.append(Item(look, missing_title(missing),
                            f"Protected Gaming Mode is on, but this start lacks: {plain.settings(missing)}.", todo(r.remediation), r.id))
            continue
        if (look not in ("fail", "warn", "unknown") and not coming) or r.id in ("PM-1",) or (r.id == "VIRT-1" and m.platform.is_virtual and not c.by_signs):       # said above, in words of their own
            continue
        if r.id in counting and (r.id not in c.warned or r.id in ATTENTION_ANYWAY):
            continue
        if r.status == "unknown" and whygame.RESTS_ON.match(r.detail):         # the line about the record of the start says why
            taken_back += 1
        elif r.id == "VIRT-1" and c.by_signs:
            signs = r.detail.partition("Signs of a virtual machine: ")[2].partition(". ")[0]
            out.append(Item(look, "Signs of a virtual machine", f"Something about this PC looks like a virtual machine, and anti-cheats may refuse those. {_technical(f'{signs}.' if signs else r.detail)}", "", r.id,
                            "the signs of a virtual machine"))
        elif r.plain:                                                # the words of plain.py; the names of checks stand beside a line here, not in it
            x = Item(look, r.plain_title.replace(f" ({r.id})", ""), CODES.sub("", DETAILS.sub(r"\1he Advanced view's details", _short(r.plain))), "", r.id,
                     "the old boot loader" if r.id == "SB-5" and r.evidence.get("refused_now") is True else "")
            (no_answer if look == "unknown" and "What to do" not in x.text else out).append(x)
        elif (r.id, r.status) == ("IO-2", "warn"):
            title, text, _ = CHECKS["IO-2", "warn"]
            fix = r.remediation if r.remediation != ADD_STRICT else ""
            waits = c.mode == "general" and (c.chip_silent or c.refused)         # no advice to restart then: it would come back here (D-460)
            out.append(Item(look, title, f"{text} {STRICT_LATER}" if waits and not fix else text,
                            todo(fix) if fix else "" if waits else f"What to do: {STRICT_IN_GENERAL if c.mode == 'general' else RESTORE_IF}", r.id))
        elif r.id == "K-6" and r.evidence.get("unread_blacklist"):
            fixed = [str(n) for n in r.evidence["built_in"]] if isinstance(r.evidence.get("built_in"), list) else []
            names = whygame.clean(", ".join(n for n in map(str, r.evidence["unread_blacklist"]) if n not in fixed), 120)
            title, text = (("A start option can't block a driver", "") if not names else
                           ("Two start options block drivers", f"The kernel (the core of the system) reads only the last one, so TGOS blocks these itself: {names}. You don't need to do anything about them.")
                           if r.evidence.get("kept_blocked") is True else
                           ("Two start options block drivers, and only the last one counts", f"So the kernel (the core of the system) doesn't block: {names}."))
            if fixed:
                text = f"{text} A list of blocked drivers can't stop a driver that's part of the kernel{'' if names else ' (the core of the system)'}: {whygame.clean(', '.join(fixed), 120)}.".strip()
            out.append(Item(look, title, text, todo(r.remediation), r.id))
        elif (r.id, r.status) == ("K-9", "warn") and any(w.partition("=")[0] in LIMITS for w in lacks(by)):           # a restart alone does not bring the setting back
            out.append(_known((*CHECKS["K-9", "warn"][:2], f'Do what the note "{missing_title(lacks(by))}" on this page says.'), look, r.id))
        elif (r.id, r.status) in CHECKS:
            out.append(_known(CHECKS[r.id, r.status], look, r.id))
        else:
            out.append(Item(look, r.title, _technical(r.detail), todo(r.remediation), r.id))
    out += no_answer if len(no_answer) < 2 else [Item("unknown", f"{len(no_answer)} more checks gave no answer", "There's nothing for you to do. The Advanced view names them.")]
    if taken_back:
        out.append(Item("unknown", f"{counted(taken_back, 'other check has', 'other checks have')} no proof either", f"That's because of the same record of the start. The Advanced view names {'it' if taken_back == 1 else 'them'}."))
    for found in (m.guards, m.tpm.notes, m.board.notes, m.secure_boot_certs.notes):
        for n in found:
            if n["level"] == "warn":
                known = NOTES.get(n["id"])
                if known and NOT_OUT_YET in n["text"]:
                    known = (known[0], known[1], f"{known[2]} In December 2025 the maker said the update for this board wasn't out yet: check whether it's out now.")
                out.append(_known(known, "warn", bitlocker=BITLOCKER_NOTE in n["text"]) if known else Item("warn", "A note about this PC's hardware", n["text"]))
    a = m.attestation
    if not a.not_set_up:
        run = a.last_run if isinstance(a.last_run, dict) else {}
        failed = f" The last try didn't work: {run.get('error')}." if run and not run.get("ok") else ""
        out.append(Item(a.status, "The remote check of this PC", f"{a.headline.rstrip('.')}.{failed} The Advanced view has the details, on the Attestation page."))
    rank = {"fail": 0, "warn": 1, "unknown": 2}
    return sorted(out, key=lambda x: rank.get(x.look, 3))


NOT_USABLE = "The result of the last check can't be used."
NONE_YET = "This PC hasn't been checked yet."
MEANS = "Whether a game lets you play is still up to its publisher."


def never(m: DashboardModel) -> bool:
    """No result at all yet, and not one that was refused or could not be read."""
    return m.source.kind == "none" and not any(n.kind in ("refused", "unreadable", "broken") for n in m.notices)


def old_words(m: DashboardModel) -> str:
    """Why the result is old or missing, in plain words. How old it is stands in the line that a window left open keeps right (checked_text)."""
    s = m.source
    if s.kind == "none":
        return NONE_YET if never(m) else NOT_USABLE
    if not s.stale:
        return ""
    return ("The last security check is from before the last restart." if "different boot" in s.stale_reason else
            "The last security check is from before the PC slept." if "slept" in s.stale_reason else
            "The last security check is old." if s.age_seconds is not None and s.age_seconds > 0 else "There's no telling when the last security check was.")


def checked_text(s: SourceView, now: float) -> str:
    """The small line that says how old the result is at `now`. None where nobody can know (no time in it, or the clock was set back since): the page's old_words say that."""
    if s.kind == "none" or s.kind not in ("file", "testing") and s.generated_at is None:
        return ""
    if s.kind in ("file", "testing"):
        return "These results come from a file, not from this PC."
    age = now - s.generated_at
    return f"Last checked {fmt_age(age)} ago." if age >= 0 else ""


def counted(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


SENT = re.compile(r"\b(?:[Ii]n|[Oo]pen) Terminal\b(?! [A-Z(])")          # not the name of the program that crashed, nor a game such as Terminal Velocity


def help_for(said: str) -> list[tuple[str, str]]:
    """How to do what a page asks for with these words, in the order of the steps. A report says itself how to get to the BIOS settings."""
    return [h for h, there in ((TERMINAL_HELP, SENT.search(said)), (BLUE_HELP, "enroll-secure-boot-key" in said), (BLUE_CHECKS, "--enable-validation" in said), (BIOS_HELP, "BIOS settings" in said and "keep tapping Del or F2" not in said),
                               (REPORT_HELP, "eport it to TGOS" in said)) if there]


def build(m: DashboardModel) -> SimpleView:
    v, s, by = m.verdict, m.source, rows_of(m)
    c = checks_of(m)
    vm = c.virtual or bool(m.platform.is_virtual)
    todo_list, count, off = attention(m, c, by)
    look = "fail" if c.failed else "unknown" if c.open and v.status == "pass" else v.status       # the rows and the verdict could disagree: the worse of them counts
    out = SimpleView(look, "", "", attention=todo_list, parts=parts(m, c, by), notes=told_once(notes(m, c, by), todo_list), virtual=(whygame.SIGNS if c.by_signs else whygame.VIRTUAL) if vm else "", old=old_words(m), mode=c.mode)
    pc, old = ("virtual machine" if vm and not c.by_signs else "PC"), s.stale
    other = s.kind in ("file", "testing") or v.untrusted_source
    this = f"The {pc} in this file" if other else f"This {pc}"
    last = " when it was last checked" if old else ""
    met = v.state in ("met", "met_on_virtual_tpm") and not (c.failed or c.open)
    count += met and any(n.kind.startswith("account ") for n in m.notices)         # no check asks about the account, so its line isn't counted among what a game may refuse
    needs = f"{counted(count, 'thing needs', 'things need')} your attention: see below." if count else ""
    refuse = "Until that's fixed, games that check this may refuse to start."
    now = " Check now to see where it stands."          # only with an old result, and a file is never called old
    if c.failed and not c.open and not {*c.failed} - {*c.own}:
        refuse = f"Only TGOS asks for {'this, so it' if len(c.failed) == 1 else 'these, so they'} may not matter to your games."
    if not v.available:
        none, told = not by and never(m), any(n.kind in ("refused", "unreadable", "broken") for n in m.notices)
        out.title = "This PC hasn't been checked yet" if none else NOT_USABLE.rstrip(".")
        out.text = ("" if other else f"Press \"{AGAIN}\". It takes a few seconds.") + ("" if none or told else f" In technical words: {_here(v.note)}") + (f" {needs}" if needs and not none else "")
        out.button = "refresh"
    elif met:
        out.title = f"{this} {'passed the checks' if vm else 'met the security requirements' if old else 'meets the security requirements'}{last}"
        out.text = f"It passed all {len(c.passed)} security checks that count. " + ((f"But {c.vm}. If that's right, this says nothing about a real PC." if c.by_signs else
                                                                         "That says nothing about a real PC.") if vm else MEANS)
        if old:
            out.text, out.button = f"Things may have changed since then.{now}", "refresh"
        elif count:
            out.text += f" {needs}"
    elif v.state not in ("met", "met_on_virtual_tpm", "not_met"):
        out.title, out.button = NOT_USABLE.rstrip("."), "refresh"
        out.text = f"TGOS doesn't know this result: {v.state}. {needs}".strip()
    elif c.mode == "general":
        out.title = f"{this} {'was' if old else 'is'} in General mode{last}"
        some = counted(off, "protection", "protections") if off else "some protection"
        verb = ("was" if old else "is") if off < 2 else "were" if old else "are"
        if old:                                                          # the restart since then normally ended this mode
            out.text = f"It didn't meet the security requirements: {some} {verb} off in that mode. {needs}".strip() + now
        else:
            first = f"{needs} Fix {'that' if count == 1 else 'those'}, then restart" if count else "Restart"
            out.text = f"It doesn't meet the security requirements: {some} {verb} off in this mode, so some games may refuse to start. " + (
                needs if c.chip_silent else                                       # no restart ends General mode then (KI-535, D-460)
                f"The security chip (TPM) didn't record the last start in Protected Gaming Mode. Shut the PC down completely, then switch it on to try again. {needs}".strip() if c.refused else
                f"{first} into Protected Gaming Mode to play them.")
        out.button = "refresh" if old or c.chip_silent or c.refused else "protected"
    elif c.failed:
        out.title = f"{this} {'did' if old else 'does'}n't meet the security requirements{last}"
        out.text, out.button = f"{needs} {refuse}".strip(), "refresh"
    else:
        out.title = f"{this} couldn't be fully checked"
        out.text, out.button = f"{needs} What isn't proven counts as not met. {refuse}".strip(), "refresh"
    if old:
        out.text = f"{out.old} {out.text}"
    if other:
        out.button, out.look = "", "unknown" if out.look == "pass" else out.look
        out.text = f"You're looking at a file, not at this PC. {out.text}"
    out.help = help_for(" ".join(x.said for x in out.attention + out.notes))
    return out


# --- the page Games ---------------------------------------------------------------------------------------------------------------------------

GAMES_INTRO = ("For games with anti-cheat, the publisher decides whether you can play on Linux. Here's where each one stands. "
               "(Proton is the part of Steam that runs Windows games on Linux.)")
HEADLINES = {"verified": "Played on TGOS", "open": "Open to Linux", "offline": _games.OFFLINE_ONLY, "pending": "Not on Linux yet", "windows": "Windows only", "unknown": "Not known"}
KINDS = {
    "verified": "A whole match was played and recorded on a TGOS PC.",
    "open": "The publisher has opened a way to play it on Linux.",
    "offline": "Online play is closed on Linux. The part that each line names doesn't need the anti-cheat.",
    "pending": "The anti-cheat could run on Linux, but the publisher hasn't turned it on, or only for Valve's SteamOS. Play these on Windows.",
    "windows": "The anti-cheat runs on Windows only.",
    "unknown": "The sources are missing or disagree.",
}
KIND_LOOK = {"verified": "pass", "open": "unknown", "offline": "unknown", "pending": "fail", "windows": "fail", "unknown": "unknown"}       # what a player can do with it; only a recorded match is green


def game_advice(text: str, button: str) -> str:
    """`button`: what the page Overview offers (SimpleView.button). A restart is not promised where that page says that it does not help."""
    for a, b in ((_games.SEE_STATUS_HERE, "the Overview page shows whether this PC meets what it checks"),
                 (f"restart into Protected Gaming Mode first ({_games.SWITCH_HERE})", "restart into Protected Gaming Mode first (the button is on the Overview page)" if button == "protected" else
                  "the Overview page says what to do"),
                 ("opened a Linux path for this game's anti-cheat", "turned on Linux for this game's anti-cheat")):
        text = text.replace(a, b)
    return text


def game_text(gm, v: SimpleView) -> str:
    """What to know about one game, with what this PC lacks for it."""
    text = gm.advice if v.mode != "unknown" else gm.advice.replace(_games.NOT_PROTECTED.format(_games.NOT_IN_IT), "")        # nobody can say that then
    text = game_advice(text, v.button)
    if gm.advice_kind in ("verified", "open") and gm.platform.required:
        if gm.platform.state == "not_satisfied":
            text += (" At the last check, this PC didn't meet" if v.old else " Right now this PC doesn't meet") + " what its anti-cheat asks for" + ": see the Overview page."
        elif gm.platform.state == "not_evaluated":
            text += " Whether this PC meets what its anti-cheat asks for isn't known right now: see the Overview page."
        elif gm.virtual_platform:
            text += " TGOS sees signs of a virtual machine here, which its anti-cheat may refuse." if gm.by_signs else " This is a virtual machine, which its anti-cheat may refuse."
    return text


def game_headline(gm) -> str:
    """The Advanced view's headline of a kind in words of this view; one of its own ("SteamOS only") stays."""
    return HEADLINES[gm.advice_kind] if gm.advice_headline == _games.HEADLINE[gm.advice_kind] else gm.advice_headline


def game_look(gm) -> str:
    """The sign of a game: that of the group it is shown in."""
    return KIND_LOOK.get(_games.group_of(gm.advice_kind, gm.advice_headline), "unknown")


def all_games(items, v: SimpleView) -> list[tuple[Item, list[Item]]]:
    """Every game of TGOS's list, by what is known about it."""
    out = []
    for kind in _games.GROUPS:
        those = [gm for gm in items if _games.group_of(gm.advice_kind, gm.advice_headline) == kind]
        if those:
            out.append((Item(KIND_LOOK[kind], f"{HEADLINES[kind]} ({len(those)})", KINDS[kind]),
                        [Item("", gm.title + ("" if gm.advice_headline == _games.GROUP_HEADLINE[kind] else f": {gm.advice_headline}"), game_text(gm, v)) for gm in sorted(those, key=lambda g: g.title.lower())]))
    return out


# --- the page Problems ------------------------------------------------------------------------------------------------------------------------

_KNOWN = re.compile("|".join([*(re.escape(x.strip()) for x in _BY_LENGTH), *(rx.pattern.replace("(?P<cmd>", "(?:") for rx, _to in PATTERNS)]), re.S)


# A report is read in a terminal too. On this page its reader has the dashboard open already.
HERE = tuple((re.compile(p.replace("NAME", "TGOS Security(?: Dashboard)?")), to) for p, to in (                       # its name up to version 0.1.10 stands in older reports
    (r"Open (?:the )?NAME(?:, or run: ujust tgos-status)?[.:] [Ii]t says", "The Overview page says"), (r" page of (?:the )?NAME", " page"),
    (r"(?<![a-z,] )(?:The )?NAME(?:, or run: ujust tgos-status)?", "The Overview page"), (r"(?:the )?NAME(?:, or run: ujust tgos-status)?", "the Overview page")))
ITSELF = re.compile(r"TGOS Security\b[^.]* (?:crashed|went with it)\b|the crash of TGOS Security\b")          # there it's the name of the program that crashed


def report_line(line: str) -> tuple[str, str]:
    """One line of a saved report (tgos.problems), which quotes the policy engine: (what stays as it is, its advice in this view's words)."""
    for rx, to in HERE if not ITSELF.search(line) else ():
        line = rx.sub(to, line)
    for good, bad in whygame.PLAIN.values():
        for name in (good, bad):
            line = line.replace(name, _bare(name))
    m = _KNOWN.search(line)
    return (line, "") if m is None else (line[:m.start()], advice(line[m.start():])[0])


def report_lines(lines: list[str]) -> list[tuple[str, str]]:
    """All lines of a section. A report cuts a long line after a sentence (whygame.in_lines), and an advice can be longer than one line: its parts are read together."""
    out, i = [], 0
    while i < len(lines):
        n = 1
        for more in range(2, 5):
            whole = " ".join(lines[i:i + more])
            if i + more <= len(lines) and any(m.start() < len(lines[i]) and m.end() > len(" ".join(lines[i:i + more - 1])) + 1 for m in _KNOWN.finditer(whole)):
                n = more
                break
        out.append(report_line(" ".join(lines[i:i + n])))
        i += n
    return out


# --- when a button did not work ---------------------------------------------------------------------------------------------------------------

DID_NOT_WORK = {
    "check": f"The check didn't finish. Restart the PC and try again. {REPORT}",
    "protected": "Changing the mode didn't finish. Restart the PC normally. This window then shows which mode it's in.",
    "general": f"Changing the mode didn't finish. Restart the PC and try again. {REPORT}",
}
BLOCKED = ("The PC didn't restart: another program won't allow it right now, for example because it's installing new firmware. Don't switch the PC off. Wait until that's done, then try "
           "again.")
WHY_NOT = {                                                          # actions.Outcome.why
    "cancelled": "You closed the password prompt, so nothing was changed.",
    "not here": "The system didn't allow it. Only someone signed in at this PC itself can do this.",
    "password": "The system didn't allow it. It needs the password of an administrator on this PC. Try again.",
    "blocked": f"{BLOCKED} Nothing was changed.",
    "lost": RESTORE,
    "other": "The next start of this PC is another system, not TGOS. To go back to TGOS, run `sudo bootc rollback` in Terminal. Then restart.",
    "loaded": "What's loaded for the next start isn't Protected Gaming Mode. The Updates page shows what it is. If it's TGOS, run `ujust tgos-restore-parameters` in Terminal. Then restart. If it's another system, `sudo rpm-ostree cleanup -p` drops it.",
    "armed": f"{BLOCKED} General mode stays chosen for the next start. If you don't want that, run `sudo tgos mode protected` in Terminal.",
}
RESTARTS = "Restarting now..."


def did_not_work(what: str, why: str, message: str) -> str:
    """The text of the window that opens then. `what`: check | protected | general."""
    return WHY_NOT["cancelled"] if why == "cancelled" else f"{WHY_NOT.get(why) or DID_NOT_WORK[what]}\n\n{_technical(message)}".strip()
