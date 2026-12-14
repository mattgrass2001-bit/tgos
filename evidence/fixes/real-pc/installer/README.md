# The installer after the first installation on a real PC (2026-12-11, E-062 to E-064)

Everything here is VIRTUAL: QEMU/KVM with Secure Boot, a software TPM and a virtual IOMMU. The first three faults came from a real PC ([record](../../../physical/first-start-2026-12-10.md)); the
changed installer has not run on a real PC yet.

| 0.1.7 | Now | |
|---|---|---|
| A PC with Windows has UTC in its clock chip after the installer, also if one only looks around in it. Windows and the first start of TGOS are hours wrong | The chip stays on local time | [1](#1-the-clock-chip) |
| The page "User Creation" can make an administrator without a password | The switch for it is on and grey; text mode asks for the password | [2](#2-no-administrator-without-a-password) |
| After the restart a blue screen wants a password that stands nowhere | A page before the restart has the questions and the answers. The key is also a file on the EFI partition, and that way needs no password | [3](#3-the-blue-screen) |
| What an old Linux has left on the EFI partition stops the installation. The fix made after 0.1.7 had been shown only with the unattended ISO | It works in the interactive ISO | [4](#4-the-boot-files-of-an-old-linux) |
| TGOS installed in text mode starts with a text login | It starts its desktop | [5](#5-text-mode) |

## How it was tried

The starting point is the interactive ISO of 0.1.7 that this lab built on the same day, from the source of 0.1.7 and with the published image (id `fee3ac3cc4b3`). The file is not the released one.
[make-new-iso.sh](tools/make-new-iso.sh) puts the changed files on it, with the project's own `lab/iso-interactive-finish.sh`; `bootc-image-builder` did not run again. With the files of 0.1.7 the same steps
give the kickstart text of that ISO byte for byte. [make-new-unattended.sh](tools/make-new-unattended.sh) does it for the unattended lab ISO. (Both need the ISO as `bootc-image-builder` writes it. It is
called `...-installer.iso.bib` while `lab/image-iso.sh` runs, which deletes it at the end.)

[disk.sh](tools/disk.sh) makes a disk like the one of the real PC: an EFI partition with a stand-in for Windows' folder, Microsoft's reserved partition, an NTFS partition, 100 GB of free space and a
recovery partition. No Microsoft software is on it. [run-iso.sh](tools/run-iso.sh) starts the VM with a clock chip on Chicago's time, and [rtc-watch.py](tools/rtc-watch.py) asks QEMU twice a second what
the chip says and notes every write.

One thing differs from a real PC: the VMs have no HPET. With QEMU's HPET the chip gives no interrupt, and `hwclock` can write it but not read it ([log](hwclock-with-hpet.txt)). Anaconda reads it once, to
set its own clock. (The first look at 0.1.7 was made with the HPET and showed the fault all the same, through the kernel: [chip](old-first-look-chip.txt).)

| Run | Medium | The changed files |
|---|---|---|
| 0.1.7 | interactive | none |
| First (Secure Boot, network, boot files of an old Linux) | interactive | the clock, the boot files, the page and the rule for passwords (except for one comment) are the ones in the tree now; the parts for text mode (section 5) were not there yet |
| Text mode | interactive | without `xconfig --startxonboot` |
| Unattended; without a network and with Secure Boot off; another Linux on the disk | unattended; interactive | all as they are in the tree now (compared file by file; afterwards only the number of a record in a comment of clock.ks was corrected) |

The lab's disk failed in the middle of the first try without a network (10:51 UTC). That try was thrown away and made again in a new VM. The records of the other runs had been copied out before; the ISO
and the scripts had the same checksums afterwards as before, and the test disks had no errors.

## 1. The clock chip

The difference between the chip and the real time (UTC), from the recorder ([0.1.7](old-chip.txt), [now](new-chip.txt)) and the installers' journals ([0.1.7](old-installer-clock.txt),
[now](new-installer-clock.txt)). Windows expects -6:00.

| | 0.1.7 | Now |
|---|---|---|
| The PC starts | -6:00 | -6:00 |
| 65 s after the first answer from the network, while the person still looks at the first pages | **0:00** (08:15:24) | -6:00 |
| Every 11 minutes after that | **0:00** again (08:26:23, 08:37:22, 08:48:21) | -6:00, no write in 14 minutes of network time (09:09 to 09:23) |
| Anaconda's last step, `hwclock --systohc --local` | **0:00** (08:30:54) | 0:00 (09:23:15) |
| TGOS's section, three seconds later | - | **-6:00** (09:23:18, [log](new-after-installation.txt)) |
| The installer stays on for half an hour | **0:00** | -6:00 until the restart (09:53:43) |
| The first start of TGOS | six hours ahead for 191 seconds, until the network corrects it by 21600 seconds; the chip is right again at 08:53:31 ([log](old-first-start.txt)) | right from the start; the network corrects it by 2 seconds ([log](new-first-start.txt)) |

So two things wrote UTC, not one:

- **The kernel.** With `rtcsync` in `/etc/chrony.conf` the kernel writes the time into the chip by itself, in UTC, soon after the network has answered. Stopping chronyd alone does not end that, setting the
  clock does. That is why it was enough to start the installer.
- **Anaconda itself.** `--local` means the local time of the system that runs `hwclock`, and the installer's own system has no time zone (no `/etc/localtime`). With the kernel's writing switched off one
  can see it: the chip goes from -6:00 to 0:00 at that moment. The record of the real PC says that this step wrote local time; by what is seen here it wrote UTC. The PC's log fits: two seconds after the network's answer
  `hwclock --hctosys --localtime` read the chip and the clock did not go back, so the chip was on UTC by then.

[clock.ks](../../../../image/installer/clock.ks) therefore has two parts, in both ISOs: before chronyd starts, `rtcsync` is taken out; after the installation the clock is set once, chronyd is stopped, and the chip is
written with the new system's time zone, read back and logged. It never stops an installation. The installed TGOS keeps `rtcsync`: there systemd has told the kernel the time zone.

| Case | What happens |
|---|---|
| The order of the real PC: Anaconda reads the chip after the network has set the clock | the clock falls back to local time and is right again after three minutes; the chip is not touched ([log](new-order-of-the-real-pc.txt)) |
| The unattended ISO, Berlin | Anaconda's step 0:00, two seconds later +1:00:00; right from the first start on ([log](unattended.txt)) |
| Another time zone in the installer (New York) than the chip had (Chicago) | the chip gets New York's time, as the new system reads it ([log](text-mode.txt)) |
| Without a network | Anaconda's step writes a time that is three hours off, because it had put its clock forward to the date of the medium. Three seconds later the chip goes on as Windows left it ([log](no-network.txt)) |
| Only looking around, "Quit" after four minutes of network time | the chip stays on Windows' time ([log](another-linux.txt)). 0.1.7 had written UTC after 65 seconds |

## 2. No administrator without a password

Anaconda's rule for users has the word `empty`. [0.1.7](01-user-page-of-0.1.7.png): the switch "Require a password to use this account" can be turned off, "Add administrative privileges" stays on, and
the page is complete. [Now](02-password-required.png): the switch is on and grey, a click does nothing, "The password is empty", and "Done", pressed three times, does not leave the page.

The rule is [90-tgos.conf](../../../../image/installer/product/etc/anaconda/conf.d/90-tgos.conf), which gets into the installer through `images/product.img`. Anaconda says that it has read the
file ([log](new-after-installation.txt)). Text mode does not look at this rule: there "Use password" can be switched off, and the overview then says that the administrator will be created. So TGOS has a page of its own there
([picture](06-text-mode.png)): it comes before the installation starts, only if a user has no password, and nothing but a good password or quitting gets past it.

## 3. The blue screen

### The page before the restart

[The page](04-page-before-the-restart.png) comes when the person presses "Reboot System" after the installation. It is an Anaconda add-on of TGOS's own
([files](../../../../image/installer/product/usr/share/anaconda/addons/org_tgos_kernel_key)); nothing of Anaconda is patched. That place was chosen because the installation is finished and saved then, the request for
the key is known, and nothing lies between reading and the blue screen. A page on the overview would come 15 minutes too early, and only to tell something.

| It must not | What it does | Seen |
|---|---|---|
| be skipped by accident | "Restart now" is where "Reboot System" was, so it works only after five seconds | [picture](03-a-double-click-stops-here.png), two seconds after a double click on "Reboot System" |
| hold up a PC without a person or a screen | after 30 minutes the PC restarts by itself | shown at 09:23:41 ([log](new-after-installation.txt)), restarted at 09:53:43 ([chip's record](new-chip.txt)) |
| come without a reason | it looks whether the key of the installed TGOS is in the firmware's request (`MokNew`) | Secure Boot off, so no request: "nothing to say", the PC restarts two seconds after the click on "Reboot System" ([log](no-network.txt), last lines) |
| come in an automatic installation | with a kickstart file of one's own it is not in Anaconda's list of pages; the unattended ISO does not contain it | unit test; [unattended](unattended.txt) |
| spoil the finished installation | any fault in it is caught, and the PC restarts as before | unit test |

In text mode nothing can follow Anaconda's last page, so the same words come before the installation starts, if Secure Boot is on ([picture](06-text-mode.png), lower half).

### The key as a file

The installer copies the certificate to the top of the EFI partition as `TGOS-KERNEL-KEY.cer`. Tried with the keyboard on the disk of the first run:

| Step | Seen |
|---|---|
| The blue screen comes, and the PC is switched off there | shim has thrown the request away. The next start counts down from ten, then GRUB says `bad shim signature`; the start after that has no blue screen at all |
| The blue screen again (with the firmware variables of that moment) | its menu has "Reset MOK" where "Enroll MOK" was |
| "Enroll key from disk", `SYSTEM`, [the file](05-the-key-on-the-disk.png), "Continue", "Yes", "Reboot" | no password; TGOS starts, `mokutil` lists the key, `tgos status` says MET_ON_VIRTUAL_TPM ([log](new-first-start.txt)) |
| The same at the first blue screen, while the request still waits | works too; the blue screen comes once more, counts down and goes on by itself |

The way to this screen from TGOS's boot menu belongs to the section [menu](../menu/README.md).

## 4. The boot files of an old Linux

[disk.sh](tools/disk.sh) `stale` puts what the real PC had on the EFI partition: `EFI/fedora/grub.cfg` that names a file system that is gone. 0.1.7 stops there with `Bootloader write config: grub2-mkconfig`
([log](../../../M5/0.1.7/beside-windows/stale.txt)). The interactive ISO with [shared-efi.ks](../../../../image/installer/shared-efi.ks) ([log](new-stale-disk.txt)) says that it replaces these files, keeps ostree
away from GRUB, and installs; TGOS starts, and Windows' partition and the recovery partition are unchanged ([log](new-first-start.txt), last lines).

If the Linux that starts from `EFI/fedora` is still on the PC, the installation stops ([picture](07-another-linux-is-still-there.png), [log](another-linux.txt)). Until now only a unit test had shown that.
The other Linux, its boot files, Windows and the recovery partition have the same checksums as before. TGOS's two new partitions are in the empty space by then. "Exit Installer" restarts the PC.

## 5. Text mode

Nobody has to ask for it: Anaconda changes to text mode when its graphical display does not start. An installation in it ([log](text-mode.txt)) showed two things that were not in the plan for this section:
the administrator without a password (above), and a text login instead of the desktop. `xconfig --startxonboot` in the kickstart text corrects the second one: the unattended ISO
installs in text mode too, and its TGOS starts the desktop ([log](unattended.txt)). The installation with a person in text mode was not repeated after that.
With a network connection Anaconda 45.30 does not get that far: it asks "Connect via RDP" or "Use text mode" and stops with an error at either answer. That is its own fault, and 0.1.7 has it too.

## Tests

`tests/test_installer.py` (25 tests) runs the kickstart sections themselves, as `lab/image-iso.sh` puts them together, with stand-ins for the chip, `chronyd` and the firmware; the stand-in for the installer has only
the programs that the real one has. `tests/test_interactive_iso.py` has one new test and one that looks at more, `tests/test_hands_on.py` one that looks at more. On the code before the change all 25 fail, and so do
these three ([list](new-tests-on-the-old-code.txt)).
[mutate.py](tools/mutate.py) puts 48 faults into the new files, one at a time, and the tests notice every one ([list](mutations.txt)).

## What this does not show

- A real PC, and the image of 0.1.8: these ISOs contain the image of 0.1.7. The ISO that `lab/image-iso.sh` builds for 0.1.8 has to go through `lab/image-install-test.sh` and one installation by hand.
- The page when the installer is used from another PC (RDP). It has the same time limit there. Its text is in English only, in every language of the installer.
- The page on other screens than 1280x800. Its letters grow with the screen; from 800x600 to 3840x2160 it was only drawn outside the installer, to look at the layout.
- A clock that a person sets by hand in the installer (unit test only).
- If the installation stops between Anaconda's step for the clock and TGOS's section, UTC stays in the chip. Only Anaconda's own steps (network, users, start image) and the `bootc switch` that
  bootc-image-builder adds run in between, nothing of TGOS.
- After the order of events of the real PC the installer's own clock is wrong for about three minutes. Only its logs show that.
