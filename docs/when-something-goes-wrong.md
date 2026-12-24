# When something goes wrong

This page is for a PC with TGOS that does not work as it should. Find your problem below and follow the steps in order.
**[UNTESTED]** marks a step that nobody has tried yet. How the others were tested, most of them in virtual PCs, is in the [records](status.md).
The page is for version 0.1.10. If your PC has 0.1.8, read [Still on 0.1.8?](#still-on-018) first.

## Three things to know first

**The boot menu** shows for five seconds at every start. Tap an arrow key and it waits. Pick a line with the arrows, then Enter.

| Line in the menu | What it starts |
|---|---|
| `TGOS (Bazzite-based) (ostree:0)` | Protected Gaming Mode, the normal start |
| The same, ending in `General (developer) mode` | General mode: the same system without the gaming protections |
| Lines with `(ostree:1)` | The one before, in either mode. It appears after the first change, such as an update |
| Lines with `(ostree:2)` | An older version. It is there only sometimes, for example after you installed an extra package |

**A terminal** is a window where you type commands. It is the program Konsole: the dark icon with `>` in the bottom bar.
Type a command and press Enter. To paste, use the window's **Paste** button (Ctrl+V does not work). When it asks for your
password, nothing shows while you type.

**Going back a version keeps your home folder:** your files, and the games and saves in it. System settings changed since the
update (a new password, a Wi-Fi network saved for all users) go back to how they were.

**An older version for one start:** the daily update must not run while it does. It replaces the newer version, and a password, an account or a Wi-Fi network that you changed there is then gone. So let the day's update run in the
newer version first, pick the older line in the boot menu then, and restart before 4 a.m. Do not do this with 0.1.8: once picked, it stays the version that starts next.
[The guide](install-and-recovery.md#61-an-older-version-for-one-start) has the steps.

## "A game (or something else) stopped working after an update"

1. Open the **TGOS Security Dashboard** (click the first icon in the bottom bar and type `TGOS`) and choose **Updates** at the top.
2. Press **Go back to TGOS ...**. It names both versions and asks before it changes anything, then asks for your
   password. The previous version is then the one that starts, and updates skip only the version you left.
3. Restart. Later updates arrive as usual, starting with the next version that is published. If one is loaded before you restart, that
   newer version starts instead.

The same in a terminal: `ujust tgos-updates back`, then restart.

If there is no such button, the page says why. For example, another update is waiting for a restart: restart, then try again. Other
reasons: [Updates](install-and-recovery.md#6-updates).

## "The PC does not reach the desktop after an update"

1. Restart the PC. If it hangs, hold the power button until it is off, then switch it on.
   In the boot menu, pick `TGOS (Bazzite-based) (ostree:1)`. If that has the same trouble and the menu has a line with
   `(ostree:2)`, do it again with that one.
2. There, open the dashboard's page **Updates** (as above) and press **Keep TGOS ...**, or run
   `ujust tgos-updates back` in a terminal. It keeps this version. No second restart is needed.
   If that version is 0.1.8, it has neither: follow [Still on 0.1.8?](#still-on-018).
   **If 0.1.10 stops with a dark screen right after the boot menu and the PC has an ASUS board for AMD Ryzen (AM4),** run `ujust tgos-updates hold` instead and restart:
   the next version may have the same kernel ([KI-276](known-issues.md)).

By itself, after four starts that do not finish, the fifth runs the previous version (not after the update from
0.1.8, which does not start this count). A black screen on a system
that otherwise runs is not noticed, so do not wait for this.

## "The PC hangs or the screen stays black" (no update before)

1. Hold the power button until the PC is off, then switch it on.
2. In the boot menu, pick the line ending in `General (developer) mode`. You have to choose it again at every start.
3. Games with Easy Anti-Cheat for Linux may refuse to start in General mode. A normal restart returns to Protected Gaming Mode.

More, including a screen that stays dark after the monitor was off: [Recovery](install-and-recovery.md#7-recovery).

## "bad shim signature", or a blue screen about MOK

This is not a crash. The PC is asking whether to trust the key that TGOS's system is signed with. Do not switch it off.

**Right after installing:** follow [step 5 of the installation](install-and-recovery.md#2-install-from-the-iso).

**"bad shim signature" later** (for example after a firmware reset):

1. Read the steps on the screen and take a photo. Press **Esc** once. On the blue screen, press any key within 10 seconds.
2. Choose **Enroll key from disk**, then the disk that has `TGOS-KERNEL-KEY.cer`, then that file.
3. **Check the key before you add it.** Choose **View key 0** and compare its fingerprint with the two rows in
   [section 7.2](install-and-recovery.md#72-bad-shim-signature-the-kernels-key-is-missing), on another device. Do not trust only
   the text on the PC. If it differs, do not add it: follow section 7.2.
4. If it matches, choose **Continue**, **Yes** and **Reboot**.

No such screen or menu line? Use the other way in
[section 7.2](install-and-recovery.md#72-bad-shim-signature-the-kernels-key-is-missing).

## "A game says my PC does not meet the requirements" or TGOS says NOT MET

Click the first icon in the bottom bar, type `TGOS` and open the **TGOS Security Dashboard**. It shows MET or NOT MET, the
mode, and under "Failed and warning checks" what to do. The three usual causes:

1. **It says General mode.** Restart. General mode never meets the requirements.
2. **A firmware update switched something off:** Secure Boot, the TPM (the PC's security chip) or the IOMMU (VT-d or AMD-Vi).
   Switch it on again in the firmware setup (BIOS). **If Windows is on this PC, first get its BitLocker recovery key**, usually at
   <https://aka.ms/myrecoverykey> ([where else it can be](install-and-recovery.md#11-windows-recovery-key)). If TGOS's disk is encrypted, have its
   passphrase ready too. How to get in: [What the PC needs](install-and-recovery.md#1-what-the-pc-needs).
3. **A kernel parameter** (start option) was added or removed, for example by a tuning guide. Do what the dashboard says. If it
   says a parameter was lost, run `ujust tgos-restore-parameters` and restart.

Other failed checks: [the table of checks](install-and-recovery.md#7-recovery).

## You no longer know the disk's passphrase

This is about a PC with an encrypted disk whose security chip opens it at the start, after `ujust setup-luks-tpm-unlock`. While
the chip still opens the disk, make a new passphrase now. After a Windows update that changes Secure Boot's lists, a firmware
(BIOS) update, a cleared security chip, a change of Secure Boot or of its keys, or with another mainboard, only a passphrase
may open the disk.

**At the start, TGOS knows only one keyboard layout: the one that you chose at the installation.** `cat /proc/cmdline` shows it
after `vconsole.keymap=`; `us`, or nothing, means the American one. If you use another layout now, switch to that one before
step 1, and use only letters and digits. **[UNTESTED]**

1. Start TGOS, open a terminal and type `sudo systemd-cryptenroll --unlock-tpm2-device=auto --password`.
2. It asks for your password, for the chip's PIN if you set one, then twice for a new passphrase. Write the passphrase down and
   keep it somewhere else than on this PC. If it asks for the PIN a second time, press Ctrl and C and check the keyboard layout:
   each wrong PIN counts against the security chip, which makes everybody wait after many of them.
3. Check the new passphrase: type `lsblk -f`, find the line with `crypto_LUKS`, and type
   `sudo cryptsetup -v open --test-passphrase --disable-external-tokens /dev/NAME`, with the name from that line in place of NAME.
   `Command successful.`, or the same in your language, means that the passphrase is right. The test changes nothing.

Your old passphrase still works too. A second encrypted disk needs the command of step 1 with its name at the end, for example
`/dev/sdb1`, and the test of step 3. **If nothing opens the disk any more, then nobody can open it.**

## "My password is not accepted"

First, look at the login screen: is Caps Lock on, and is the keyboard layout the one that you used for your password? With two
layouts, a button at the bottom switches them, and the eye in the password field shows what you type.

If you no longer know it, set a new one. Your files stay as they are.

1. Restart. At the boot menu, tap an arrow key, choose the line `TGOS (Bazzite-based) (ostree:0)` that ends in
   `General (developer) mode`, and press `e`.
2. Go to the line that begins with `linux`, press the End key, type a space and then `rescue`.
3. Press Ctrl and X together. An encrypted disk asks for its passphrase, or for the PIN if you set one. At "Press Enter for system maintenance (or press
   Control-D to continue):" press **Enter**.
4. Type `ls /var/home` to see the user names, then `passwd NAME` with yours in place of NAME, and type the new password twice.
   The keyboard is the one that you chose at the installation.
5. Type `reboot`.

Passwords that KDE Wallet saved stay locked with the old password. If your boot menu asks for a password of its own when you press
`e`, that is one that somebody set on this PC.

## "A black screen says grub>", or you want only Windows again

**`grub>` means that TGOS's start program found no boot menu.** Mostly TGOS's partitions were deleted, or their disk is not
connected; a damaged TGOS boot partition shows the same screen. To start Windows, type `fwsetup` and press Enter, or restart and
choose Windows in the one-time boot menu (often F8, F11 or F12).

- **You want only Windows again:** do not only delete TGOS's partitions. Follow [Removing TGOS and keeping
  Windows](install-and-recovery.md#75-removing-tgos-and-keeping-windows), in that order. If you already deleted them, Windows is
  still there.
- **You deleted nothing:** check the disk's cable. If `grub>` stays, save your files and install TGOS again
  ([Recovery](install-and-recovery.md#7-recovery)).

## "Windows no longer starts" after installing TGOS or erasing a disk

First choose **Windows Boot Manager** in the one-time boot menu (often F8, F11 or F12). If Windows starts, only the boot order
changed. If it does not: Windows starts from a small partition that can be on another disk than drive C:. If that disk was erased,
Windows and your files are still there, and its start files can be written again: [the
steps](install-and-recovery.md#76-windows-no-longer-starts-after-a-disk-was-erased).

## A drive from Windows asks for a password

If you set no password for that drive, Windows encrypted it. Type the drive's 48-digit BitLocker recovery key, with the dashes
([where the key is](install-and-recovery.md#11-windows-recovery-key)). **[UNTESTED]**

## "Windows starts instead of TGOS"

1. Get the BitLocker recovery key first ([where it is](install-and-recovery.md#11-windows-recovery-key)).
2. In the firmware setup, put TGOS first in the boot order. The entry is called "Bazzite", or "Fedora" after the firmware lost its
   entries. If there is neither, choose the disk that holds TGOS in the one-time boot menu.

## "A notice says TGOS was updated, went back, started the previous version, or could not install an update"

A click on the notice opens the dashboard's page **Updates**.

- **"TGOS was updated to ..."**: nothing to do. If something stopped working since then, go back as described above.
  After an update from 0.1.8, and after a new installation, the PC can be slow for some minutes, once. Wait with
  a game until `systemctl status tgos-verity-migrate` says "inactive (dead)" ([KI-270](known-issues.md)).
- **"TGOS went back to the previous version"** and it says **"Updates skip"**: nothing to do.
- The same without "Updates skip": press **Keep TGOS ...** on that page.
- **"TGOS started the previous version"**: if you chose it in the boot menu, nothing is wrong. Otherwise the newer version did
  not start, and updates may load it again. To skip it, press **Keep TGOS ...** on that page. If it says the version
  failed to start several times in a row and this happens again, see [Recovery](install-and-recovery.md#7-recovery).
- **"TGOS could not install the last update"**: TGOS works as before, but newer versions do not arrive. If it says that something is
  full, make room: for "the disk", delete a game you no longer play; for "the boot partition", see
  [Recovery](install-and-recovery.md#7-recovery). The daily update then tries again.

## "Nothing starts at all"

You need a USB stick with the TGOS installer. No stick any more? Make one on another PC:
[Install from the ISO](install-and-recovery.md#2-install-from-the-iso), steps 1 and 2. Start the broken PC from the stick with
its one-time boot menu key (often F8, F11 or F12), with Secure Boot on.

**If you want your files first:** choose "Troubleshooting", "Rescue a TGOS system", type `1`, press Enter. An encrypted disk
asks for its passphrase (US keyboard layout). Press Enter again for a command line. Your files are in `/mnt/sysimage/home`.
Copy them to another disk, not to the stick that you started from. That needs some Linux knowledge, so ask for help. `exit` restarts.

**Reinstalling erases the disk you choose, with all files on it,** also your files in TGOS: they lie on the same partition as the
system. With Windows on the same disk, delete only TGOS's two partitions; a wrong click can delete Windows. Read [Install from the
ISO](install-and-recovery.md#2-install-from-the-iso) before you start.

## Still on 0.1.8?

> To see your version, run `rpm-ostree status` and look for `tgos.0.1.8`.
> 0.1.8 has no page Updates, no `ujust tgos-updates back` or `status`, and no notice at the login about updates. To leave a bad
> update:
>
> 1. In the boot menu, pick `TGOS (Bazzite-based) (ostree:1)`.
> 2. Run `ujust tgos-updates hold` and answer yes. Then restart.
> 3. The PC now gets no updates. Once a version newer than the bad one is out, run `ujust tgos-updates`.
>    Running it earlier would load the bad version again.
>
> If you installed extra packages with `rpm-ostree install`, read [Updates](install-and-recovery.md#6-updates) first: both lines of the
> boot menu can then be the same version, and that section says how to keep an older one.
>
> **The screen stays black instead of the login screen, or after the login:** the disk may be full (KI-229 and KI-235, both fixed since 0.1.10). Press
> `Ctrl`+`Alt`+`F3`, log in with your name and password, and type `df -h /var/home`. If it says 100 %, delete something large, for example a
> game's folder below `~/.local/share/Steam/steamapps/common`, and KDE's picture cache with `rm ~/.cache/*.kcache`. Then type
> `systemctl reboot`.

## What to send when you ask for help

These commands only look. They change nothing.

- `ujust tgos-updates status`: versions and updates (not on 0.1.8; use `rpm-ostree status`).
- `sudo tgos status`: every security check.
- `journalctl -b -1 -p err`: errors from the start before this one.

The output can contain your PC's name, your user name and other details. Read it before you post it in public.

The full guide, with its test records: [Installing, updating and recovering TGOS](install-and-recovery.md).
