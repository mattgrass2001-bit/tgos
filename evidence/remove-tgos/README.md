# Removing TGOS from a PC with Windows: what the PC does after each step (E-880)

Level: **VIRTUAL**. QEMU without KVM, OVMF 2024.02 (Secure Boot on, Microsoft's keys), swtpm, one disk with an EFI partition that two systems share, as the installer
leaves it next to Windows. Made on 2026-12-24 with the boot files of the pinned desktop base: shim 16.1-7, GRUB 2.12-84.fc45 and bootupd's static GRUB configuration.
**Windows is a stand-in:** a small EFI program signed with a throwaway key, put where `bootmgfw.efi` lies, which prints a marker and the values of PCR 4 and 7
(`standin.c`). No Windows ran, and no command of Windows was tried.

`build.sh` makes the disks, `run-all.sh` runs every case, `drive.py` types on the serial console and records it (`logs/NAME.txt` and `.serial.raw`, pictures of the
screen as `.png`). The list of the disks and the sums of the files that came from the base image: `disks.txt`. All runs passed (`run-all.out`).

| Case | State of the disk, order of the firmware's entries | What happened |
|---|---|---|
| `control-before-deletion` | whole, TGOS first | the GRUB menu of TGOS's `/boot` (stand-in) |
| `a-partitions-deleted` | TGOS's `/boot` and system deleted, TGOS first | stops at `GRUB version 2.12` and a `grub>` prompt, still after 120 s. The Windows entry is not tried |
| `b-exit` | the same, `exit` typed | Windows starts, but PCR 7 differs from a direct start: likely BitLocker's recovery key. The guide does not give this way |
| `b2-exit-no-windows-entry` | the same without a Windows entry, `exit` typed | `grub>` again: shim's fallback program makes an entry "Fedora" for the same files |
| `b-fwsetup` | the same, `fwsetup` typed | the firmware setup opens, and Windows can be chosen there |
| `c-windows-first` | the same, Windows first | Windows starts straight away, with the PCR values of a normal start |
| `d1-fedora-folder-deleted` | `EFI/fedora` deleted as well, TGOS first | the firmware goes on to the Windows entry, and Windows starts |
| `d2-no-windows-entry` | the same, no Windows entry in the firmware | shim's fallback program (`EFI/BOOT/fbx64.efi`) restarts the PC again and again ("Boot Option Restoration") |
| `d2-key-pressed` | the same, a key pressed at the countdown | a menu; "Continue boot" comes back to the countdown |
| `d3-no-entries-at-all` | `EFI/fedora` deleted, no entries at all | restarts again and again, as `d2` |
| `d4`, `d5` | `EFI/fedora` and `fbx64.efi` deleted | "No bootable option or device was found": deleting `fbx64.efi` is no repair |
| `d6-bootx64-restored` | `EFI/BOOT/BOOTX64.EFI` is the Windows program again, no Windows entry | Windows starts |
| `e-no-entries-fedora-folder-left` | only the partitions deleted, no entries at all | `grub>` |
| `sboff-*` | Secure Boot off, no TPM | the same as `a` and `d2` |

What the guide takes from it ([section 7.5](../../docs/install-and-recovery.md#75-removing-tgos-and-keeping-windows)): put Windows first and start it before anything is
deleted; then TGOS's two partitions; then, on a shared EFI partition, put `bootmgfw.efi` into the fallback path `EFI\Boot\bootx64.efi` **before** `EFI\fedora` is
deleted. Not shown: the commands in Windows (`bcdedit`, Disk Management, `mountvol`), a real firmware, and real Windows. Section 7.6 (writing Windows' start files again
with `bcdboot`) was not tried at all.
