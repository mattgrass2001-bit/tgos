# The first installation on real hardware (PHYSICAL, 2026-12-10): stopped by an old Linux's GRUB file

The project lead started the 0.1.7 stick on their own PC (Gigabyte Z890, Radeon RX 9070 XT and Intel graphics, Secure Boot on) and installed into about 159 GB of
unallocated space on the Samsung NVMe disk, next to Windows 11, not on the separate disk that the instructions named. Source: the lead's report, a photo of the screen
(not published), and a read-only look at the disk from Windows afterwards.

**What worked (the first results of TGOS's installer on a real PC):** the stick started in UEFI mode, the installer's graphical pages worked on this PC, automatic partitioning used the free
space and left every Windows partition alone, and the image was copied (10.4 GB).

**Where it stopped (20:07 to about 20:20 CST), from the photo:**

> The following error occurred while installing the payload. This is a fatal error and installation will be aborted. The command 'ostree container image deploy
> --sysroot=/mnt/sysimage --image=/run/install/repo/container --transport=oci' exited with the code 1: error: Performing deployment: Bootloader write config: grub2-mkconfig: Child
> process exited with code 1

**Cause.** Installed into free space, TGOS shares the disk's EFI partition with Windows. There was still the folder `EFI/fedora` of an older Fedora-type Linux (grub.cfg of 2026-09-22, its
file system no longer on the PC). ostree takes GRUB for the active boot loader as soon as a folder in `EFI` (except `BOOT`) holds a `grub.cfg`, and then runs `grub2-mkconfig`, which cannot
work in the installer (ostree v2026.4, `ostree-bootloader-grub2.c`; the same cause: Red Hat bug 1575957, Bazzite's troubleshooting page). No lab test had such a file, or shared Windows' EFI partition.

**Proof, VIRTUAL** (`lab/beside-windows-test.sh`, a disk laid out like this PC's, with a copy of its EFI partition, Secure Boot on):
- with the old files: the same error, word for word ([log](../M5/0.1.7/beside-windows/stale.txt));
- without them: installed next to Windows, started, `tgos status` met on a virtual TPM, all 138 boot files of Windows and its partitions unchanged ([log](../M5/0.1.7/beside-windows/clean.txt)).

**The fix for the installer** (`image/installer/shared-efi.ks`, from the next ISO on): with the old files still there, the same test installs, starts and leaves Windows unchanged ([log](../M5/0.1.7/beside-windows/stale-with-fix.txt)).

**The graphics messages.** The lead also saw errors such as "GPU failed to initialize" while the stick started. The installer (Fedora's own environment) contains the amdgpu, i915 and xe drivers but
none of their firmware (0 files each in its install.img), so they give up and the simple screen of the firmware stays in use. They did not stop the installation. The installed TGOS has the
firmware ([check](../handoff/hardware-support-0.1.7.txt)), and at its first start both graphics chips had their drivers and the Radeon drew the desktop with acceleration
([record](first-start-2026-12-10.md)).

**Cleaned up on the PC, at the lead's request** ("so that all that is there is windows, and the empty space is ready for the TGOS install"), by a script that three reviewers had checked, after two
backups (raw image of the EFI partition, both copies of the partition table, boot entries): the older Linux's 17 files, its entry "Fedora" in the firmware, and the two partitions of the failed
installation (made at 20:07, last mounted on `/mnt/sysimage/boot`, label `tgos_fedora`). The fallback loader is Windows' boot manager again. Checked afterwards: four Windows partitions at
their old places, 158.8 GB unallocated, Windows' boot files unchanged, Windows Boot Manager alone in the boot list.

**How it went on:** the same evening a second installation on this PC went through, but its first start stopped at the missing kernel key ([DEVELOPMENT.md](../../DEVELOPMENT.md) E-063). After
the key was enrolled, TGOS started at 23:30 CST, and `sudo tgos status` said `met` ([record](first-start-2026-12-10.md), E-064).
