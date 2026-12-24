# Installing, updating and recovering TGOS

**Something broke? Start with the short page [When something goes wrong](when-something-goes-wrong.md).**

> **Development build. Only one physical PC has run TGOS so far** ([physical-validation.md](physical-validation.md)): 0.1.7 was
> installed on it by hand next to Windows ([record of its first start](../evidence/physical/first-start-2026-12-10.md)), and 0.1.8, 0.1.9 and 0.1.10 came as updates (E-280, E-492, E-497).
> Unless it says otherwise, everything below
> was exercised only on **virtual hardware** in the lab (QEMU/KVM, OVMF Secure Boot, swtpm vTPM). Steps that have not been
> run anywhere are marked **[UNTESTED]**. The tests of version 0.1.7 are in DEVELOPMENT.md E-057, E-059
> and E-062 to E-069; those of 0.1.8 in E-144 to E-146 (E-146 PHYSICAL, the others VIRTUAL); the release run of 0.1.9 is E-286 (VIRTUAL);
> that of 0.1.10, the current version, is E-509 ([judged results](../evidence/M5/0.1.10/judged-stages.txt), VIRTUAL), and its first start on that PC is E-497 (PHYSICAL)
> (numbers such as E-057 and D-006 are entries in that file), those of 0.1.6 in E-054 to E-056. The steps that a person does
> with mouse and keyboard were done that way with 0.1.4 and 0.1.5, and the installation, the first start, `hold` and the
> updater app again with 0.1.6; with 0.1.7 the installation, the first start and the updater app, on the physical PC
> (E-051, E-052, E-055, E-056, E-062 to E-064; records
> with pictures: [0.1.4](../evidence/M5/0.1.4/by-hand/README.md), [0.1.5](../evidence/M5/0.1.5/by-hand/README.md),
> [0.1.6](../evidence/M5/0.1.6/by-hand/README.md), [0.1.6 after the publication](../evidence/M5/0.1.6/by-hand-public/README.md)).

