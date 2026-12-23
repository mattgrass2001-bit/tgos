# Opening an encrypted disk with the PC's security chip (E-547; D-269; KI-135, KI-316)

2026-12-23, for the version after 0.1.10.

TGOS's installer can encrypt the disk. The start then asks for a passphrase. Bazzite has a recipe that lets the TPM hold a key for the disk, `ujust setup-luks-tpm-unlock`, and TGOS had it unchanged. It had two faults on TGOS.

## What was wrong

**The usual answers left the disk open to whoever has the PC (KI-316).** The recipe asks "Would you like to set a PIN? (y/N)", and the answer by default is no. Without a PIN the TPM gives the disk's key to every system that starts with the same state of Secure Boot, because the key depends on the PCRs 7 and 14 only. These
hold Secure Boot's keys and what they allowed to start. They do not hold the kernel's command line, the choice in the boot menu, or which disk the system came from. So another system that Microsoft's or Fedora's keys allow can ask the TPM for the key, and so can the installed one with a changed line in the
boot menu. The encryption then protects a disk that was taken out of the PC, and no more. The recipe warns of a flaw in older AMD processors and does not say this.

**It broke the verdict of Protected Gaming Mode (KI-135).** Whether or not the TPM's libraries are in the initramfs, the recipe has the PC build one of its own: `if lsinitrd | grep -q tpm2-tss; then … rpm-ostree initramfs --enable`. The comments in the recipe say the opposite, so the test seems to be the wrong way round. An
initramfs that was built on the PC is no published release's, so the check K-10 fails, and `bootc` refuses to update the PC afterwards.

The initramfs of the base and TGOS's own have all that is needed. dracut puts its module `tpm2-tss` in, with systemd's plug-in for the disk's keys.

## What was done

`/usr/libexec/luks-enable-tpm2-autounlock` is a program of TGOS now. The recipe calls it as before, and Bazzite's `ujust remove-luks-tpm-unlock` still takes the key away.

- A PIN is the usual way. Without one it goes on only when `WITHOUT PIN` is typed, after two sentences that say what is lost.
- It finds each disk that the start opens, asks for a TPM 2.0 and for LUKS2, and has `systemd-cryptenroll` write the key. An older key of the TPM for that disk goes away in the same step.
- It builds no initramfs. If an earlier run of Bazzite's program had one built, it offers to go back to the image's.
- The passphrase stays as it is.
- The build of the image stops when the initramfs lacks a part that the TPM's key needs (`disk_unlock_problems()` in `src/tgos/policy/initramfs.py`).

## Seen

| What | Level | How |
|---|---|---|
| The questions and their answers, each reason to stop, what `systemd-cryptenroll` is asked for, the way back from an earlier initramfs, and the check of the build | UNIT | `tests/test_disk_unlock.py` |
| The base's own initramfs (45.20261221) has every part that the check asks for | UNIT | the same check, on the base's file |
| A whole PC with a second, encrypted disk | @@SEEN547@@ | the VM case `an-encrypted-disk-and-the-security-chip` |

## Not shown

- The disk of the running system itself. The VM's second disk is opened by the same service of the initramfs, before the system starts.
- A real TPM, and a screen on which somebody types. In the VM keys were sent to the virtual keyboard.
- What each TPM does after many wrong PINs. It makes everybody wait, and it counts for Windows on the same PC too.
- That a PIN stops somebody who can open the TPM itself. For some AMD processors such an attack was published ([faulTPM](https://arxiv.org/abs/2304.14717)); systemd mixes the PIN into the key, so a short one can then be guessed.

## Review

@@REVIEW547@@
