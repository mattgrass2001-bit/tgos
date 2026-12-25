# HANDOFF-0.1.8 step 8 (a): a missed blue screen on purpose, and the way back (E-144, VIRTUAL, 2026-12-15)

On the images of candidate 4 (`ec446e5`), the release run of [release-run.log](../release-run.log). A new VM `tgos-mok` was
installed from that run's LAB-unattended ISO, as `lab/image-install-test.sh` installs `tgos-iso` (Secure Boot on with Microsoft's
keys only, no MOK, a software TPM, an emulated IOMMU; [mok-install.sh](mok-install.sh), [install.txt](install.txt): 1061 s). Its
first start from disk was then driven by hand through the VM's screen and keyboard (QEMU's control socket, `lab/vm-display.py`;
[md.sh](md.sh) took the pictures). Nothing was typed but the keys named below.

| # | Seen | Key |
|---|---|---|
| [1](pictures/01-first-blue-screen.png) | "Perform MOK management": **Continue boot** (marked), Enroll MOK, Enroll key from disk, Enroll hash from disk. The installer's request is waiting | Enter on **Continue boot**: the request is missed on purpose |
| [2](pictures/02-after-continue-boot.png) | GRUB: "Booting `TGOS (Bazzite-based) (ostree:0)'", "bad shim signature", "you need to load the kernel first", "Press any key to continue..." | none |
| [3](pictures/03-later.png) | **"Falling back to `TGOS does not start: bad shim signature? Let this PC trust the TGOS kernel'"**, then its text: the five steps, the two fingerprint rows `2b e9 91 e3 b1 b5 40 70 f4 3d` / `80 bb 13 eb c6 57 e5 a3 78 0d`, "Press Esc once to open the blue screen." The entry opened **by itself** | Esc |
| [4](pictures/04-after-esc.png) | "Shim UEFI key management", "Press any key to perform MOK management", "Booting in 7 seconds" | Enter |
| [5](pictures/05-after-any-key.png) | "Perform MOK management": Continue boot, Enroll key from disk, Enroll hash from disk. **"Enroll MOK" is gone**: the missed request is used up | Down, Enter |
| [6](pictures/06-select-disk.png) | "Select Key", the three warning lines, one disk shown as `PciRoot(0)/Pci(0x1,0x0)/HD(1,GPT,...)` (the installer's EFI partition has no name) | Enter |
| [7](pictures/07-files.png) | `EFI/`, `TGOS-KERNEL-KEY.cer` | Down, Enter |
| [8](pictures/08-enroll-mok.png) | "[Enroll MOK]": View key 0 (marked), Continue | Enter on **View key 0** |
| [9](pictures/09-view-key-0.png) | **[Issuer] and [Subject] `CN=ublue kernel, O=Universal Blue`, [Valid Not Before] Jul 11 2024, [Valid Not After] Jun 17 2124, [Fingerprint] `2B E9 91 E3 B1 B5 40 70 F4 3D` / `80 BB 13 EB C6 57 E5 A3 78 0D`**: the rows that the guide and the entry's text give | Enter (any key) |
| [10](pictures/10-back-to-enroll-mok.png) | back at "[Enroll MOK]" | Down, Enter on **Continue** |
| [11](pictures/11-enroll-the-keys.png) | "Enroll the key(s)?": No (marked), Yes | Down, Enter on **Yes** |
| [12](pictures/12-reboot-menu.png) | "Perform MOK management": Reboot (marked), Enroll key from disk, Enroll hash from disk | Enter |
| [13](pictures/13-after-reboot.png) | TGOS's lock screen, in German (the unattended ISO installs in German on purpose) | none |

**After the restart** ([after-enrolment.txt](after-enrolment.txt), [attestation.txt](attestation.txt)): Protected Gaming Mode,
Secure Boot on; `mokutil` lists Fedora's CA and `CN=ublue kernel` (SHA-1 `2b:e9:91:e3:...:78:0d`); `sudo tgos bootentries status`
exits **0** (the key entry present, `/boot/efi/TGOS-KERNEL-KEY.cer: up to date`); `tgos status` **MET_ON_VIRTUAL_TPM** (exit 3, no
failing check, no failed unit); the remote attestation against the lab verifier **`met_on_virtual_tpm`**, authenticated, measured
mode protected (exit 3).

**What this turns from [UNTESTED] into VIRTUAL:** the "View key 0" screen of shim 16.1's MokManager with the subject and the two
fingerprint rows that [install-and-recovery.md §7.2](../../../../docs/install-and-recovery.md#72-bad-shim-signature-the-kernels-key-is-missing)
and the entry's own text ask the user to compare (picture 9), and the whole way back after a missed blue screen on an installed
system: the key entry opening by itself after the failed start, the enrollment from disk without a password, and TGOS starting.

**Not done here** (the other checks of step 8 (a)): Esc twice at "Press any key to continue"; another certificate as
`TGOS-KERNEL-KEY.cer` with "Continue, then No". Real hardware: none of this ran on a real PC.
