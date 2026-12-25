# Removing TGOS from a PC with Windows: what the PC does after each step (E-880)

Level: **VIRTUAL**. QEMU without KVM, OVMF 2024.02 (Secure Boot on, Microsoft's keys), swtpm, one disk with an EFI partition that two systems share, as the installer
leaves it next to Windows. Made on 2026-12-24 with the boot files of the pinned desktop base: shim 16.1-7, GRUB 2.12-84.fc45 and bootupd's static GRUB configuration.
**Windows is a stand-in:** a small EFI program signed with a throwaway key, put where `bootmgfw.efi` lies, which prints a marker and the values of PCR 4 and 7
(`standin.c`). In these runs no Windows ran, and no command of Windows was tried.

`build.sh` makes the disks, `run-all.sh` runs every case, `drive.py` types on the serial console and records it (`logs/NAME.txt` and `.serial.raw`, pictures of the
screen as `.png`). The list of the disks and the sums of the files that came from the base image: `disks.txt`. All runs passed (`run-all.out`).
An `ok` is no proof for a case that only waits and takes a picture, and `run-more.sh` (below) says `ok` for any case, because `drive.py` ends with 0 even when an expected text
did not come: what the tables say about those, and about `b2-exit-no-windows-entry`, which `run-all.out` does not list, was read from their logs (`logs/`).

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
deleted. Not shown in these runs: the commands in Windows (`bcdedit`, Disk Management, `mountvol`), a real firmware, and real Windows. Section 7.6 (writing Windows' start files again
with `bcdboot`) was not tried in this run; what ran of it on a Windows machine is [below](#the-guides-windows-steps-on-a-windows-machine).

## What happens with Windows' boot manager at the fallback path, and when the start stops at `grub>` (E-882)

Level: **VIRTUAL**, the same machine, disks and stand-in. `build-more.sh` makes further disks after `build.sh`, `run-more.sh` runs the cases (`logs/q*` and
`logs/g*`). The question: [section 7.6](../../docs/install-and-recovery.md#76-windows-no-longer-starts-after-a-disk-was-erased) puts `bootmgfw.efi` at `EFI\Boot\bootx64.efi`
on a partition that TGOS starts from too. `EFI/BOOT/BOOTX64.EFI` and `EFI/fedora/shimx64.efi` of the pinned base are the same file, byte for byte (sha256
`351e131d...`), so copying the second over the first gives TGOS its file back.

| Case | State of the disk, the firmware's entries | What happened |
|---|---|---|
| `q2-winfb-no-entries` | Windows' program at the fallback path, TGOS whole, no entries | Windows starts; no entry for TGOS is made |
| `q2-copyback-no-entries` | TGOS's file copied back, no entries | shim's fallback program makes an entry "Fedora" and TGOS's boot menu comes |
| `q3-copyback-windows-entry-first` | TGOS's file copied back, a Windows entry first | Windows starts from its entry |
| `g1`, `g4` | `/boot/grub2/grub.cfg` missing, or empty | `grub>` |
| `g2` | the file system of `/boot` damaged | `grub>` |
| `g3` | `EFI/fedora/grub.cfg` on the EFI partition missing | `grub>` |
| `g6` | bootupd's menu without TGOS's entries | the firmware's setup, not `grub>` |
| `g7` | the kernel missing | GRUB's error, then the menu, not `grub>` |

What bootupd does with Windows' program at the fallback path was read, not run: with db without Microsoft UEFI CA 2023 and Secure Boot on, `tgos-boot-loader-update`
finds a file that differs and leaves bootupd's check on, so no boot loader update is written (KI-260); elsewhere a later shim update writes shim over it
(bootupd 0.3.2 `filetree.rs`, [sources](../boot-loaders/e472/README.md)).

## The guide's Windows steps on a Windows machine

Level: **VIRTUAL**: GitHub's `windows-latest` (Windows Server 2025, build 26100, a Hyper-V virtual machine, UEFI), in a temporary workflow (commits d92688a4, 44c22294 and 135b5d04 of pull request 365; removed before the merge). Nothing was restarted, and
no disk of the machine was erased. The output of the steps: [run 1](windows/run-1.txt), [run 3](windows/run-3.txt), [run 4](windows/run-4.txt).

| What | What happened |
|---|---|
| `bcdedit /set {fwbootmgr} displayorder {bootmgr} /addfirst` | "The operation completed successfully." |
| `mountvol S: /S`, `dir S:\EFI` | the EFI partition that Windows started from |
| The removal lines (`copy /y ...bootmgfw.efi ...bootx64.efi`, `rmdir /s /q ...\fedora`) on a partition made for it | "1 file(s) copied.", the folder gone |
| `bcdboot C:\Windows /s Q: /f UEFI` on an empty EFI partition | "Boot files successfully created."; it writes `EFI\Boot\bootx64.efi` itself, the same file as `bootmgfw.efi` |
| `bcdboot C:\Windows` (no `/s`) with another file at the fallback path | the fallback file is left alone; "Windows Boot Manager" is put first in the firmware's boot order again |
| `bcdboot C:\Windows /f UEFI` (no `/s`) | an error: `/f` needs `/s` |
| `manage-bde -unlock -?` | `-RecoveryPassword`, short `-rp` |
| `tools/check-windows-pc.py`, as administrator and as a standard user | names the disk that Windows is on and starts from, and the other disk of the same model and size |

Not shown on Windows: a PC on which Windows starts from another disk than drive `C:`. In these runs both were on disk 0; the answer that names two disks was tested with a
made-up `kernel32` only (UNIT, `tests/test_check_windows_pc.py`).