**To try TGOS on a spare PC, read sections 1 to 3. Section 7 is for problems; section 8 holds the records of the update
tests.** A PC with Bazzite can switch instead of installing: [§2.1](#21-from-an-installed-bazzite-instead-of-the-iso)
(tried in a VM only, E-147). Read section 2 to its end before you begin,
and keep this guide open on another device, because the PC itself is busy then. The links called "picture" show the real
screens of versions 0.1.4, 0.1.5 and 0.1.6. What is different from 0.1.8 on is marked "since 0.1.8", from 0.1.9 on
"since 0.1.9". The changes of its
installer were tried in VMs, on the ISO of 0.1.7 ([record](../evidence/fixes/real-pc/installer/README.md)).

TGOS is Bazzite (Universal Blue), a Linux for gaming, as a bootc image. It normally starts in **Protected Gaming Mode**, with
the protections that Epic's Easy Anti-Cheat (EAC) v2 for Linux asks for. A second entry in the boot menu, **General
(developer) mode**, is for everything else ([protected-gaming-mode.md](protected-gaming-mode.md)). TGOS keeps Bazzite's
signed boot chain and kernel: Microsoft-signed shim, Fedora-signed GRUB, and a kernel and modules signed by Universal Blue.
It adds no signing keys of its own to that boot chain. Since 0.1.6 the project has keys of its own, but only for the
signatures of its update images (§6).

**The installer ISO of 0.1.10 has been public since 2026-12-24** ([release `v0.1.10`](https://github.com/mattgrass2001-bit/tgos/releases/tag/v0.1.10), [D-100](decisions.md#d-100)): the
file that the release run built and recorded, in four parts that you join (§2, step 1). Since 0.1.6 an installed TGOS looks once a day for a new
version and accepts it only with the project's signature (§6; the update images are signed on GitHub and have been public
since 10 December 2026). But security fixes arrive only when this small project publishes a new
version: a fix of Bazzite can take weeks. Use TGOS for tests, not as your everyday PC. The ISOs of 0.1.7 and 0.1.6 are not
published; their checksums are in the folder `release/`.

## 1. What the PC needs

**Do not install 0.1.10 on some ASUS boards for AMD Ryzen (AM4).** By reports to Red Hat, the kernel of this version freezes there right after the boot menu, with a
dark screen: PRIME B350-PLUS, PRIME A320M-K, PRIME A320I-K and a "PRIME 450-PLUS" ([KI-276](known-issues.md)). Others may be affected. That the installer starts proves nothing, because
it has another kernel. The [release page](https://github.com/mattgrass2001-bit/tgos/releases/tag/v0.1.10) says what to do instead. Windows names the board in its program
"System Information" (`msinfo32`), in the line "BaseBoard Product" **[UNTESTED]**.

Most of this is set in the **firmware setup**, the PC's own settings program, often called BIOS. It looks different on every
PC, and the names in it vary.

- **Opening it from Windows:** hold the Shift key while you click **Restart** in the Start menu, then choose
  **Troubleshoot**, **Advanced options**, **UEFI Firmware Settings** and **Restart**.
- **Opening it without Windows:** right after you switch the PC on, press a certain key again and again. It is often Del or
  F2; the PC's manual names it.
- **The one-time boot menu** has another key, often F8, F11 or F12. It starts the PC once from a USB stick or another disk
  and changes no setting.

**If Windows stays on the PC, have its recovery key ready before you change anything in the firmware setup.** Other settings
for Secure Boot or the TPM change what Windows' TPM measures, so Windows may ask for the BitLocker recovery key on its next
start. Many PCs have this encryption on without their owner knowing; Windows Home calls it "Device encryption". The key is
usually in your Microsoft account: <https://aka.ms/myrecoverykey>.

**If Windows is on the PC, check the PC first.** A program in the folder of this project reads the firmware and the TPM and
says what has to be changed, for example Secure Boot, the TPM or the IOMMU. It needs no administrator rights, and it changes
nothing.

1. Install Python 3.11 or newer, for example from the Microsoft Store.
2. Copy the project folder to the PC (for this check, `src`, `tools` and `data` in it are enough) and open it in File Explorer.
3. Click into the address bar at the top, type `powershell` and press Enter.
4. In the window that opens, type `python tools\check-windows-pc.py` and press Enter.

Each line with `[FIX ]` names something to change. The program also compares the firmware's measurement log with the TPM,
which is what TGOS's most important check depends on. It names your TPM (for example "AMD fTPM") and its firmware version, and
says if AMD, Activision or ST list that firmware as needing an update (E-102, E-103). It names your board, its BIOS and chipset, and
says if the board's maker lists such boards as having the pre-boot DMA flaw that Riot found (CERT VU#382314): a BIOS from before 2025
cannot have the fix, so install the newest one from the maker's support page (E-103). It
also says whether the firmware holds Microsoft's 2023
Secure Boot certificates, which a future shim may need, and how far Windows has got with adding them (E-105), and whether the firmware's
list of revoked boot programs (dbx) holds Microsoft's revocations (E-106). None of these lines stops
TGOS; they are unit-tested only. At the end it
lists those of your games (from Steam, the Epic Games
Launcher and the Riot Client) that TGOS's game list knows, and which of them to keep playing on Windows, for example VALORANT and
League of Legends. For that part it needs PyYAML: type `python -m pip install pyyaml` first. Unit-tested only (E-101); **[UNTESTED]** on
Windows. On the PC this project is developed on it finds nothing to change
([result](../evidence/physical/windows-precheck.md)).

| What the PC needs | Why | Firmware setting (names vary by vendor) |
|---|---|---|
| x86-64 (a normal PC with an Intel or AMD processor), UEFI boot | shim and GRUB, the programs that start TGOS, are EFI programs; legacy BIOS boot has no Secure Boot | "UEFI only", CSM (the old mode) off. A Windows that was installed in the old mode may then no longer start |
| Secure Boot with the **factory (Microsoft) keys** | EAC v2 accepts only well-known keys | Secure Boot on, "Standard"/"Windows UEFI" mode. If there is a setting for the **Microsoft 3rd-party UEFI CA**, allow it: shim is signed by it |
| TPM 2.0, a security chip that is often part of the processor | It records what the PC starts, and TGOS checks this record (measured boot and attestation) | "fTPM" (AMD), "PTT" (Intel) or "Security Device", enabled; if there is a choice of PCR banks: SHA-256 |
| IOMMU, which limits the memory that a device can reach | DMA protection: no device reads the memory on its own (EAC v2 requirement 5) | "VT-d" (Intel) or "IOMMU"/"AMD-Vi" (AMD); "Kernel DMA Protection" on if offered |
| 64 GB+ disk | Bazzite's root file system needs at least 40 GiB | - |
| AMD or Intel graphics | The ISO is made for them. On the first real PC a Radeon RX 9070 XT draws the desktop, and the Intel graphics has its driver ([record](../evidence/physical/first-start-2026-12-10.md), E-064). Everything else is **[UNTESTED]** | - |

- **NVIDIA graphics: take another PC for a first try.** There is an NVIDIA-open image (`tgos-nvidia`, for Turing or newer:
  GTX 16, RTX 20 and later), but no installer ISO of it. Install the desktop image, run `ujust tgos-updates nvidia` in a
  terminal (§3; a large download, signed like every update) and restart. The NVIDIA modules are signed with the Universal Blue key
  that the installer enrolls anyway, so no extra key is needed (E-027). The NVIDIA image of 0.1.7 booted in a VM in Protected
  Gaming Mode, and the kernel accepted the driver's signature, both when the lab loaded it from its own registry
  ([log](../evidence/M5/0.1.7/nvidia-open.txt), E-057) and when `ujust tgos-updates nvidia` loaded it from GitHub's registry
  ([log](../evidence/M5/0.1.7/github-nvidia.txt), E-059; §6). Neither VM has an NVIDIA card. **[UNTESTED]** on any real GPU.
- **Not targets today:** Steam Deck and other handhelds (D-006), virtual machines for real play (TGOS always reports them as
  virtual), ARM.

**If another system stays on the PC:**

- **Windows:** a disk of its own for TGOS is the simplest. TGOS can also go into empty (unallocated) space on Windows' own disk,
  64 GB or more: §2 step 4, "Next to Windows on the same disk". If you unplug the disk with Windows for the installation, set
  the clock afterwards ([§3](#3-check-what-you-got), "The clock").
- **Starting Windows afterwards:** TGOS's boot menu does not list Windows. Make TGOS the first entry in the firmware's boot
  order (it is called "Bazzite" there in the lab's VMs) and start Windows the other way, once each time:
  - from TGOS, type `boot-windows` in a terminal (§3). It asks for your password and restarts straight into Windows; the
    start after that is TGOS again. It is Bazzite's: it sets the firmware's choice for the next start only (`efibootmgr
    --bootnext`), so the firmware starts Windows itself, as from its one-time boot menu. Read in Bazzite's source,
    **[UNTESTED]** on TGOS. Bazzite's `ujust setup-boot-windows-steam` puts the same command into Steam, but it also lets
    every administrator account change the firmware's boot entries without a password;
  - or use the firmware's one-time boot menu (§1).

  Not the other way round: a start of TGOS through the firmware's menu can fail the check MB-2 (§7) **[UNTESTED]**. If
  Windows starts by itself one day, see [§7](#7-recovery), "Other questions".
- **Another Linux:** do not put TGOS next to it on the same disk. The installer of 0.1.7 stops with an error, after it has
  changed the disk, when any folder except `BOOT` on the EFI partition, from which the firmware starts the systems, holds the
  GRUB file (`grub.cfg`) of another Linux ([§7](#7-recovery), E-062). A Fedora-based Linux (Fedora, Bazzite, Nobara, Silverblue
  and others) even uses the same folder there as TGOS, `EFI/fedora`: if TGOS replaced it, the other system would no longer
  start. Use a separate disk. Windows has a folder of its own. **Since 0.1.8** files that an old Linux has left there do not
  stop the installer any more. It stops only if a Linux that is still on this PC starts from `EFI/fedora`, and leaves that
  Linux as it is ([§7](#7-recovery)).

## 2. Install from the ISO

> **The installation erases the disk you choose,** unless TGOS goes into empty space on it (step 4, "Next to Windows on the same
> disk"). An erased Windows comes back only by installing it again. Use
> a spare PC. Back up what you need, and unplug disks that must not be touched. Step 5 enrolls a Secure Boot key in the PC's
> firmware storage.

This section was done by hand in the lab with the delivered ISO of 0.1.5, on a virtual PC with two disks that had Windows
partitions on them, and again with the delivered ISO of 0.1.6, on an empty disk next to a disk with the partitions that
Windows 11 makes ([record](../evidence/M5/0.1.6/by-hand/README.md), E-055). Both times the disk that was not chosen stayed
as it was, bit by bit. 0.1.7 was installed by hand on a real PC, from a USB stick with the files of the ISO
([log](../evidence/physical/usb-stick-0.1.7.txt)), next to Windows on the same disk. The first try stopped at the boot files of
an old Linux ([record](../evidence/physical/first-install-2026-12-10.md), E-062; §7). The second went through, and TGOS started once
the key of step 5 was confirmed ([record](../evidence/physical/first-start-2026-12-10.md), E-063, E-064).
The unattended lab variant of 0.1.7
was installed, in a VM and without a person ([judgement](../evidence/M5/0.1.7/iso/judged-install.txt),
[log](../evidence/M5/0.1.7/iso/tgos-iso-install.txt), E-057). A system installed from the ISO of 0.1.6
follows `stable` and is offered 0.1.7 by its daily update (shown in a VM with the lab variant of
that ISO, §6). The published ISO of 0.1.8 was installed by hand on an empty disk in a VM before its upload: the steps below,
the key of step 5, `tgos status` and the first update passed ([record](../evidence/M5/0.1.8/iso-by-hand/README.md), E-208,
VIRTUAL). No real PC has been installed from it. The ISO of 0.1.9 was joined from its four parts and
installed by hand on an empty disk in a VM in the same way ([record](../evidence/M5/0.1.9/iso-by-hand/README.md), E-286, VIRTUAL). The one of
0.1.10, which step 1 downloads, was installed in VMs on the second of two equal disks and next to Windows' files. There a file answered
the installer's questions, and the key of step 5 was enrolled already; nobody went through the steps below with this ISO
([outputs](../evidence/M4/0.1.10/cases/README.md#the-installer-of-the-release-run-itself), VIRTUAL; its first update was not tried). On a real PC it is **[UNTESTED]**. Set up the firmware (§1) first.

1. **Download, join and check the file.** The ISO of 0.1.10 is `tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso` (6.91 GB;
   build record [artifacts.txt](../evidence/M4/0.1.10/iso/artifacts.txt)). GitHub takes no file of 2 GiB or more, so the
   [release `v0.1.10`](https://github.com/mattgrass2001-bit/tgos/releases/tag/v0.1.10) has it in four parts: `tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso.part1`, `.part2`, `.part3` and `.part4`.
   Download the four parts into one folder. Joining needs about 14 GB of free space; delete the parts afterwards. Then join
   them in order and check the result against the SHA-256 written here, `89598fa01c931c01095f297bf7795f9203d9399763c99586aa0402e781a40c5c`:
   - **On Windows:** open the folder in File Explorer, click into the address bar, type `powershell`, press Enter, and run these
     two lines (they were tried on these parts in Windows PowerShell 5.1 and PowerShell 7 on GitHub's
     Windows Server 2025 machine, E-498; not yet on a Windows 10 or 11 PC):

     ```powershell
     cmd /c copy /b tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso.part1 + tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso.part2 + tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso.part3 + tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso.part4 tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso
     (Get-FileHash tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso).Hash -eq '89598fa01c931c01095f297bf7795f9203d9399763c99586aa0402e781a40c5c'
     ```

     After a while the second line must print `True`.
   - **On Linux:** run these two lines in that folder; the second must print `tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso: OK` (tried on these parts on GitHub's Ubuntu machine, E-498):

     ```sh
     cat tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso.part1 tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso.part2 tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso.part3 tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso.part4 > tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso
     echo "89598fa01c931c01095f297bf7795f9203d9399763c99586aa0402e781a40c5c  tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso" | sha256sum -c
     ```
   - **On macOS:** open Terminal, type `cd ` (with the space), drag the folder into the window, press Enter **[UNTESTED]**, and
     run these two lines; the second must print `tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso: OK` (tried in zsh on GitHub's macOS 15 machine with the parts of 0.1.9, E-494; for these GitHub had no free Mac):

     ```sh
     cat tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso.part1 tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso.part2 tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso.part3 tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso.part4 > tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso
     echo "89598fa01c931c01095f297bf7795f9203d9399763c99586aa0402e781a40c5c  tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso" | shasum -a 256 -c
     ```

   If the check fails, download the parts again and do not use the file. The same SHA-256 is in
   the folder [`release/`](../release/), file [`tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso.sha256`](../release/tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso.sha256), and in the release run's build record. GitHub signs it too
   ([D-100](decisions.md#d-100)): after the publication its workflow `iso.yml` joins the parts that the release serves, compares
   them with this SHA-256 and has GitHub sign the result (done on 2026-12-24, E-498). With GitHub's command line tool `gh`, signed in to any GitHub account, this checks that signature:
   `gh attestation verify tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso --repo mattgrass2001-bit/tgos --signer-workflow mattgrass2001-bit/tgos/.github/workflows/iso.yml --source-ref refs/heads/main --predicate-type https://github.com/mattgrass2001-bit/tgos/blob/main/docs/decisions.md#d-100`.
2. **Write it to a USB stick** of 8 GB or more. This erases the stick. Copying the file onto the stick is not
   enough. Use Fedora Media Writer (free, from `fedoraproject.org`, for Windows, macOS and Linux): choose **Select .iso
   file**, then the ISO and the stick, and press **Write** **[UNTESTED]**. On Linux, `dd` works too. On Windows, the
   project's own `tools\write-usb.ps1` (run as administrator; its first lines say how) checks the stick's serial number and
   the ISO's checksum before it erases anything, and reads the stick back afterwards: the first real stick was made with it.
   - If Windows then offers to format the stick, press **Cancel**.
   - Do not use a Ventoy stick: with Secure Boot on it needs a key of its own in the PC, and the check SB-3 then fails
     ([§7.3](#73-removing-an-extra-secure-boot-key-sb-3)).
3. **Boot the stick in UEFI mode with Secure Boot on:** plug it in, switch the PC on, open the one-time boot menu (§1) and
   choose the stick. If it is listed twice, take the entry with UEFI in its name.
   - **Do not turn Secure Boot off:** the installer then does not queue the key of step 5. If the firmware refuses the stick,
     allow the Microsoft 3rd-party UEFI CA (§1).
   - In the menu of the stick ([picture](../evidence/M5/0.1.4/by-hand/01-iso-boot-menu.png)), "Install TGOS 45" is
     preselected and starts by itself after a minute. Better press the down arrow and Enter: "Test this media & install TGOS
     45" checks the stick first (less than a minute in the lab, longer with a slow stick). "Supported ISO: no" on the screen
     is normal.
   - The installer is Fedora's own (Microsoft-signed shim, Fedora-signed GRUB and kernel) and shows Fedora's logo. TGOS
     itself will show Bazzite's. That is normal.
4. **Install.** The names below are the English ones. To leave without installing, press **Quit** on the overview page and
   then **Yes**. The PC restarts, and nothing on its disks has been changed. (The installer of 0.1.7 can change the clock of a
   PC with Windows even then: [§3](#3-check-what-you-got), "The clock". That of 0.1.8 does not.)
   - **Language:** choose it and press **Continue** ([picture](../evidence/M5/0.1.5/by-hand/03-language.png)). TGOS will use the same language. With a
     network cable the page may already be in the language of your country, because the installer asks a server of the Fedora
     project where the PC is.
   - On the **overview page** ([picture](../evidence/M5/0.1.5/by-hand/07-overview-no-disks-selected.png)), open four items one after the other, also
     those without an orange sign: **Keyboard**, **Time & Date**, **Installation Destination** and **User Creation**. Leave each
     page with **Done** at the top left.
   - **Keyboard:** first, because you type your passwords with this layout. The installer takes the usual layout of the
     language, which may not be the one of your keyboard. **+** adds a layout and **-** removes one. The right one must be the
     first in the list. You can try it in the field on the right ([picture](../evidence/M5/0.1.5/by-hand/05-try-the-keyboard-layout.png)).
   - **Time & Date:** check the region and the city ([picture](../evidence/M5/0.1.5/by-hand/06-time-zone.png)). Without a network the installer knows
     only your language: with English (United States) it takes New York.
   - **Installation Destination** ([picture](../evidence/M5/0.1.5/by-hand/08-two-disks-none-marked.png)):
     - **Only the disk for TGOS may have the black check mark** ([picture](../evidence/M5/0.1.5/by-hand/09-only-the-disk-for-tgos-marked.png)). If the
       PC has one disk, it is marked already. If it has several, none is marked at first: click the one for TGOS. A click on a
       marked disk takes the mark away again. Check the name and the size of the marked disk. Disks without a mark are not
       touched. Two disks of the same model and size differ here in their free space, and a disk's serial number shows when the pointer rests on
       it ([picture](../evidence/edge-cases-1.0/vm/pictures/two-equal-disks-4-pointer-on-disk-1.png); seen in a VM, E-418).
     - **Next to Windows on the same disk:** only if the disk has 64 GB or more of unallocated space (in Windows: Disk Management,
       "Shrink Volume"; back up first). Mark that disk, leave "Automatic" and press **Done**: TGOS takes the empty space. **No window about
       missing space may come up. If one does, press Cancel: "Delete all" would delete Windows.** Done by hand on a real PC:
       the installer used only the empty space, and Windows still started afterwards
       ([record](../evidence/physical/first-install-2026-12-10.md), E-062, E-063). In a VM, with the unattended lab
       installer, Windows' files and partitions stayed as they were ([log](../evidence/M5/0.1.7/beside-windows/clean.txt), E-062).
       With the published 0.1.8 ISO, by hand in a VM next to Windows' partitions, these steps took the empty space, and Windows'
       partitions and its folder `EFI/Microsoft` stayed as they were; the firmware's fallback loader `EFI/Boot/bootx64.efi` became
       shim ([known-issues.md](known-issues.md), KI-130; E-208, VIRTUAL, [record](../evidence/M5/0.1.8/iso-by-hand/README.md)).
       The installer may warn that the `/boot/efi` partition is smaller than 500 MiB: Windows makes it 100 MB. The warning does
       not stop the installation, and TGOS started from it there (E-208). TGOS's boot files need 14 MB on that partition,
       and as much again while an update replaces them. Since 0.1.9 the installer looks for 30 MB before it changes a file there,
       and stops if they are missing ([D-179](decisions.md#d-179)); the one of 0.1.8 does not look ([KI-230](known-issues.md)).
       **If a Linux was on this PC before, remove its boot files first** ([§7](#7-recovery), row
       *Bootloader write config*): the installer of 0.1.7 stops at them, after it has changed the disk. Since 0.1.8 they may
       stay.
     - Leave "Automatic" selected. "Custom" is for experts (end of this section).
     - **"Encrypt my data"** is optional and works. After **Done** you choose a passphrase
       ([picture](../evidence/M5/0.1.5/by-hand/10-passphrase.png)), and the PC asks for it at every start. The warning in that window means that only
       the first layout of the page **Keyboard** works there. Without the passphrase your files are lost. The verdict of §3 is
       the same (E-052). From the version after 0.1.10 on you can type a short PIN in place of the passphrase: once TGOS runs, open a terminal,
       run `ujust setup-luks-tpm-unlock` and follow it. The PC's security chip (TPM) then keeps a key for the disk and makes whoever guesses the PIN
       wait. Keep the passphrase: after a change of Secure Boot's keys or lists, which Windows updates bring too, the start asks for it again (seen in a VM with Secure Boot switched off; **[UNTESTED]** on a PC).
     - **If the disk is full and everything on it may be erased,** for example an old Windows with all its files,
       **Done** opens a window that says that there is not enough
       space ([picture](../evidence/M5/0.1.5/by-hand/11-installation-options.png)). Press **Reclaim space**. The next window shows what is on this disk
       ([picture](../evidence/M5/0.1.5/by-hand/12-delete-all-lists-only-this-disk.png)): press **Delete all**, then **Reclaim space**.
     - These windows say that about 600 MiB are enough. That is wrong: TGOS needs a disk of 64 GB or more (§1). With too little
       free space the installer begins all the same and then stops with an error.
     - If you only wanted to look and the page does not let you go, click the marked disk, so that its mark disappears, and press
       **Done**.
   - **User Creation:** enter your name and a password. Leave "Add administrative privileges" on, because every `sudo`
     command below needs it. Leave "Require a password to use this account" on as well: without a password everybody at the PC
     could log in and change everything. Since 0.1.8 this switch cannot be turned off
     ([picture](../evidence/fixes/real-pc/installer/02-password-required.png)).
   - Leave **Root Account** and **Network & Host Name** alone. A root account is not needed, and its orange sign goes away
     when you have created your user. The TGOS image is inside the ISO, so no network is needed.
   - Press **Begin Installation**. **Nothing is written to a disk before that, and nothing is asked after it:** what you marked
     with "Delete all" is then gone. The installation took 10 to 14 minutes in the lab. **The progress bar stands still at
     about 10 % for nearly all of that time** ([picture](../evidence/M5/0.1.4/by-hand/05-installer-progress-stands-still.png)).
   - If the installer stops with an error, the disk has already been changed: note the message, look for it in
     [§7](#7-recovery), and install again.
   - Wait for "Complete!" and press **Reboot System**. **Since 0.1.8 one more page comes: it shows the questions of step 5 and
     the answers** ([picture](../evidence/fixes/real-pc/installer/04-page-before-the-restart.png)). Write them down or take a
     photo, then press **Restart now**; the button works after five seconds. If nobody presses it, the PC restarts by itself
     after 30 minutes. The page does not come if step 5 will not come. Since 0.1.9 (E-137): if
     Secure Boot was off during the installation, step 5 does not come, and the page says instead how to turn Secure Boot on
     without locking TGOS out, in the order of [§7.2](#72-bad-shim-signature-the-kernels-key-is-missing) steps 2 to 5
     **[UNTESTED]** in a real installer.
   - Remove the stick when the screen goes dark. **Stay at the PC: the next screen needs you.**
5. **Confirm the key. Do not just press Enter here.** The restart shows a blue screen
   ([picture](../evidence/M5/0.1.4/by-hand/07-mokmanager.png)) and waits. This is not a crash: it asks whether the PC may
   trust the key with which TGOS's kernel is signed. On the first three screens the wrong answer is preselected: **press the
   down arrow once, then Enter.**

   | Title of the screen | Preselected | Choose |
   |---|---|---|
   | Perform MOK management | Continue boot | **Enroll MOK** |
   | [Enroll MOK] | View key 0 | **Continue** |
   | Enroll the key(s)? | No | **Yes** |
   | Password: | - | type **`universalblue`** and press Enter (nothing is shown while you type) |
   | Perform MOK management | Reboot | **Reboot**: press Enter |

   This is the same step as on Bazzite. MOK means Machine Owner Key.
   - **"Continue boot" or switching the PC off here drops the request, and TGOS then does not start.** Since 0.1.8 the PC
     then shows the way back to this blue screen by itself. The way out is in
     [§7.2](#72-bad-shim-signature-the-kernels-key-is-missing).
   - The blue screen uses a US keyboard layout. On a French keyboard, for example, the letter `a` is on the key marked `Q`.
   - **Without the password (since 0.1.8):** the key is also a file on the disk. On the first screen choose **Enroll key from
     disk**, then the disk (the one of Windows on the first real PC is called `SYSTEM`; one without a name shows as a long path)
     and the file `TGOS-KERNEL-KEY.cer` ([picture](../evidence/fixes/real-pc/installer/05-the-key-on-the-disk.png)). **Check
     the key before you add it:** choose **View key 0**. Go on only if `[Subject]` shows `CN=ublue kernel` and `[Fingerprint]`
     shows `2b e9 91 e3 b1 b5 40 70 f4 3d` and `80 bb 13 eb c6 57 e5 a3 78 0d`; any key brings you back. Then choose
     **Continue**, **Yes** and **Reboot**. If the key shows anything else, do not add it: choose **Continue**, then **No** (not
     Esc: there Esc counts as yes), then **Continue boot**, and read [§7.2](#72-bad-shim-signature-the-kernels-key-is-missing).
     Seen on the screen in lab VMs, with these rows ([record](../evidence/M5/0.1.8/handoff-8a/README.md), E-144; [picture](../evidence/update-recovery-edges/pictures/view-key-0.png), E-451; VIRTUAL).
     The screen writes the letters as capitals. **[UNTESTED]** on a PC. The check itself was read in shim's source ([record](../evidence/fixes/real-pc/menu/FIXES.md)). If the blue screen comes once more and counts down, leave it alone.
   - **The first screen says "Reset MOK" where "Enroll MOK" should be?** Then the PC was switched off at this screen before, and
     the installer's question is used up. Do not choose "Reset MOK". With 0.1.8 use **Enroll key from disk** as above, with 0.1.7
     [§7.2](#72-bad-shim-signature-the-kernels-key-is-missing).
   - If the menu of the stick appears after this, the stick is still plugged in: remove it and restart.
   - No blue screen? Usually the key is already there then, because Bazzite or TGOS was on this PC before. If Secure Boot was
     off during the installation, turn it on and follow the steps that the PC then shows
     ([§7.2](#72-bad-shim-signature-the-kernels-key-is-missing)). With 0.1.7 and older do the second part of §7.2 from its
     step 2 on first, or TGOS will not start.
6. **First start.** The boot menu is on screen for five seconds
   ([picture](../evidence/M5/0.1.6/by-hand/11-boot-menu.png)), then Protected Gaming Mode starts by itself. With "Encrypt
   my data" the PC now asks for the passphrase
   ([picture](../evidence/M5/0.1.4/by-hand/44-start-asks-for-the-passphrase.png)).
   - Bazzite's hardware setup may add a few hardware-specific kernel parameters (start options of the system) and restart
     once by itself; that is expected. If this first start hangs, see the first row of [§7](#7-recovery).
   - Log in with your password ([picture](../evidence/M5/0.1.4/by-hand/11-login-screen.png)). Two small messages may come up at
     the lower right ([picture](../evidence/M5/0.1.5/by-hand/18-desktop-and-its-messages.png)): "Announcements" is news of the
     Bazzite project. If "Some System Updates Failed" comes up, see §6. Close both. Bazzite's welcome window opens,
     and Steam downloads its client (about 480 MB) and then asks you to sign in. For Wi-Fi, click the network icon at the
     right end of the bar at the bottom.
   - **Since 0.1.9** (E-135, UNIT only): if this start does not meet the anti-cheat requirements,
     one more notice, "TGOS: this PC doesn't meet the anti-cheat requirements" ("does not" up to 0.1.10), says what is not met, for example "Secure
     Boot" (up to 0.1.10 with the name of the check, SB-1); a click on it opens the dashboard (§3), which says what to do. In General mode it says that a restart
     brings Protected Gaming Mode back. It comes once per start and login, and never when everything is met. To switch it
     off for your account, use the desktop's autostart settings, or this line in a terminal **[UNTESTED]**:
     `mkdir -p ~/.config/autostart && printf '[Desktop Entry]\nHidden=true\n' > ~/.config/autostart/org.tgos.LoginNotice.desktop`
   - **Since 0.1.9** (E-222, D-110, E-311, D-156, UNIT only): a notice says so if this is the first
     start of a newer TGOS version ("TGOS was updated to ..."), if TGOS went back to
     the previous version because the update failed its checks at the start ("TGOS went back to the previous version"), or if the
     previous version started instead of the update ("TGOS started the previous version"), with both version numbers (§6). A click
     opens the dashboard's page Updates. It is switched off the same way, with the file name `org.tgos.UpdateNotice.desktop` **[UNTESTED]**.

**Custom partitioning [UNTESTED]:** create `/boot` as a partition of its own with ext4 (1 GB or more), also when `/` is
btrfs, and let the installer format `/` **and** `/boot`. GRUB does not find its files inside a btrfs subvolume, and with an
old `/boot` the installation stops with an `ostree` error after the old system is gone. To keep an existing `/home`, do not
tick "Reformat" for it or for `/boot/efi`. (With the same choices the unattended lab installer kept a `/home` on a partition of its own, in a VM,
E-416.) Keep `/` on btrfs, the installer's default: since 0.1.9, which pins
its system files ([D-115](decisions.md#d-115)), `bootc install` needs a file system with fs-verity,
and fails on xfs or on ext4 without its `verity` feature (read in bootc's source, **[UNTESTED]**; whether the installer's
own path does the same is not known).

**What the installer adds to a normal Fedora installation:** the protected kernel parameters on the default boot entry and
the General entry next to it ([protected-kargs.ks](../image/installer/protected-kargs.ks); without the parameters the
installation fails), the address of the signed updates ([update-source.ks](../image/installer/update-source.ks)), and, if Secure Boot
is on, the request to enroll the Universal Blue kernel key as a Machine Owner Key ([interactive.ks](../image/installer/interactive.ks)).
Since 0.1.8 also: the same key as the file `TGOS-KERNEL-KEY.cer` on the EFI partition (the same script); the time in the PC's
clock the way the installed system reads it ([clock.ks](../image/installer/clock.ks)); and a setting that keeps ostree from
running GRUB's own tool, which an old Linux's files made it do ([shared-efi.ks](../image/installer/shared-efi.ks)). The
installer itself has two additions ([files](../image/installer/product)): the rule that a user needs a password, and the page
before the restart.

### 2.1 From an installed Bazzite instead of the ISO

**Tried in a VM only: one run on 2026-12-15 passed, from a stock Bazzite 45.20261207 to 0.1.8 from GitHub (E-147, VIRTUAL,
[record](../evidence/fixes/first-boot/bazzite-switch.txt)). No real PC has done it yet (E-136, D-063).** The script is in the repository, not in
the image. A PC that already runs
Bazzite can switch to TGOS instead of installing from the ISO. It needs Bazzite's KDE desktop (`ghcr.io/ublue-os/bazzite`) or its
image for NVIDIA's open driver (`ghcr.io/ublue-os/bazzite-nvidia-open`), set up as in §1, with Secure Boot on. Not the
handheld variant (`bazzite-deck`), not GNOME, not the image for NVIDIA's closed driver. Your files in `/home` stay.

1. **Get the file** [tools/switch-from-bazzite.py](../tools/switch-from-bazzite.py). In a terminal (§3):
   `curl -fLO https://raw.githubusercontent.com/mattgrass2001-bit/tgos/main/tools/switch-from-bazzite.py` puts it into the folder
   the terminal is in. It needs nothing else: TGOS's address and its two public keys are in it. Read it before you run it with
   administrator rights.
2. **Let it look first:** `sudo python3 -I switch-from-bazzite.py --dry-run` (`-I` keeps Python from loading other files of
   that folder as root). It changes nothing and says whether this PC can switch. It stops, with the reason, for another
   variant of Bazzite, for a Bazzite on a newer Fedora than the published TGOS (wait for a TGOS on that Fedora), and for a
   `/etc/containers/policy.json` that is missing, broken or accepts every image (look at it by hand). Lines that begin with
   `Note:` do not stop it:
   - **local changes made with rpm-ostree are not taken along:** packages from `rpm-ostree install`, overrides, and initramfs
     settings, also one loaded for the next start. `bootc switch` starts TGOS with nothing but its image (read in bootc's
     source). Note the packages and install them again in TGOS if you need them. If you set up TPM disk unlocking
     (`ujust setup-luks-tpm-unlock`), have the disk's passphrase ready for the first start **[UNTESTED]**. From the version after 0.1.10 on, run that
     command once more in TGOS: it asks for a PIN, which Bazzite's does not unless you want one ([KI-316](known-issues.md));
   - Secure Boot off, the kernel's key not enrolled, an account without a password, a Bazzite update that waits for the restart
     (the switch replaces it).
3. **Switch:** `sudo python3 -I switch-from-bazzite.py` and answer `y`. It first writes TGOS's rule for its updates (§6) and its
   two keys into `/etc`, so that already this first download is accepted only with TGOS's signature, unlike the first switch
   of a PC with 0.1.5 (KI-11). Then it runs `bootc switch --enforce-container-sigpolicy` to `ghcr.io/mattgrass2001-bit/tgos:stable`
   (NVIDIA: `tgos-nvidia`), with the rule in `/etc` (also if root has a `policy.json` of its own), and bootc shows the download
   of a few GB. bootc puts TGOS's protected kernel parameters on the new boot entry. If the switch fails or is stopped, the PC
   stays on Bazzite; the rule stays too, which concerns only TGOS's images.
4. **Restart.** TGOS starts in Protected Gaming Mode. During this first start it writes its General entries, which are in
   the boot menu from the next start on, and since 0.1.8 the file `TGOS-KERNEL-KEY.cer` (§2 step 5); 0.1.7 did not write
   that file. Check the result (§3).

What the ISO does and this way does not: the clock with Windows (§3, "The clock"), the rule that every administrator needs a
password (it only warns), and the page about the blue screen; Bazzite's installer has enrolled the same kernel key already, if
Secure Boot was on then. To drop the switch before the restart: `sudo rpm-ostree cleanup -p`. To go back to Bazzite after it:
`sudo bootc rollback` and restart, or later [§7.1](#71-going-back-to-stock-bazzite).

## 3. Check what you got

**With the mouse,** after the login: click the first icon in the bar at the bottom, type `TGOS` and open the **TGOS Security
Dashboard**. The button with the two arrows at the top left checks again. What you see depends on the version:

- **After 0.1.10,** the app opens in a simple view ([D-325](decisions.md#d-325), [pictures](../evidence/simple-dashboard/README.md)). It says at
  the top whether this PC meets the security requirements. If not, "What needs your attention" says what is wrong and what to do. The switch
  **Advanced** at the top right shows everything that is described next, and the app remembers your choice.
- **Up to 0.1.10,** and with **Advanced** on, it says at the top MET or NOT MET and which mode is running
  ([picture](../evidence/M5/0.1.4/by-hand/16-dashboard-repaired-met-on-virtual-tpm.png)). Further down, "Failed and warning checks" says what
  to do ("Remediation"). The app also says where each answer comes from: *measured* (the TPM-backed boot log), *runtime* (the running
  system) or a verifier's signed result.

**With commands:** you type them in a **terminal**. Here it is the program Konsole, the dark icon with the sign `>` in the
bar at the bottom ([picture](../evidence/M5/0.1.4/by-hand/13-ujust-enroll-secure-boot-key.png)).

- Type one command at a time and press Enter. What follows a `#` is only an explanation. To paste, use the button **Paste**
  of the window; Ctrl+V does not work there.
- `sudo` runs a command with administrator rights. It asks for the password you log in with. **Nothing is shown while you
  type it.**
- `ujust` runs a ready-made helper of Bazzite or TGOS. Some helpers ask for the same password in a window.

```sh
sudo tgos status            # every check, from this boot's measurements; `ujust tgos-status` does the same
sudo tgos mode status       # which mode this boot is in, and what the next boot will be
ujust check-anticheat       # Bazzite's own EAC v2 readiness check: an independent second opinion
```

Since 0.1.8 `ujust check-anticheat` only looks. Its options `--unset-kargs` and `--set-kargs`, which in Bazzite change the
boot entry, explain TGOS's own ways instead: General mode (§5) and `ujust tgos-restore-parameters`
([record](../evidence/fixes/real-pc/base/recipe.txt), VIRTUAL with stand-ins for `pkexec` and `rpm-ostree`).

The result of `tgos status` is near its end, after "EAC Linux v2 platform requirements:"
([picture](../evidence/M5/0.1.4/by-hand/45-encrypted-system-met-on-virtual-tpm.png)): `MET` (exit code 0),
`MET_ON_VIRTUAL_TPM` (3, in a virtual machine) or `NOT_MET` (1) with the short names of the failed checks, such as SB-1.
In the version after 0.1.10 the next line names the checks that could not be proven. They count like failed ones.
Under each failed check, an arrow shows what to do; `[WARN]` is only a hint. All exit codes are in
[protected-gaming-mode.md §7](protected-gaming-mode.md#exit-codes). On a physical PC the expected result is `MET`;
the first one gave it ([output](../evidence/physical/first-start-2026-12-10/tgos-status.txt), E-064).

**If it says `NOT_MET`,** look up the names in [§7](#7-recovery). The usual causes are:

- Only PM-2 fails in the dashboard: TGOS checks itself once during the start. Up to 0.1.7 that check can come a moment before
  the boot splash ends, as on the first real PC ([record](../evidence/physical/first-start-2026-12-10.md), E-064). Check again
  with the button with the two arrows. Since 0.1.8 the check waits for the splash
  ([record](../evidence/fixes/real-pc/status/README.md), VIRTUAL), so a PM-2 that fails right after the start is a finding:
  `journalctl -b -u tgos-status` names the process that it waited for.
- The PC is in General mode, which never meets the requirements (§5).
- A firmware setting (§1), or an extra Secure Boot key ([§7.3](#73-removing-an-extra-secure-boot-key-sb-3)). If Windows is
  on this PC too, have its BitLocker recovery key ready before you change a firmware setting (§1). Since 0.1.9
  every printed advice that sends you into firmware setup says so at its end (E-134).
- A kernel parameter that you added, for example from a tuning guide. Parameters such as `mitigations=off`, `nokaslr`,
  `iommu=pt` or a `memmap=` workaround fail on purpose. [protected-gaming-mode.md §3.3](protected-gaming-mode.md) has the
  groups and shows how to remove one.

**What `MET` means:** this machine passes TGOS's own checks of Epic's published requirements. It is **not** Epic's decision:
Epic's service does its own checks, and nobody has seen its answer for a TGOS machine. The local check also does not prove
that the TPM is genuine. Only remote attestation looks at the TPM manufacturer's certificate. Neither of them proves that the
installed system is an unchanged TGOS: an older kernel with a valid signature passes, and the initrd (the part that is loaded
together with the kernel) of a General mode start and the system files are not compared with a reference
([threat-model.md R10](threat-model.md)). Since 0.1.9 a Protected Gaming Mode boot also needs the kernel and initrd of a published release
(check K-10; those of an older release still pass). The system files are still not compared.

**The clock.** Windows keeps the PC's hardware clock on local time, Linux prefers UTC. If the installer finds a Windows (NTFS)
partition on one of the disks, it sets TGOS to local time. Otherwise it sets it to UTC. **The installer of 0.1.7 leaves the
clock in UTC all the same if it has a network connection, also if you only look around in it and quit:** Windows then shows a
wrong time, off by the difference between your time zone and UTC (six hours
ahead on the first real PC). Start TGOS once with a network connection: it corrects the clock, which is then on local time, as
Windows expects
([record](../evidence/physical/first-start-2026-12-10.md), E-064). The installer of 0.1.8 leaves the clock on local time
([record](../evidence/fixes/real-pc/installer/README.md)). These cases need a step of their own:

- **Windows stays on the PC, but its disk was unplugged during the installation,** or Windows shows a wrong time after you have
  used TGOS: `sudo timedatectl set-local-rtc 1`.
- Windows was on the PC and is gone now: `sudo timedatectl set-local-rtc 0`. TGOS also works without this.
- **Windows keeps the clock on UTC** (you have set `RealTimeIsUniversal` in Windows): the installer of 0.1.8 puts the clock
  on local time if it has a network connection. In TGOS run `sudo timedatectl set-local-rtc 0`, then let Windows correct its
  clock once **[UNTESTED]** ([known-issues.md](known-issues.md), KI-50).
- **The installation stopped with an error** after the installer had set the clock: Windows may show a wrong time. Let
  Windows set its clock again (Settings, Time & language, Date & time, "Sync now"). The installer of 0.1.8 leaves UTC in the clock then; since 0.1.9 the installer
  puts local time back on its way out (seen once in a lab VM in text mode, E-206, VIRTUAL; **[UNTESTED]** in the
  graphical installer and on a PC; [known-issues.md](known-issues.md), KI-51).

**Your games.** Since 0.1.8, `ujust tgos-games` (or `tgos games`, without `sudo`) reads your Steam libraries and the Epic games
you installed with Heroic or legendary, and says for each installed game that is on TGOS's [game list](game-compatibility-matrix.md) what that list knows: "Linux path open", "No Linux path
yet" or "Needs Windows" (play those on Windows), with the anti-cheat. `ujust tgos-games all` also lists every game on the list. 0.1.8 does
not read other launchers. Since 0.1.9 (E-430) it also reads the Epic Games Launcher for Linux, Lutris, Bottles, Faugus
Launcher, Minigalaxy and GOG's installers, the itch app, Heroic's other stores, the programs you added to Steam, and what the Windows launchers of
Epic, Riot, Battle.net, Ubisoft, EA and GOG installed in the Wine prefixes of those programs. It says which launcher has the game, and "recognised by
its name" when it had no better sign. A name that other programs have too, such as "Rust", is listed apart: check that one yourself. What it does not find:
[known-issues.md](known-issues.md), KI-241. For Fortnite from another launcher than Epic's own for Linux it adds that Epic names its own launcher as the way.
Also since 0.1.9, where the game's publisher has said
something about Secure Boot, a TPM or attestation, a line under the game names it, and `tgos games --details` gives the words and the
source; `tgos games --find TITLE` answers for one game of the list and says whether it is installed (since 0.1.9, E-301, E-430). "SteamOS only" (also since 0.1.9) means that the
anti-cheat was seen to let the game run on Valve's SteamOS and to refuse other Linux systems, TGOS among them ([D-150](decisions.md#d-150)).
`tgos games` measures nothing, so it points to `ujust tgos-status` for what your PC proves. The dashboard's Games page shows the
same list, your games first; since 0.1.9 it also puts your PC's own Secure Boot, TPM and measured-boot checks next to each such
statement (E-108; after 0.1.10 with **Advanced** on). None of this is a promise that a game lets you in: its publisher and its anti-cheat decide that on their
servers. Nothing is sent anywhere, but `tgos games --json` contains your game names: think before you share it. Seen on one PC: Steam's
games and Fortnite in Epic's launcher for Linux (PHYSICAL, E-431). The other launchers are unit-tested only, with files written by the tests, and
**[UNTESTED]** on a PC.

**A game that closes at its start.** From the version after 0.1.10, TGOS tells you why, as far as it can: [when something goes
wrong](when-something-goes-wrong.md#a-game-closes-right-after-it-starts-and-says-nothing) (E-530, **[UNTESTED]** on a PC).

**Remote attestation: players do not need it.** `sudo tgos attest --verifier URL --verifier-key KEY` talks to TGOS's
development verifier, not to Epic's. Use an `https://` URL: plain `http://` is accepted only to the same machine, written
as `127.0.0.1` or `[::1]`, when the verifier there runs as root, or with `--allow-insecure-http` (lab networks, or a
verifier you started as yourself). That rule for plain `http://` holds since 0.1.9 (D-070): 0.1.8 accepts it to any loopback address.
Without `--verifier-key`, and without a key in `/etc/tgos/attestation.conf`, the result is UNAUTHENTICATED (exit code 5). The
verifier keeps the evidence it receives on its disk (since 0.1.9 at most 1 GiB of it by default, `--store-limit`; the oldest is
removed first, [D-108](decisions.md#d-108)).

## 4. Fortnite and other EAC Linux v2 games

**Fortnite was played on TGOS 0.1.7 in Protected Gaming Mode on one PC:** 8 online matches on 2026-12-13 and 14, each in its own Easy Anti-Cheat session, two of them played to their end and won, with no violation and no kick ([record](../evidence/physical/fortnite-2026-12-13-and-14.md), E-122). That is one PC, not a promise for yours: Epic decides on its servers. Before that, Epic's launcher was started once on a real PC
with TGOS, without an account: its own check found nothing missing ([record](../evidence/physical/games-2026-12-11.md), E-065).
In General mode the same check names four things (`Lockdown`, `KexecEnabled`, `IommuDisabled`, `IommuPassthrough`; seen in a lab VM,
[record](../evidence/M7/eac/launcher-check/README.md), E-068): restart the PC, and it is in Protected Gaming Mode again.
Epic's list of supported systems does not name TGOS.

Epic's player guide tells Bazzite users to add four kernel parameters:
`lockdown=integrity iommu.passthrough=0 intel_iommu=on sysctl.kernel.kexec_load_disabled=1`. **Protected Gaming Mode already
has all four**, so skip that step: you change nothing on TGOS.

1. Get the **Epic Games Launcher** for Linux. In a terminal (§3), `ujust install-epic-games-launcher` downloads Epic's
   official AppImage, a program in one file, from Epic and adds it to the application menu. Answer its question with `y`. Or
   download it yourself from `launcher.epicgames.com`: take the **AppImage**, the format Epic offers for Fedora.
2. On the first Fortnite launch, the launcher asks to install Epic's anti-cheat system service. That step needs your
   administrator password.
3. Launchers that run inside a Flatpak sandbox (Flatpak is the format of the apps in the desktop's app store) need Epic's
   helper instead: `ujust install-eac-helper` runs the command from Epic's player guide
   (`easyanticheat_eos_setup install standalone`). To undo it: `sudo easyanticheat_eos_setup uninstall standalone`.

**Partly tested:** on virtual hardware, with TGOS 0.1.0, Epic's anti-cheat service installs on TGOS's read-only `/usr`
(Epic's installer uses a systemd system extension), starts in Protected Gaming Mode, and its uninstaller removes the units
and the system extension (DEVELOPMENT.md E-031). The test ran Epic's command directly; the two `ujust` recipes above are
**[UNTESTED]**. Epic does not support Linux in tournaments, or Fortnite on Steam Deck and Steam Machine.

## 5. Switching modes

You need General mode only for what Protected Gaming Mode blocks, such as undervolting
([list](protected-gaming-mode.md#3-practical-impact-on-gamers)), or if Protected Gaming Mode does not start. It lasts for one
start: the following one is protected again. There are three ways:

- **In the dashboard** (§3), press **Restart into General (developer) mode** and then **Restart now**
  ([picture](../evidence/M5/0.1.4/by-hand/17-dashboard-restart-question.png)), and type your password. The PC restarts
  immediately, so save your work first. In the simple view (after 0.1.10) this is **Restart into General mode** in the menu, the button with
  the three lines at the top right.
- **In a terminal** (§3). These commands also restart immediately; `ujust tgos-mode general` and the buttons of the dashboard
  run the same ones:

  ```sh
  sudo tgos mode general --reboot     # boot General (developer) mode once; the following boot is protected again
  sudo tgos mode protected --reboot   # back to Protected Gaming Mode
  ```

- **In the boot menu,** which you see at every start for five seconds (one second before 0.1.5). Press an arrow key and it
  waits for you. Choose with the arrow keys and Enter
  ([picture](../evidence/M5/0.1.4/by-hand/15-boot-menu-visible-for-one-second.png)):

| Entry in the boot menu | What it starts |
|---|---|
| TGOS (Bazzite-based) (ostree:0) | **Protected Gaming Mode**, the normal start (the menu does not call it that) |
| TGOS (Bazzite-based) (ostree:0) - General (developer) mode | **General mode** |
| TGOS (Bazzite-based) (ostree:1), with and without "General" | The same two modes of the previous version. These entries appear after the first change, such as an update or a new kernel parameter |
| TGOS (Bazzite-based) (ostree:2), with and without "General" | An older version that stays because `(ostree:1)` is the same version as `(ostree:0)`, for example after you installed a package (since 0.1.9; §6), or one that you pinned |
| TGOS does not start: bad shim signature? Let this PC trust the TGOS kernel | Not a system: the way back to the blue screen about the kernel's key ([§7.2](#72-bad-shim-signature-the-kernels-key-is-missing)). Since 0.1.8, only with Secure Boot on. Opened by mistake it does no harm: "Continue boot" on the blue screen restarts the PC |
| UEFI Firmware Settings | The firmware setup of the PC (§1) |

There is no switch without a reboot: the TPM must measure the new kernel parameters at boot
([architecture.md §4.1](architecture.md)).

## 6. Updates

**Since 0.1.6 TGOS updates itself.** Once a day, at 4 in the morning or within about 15 minutes after the next start if the
PC was off then, Bazzite's updater (`uupd`) looks at `ghcr.io/mattgrass2001-bit/tgos:stable` (the NVIDIA image: `tgos-nvidia`)
and loads a new version in the background. It is used from the next restart on. There is no message when it worked, and
nothing is loaded over a metered connection. A new TGOS on the same Bazzite is 1 to 2 MB, one with a newer Bazzite a few GB.

- **Only signed versions.** TGOS accepts an image from that address, and from any other name under
  `ghcr.io/mattgrass2001-bit`, only with a signature of the project's key or of its spare. Anything else is refused, and the
  PC stays as it is.
- **A PC that was switched off for a very long time** can refuse every update with a signature error: that happens when TGOS changed its keys twice
  meanwhile. (TGOS has never changed them so far. The version after 0.1.10 is planned to ship new ones, and is signed so that every PC from 0.1.6 on accepts it: [D-360](decisions.md#d-360).) The release notes then name a version between the two changes. Load it by its number,
  restart, and follow the updates again: `sudo bootc switch --enforce-container-sigpolicy ghcr.io/mattgrass2001-bit/tgos:X.Y.Z` (NVIDIA:
  `tgos-nvidia:X.Y.Z`), restart, `ujust tgos-updates`, restart. These steps were tried in a VM with test keys
  (E-412, VIRTUAL, [D-177](decisions.md#d-177)), not on a PC.
- **There is no fixed schedule.** Security fixes of Bazzite reach TGOS only when the project publishes a version with them.
- **Messages of the updater.** "Some System Updates Failed" means that the address could not be reached or that a signature
  was wrong: the PC stays as it is and tries again the next day (`journalctl -b -u uupd.service` says why). The updater also puts
  the update off, without a message, while the network is busy, for example with a game's download. Up to 0.1.8 it then waits for the
  next day or the next start; since 0.1.9 it tries again every hour ([D-163](decisions.md#d-163)). "There hasn't been
  an update in over a month" means that this PC has run the same version for a month: nothing new was published, or the PC
  was not restarted after an update was loaded, or it is on hold (`sudo bootc status` shows a version number instead of
  `stable`; `ujust tgos-updates` ends the hold). The PC works, but it misses security fixes.
- **The dashboard's page Updates** (since 0.1.9; E-310, [D-155](decisions.md#d-155); tested only with
  stand-ins, **[UNTESTED]** on a PC) shows the running version, a version loaded for the next start, the daily update and the skipped
  versions, and has a button to go back to the version before. It does what `ujust tgos-updates status` and `back` do in a terminal.
- **What updates do on this PC.** `ujust tgos-updates status` says it in words and changes nothing (since 0.1.9;
  tested only with stand-ins, **[UNTESTED]** on a PC): the running version, whether updates follow the tested
  versions, a held version or the developer builds, a version loaded for the next start, the versions that updates skip, and
  whether the daily update is on, with its next and last run. It asks for no password. Only the list of skipped versions may
  need `sudo` after `tgos attest`, and it says so.
- **Automatic updates off or on.** `sudo systemctl disable --now uupd.timer` ends the daily update, and
  `sudo systemctl enable --now uupd.timer` starts it again (both **[UNTESTED]** on TGOS). Without the daily update no fix arrives by
  itself: look for one with `sudo bootc upgrade`. `ujust tgos-updates status` and the dashboard's page Updates say which it is.
  From 0.1.10 on, Bazzite's updater app ("System Updater") has a switch "Automatic updates" for the same timer **[UNTESTED]**.
  Universal Blue's `ujust toggle-updates`, which other guides name, is not in Bazzite's image and so not in TGOS (E-313).

```sh
ujust tgos-updates status      # what updates do on this PC; changes nothing (since 0.1.9)
sudo bootc status              # the running, the staged and the previous version, and where updates come from
sudo bootc upgrade             # look for a new version now; it is used from the next restart
ujust tgos-updates back        # go back from a version that causes trouble; updates skip only that one (since 0.1.9)
ujust tgos-updates hold        # stay on the running version, for example after going back from a bad one
ujust tgos-updates             # follow all new tested versions again
ujust tgos-updates nvidia      # change to the image for NVIDIA graphics; "desktop" changes back (not Bazzite's toggle-nvk)
ujust tgos-updates dev         # follow the untested builds of the developer branch (since 0.1.7; it asks first)
```

- **Developer builds** are for a test PC, not for one you rely on. Since 10 December 2026 GitHub builds the
  project's developer branch (`dev`) whenever changes are pushed to it, and publishes each build at once as `ghcr.io/mattgrass2001-bit/tgos-dev:latest` (NVIDIA:
  `tgos-nvidia-dev:latest`), **before any test has run on it**. Since 0.1.7 `ujust tgos-updates dev` follows them and asks
  first ([log](../evidence/M4/0.1.7/helper.txt), scenario dev); with 0.1.6, run
  `sudo bootc switch --enforce-container-sigpolicy ghcr.io/mattgrass2001-bit/tgos-dev:latest` once and restart. The daily
  updater then loads each new build. `ujust tgos-updates` brings the tested versions back, and `ujust tgos-updates hold`
  keeps the developer build you run. In a tested version that you start from the boot menu, for example because a developer
  build does not start properly, the plain `ujust tgos-updates` makes that version the next start (scenario devplain of the
  same log). On 0.1.6 it does nothing there (an issue of 0.1.6, §8): run `ujust tgos-updates hold` there, answer yes,
  restart, and then run `ujust tgos-updates`. `grep BUILD_ID /etc/os-release` names the commit a developer build was made from
  (`dev-g…`; a tested version says `release`). Developer builds are signed
  for addresses of their own, and a signature counts only for its address: a PC that follows the tested versions never
  accepts one. From the version after 0.1.10 on they are signed with a key of their own ([D-360](decisions.md#d-360)). A PC with 0.1.10 or earlier, or with an older developer build, may then refuse the newest one ("signature"): follow the
  tested versions (`ujust tgos-updates`), and go to the developer builds again when the PC runs the version after 0.1.10.

- **A new version causes trouble:** **since 0.1.9** (E-170, E-201: UNIT, and a lab VM run without local rpm-ostree changes that passed after two fixes; **[UNTESTED]** on a
  PC): run `ujust tgos-updates back` in a terminal and restart, or use the button on the dashboard's page Updates, which runs the same
  program (E-310, UNIT). If the daily update loads a newer version before that restart, the newer one starts instead, and the version you went
  back to stays in the boot menu ([D-157](decisions.md#d-157), if there is room). It names the version you run and the older one in the boot
  menu and asks first; then it asks for your password. The older version starts from the next restart on, and the daily update does
  not load the newer one again; the next version that is published is loaded as usual. If the new version does not get as far as the
  desktop, start the previous version from the boot menu (the entries with `ostree:1`) and run `ujust tgos-updates back` there: it
  keeps that version for the next starts, and no restart is needed. If `ostree:1` has the same trouble and the menu has `ostree:2`, do the
  same with that one: after an installed package `ostree:1` is the same version without the package. `back` looks at two versions only, the one you
  run and the next older one (or the one that starts next), and never goes to a newer version. It changes nothing, and says why, while an update runs (the
  daily update or the updater app), when another update is loaded for the next start already (restart into that one first: it may fix
  the trouble), when the two versions follow different addresses (a held version, the developer builds, or the other image: going back
  would change where updates come from), and when it cannot tell which version is newer (two developer builds of one version). Use
  `hold` there. Your files
  in your home folder stay as they are; system settings that changed since the update (a new password, a Wi-Fi network saved for all
  users) are as they were in the older version. Choosing the version you left once in the boot menu does not end the skip; to try it
  again for good, run `sudo bootc upgrade` (with local rpm-ostree changes: `sudo rpm-ostree upgrade`) in the version you went back to,
  then restart. With local rpm-ostree changes, on 0.1.8 a shutdown or restart while the daily update loads again a version that
  greenboot took back can make that version the default again: it then runs at every start, and greenboot no longer takes it back
  (its journal says "manual intervention required"; KI-116, E-202, VIRTUAL; 0.1.9 has a fix, and the `dev` build tried kept the older version). The way out for 0.1.8
  below got a lab VM out of that state (E-203, VIRTUAL).
  In 0.1.8 and older, which do not have `back`, do this instead,
  in this order: start the previous version from the boot menu (the entries with
  `ostree:1`), run `ujust tgos-updates hold` in a terminal, and restart. Without the hold the updater installs the same version
  again the next day; `sudo bootc rollback` alone does not last for the same reason, and neither Bazzite's updater app nor the
  Bazzite Portal rolls back in TGOS: the app's rollback card is off
  ([picture](../evidence/M5/0.1.6/by-hand/24-updater-app-without-a-rollback-card.png)), and the Portal's rollback explains
  this way and stops without a restart ([picture](../evidence/M5/0.1.6/by-hand/22-portal-rollback-gives-the-tgos-way.png),
  [picture](../evidence/M5/0.1.6/by-hand/23-no-restart-after-it.png)). The app's Rebase page is off too
  ([picture](../evidence/M5/0.1.6/by-hand/25-updater-app-menu-without-a-rebase-page.png)), and the Portal's "Move to the
  stable update track" gives the same explanation and rebases nothing
  ([picture](../evidence/M5/0.1.6/by-hand/20-portal-update-track-gives-the-tgos-way.png)).
  `hold` makes the version you run the next start and keeps it. It first names the version that would start next and the versions
  the restart removes, and asks "Keep VERSION?": answer yes in the version you started from the boot menu. On a PC with local
  rpm-ostree changes (packages from `rpm-ostree install`, overrides or removed packages, initramfs settings), it then names them, says that they are not taken along, and asks again: answer yes. After the
  restart, make them again (packages: `sudo rpm-ostree install NAME`, then restart) **[UNTESTED]**. Both questions and the restart
  were seen on 0.1.8 in a lab VM with a layered package (E-203, VIRTUAL, [record](../evidence/fixes/rpmostree-shutdown/0.1.8-guide/README.md)). If the
  restart would remove another version, a loaded update included, it names both and asks first (pinned versions stay):
  answer no if you are in the bad version ([log](../evidence/M4/0.1.7/helper.txt), scenarios answers and newest). 0.1.6 asks
  only if the next start would run another version (§8). If the version you run was held before, the other one stays as
  the previous version.
- **Extra packages and the version to go back to.** Bazzite's system keeps two versions: the one that runs and the one before. After
  `sudo rpm-ostree install NAME`, a kernel parameter or another change of that kind, both are the version you run, once with and once
  without the change, and the older one is gone ([KI-181](known-issues.md), seen on a PC with 0.1.8).
  - Since 0.1.9 TGOS keeps the older one as a third entry in the boot menu, `(ostree:2)`, until the next
    update ([D-157](decisions.md#d-157), E-314; tried with the real ostree in a container, **[UNTESTED]** on a PC). It does not when `/boot` or the disk
    is short of space (`journalctl -b -1 -u tgos-keep-version.service` says why). On a disk that is nearly full TGOS
    removes that version again, so that updates still fit.
  - In 0.1.8 and older: run `sudo ostree admin pin 1` **before** you install the package, with no update loaded; `sudo ostree admin status` lists the
    versions, and the pinned one stays until you remove the pin with `sudo ostree admin pin --unpin 2` (its number then, `ostree:2` in the boot
    menu) **[UNTESTED]** on a PC. Do not keep many: each needs space on `/boot`, and an update fails when that is full.
  - Since 0.1.9, to keep the version that TGOS keeps already for as long as you like, remove the pin and set it again:
    `sudo ostree admin pin --unpin 2`, then `sudo ostree admin pin 2`. TGOS never removes a pin of yours.
- **If the NVIDIA image does not start** after `ujust tgos-updates nvidia`: choose the previous entry in the boot menu, run
  `ujust tgos-updates desktop`, and restart. Since 0.1.7 `nvidia` and `desktop` keep a hold: a PC that is held on a version
  stays on that version of the other image ([log](../evidence/M4/0.1.7/helper.txt), scenario images). In 0.1.6 they end the
  hold and follow the newest version: go back from a failed NVIDIA image there with `ujust tgos-updates hold` in the previous
  entry instead of `desktop`.
- **An older version does not come by itself** (from the version after 0.1.10 on; [D-304](decisions.md#d-304)). Its signature stays good for
  ever, so somebody who can change what the address names could otherwise bring back a version whose flaws are known. If the
  address names one, TGOS does not load it, tells you at the next login, and `ujust tgos-updates status` names it. If the version you run was taken
  back, [the page for releases](https://github.com/mattgrass2001-bit/tgos/releases) says so. A new version with a higher number then comes like every
  update. A PC that has loaded the bad version but not started it yet starts it at the next
  restart; `sudo rpm-ostree cleanup -p` before the restart avoids that. You need not wait for the new version: `ujust tgos-updates back`, or `sudo bootc upgrade` and a restart if the older version is no longer on the PC
  (with packages that you added: `sudo rpm-ostree upgrade --allow-downgrade`, because without that word rpm-ostree refuses an image with an older date) **[UNTESTED]** on a PC.
- **When the project gives an older version back to all PCs**, because a new one was bad, a PC with 0.1.10 or an earlier version gets it the next day like an
  update. Two kinds of PC need a hand. One that has already loaded the bad version but not restarted starts it once; run
  `sudo rpm-ostree cleanup -p` before restarting, which removes the loaded update. One with local rpm-ostree changes (see
  below) gets the older version only if both have the same Bazzite base; otherwise it stays on the bad version until a newer
  one is published. Go back by hand there: `sudo rpm-ostree upgrade --allow-downgrade` and restart, or start the previous
  version from the boot menu and use `hold`. Tried with the real bootc and rpm-ostree of 0.1.6 on small test images, not on a
  whole PC ([record](../evidence/fixes/updates/taken-back/README.md), E-055): bootc took the older version; rpm-ostree took
  it only if both had the same image date, or with `--allow-downgrade`. In TGOS the image date is that of the Bazzite base.
- **A new version that fails its start-up health check** at four starts is taken back by itself. On a real PC few things
  trigger that check. Up to 0.1.8 this can be missing on a PC with packages that you added with `rpm-ostree install`
  ([KI-186](known-issues.md); fixed since 0.1.9, but an update that 0.1.8 loads, to 0.1.9 or 0.1.10, still runs 0.1.8's code). Up to 0.1.8 a new
  version whose first start never gets that far (it hangs, the kernel panics, or an emergency shell
  opens) starts again at every restart (KI-10, read in greenboot's source, E-177; the hang was seen in VMs with 0.1.6 and
  0.1.8, E-453, VIRTUAL). A black screen on a running system is not noticed. Choose the previous version in the boot menu then; it shows for five seconds at every start, unless the
  menu was hidden or its time changed (§7,
  [protected-gaming-mode.md §6](protected-gaming-mode.md#6-recovery-if-a-protected-boot-fails)), and use `back` (since 0.1.9) or `hold`
  as above. **Since 0.1.9** (E-224, [D-112](decisions.md#d-112), UNIT;
  in a lab VM, E-204, VIRTUAL: four starts, the previous version at the fifth, the version listed and the login note written; a later
  update skipping it and the notice on a desktop not shown; **[UNTESTED]** on a PC; not for an update that 0.1.8 loads, to 0.1.9 or 0.1.10, which
  runs 0.1.8's code): TGOS counts a new version's first starts too, so after four starts that never finish, the fifth start
  runs the previous version by itself, updates skip the version left, and a notice at the login says so. A start finishes when
  greenboot's check has passed; how long that takes on a PC was not timed (in E-204's lab VM each start whose check failed was
  over after about 21 seconds). So after an update, let the PC start fully at least once: a working version whose first four
  starts are all switched off before the check (at the boot menu or by a power cut, for example) is left and skipped like a
  failed one until the next version ([D-112](decisions.md#d-112); not tried with a working version, **[UNTESTED]**). To try
  such a version once more, see the end of this bullet. Since 0.1.9 the next starts of a version that has started well are
  counted too ([D-135](decisions.md#d-135), [D-176](decisions.md#d-176); the counting PHYSICAL on one PC, E-492 and E-497; the way back after such starts UNIT, **[UNTESTED]** on a PC): the count begins as soon as
  greenboot's check has passed, so it also covers a session that ends with a power cut. When no version on the PC passes the check, the PC
  restarts by itself and then stays with the one you can use; the next update is tried as usual (KI-227, E-356, UNIT). Such a version is also left after four
  starts in a row that do not get that far, but it is not put on the list, so updates can load it again. A PC with a single
  version, as after an installation, is not counted, because there is nothing to go back to. A kernel panic between the initramfs and that check restarts the PC
  after 30 seconds by itself ([D-130](decisions.md#d-130); UNIT, **[UNTESTED]**). In the version after 0.1.10 a crash later in the session restarts the PC too, after 10 seconds, and
  is told after the login ([D-250](decisions.md#d-250), VIRTUAL, **[UNTESTED]** on a PC); it counts nothing against the version. Up to 0.1.7,
  after the automatic way back the updater loads the failing version again the next day: run `ujust tgos-updates hold` in the
  version that came back and restart. If the updater has already loaded the failing version again, hold names it and asks:
  answer yes there, because the version you run is the good one. **Since 0.1.8** (E-087: UNIT; in a lab VM on `dev`, case 8 of
  E-170's run, and on 0.1.8 with a layered package, E-202 and E-203 steps 2 and 3; KI-55): TGOS notes a version that greenboot took back after failed health checks, and the daily update and
  the updater app do not load it again. Up to 0.1.10 they load it each day and TGOS removes it again; the version after it asks first and loads nothing (E-606). Then you need not hold; the next version that is published is loaded as usual
  **[UNTESTED]**. Two exceptions. On 0.1.9 and 0.1.10, mostly with packages that you added, a shutdown while the daily update is at work can let that version start
  once more; after four failed starts the PC takes it back again ([KI-283](known-issues.md), repaired in the version after 0.1.10). And on 0.1.8 with local rpm-ostree changes, a shutdown while the daily update loads that version
  again can make it the default again (KI-116, E-202); then use the way out for 0.1.8 in the bullet above (E-203, VIRTUAL). Since 0.1.9 a notice at the login says that TGOS went back and names both versions (E-222, D-110, UNIT); without it,
  greenboot says so only in a terminal ("FALLBACK BOOT DETECTED!"). A version that you left by choosing an older entry in the boot
  menu is not noted. Right after an update was loaded, greenboot cannot tell that choice from an update that GRUB could not start,
  and keeps the older version as the next start in both cases; since 0.1.9 a notice at the login then says "TGOS started the previous
  version", and `ujust tgos-updates back` skips the newer one. `ujust update` does not show
  that a version was left out or removed again; `journalctl -b -u uupd.service -u uupd-manual.service` does (seen for `uupd.service` in a lab VM). To try that
  version once more: `sudo bootc upgrade` (with local rpm-ostree changes: `sudo rpm-ostree upgrade`) and restart; once it
  starts healthy it is taken off the list **[UNTESTED]**.
- **A PC with 0.1.5** does not know the address or the key yet. Run once
  `sudo bootc switch --enforce-container-sigpolicy ghcr.io/mattgrass2001-bit/tgos:stable` and restart. This one download is
  protected by HTTPS only; every later one must be signed. Packages from `rpm-ostree install` are not taken along: note them
  first (`rpm-ostree status`). To go back to 0.1.5 afterwards: start it from the boot menu, run `sudo bootc rollback`, and
  restart. 0.1.5 has no `ujust tgos-updates`, but there the rollback lasts, because 0.1.5 does not know the address; the
  updater then reports "Some System Updates Failed" every day.
- **Packages from `rpm-ostree install`.** Updates still arrive, signed, but through rpm-ostree, which does not apply a new
  protected kernel parameter of a later version by itself. Up to 0.1.7, and after `sudo rpm-ostree upgrade` typed by hand or an
  update cut short by a shutdown, `tgos status` then names it, and `ujust tgos-restore-parameters` puts it back. Since 0.1.8
  (D-060) the daily update and Bazzite's updater app apply the new version's parameters to the update they loaded,
  as bootc does (UNIT only; a change of version this way is **[UNTESTED]**); the journal of `uupd.service` says so. Restart after
  `ujust tgos-restore-parameters` before you run `ujust tgos-updates`: a change of the address would drop the restored parameter again.
  `ujust tgos-updates` names such packages and every other local change (overrides, removed packages, initramfs settings)
  and asks first, because a change of the address drops them. `sudo bootc upgrade`
  by hand refuses with "Deployment contains local rpm-ostree modifications" (an initramfs that you had the PC build
  counts too): note the packages, run `sudo rpm-ostree reset`, restart, update, and install them again.
- Use `bootc switch`, **not** `rpm-ostree rebase`: a rebase does not apply the image's protected kernel parameters.
- The protected parameters travel **inside the image**, so updates carry them, and TGOS writes matching General entries for the
  new version. Parameters you added yourself stay.
- **Rollback** returns to the previous image with its own protected parameters and General entries. Your files in `/home` are
  shared. Each version has its own `/etc`, so system settings you changed after the update are not in the older one.
- If you changed `/etc/containers/policy.json` yourself, TGOS puts its own rule for updates back at every start
  (`tgos-update-rule.service`) and leaves your rules alone, except rules for single images under `ghcr.io/mattgrass2001-bit`:
  they would win over TGOS's rule, so they are removed, and the journal names them. Since 0.1.9 (UNIT only; KI-101,
  D-072) it also puts back TGOS's keys in `/etc/pki/containers` (`tgos-updates.pub`, `tgos-updates-backup.pub`; after 0.1.10 also `tgos-dev.pub`, for the developer builds) if they
  were changed, removed or made links: a key of your own there is replaced at the next start **[UNTESTED]**. For images of your
  own, use another address with a key file of another name. Anything at these paths that is not a regular file of a sane size
  (a FIFO, a device, a `policy.json` of more than 1 MiB, a key larger than the image's copy) is replaced by the image's copy too, and the journal names it. So is a link at these paths, a file with a second name, one that is not root's or one that group or others may write; a link at `policy.json` is replaced by a file with the same rules **[UNTESTED]**.
- **`rpm-ostree` without `sudo` asks for the password.** Since 0.1.9 (UNIT only; KI-96, D-071), `rpm-ostree rollback`,
  `cleanup`, `cancel`, `install`, `uninstall`, `upgrade` (also `upgrade --check`) and `refresh-md`, typed without `sudo` or
  started by a program of your desktop, ask for an administrator's password in the desktop's password window, as `kargs`,
  `rebase` and `deploy` already did. Bazzite let any program of yours run them without one, and so make an older version the
  next start, drop a loaded update, or keep the next update from applying. In a terminal without the desktop, use `sudo`.
  `rpm-ostree status` asks nothing, as before, and the daily update, the updater app's "Start update" (both run as root) and
  `ujust tgos-updates` are not changed **[UNTESTED]**.

How these updates were tested, and the issues of 0.1.6 with their ways out, are in [§8](#8-how-updates-were-tested-and-issues-of-old-versions).

## 7. Recovery

A short version for the common problems: [When something goes wrong](when-something-goes-wrong.md).

The bold words say what to do. The firmware setup is explained in §1, the terminal and `sudo` in §3, the boot menu in §5.

**The PC does not start as it should**

| What you see | What to do |
|---|---|
| Protected Gaming Mode does not boot or misbehaves, for example the PC hangs or the screen stays black | **Choose General (developer) mode in the boot menu** (§5). It is the same signed system without the protected parameters, and it is there from the very first start on. You choose it anew at every start. If the PC hangs, hold the power button until it is off, and switch it on again. If you miss the five seconds, tap an arrow key while the PC starts. If the PC restarts by itself before the login screen appears (Bazzite's hardware setup can do that once), choose General again. Since 0.1.9 (E-258) a protected start also stops, with *Freezing execution* or a restart before the login, when it cannot check its system files or measure them; General starts as before ([KI-151](known-issues.md)) **[UNTESTED]** on a PC. Since 0.1.9 (E-273) the PC counts such starts: after four starts in a row that stop before the system's start-up check, the fifth runs the previous version and keeps it, and a notice at the login says so ([D-135](decisions.md#d-135)) **[UNTESTED]**. A frozen start counts once you switch the PC off and on. Since 0.1.9 a kernel panic between the initramfs and that check restarts the PC by itself after 30 seconds ([D-130](decisions.md#d-130)) **[UNTESTED]**. Possible causes are firmware IOMMU bugs and devices that fail under strict IOMMU: report the hardware ([physical-validation.md](physical-validation.md)). |
| *bad shim signature* and *you need to load the kernel first* after the boot menu ([picture](../evidence/M5/0.1.4/by-hand/09-key-missing-bad-shim-signature.png)) | **Enroll the missing key:** follow the steps that the PC shows (since 0.1.8), or [§7.2](#72-bad-shim-signature-the-kernels-key-is-missing). General mode does not help, because it uses the same kernel. |
| A blue screen about "MOK management" | **This is not a crash: do not switch the PC off.** After an installation, do §2 step 5 (the password is `universalblue`); after `mokutil --delete`, [§7.3](#73-removing-an-extra-secure-boot-key-sb-3) step 5. |
| An update broke something | **Run `ujust tgos-updates back` and restart**, or press "Go back to TGOS ..." on the dashboard's page Updates (both since 0.1.9; the command was seen in a lab VM, the page only with stand-ins, **[UNTESTED]** on a PC): the previous version starts, and updates skip only the version you left (§6). If the new version does not start properly, **choose the previous version** (the previous deployment, `ostree:1`) in the boot menu first and run `ujust tgos-updates back` there. In 0.1.8 and older: choose the previous version in the boot menu, run `ujust tgos-updates hold`, and restart (a lab VM, E-203); run `ujust tgos-updates` to follow new versions again only once a version newer than the bad one is published: run earlier, it would load the bad one again **[UNTESTED]** (§6). |
| The firmware's settings open at every start instead of TGOS, on a PC with a single version (0.1.8 and older) | **Choose `TGOS (Bazzite-based) (ostree:0)` in the boot menu** (§5), at every start until TGOS's start-up check passes again. greenboot's check failed four starts in a row and ended its count in the boot menu's second entry, which is "UEFI Firmware Settings" when there is no previous version ([KI-227](known-issues.md)). `journalctl -b -u greenboot-healthcheck.service` names the check that fails. `sudo mount -o remount,rw /boot` and then `sudo grub2-editenv - set boot_counter=-2` make TGOS start by itself again **[UNTESTED]**. |
| A kernel parameter you added | **Choose the previous entry** (`ostree:1`) in the boot menu, then run `sudo bootc rollback` and restart. Here that lasts, because both entries are the same version; `hold` would also stop all updates. Or remove the parameter: `sudo rpm-ostree kargs --delete=NAME=VALUE`. If you do neither, every restart tries the new entry four times before the fifth start works ([KI-417](known-issues.md)). |
| The installer's screen stays black | **In the menu of the stick, choose "Troubleshooting" and then "Install TGOS 45 in basic graphics mode"** **[UNTESTED]**. |
| Messages such as *GPU failed to initialize* while the stick starts | **Ignore them if the installer's pages appear.** The installer of 0.1.7 has no firmware for AMD and Intel graphics cards and uses a simple screen; the installed TGOS has the firmware (E-062). The ISO of 0.1.8 has no such firmware either ([E-229](../evidence/fixes/installer-gpu-firmware/README.md), read from the published file); that its pages appear on a real PC was seen with 0.1.7 only. Since 0.1.9 the ISO has the firmware (KI-06, E-270; a lab build and an unattended install, E-283, VIRTUAL; **[UNTESTED]** on a real PC). |
| The stick was pulled out, or lost its contact, during the installation: a page full of error texts, *input/output error* | **Switch the PC off, plug the stick in again and start the installation from the beginning**, on the same disk. That the disk is half written does not matter, and the other disks were not touched (seen in a VM, E-417) |
| The installer of 0.1.7 stops with *Bootloader write config: grub2-mkconfig: Child process exited with code 1* | **Remove the boot files of an old Linux, then install again** (0.1.8 does not need this). The boot partition that TGOS shares with Windows still holds them ([what happened](../evidence/physical/first-install-2026-12-10.md)). Only if no other Linux on this PC is in use: in Windows, open a terminal as administrator and run `mountvol S: /S`, `dir S:\EFI`, then for a folder of the old Linux, for example `fedora`, `cmd /c rmdir /s S:\EFI\fedora` (answer `Y`), and `mountvol S: /D` **[UNTESTED]**. Leave `Microsoft` and `Boot` alone. Delete the two partitions of the failed installation in Disk Management (about 2 GB and the rest of the space, without a drive letter), so that the space is empty again. |
| The installer of 0.1.8 stops with *another Linux on this PC (…) starts from the same boot partition, and TGOS would replace its boot files* ([picture](../evidence/fixes/real-pc/installer/07-another-linux-is-still-there.png)) | **Give TGOS a disk of its own** (§1), or remove the other Linux first if you do not need it any more. Nothing of that Linux or of Windows was changed, but TGOS's two new partitions are in the empty space already (2 GB and the rest): delete them before you install again. **Exit Installer** restarts the PC. |
| The installer of 0.1.9 or later stops with *the boot partition (EFI) of this disk has only … MB free* | **Give TGOS a disk of its own** (§1). No file on that partition was changed, but TGOS's two new partitions are in the empty space already (2 GB and the rest): delete them before you install again. What may be deleted on a Windows EFI partition depends on the PC, so this guide names nothing. **Exit Installer** restarts the PC. |
| You copied TGOS's disk to a larger one, and both are in the PC (since 0.1.9 a notice at the login says *Two disks hold the same TGOS*) | **Shut down and unplug the disk you do not want to use**, best before the first start after copying. Both have the same ids, so the PC takes parts from either one, and files or updates can go to the wrong disk ([KI-231](known-issues.md)). To use the old disk for something else, erase it while it is connected to another system **[UNTESTED]** |
| Nothing boots, and you want to save your files first | **Use the repair console of the stick.** In its menu choose "Troubleshooting", "Rescue a TGOS system", then type `1` and press Enter. With an encrypted disk it asks for the passphrase; the keyboard layout is US. Press Enter again for a command line ([picture](../evidence/M5/0.1.5/by-hand/25-rescue-shell-with-the-encrypted-system.png)). Your files are in `/mnt/sysimage/home`; copying them to another disk needs some Linux knowledge. `exit` restarts the PC. |
| Nothing boots | **Boot the installer USB and reinstall.** This erases the disk you choose, with your files. Custom partitioning can keep `/home` if it is a partition of its own and `/` and `/boot` are formatted (end of §2): shown in a VM with the unattended lab installer (E-416), **[UNTESTED]** by hand. |

**`tgos status` says NOT MET, or the dashboard says "This PC doesn't meet the security requirements"** (up to 0.1.10, and with **Advanced** on, it says
NOT MET too). Look for the short names of the failed checks. In the simple view they stand small at the end of each line under "What needs your
attention". In General mode it names only what a restart does not repair. Where a row below speaks of a detail, switch **Advanced** on.

| What fails | What to do |
|---|---|
| K-3, K-4 and IO-1, and the mode is General | **Restart.** General mode never meets the requirements (§5). |
| SB-1, TPM-1 or IO-1, for example after a firmware update | **Re-enable Secure Boot with factory keys, the TPM and VT-d/AMD-Vi** (§1). If Windows is on this PC too, have its BitLocker recovery key ready first (§1). Firmware updates can reset settings. If Secure Boot was off when you installed TGOS, turn it on and follow the steps that the PC then shows ([§7.2](#72-bad-shim-signature-the-kernels-key-is-missing)). With 0.1.7 and older do the second part of §7.2 from its step 2 on first, or TGOS will not start. |
| SB-2 and K-1, although Secure Boot is on | **Make the firmware enforce Secure Boot.** Some MSI boards show it as on and still start unsigned programs. "Image Execution Policy: Deny Execute" or "Secure Boot Preset: Maximum Security" is reported to help ([research R1, 2.4](../research/R1-eac-linux-v2.md)) **[UNTESTED]**. |
| K-10 names `gfxterm` | **Run `ujust regenerate-grub`, then restart.** The boot menu was written again by `ujust regenerate-grub` or `ujust grub-timeout` before TGOS 0.1.9, with GRUB's graphical screen, which the check refuses. Since 0.1.9 the same commands write a menu that passes (KI-185) **[UNTESTED]** on a PC. If you have written an `/etc/default/grub` of your own, it is kept: it needs the line `GRUB_TERMINAL_OUTPUT="console"` first. |
| K-2 (a driver without a valid signature) | **Remove the driver, or the program that brings it, then restart.** Think of what you installed last that has a driver of its own. While it is loaded, `grep -l E /sys/module/*/taint` names it: the word after `/sys/module/` **[UNTESTED]**. |
| SB-3, and its list of keys could not be read (after 0.1.10) | **Restart once. Delete no key because of this.** Without the keys of Fedora and Universal Blue, TGOS does not start with Secure Boot on. If it comes back, report it. |
| SB-3 (an unknown key) | **Remove the extra key:** [§7.3](#73-removing-an-extra-secure-boot-key-sb-3). |
| K-6, or IO-1 names a parameter | **Run the `sudo rpm-ostree kargs --delete=…` command it prints, then restart.** A kernel parameter you added weakens the system ([protected-gaming-mode.md §3.3](protected-gaming-mode.md)). |
| K-11 failed and K-13 unknown (0.1.9 and 0.1.10) | **You need not do anything.** They are shown and not counted, so the answer stays `MET`. They need a mark that these versions cannot carry themselves. From 0.9 on they show no failure for it. |
| A warning of SB-5, or K-1 says that the boot loader "is refused since" a day (after 0.1.10) | **Update TGOS and restart twice.** The boot loader GRUB lacks published repairs. 0.1.10 brings the newer one at its first start, so the warning should be gone from the second start on (VIRTUAL, E-500). The warning itself is not counted. But versions after 0.1.10 refuse the old boot loader from 2027-01-22 on, and the answer is then `NOT MET` ([D-332](decisions.md#d-332)). If it stays, `sudo bootupctl status` shows which GRUB is on the EFI partition, and the check says what else helps. |
| Any check that says that the default boot entry **has lost** a parameter | **Run `ujust tgos-restore-parameters`, then restart.** Somebody removed one of TGOS's kernel parameters, for example while undoing a guide. A restart alone does not bring it back. The command puts back every missing one. |
| MB-1 on every start | **Do what the message says: usually a firmware setting or a firmware update.** The measurement log of the PC's firmware is missing, has no SHA-256 values or does not match the TPM; the message says which. `tools/check-windows-pc.py` shows the same on Windows (§1). |
| MB-2 and K-1 | **Restart normally and check again.** The start did not go straight from the firmware to TGOS, for example because you used the firmware's one-time boot menu or the firmware had lost its boot entries. If Windows is first in the boot order, put TGOS first (§1). If the checks fail at every start, follow the printed advice. |
| MB-2 and K-1, and the detail names a **GRUB build that is not listed** ("is not an allowlisted GRUB build") | **Start the newest version, or update TGOS.** A rollback never replaces GRUB by an older one, so an older TGOS can run with a newer GRUB that it does not know. Since 0.1.2 `tgos status` also accepts the builds that any other installed TGOS version lists, so this happens only when no installed version knows the build. A remote verifier uses only its own list. |
| K-10 (since 0.1.9): the kernel or initrd is not that of a published release | **Start an unchanged TGOS release.** An initramfs that this PC built is not one ([known-issues.md](known-issues.md), KI-135): run `sudo rpm-ostree initramfs --disable` (and `sudo rpm-ostree initramfs-etc --untrack-all`), then restart. With an encrypted disk, have its passphrase ready. For other causes, follow the printed advice. **[UNTESTED]** on a PC. |
| K-1 (and MB-2), and the detail says "revoked by Microsoft's dbx list" (since 0.1.9) | **Follow the printed advice.** A program that Microsoft has revoked was part of this start. Start TGOS's own boot entry, remove that program from the boot order, and bring the firmware's list of revoked programs (dbx) up to date. **[UNTESTED]** on a PC. |
| PM-2 | **Check again after logging in.** Part of the protection is not running, and right after the start of 0.1.7 the reason can be the boot splash (since 0.1.8 the check of the start waits for it, and `journalctl -b -u tgos-status` names what it waited for). If it stays, follow the printed advice. A restart into Protected Gaming Mode restores changed values. A masked service (one that somebody switched off for good) must be unmasked first: `sudo systemctl unmask tgos-protected-hardening.service tgos-protected-sysctl.service`. |

**Other questions**

| What happened | What to do |
|---|---|
| The PC works but the screen is black or stands still, for example after the graphics card hung in a game (after 0.1.10) | **Hold the left Ctrl, the left Alt and the Del key (not the one on the number pad) down together for five seconds, once. Then wait two minutes.** The PC shuts down in order and restarts, without the screen and without the desktop. If an update was waiting or running, give it up to ten minutes. If nothing happens, press the three keys once more: then it restarts at once and saves nothing. It does nothing when the system's core itself has stopped: then hold the power button. While a program blocks restarts, a firmware update for example, the first time does nothing and the second restarts the PC in the middle of it, so do not do it then. If the PC did not restart and works again, restart it from the menu soon: until then even a short press of these keys restarts it at once and saves nothing. Otherwise a short press stays the desktop's question about leaving. Seen in a virtual machine (E-581, [D-290](decisions.md#d-290)), **[UNTESTED]** on a PC. To switch it off: `sudo systemctl mask tgos-restart-keys.service`, then restart. One setting stays, and `/usr/lib/systemd/system.conf.d/90-tgos-restart-keys.conf` says how to take it back |
| A notice says "The graphics card stopped responding" (after 0.1.10) | **If the game is frozen, close it with Alt+F4 and start it again.** If it does not close, press Stop in Steam. The driver restarted the card or a part of it. Usually only the game loses its picture; after a restart of the whole card other programs can, too. If the notice says that the card could not be restarted, restart the PC. The page Problems of the dashboard has the report ([D-291](decisions.md#d-291)). **[UNTESTED]** on a PC |
| A notice at the login says "TGOS was updated to ..." (since 0.1.9; UNIT) | **You need not do anything.** This is the first start of a newer version. If something stopped working since then, a click on the notice opens the dashboard's page Updates, which says whether this PC can go back, and does it (§6). **[UNTESTED]** on a PC. |
| A notice at the login says "TGOS went back to the previous version" (since 0.1.9; UNIT) | **If it says "Updates skip", you need not do anything.** The update did not pass its checks at the start, or did not finish starting several times in a row, so the PC runs the version before it, and the daily update leaves the failed version out; the next version that is published comes as usual. Until then the PC is without that version's repairs, and a game that asks for a newer version can refuse it. **If it names a package or another change of yours** (the version after 0.1.10), that is gone with the version that did not start: make it again if you need it (`sudo rpm-ostree install NAME` for a package, then restart). **If it says that the PC runs "without that change",** the change kept the PC from starting, and you need not do anything. **If it says neither,** TGOS could not note the version, and the daily update can load it again: **run `ujust tgos-updates back`** (it says what it will do and asks first; §6). To try a skipped version once more, see the end of the bullet on failed health checks in §6. **[UNTESTED]** on a PC. |
| A notice at the login says "TGOS started the previous version" (since 0.1.9; UNIT) | **If it says that a version did not finish starting, or did not pass its checks, several times in a row,** the PC counted those starts: see the first row of the first table above. Otherwise: **if you chose the older version in the boot menu, nothing is wrong.** If you did not, the update could not start. If the screen said *bad shim signature*, see [§7.2](#72-bad-shim-signature-the-kernels-key-is-missing). The daily update can load the newer version again; to stay on the older one and skip the newer one, **run `ujust tgos-updates back`** (it says what it will do and asks first; §6). **[UNTESTED]** on a PC. |
| A notice at the login says "TGOS couldn't install the last update" (since 0.1.9, "could not" up to 0.1.10; UNIT) | **Make room, if it says that something is full.** The update was loaded, but at the shutdown it could not be written into the boot menu, so the PC still runs the version before. *The disk was full:* delete or move something large, for example a game. *The boot partition (/boot) was full:* `sudo ostree admin status` lists the versions on the PC; those marked "pinned" are kept until you run `sudo ostree admin pin --unpin N`, with N counted from 0 at the top. `sudo du -ah /boot \| sort -h \| tail` shows what else is there. Then restart. If the daily update has loaded it again meanwhile, that restart starts it; if not, the next daily update loads it, and the restart after that starts it. The notice is about the last shutdown, so it still says "was full" until you restart. **[UNTESTED]** on a PC. |
| A restart button of the dashboard says that the PC didn't restart, or `tgos mode … --reboot` that the restart was refused | **Do not switch the PC off. Try again later.** Nothing was changed. Another program blocks restarts at the moment, for example while it writes firmware. `systemd-inhibit --list` names it. |
| TPM cleared, or firmware updated | **You need not do anything.** Nothing in TGOS is sealed to the TPM, and the attestation key is created again when needed. The exception: a firmware update that also forgets the enrolled keys. Then the screen says "bad shim signature" and TGOS's help opens by itself: [§7.2](#72-bad-shim-signature-the-kernels-key-is-missing) (seen in a VM whose firmware had forgotten everything, [record](../evidence/update-recovery-edges/README.md)). If a TGOS update was waiting at that time, and the PC was restarted four times or more before the key was enrolled, it runs the version before; the next update comes as usual. If you set up TPM disk unlocking yourself (`ujust setup-luks-tpm-unlock`), expect to type your LUKS passphrase, the one of the disk, and to run that command again ([help](when-something-goes-wrong.md)) **[UNTESTED]**. |
| The screen stays dark after the monitor was off or its cable out, until a restart (an AMD graphics card, and the processor's graphics switched on in the firmware) | **Restart.** TGOS keeps such a card powered from the first version with the fix on (KI-80 says which). The board's firmware offers a laptop's switch for the card's power that cannot work on a desktop (KI-80 in [known-issues.md](known-issues.md)). On older versions, run `echo on \| sudo tee /sys/bus/pci/devices/0000:03:00.0/power/control` after every start (the card's address is `0000:` and the first column of `lspci -d 1002::0300`), or once `sudo rpm-ostree kargs --append-if-missing=amdgpu.runpm=0` and restart **[UNTESTED]**. `journalctl -k -t tgos-gpu-runtime-pm` says whether TGOS keeps the card powered and why. |
| Windows shows a wrong time after TGOS was installed or used, often off by your distance from UTC | **See "The clock" in [§3](#3-check-what-you-got).** It names the cause and the step for each case. |
| Windows starts instead of TGOS, for example after a firmware update | **Put TGOS first in the firmware's boot order again** (§1; the entry "Bazzite"). A firmware update can reset the boot order, as it can reset other settings, and some Windows updates are reported to put Windows first. Until then the firmware's one-time boot menu starts TGOS, but such a start can fail MB-2 **[UNTESTED]**. |
| Go back to stock Bazzite | See [§7.1](#71-going-back-to-stock-bazzite). |

### 7.1 Going back to stock Bazzite

In a terminal (§3):

```sh
sudo bootc switch ghcr.io/ublue-os/bazzite:stable     # desktop image; needs internet access
systemctl reboot
```

If you run the TGOS NVIDIA image, use `ghcr.io/ublue-os/bazzite-nvidia-open:stable` instead.

Since 0.1.2 the protected kernel parameters, the TGOS programs and services and the General boot entries are all gone in the
Bazzite system. There are no boot entries to clean up by hand. **[VERIFIED, virtual]** with the desktop image of 0.1.7 and an
unchanged copy of Bazzite 45.20261125 in the lab registry ([log](../evidence/M5/0.1.7/leave.txt)); the two public addresses
above were not used in the test.

What stays, and why:

- TGOS remains in the boot menu as the previous version (`ostree:1`) until a later Bazzite update replaces it. Until then
  `sudo bootc rollback` and a restart bring you back, into Protected Gaming Mode and with the General entries (part of the
  release test since 0.1.5).
- Kernel parameters you added yourself stay. `rpm-ostree kargs` shows them.
- The Universal Blue key stays enrolled. Bazzite needs it.
- The file `TGOS-KERNEL-KEY.cer` on the EFI partition (since 0.1.8). It is the public certificate of the same key; you can
  delete it.
- `/var` is shared by all versions, so the folder `/var/lib/tgos` stays. If you ever ran `tgos attest`, it holds the
  attestation keys (usable only with this PC's TPM; since 0.1.9 one for each verifier, in `aks/`) and the last result. Bazzite does not use the folder, and you can delete
  it. The test log shows these files after the switch.

Stock Bazzite starts without the protected parameters, so it does not meet the EAC v2 requirements until you add the ones
from Epic's player guide (§4).

### 7.2 "bad shim signature": the kernel's key is missing

The Universal Blue key is not enrolled, for example because the blue screen was skipped or the PC was switched off there,
because Secure Boot was off during the installation and is on now, or after a firmware reset. General mode does not help,
because it uses the same kernel.

**Since 0.1.8 the boot menu leads back to the blue screen,** with Secure Boot on and without a password. When the start fails,
its last entry, "TGOS does not start: bad shim signature? Let this PC trust the TGOS kernel", opens by itself and shows these
steps ([picture](../evidence/fixes/real-pc/menu/pictures/1-the-entry-opens-by-itself.png)). You can also choose it yourself.
**[VERIFIED, virtual]** ([record](../evidence/fixes/real-pc/menu/README.md)) Right after an update two
things can differ. The previous version may start instead ([KI-115](known-issues.md), read in the source, not tried). And with
0.1.8, when neither version starts, the menu stays on the screen: choose the entry there. Since 0.1.9 it opens by itself then, too
([KI-251](known-issues.md), [record](../evidence/update-recovery-edges/README.md), VIRTUAL).

1. Take a photo of the steps on the screen, then press **Esc** once. The blue screen comes: press any key within 10 seconds.
   Too late? The PC restarts and shows the steps again.
2. Choose **Enroll key from disk** (not "Reset MOK", if that is there too), then the disk that has the file
   `TGOS-KERNEL-KEY.cer` (not in this one? Esc, then **Enroll key from disk** again), and the file itself. The disk has a name
   such as `SYSTEM`, or shows as a long line that begins with `PciRoot`
   ([picture](../evidence/fixes/real-pc/menu/pictures/disk-without-a-name.png)). Go by the names; the order can differ.
3. **Check the key before you add it.** Choose **View key 0**. Go on only if `[Subject]` shows `CN=ublue kernel` and
   `[Fingerprint]` shows these two rows; any key brings you back.

   ```text
   2b e9 91 e3 b1 b5 40 70 f4 3d
   80 bb 13 eb c6 57 e5 a3 78 0d
   ```

   Compare with this guide, not only with the boot menu's text: whoever can change the file can change that text too. If the
   key shows anything else, do not add it, because the PC would then trust whatever that key signed. Choose **Continue**, then
   **No** (not Esc: there Esc counts as yes), then **Continue boot**, and take the way below, with Secure Boot off for a while.
   Seen on the screen in lab VMs, with these rows ([record](../evidence/M5/0.1.8/handoff-8a/README.md), E-144; [picture](../evidence/update-recovery-edges/pictures/view-key-0.png), E-451; VIRTUAL).
   The screen writes the letters as capitals. **[UNTESTED]** on a PC. The check itself was read in shim's source ([record](../evidence/fixes/real-pc/menu/FIXES.md)).
4. Choose **Continue**, **Yes** and **Reboot**.

If the same message comes again after that, the kernel file is damaged: choose the previous version (`ostree:1`) in the boot
menu, if there is one.

**With 0.1.7,** or if the entry is not there, the way out (done by hand in the lab, E-051) turns Secure Boot off for a while. **Do
not turn it on again before step 3 is done.** While it is off, TGOS reports `NOT_MET` (SB-1). If Windows is on the PC too, have
its recovery key ready (§1).

1. Press a key, choose **UEFI Firmware Settings** in the boot menu, turn Secure Boot **off** and save.
2. Start TGOS, open a terminal (§3) and run `ujust enroll-secure-boot-key`. It asks for your password. The two lines "input
   password" after that are filled in by the helper
   ([picture](../evidence/M5/0.1.4/by-hand/13-ujust-enroll-secure-boot-key.png)).
3. Restart and confirm the key on the blue screen (§2 step 5; it waits for you).
4. Start TGOS again. In a terminal, `systemctl reboot --firmware-setup` brings you back to the firmware settings: turn Secure
   Boot **on** again and save.
5. Start TGOS and check the result (§3).

### 7.3 Removing an extra Secure Boot key (SB-3)

An extra Machine Owner Key is enrolled, for example for a DKMS/akmods driver you signed yourself, or by an older installation
or a Ventoy stick ([research R8](../research/R8-distro-evaluation.md)). As long as it is enrolled, SB-3 fails in both modes.
**Never delete the Fedora or Universal Blue key.**

1. `sudo tgos status` names the enrolled keys under SB-3
   ([picture](../evidence/M5/0.1.4/by-hand/25-own-key-enrolled-sb3-fails.png)). Note the name of the one that is neither
   Fedora's nor Universal Blue's.
2. In an empty folder, write the keys as files `MOK-0001.der`, `MOK-0002.der`, …:

   ```sh
   mkdir ~/keys
   cd ~/keys
   mokutil --export
   ```

3. Find the file of that key. This command shows whose key a file is; try one number after the other:

   ```sh
   openssl x509 -inform DER -noout -subject -in MOK-0003.der
   ```

4. Ask for **your** key to be deleted (the number is an example) and set a one-time password:

   ```sh
   sudo mokutil --delete MOK-0003.der
   ```

5. Restart, and **press a key within 10 seconds** when the blue screen appears
   ([picture](../evidence/M5/0.1.4/by-hand/24-mokmanager-waits-10-seconds.png)). Otherwise the request is dropped: go back to
   step 4.
6. Choose **Delete MOK → Continue → Yes**, type the one-time password (the screen has a US keyboard layout) and restart.

**Lab note:** lab scripts answer the GRUB and MokManager menus through the serial console (DEVELOPMENT.md E-012).
`lab/vm-display.py` operates them, the installer and the desktop with keyboard and mouse on the virtual screen.

### 7.4 Close the kernel's TLS module on 0.1.8 ("Dirty Wrap")

The kernel of 0.1.8 has a flaw that lets any program on the PC take it over, also a program that you never gave your password (CVE-2026-145930, [KI-261](known-issues.md)). Programs that use it are
public since 2026-12-16. It does not work over the network: a program must already run on your PC. 0.1.10 has the repaired kernel, and 0.1.9 closes the way in by itself. The best way is to update ([§6](#6-updates)). **On 0.1.8, close it by hand.** In a terminal (§3):

```sh
printf 'blacklist bonding\nblacklist tls\n' | sudo tee /etc/modprobe.d/dirty-wrap.conf
```

Then restart the PC. (In a lab VM with 0.1.8 a program could load the module before the two lines, and no longer after them: VIRTUAL. **[UNTESTED]** on a PC.) To check it, run `lsmod | grep -w tls` after the restart: it must print nothing. Delete the file after the update to 0.1.10 or later:
`sudo rm /etc/modprobe.d/dirty-wrap.conf`.

- **What it costs:** two network cards joined into one (a "bond") stop working. An ordinary cable or Wi-Fi connection does not change.
- **Your PC uses a bond, and you update to 0.1.9 or later:** the bond stops working there too. `sudo rm -f /etc/modprobe.d/dirty-wrap.conf`, then `sudo touch /etc/modprobe.d/tgos-closed-tls.conf` and a restart bring it back. On 0.1.9 that leaves the flaw open; 0.1.10 has the repaired kernel.
- **It does not help** when `lsmod | grep -w tls` prints a line that names `mlx5_core`, `cxgb4`, `csiostor`, `nfp` or `funeth`: the driver of your network card (Mellanox/NVIDIA, Chelsio, Netronome,
  Fungible) needs the module. The flaw then stays open until you update to 0.1.10, which has the repaired kernel. Until then, run only programs that you trust.

## 8. How updates were tested, and issues of old versions

The records behind [§6](#6-updates). A PC that runs 0.1.7 or newer needs nothing from this section.

0.1.6 was tested on virtual hardware with a lab registry and a lab key: the signed update 0.1.5 → 0.1.6, the two refusals,
rollback and roll-forward, with `met_on_virtual_tpm` after every boot and the rule for signed updates in force afterwards
([log](../evidence/M5/0.1.6/update-0.1.5-to-0.1.6.txt)), and a new version that fails its health check four times and is taken
back by itself ([log](../evidence/M5/0.1.6/fallback.txt)). The scripts that sign and publish on GitHub ran with the real tools
against a test registry ([log](../evidence/M4/0.1.6/github-scripts.txt)). GitHub then signed both images of 0.1.6, which are
identical to the tested ones, and checked them like a PC does ([record](../evidence/M4/0.1.6/github-publish.txt)); the virtual
PC installed by hand from the delivered ISO follows `ghcr.io/mattgrass2001-bit/tgos:stable` and has the digest that GitHub
signed ([picture](../evidence/M5/0.1.6/by-hand/16-update-helper-source-and-password-window.png)). On 10 December 2026 the
images under `ghcr.io/mattgrass2001-bit` were made public. A manual run on GitHub then checked both images again like a PC
(readable without a login, the digest that passed the release test, a signature accepted with the keys of 0.1.6), and only
then set their tag `stable` to 0.1.6 ([record](../evidence/M4/0.1.6/github-publish.txt), last section). After that,
`lab/github-update-test.sh` ran the first real update from GitHub's registry in a VM: 30 checks passed
([log](../evidence/M5/0.1.6/github-update.txt), E-056). 0.1.5 was installed from its unattended lab ISO
([log](../evidence/M5/0.1.6/github-update/tgos-iso-install.txt)), switched once to `stable` as described above, and loaded
from GitHub the image that passed the release test. After the restart 0.1.6 ran and followed `stable`, the rule for signed
updates was in force, and the verdict was `met_on_virtual_tpm`. A signature that matches no key of the PC was refused, and
nothing waited for the next start (for the try, the two public keys on the PC were replaced by another key and put back
afterwards). `hold` named both versions and asked; with the answer no it changed nothing. A later `hold` made the PC follow
`:0.1.6`, and the plain `ujust tgos-updates` ended the hold. Bazzite's updater, started with a command, asked GitHub and
found nothing new. The test gave its commands over ssh as root, not in the desktop. Afterwards, in the desktop of the
virtual PC that was installed by hand from the delivered ISO, `hold`, its end and Bazzite's updater app were used with mouse
and keyboard; this was automated input ([what that means](overview.md#method)), no human tester
([record](../evidence/M5/0.1.6/by-hand-public/README.md), E-056). `hold` and the plain `ujust tgos-updates` each showed the
desktop's password window, which names the command. After the password, `hold` made the PC follow `:0.1.6`, and the plain
helper made it follow `stable` again. The "Start update" button of the updater app needed no password; it asked GitHub and
found nothing new, as there was no version newer than 0.1.6. On that PC the daily update was switched on, but it had not run
yet.

0.1.7 passed the same tests on virtual hardware, with the update from 0.1.6
([update](../evidence/M5/0.1.7/update-0.1.6-to-0.1.7.txt), [health check](../evidence/M5/0.1.7/fallback.txt), E-057), and
its scripts for GitHub ran again with the real tools
([log](../evidence/M4/0.1.7/github-scripts.txt)). Its release build also ran the helper `ujust tgos-updates` against the
real bootc, ostree and rpm-ostree daemon, in containers with small test images: 241 facts in 28 scenarios passed
([log](../evidence/M4/0.1.7/helper.txt)). GitHub built both images of 0.1.7 identical to the tested ones, signed them, and
checked them like a PC with 0.1.7 and like one with 0.1.6. A manual run then checked them again like a PC and set `stable`
to 0.1.7 on 10 December 2026 at 11:23 CST ([record](../evidence/M4/0.1.7/github-publish.txt), E-059). After that,
`lab/github-update-test.sh --by-itself` showed in a VM the first new version that an installed PC found by itself: 33
checks passed ([log](../evidence/M5/0.1.7/github-update.txt), E-059). 0.1.6 was installed from its unattended lab ISO
([log](../evidence/M5/0.1.7/github-update/tgos-iso-install.txt)) and followed `stable` under the rule for signed updates.
No address was changed and no update command was given: only the daily update service ran, `uupd.service`, which
`uupd.timer` starts at 4 in the morning; the test started it at once over ssh instead of waiting. It said "Update
available" for `stable`, version `45.20261125-tgos.0.1.7`, loaded it from GitHub under the rule (about 1.4 MB were new), and
ended without an error. After the restart 0.1.7 ran and followed `stable`, the rule was in force, and the verdict was
`met_on_virtual_tpm`. Then, as with 0.1.6: `hold` named both versions and asked, a signature that matches no key of the PC
was refused, `hold` and its end worked, and Bazzite's updater found nothing newer. The plain helper said "Nothing had to be
loaded, and no restart is needed." On the same VM, now on 0.1.7, `ujust tgos-updates nvidia` then loaded the NVIDIA image
of 0.1.7 from GitHub (2.0 GB) under the rule. After the restart it ran with the tested digest, the kernel accepted the
driver's signature in Protected Gaming Mode (the VM has no NVIDIA card), and the verdict was `met_on_virtual_tpm`;
`ujust tgos-updates desktop` brought the desktop image back. 17 checks passed ([log](../evidence/M5/0.1.7/github-nvidia.txt),
E-059). On the first real PC the updater app's "Start update" asked GitHub, accepted the signed image and found the version that
already runs ([record](../evidence/physical/first-start-2026-12-10.md), E-064). The daily update, started by its timer the next morning, found
the same ([log](../evidence/physical/first-start-2026-12-10/update-by-timer.txt), E-069).
Not shown with 0.1.7: an NVIDIA card, a version taken back on GitHub, and `hold` used by hand. A change of version on a physical PC was seen later (E-280, E-492, E-497).

**Issues of 0.1.6, fixed in 0.1.7** (found by the fourth review after the release run of 0.1.6 began;
[record](../evidence/fixes/updates/review-0.1.6.md)). A PC with 0.1.6 that follows `stable` loads 0.1.7 with its daily update
and runs it after the next restart (shown in a VM, above); a PC that is held on 0.1.6 stays on it until `ujust tgos-updates`
ends the hold. Until then, on 0.1.6: `hold` run in the newest version asks nothing, and the restart then removes the previous
version; `nvidia` and `desktop` end a hold without saying so (go back from a failed NVIDIA image with `ujust tgos-updates hold`
in the previous entry instead of `desktop` if the PC was on hold); and if hold answers
"The order did not change ... run: sudo rpm-ostree rollback" on a PC with more than two versions, do not run that: run
`sudo ostree admin set-default N` instead, where N is the place of the version you run in `rpm-ostree status`, counted from 0.
In 0.1.7 `hold` asks whenever the restart would remove another version, `nvidia` and `desktop` keep a hold, and `hold` makes
the running version the next start itself instead of giving that advice ([log](../evidence/M4/0.1.7/helper.txt), scenarios
newest, images and third).

**More issues of 0.1.6, found later and fixed in 0.1.7** (DEVELOPMENT.md E-055;
[record](../evidence/fixes/updates/review-0.1.6.md), fifth review). On 0.1.6 the plain `ujust tgos-updates` does nothing in a
version that was started from the boot menu and already follows the tested versions, when the next start would run a version
of another address: for example the tested version after a developer build did not start properly. It says "Image
specification is unchanged.", ends without an error, and the next start runs the other entry again. The way out on 0.1.6: in
that version run `ujust tgos-updates hold`, answer yes, restart, then run `ujust tgos-updates`. 0.1.7 makes that version the
next start ([log](../evidence/M4/0.1.7/helper.txt), scenarios devplain and followmenu). Some texts on the screen of 0.1.6 are
wrong or unclear; they change nothing about what is installed or what an update must carry
([record](../evidence/M5/0.1.6/by-hand/README.md)). Bazzite's greeting in a new terminal names
`ghcr.io/ublue-os/bazzite:stable` as the image, but TGOS does not get its updates there: `rpm-ostree status` shows the real
address ([picture](../evidence/M5/0.1.6/by-hand/14-terminal-banner-names-bazzite.png)). 0.1.7 changes the greeting when its
image is built, so that it no longer names Bazzite's image, and the build stops if it does again (the record of the reviews,
last row; the changed files under `/usr/share/ublue-os/motd` are in this
[list](../evidence/M4/0.1.7/desktop/image-diff-vs-bazzite.txt)). No record shows it on a screen yet. When the
registry refuses, for example for a version that is not published or no longer is, nothing is changed, but the helper of
0.1.6 only passes on bootc's long message. Before the images were made public, `hold` ended that way, with a message that
ends in "unauthorized" ([picture](../evidence/M5/0.1.6/by-hand/18-hold-before-the-packages-are-public.png)). When a switch
fails, 0.1.7 adds "Nothing changed. The message above says why." and the usual reasons, "unauthorized" among them (scenario
cancelled of the helper's log). And, known since the fourth review, the plain helper of 0.1.6 says "Restart the computer
now." also when nothing was loaded ([picture](../evidence/M5/0.1.6/by-hand/17-update-helper-nothing-to-load.png)); 0.1.7
says "Nothing had to be loaded, and no restart is needed." ([log](../evidence/M5/0.1.7/github-update.txt)).

**Not changed in 0.1.7** (DEVELOPMENT.md section 5a): two texts of Bazzite's updater app. It calls the image
"bazzite:stable" and gives 25 November 2026, the date of the Bazzite base, as the last update
([picture](../evidence/M5/0.1.6/by-hand/26-updater-app-names-bazzite-and-the-base-date.png), 0.1.6), but its "Start update"
looks at the real address ([picture](../evidence/M5/0.1.6/by-hand-public/10-updater-system-part-asked-github.png)). That
date is a limit of the display, kept on purpose: the image's own date stays that of its Bazzite base, because with it a PC
with local rpm-ostree changes can follow a version that is taken back within one base (above). The name belongs to the open
item about Fedora's and Bazzite's names and logos.
