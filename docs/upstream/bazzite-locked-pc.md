# Bazzite: cards at a locked PC, and the program that opens an encrypted disk with the TPM

**Status: drafts, not filed.** Two short reports. The maintainer decides whether, from which account and in which order.

**How to send them.** The first is about security, so a private way is the polite one: on GitHub the tab "Security", then "Report a vulnerability", if the project has switched it on. TGOS's list of [known issues](../known-issues.md) (KI-318, KI-316) already says the same in public, in words and without steps, and the report should
say so. What Bazzite says about texts made with an AI was not looked up: look before filing, and say that an AI helped.

**Look first** whether a current version still has it. The files were read in Bazzite 45.20261221 on 2026-12-23.

TGOS's records: [E-550](../../evidence/fixes/card-when-unlocked/README.md), [E-547](../../evidence/fixes/disk-unlock/README.md).

## Cards are repaired and mounted at the lock screen

> **Title:** SD cards and disks named `steamgames` are mounted by root while the screen is locked
>
> `99-steamos-automount.rules` and `99-framework-steam-automount.rules` start `block-device-event.sh` for every SD card and for every disk with the name `steamgames`. It runs `fsck` on the card and mounts it, also at the login screen and while the screen is locked.
>
> A file system on a prepared card is read by the kernel, and the kernel's developers do not promise that it is safe to mount one that somebody has built on purpose. So the lock screen does not keep a stranger with a card away from the kernel. It matters most for people with an encrypted disk. GNOME stopped mounting at a locked
> screen in 2011 for this reason.
>
> Seen in a virtual PC on the base 45.20261207: an SD card was mounted at the login screen before anybody had logged in, and a USB disk named `steamgames` was mounted while Plasma's screen was locked.
>
> A repair that keeps the comfort: wait in `block-device-event.sh`, before the `fsck`, until the session at the PC's own screen is a person's and not locked (`LockedHint` and `Class` of `logind`), and stop waiting when the card is taken out. The Steam Deck's Game Mode has no lock screen, so nothing changes there. We use this program, which is
> free to take (Apache-2.0):
> https://github.com/mattgrass2001-bit/tgos/blob/dev/image/files/usr/libexec/tgos/tgos-wait-for-unlock

One thing to know before sending: the program was tried in virtual PCs only, and never with Game Mode, whose session TGOS's edition does not have. That sentence about Game Mode is our reading.

## The TPM program's last condition is the wrong way round

> **Title:** `luks-enable-tpm2-autounlock`: the test for `tpm2-tss` in the initramfs is inverted, and hidden by `pipefail`
>
> At the end the program runs `if lsinitrd 2>&1 | grep -q tpm2-tss > /dev/null; then`. The comments and messages in the two branches say that the first is meant for an initramfs *without* `tpm2-tss`: it adds the module with `rpm-ostree initramfs --enable`. The condition is true when the module *is* there.
>
> It does no harm today by chance. `grep -q` ends at the first match, `lsinitrd` gets SIGPIPE, and with `set -o pipefail` the whole condition counts as false. So with the module in the initramfs, as in Bazzite's own, the second branch runs, which is right. Without the module the second branch runs, too, and says "TPM2 already present
> in initramfs."
>
> If `lsinitrd` ever writes its list faster than `grep` ends, the first branch runs. It leaves a local change in the deployment, and `bootc` then refuses to update ("Deployment contains local rpm-ostree modifications").
>
> A change that does what the comments say:
>
> ```bash
> if ! grep -q tpm2-tss <<< "$(lsinitrd 2>&1)"; then
> ```
>
> A question besides: the program asks "Would you like to set a PIN? (y/N)", so without a PIN is the default. Then whoever has the PC only has to switch it on to get to the login screen with the disk open. Would "Y/n" be the better default for an encrypted disk?

Seen: the behaviour with `pipefail`, in five of five runs of the real program with stand-ins for the programs that change something ([record](../../evidence/fixes/hands-on/honest-machines.md)). The changed line was tried in a shell only.
