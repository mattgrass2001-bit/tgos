# Opening an encrypted disk with the PC's security chip (E-547; D-269; KI-135, KI-316)

2026-12-23, for the version after 0.1.10.

TGOS's installer can encrypt the disk. The start then asks for a passphrase. Bazzite has a recipe that lets the TPM hold a key for the disk, `ujust setup-luks-tpm-unlock`, and TGOS had it unchanged.

## What was found

**The usual answers left the disk open to whoever has the PC (KI-316).** The recipe asks "Would you like to set a PIN? (y/N)", and the Enter key means no. Without a PIN the TPM gives the disk's key to every system that starts with the same content in the PCRs 7 and 14. These hold Secure Boot's keys and lists, the
certificates that verified shim, GRUB and the kernel, and the keys that were enrolled on the PC. They do not hold the kernel's command line, the choice in the boot menu, or which disk the system came from. TGOS and Bazzite start through the same three certificates (Microsoft's, Fedora's and Universal Blue's). So the installed
system with a changed line in the boot menu gets the key, and by the same reading a Bazzite on a USB stick does. The encryption then protects a disk that was taken out of the PC, and no more. The recipe warns of a flaw in older AMD processors and does not say this.

**The recipe builds no initramfs here, although it has the lines for it (KI-135).** Our records said since 0.1.9 that it does, and that the verdict of Protected Gaming Mode is lost by it. The lines are there: `if lsinitrd 2>&1 | grep -q tpm2-tss > /dev/null; then … rpm-ostree initramfs --enable`. The test is the wrong way around, by the comment
in its other branch, and it is never true: `grep -q` ends at the first hit, `lsinitrd` then dies of a closed pipe, and under the script's `set -o pipefail` that counts as a failure. The test was tried with the base's own programs and its own initramfs, three times out of three. Without `pipefail` it is true. So the two faults
cancel each other, and a small repair of the one would bring the other out. 0.1.9 in a VM did the same: the recipe ended with "TPM2 already present in initramfs.", and the PC went on with the release's own.

**The way back knew one disk only.** `ujust remove-luks-tpm-unlock` puts the names of two disks into one path and stops.

The initramfs of the base and TGOS's own have all that the TPM's key needs. dracut puts its modules `crypt` and `tpm2-tss` in, with systemd's plug-in for the disk's keys.

## What was done

`/usr/libexec/luks-enable-tpm2-autounlock` and `/usr/libexec/luks-disable-tpm2-autounlock` are TGOS's now. The recipes call them as before.

- A PIN is the usual way. Without one it goes on only when `WITHOUT PIN` is typed, after the text has said what is lost.
- On AMD processors of the families whose built-in TPM was read in the laboratory ([faulTPM](https://arxiv.org/abs/2304.14717)), it says that a short PIN can then be guessed.
- It finds each disk that the start opens, asks for a TPM 2.0 and for LUKS2, and has `systemd-cryptenroll` write the key. An older key of the TPM for that disk goes away after the new one is written.
- It builds no initramfs. If the PC has one that Bazzite's lines built, it offers to go back to the image's.
- The passphrase stays as it is.
- The build of the image stops when the initramfs lacks a part that the TPM's key needs (`disk_unlock_problems()` in `src/tgos/policy/initramfs.py`).

## Seen

| What | Level | How |
|---|---|---|
| The questions and their answers, each reason to stop, what `systemd-cryptenroll` is asked for, the way back, and the check of the build | UNIT | `tests/test_disk_unlock.py` |
| The base's own initramfs (45.20261221) has every part that the check asks for | UNIT | the same check, on the base's file |
| systemd 262.2 of the base with a LUKS2 file and a software TPM: a new key is written before the old one goes; the passphrase works after a wrong passphrase, an empty PIN, a TPM that waits, and a program killed at 20 moments; a wrong PIN counts once in the TPM; with a changed PCR 7 the right PIN leads on to the passphrase; a TPM that waits after wrong PINs leads there without a question for the PIN | tried by the second reader, no PC | the base's own programs, in a container |
| A whole PC with a second, encrypted disk | VIRTUAL: [13 of 13 checks](vm/this-build.txt) with a developer build. The start asks for the PIN; a wrong one opens nothing, and the TPM counts it. With Secure Boot off it asks for the passphrase after the PIN. The words of the help page lead to the passphrase. A key without a PIN opens the disk by itself, also with a changed line in the boot menu. [The published 0.1.9](vm/published-0.1.9.txt): the usual answers make a key without a PIN | the VM case `an-encrypted-disk-and-the-security-chip` |

## Not shown

- The disk of the running system itself. The VM's second disk is opened by the same service of the initramfs, before the system starts.
- A real TPM, and a screen at which somebody types. In the VM keys were sent to the virtual keyboard.
- A Bazzite on a USB stick that asks the TPM for the key.
- How long each TPM makes people wait after many wrong PINs. It counts for Windows on the same PC too.

## Review

A second reader, who did not write the change, ran the base's own systemd against it and found eleven points. The largest: our own claim about the initramfs, which this page had repeated, was wrong (above). The help page had left out that the start asks for the PIN first when Secure Boot has changed, that a TPM that waits
leads to the passphrase by itself, and that the word on the kernel's line makes that one start fail the check K-6. The text had named too many systems that get the key without a PIN. The build's check did not look for two libraries that systemd loads by name. The warning about AMD's processors had been dropped, Ctrl+C ended in a
Python traceback, and the recipe's way back could not undo what the new program does for two disks. All of it is changed. No way was found to lose the passphrase.
