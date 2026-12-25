# TGOS 0.1.5 installed by hand from the delivered ISO (2026-12-08, VIRTUAL, DEVELOPMENT.md E-052)

The delivered installer ISO (SHA-256 `b29759b448e05f40a209f02adfe257fb44120129a113dd6608e578981e3f6c3f`, the file in `release/`) was installed and used like a person would do it: only mouse and keyboard, sent to the virtual screen with `lab/vm-display.py`.
This was automated input, no human tester ([what that means](../../../../docs/overview.md#method)). VM `tgos-try`: 6 GB memory, 4 CPUs, OVMF with Secure Boot on and only Microsoft's keys, virtual TPM, emulated VT-d, no GPU, the ISO attached as a USB stick.

**The test is about two disks.** Both had the partitions that Windows 11 makes, with our own test files in them (`lab/windows-disk.sh`, no Microsoft software): a 32 GB disk "Windows-SSD" that must stay as it is, and a 64 GB disk for TGOS.
The earlier installer selected every disk of a PC by itself. How that was found and repaired: [review](../../../fixes/hands-on/interactive-iso-review.md).
English system, German keyboard, encrypted disk. The account, its password and the passphrase exist only in this VM.

| Picture | Step | Result |
|---|---|---|
| [01](01-menu-of-the-stick.png), [02](02-media-check.png) | Start from the stick with Secure Boot on, "Test this media & install TGOS 45" | The stick is checked in about half a minute, then the installer starts |
| [03](03-language.png) | Language page | English was already chosen. The VM had a network, so the installer had looked up the country |
| [04](04-add-a-keyboard-layout.png), [05](05-try-the-keyboard-layout.png) | Keyboard: German added, English removed, a text with y and z typed into the test field | Works. As long as the new layout is second in the list, the old one stays active (sign at the top right) |
| [06](06-time-zone.png) | Time & Date: Europe/Berlin | Works. The page has no orange sign, so a person has to know that it should be opened |
| [07](07-overview-no-disks-selected.png), [08](08-two-disks-none-marked.png) | Overview and Installation Destination | **"No disks selected": neither disk is selected** |
| [09](09-only-the-disk-for-tgos-marked.png), [10](10-passphrase.png) | The 64 GB disk clicked, "Encrypt my data", passphrase with y and z | Only this disk has the mark |
| [11](11-installation-options.png), [12](12-delete-all-lists-only-this-disk.png) | Done, "Reclaim space", "Delete all", "Reclaim space" | **The window lists the partitions of the chosen disk and no other.** It claims that 597 MiB are enough, which is wrong (guide) |
| [13](13-overview-ready.png), [14](14-finished.png) | User, "Begin Installation" | 11 min 19 s |
| | The VM stopped at the blue screen, before TGOS had ever started: SHA-256 of the whole 32 GB disk | **Unchanged, bit by bit:** `1a24409c03ee70123e82c5bf5a1c65d873ebebed53d80d3b3b15a85989f6cfa9` before and after |
| [15](15-key-confirmed.png) | MokManager: Enroll MOK, Continue, Yes, `universalblue` | Works as in the guide |
| [16](16-boot-menu-five-seconds.png) | First start: boot menu | On screen for five seconds, with the General entry |
| [17](17-passphrase-with-the-german-layout.png) | Passphrase | The screen shows the layout "de", and the passphrase with y and z opens the disk |
| [18](18-desktop-and-its-messages.png) | Login | Right local time. Two messages come up: one of Bazzite's announcements, and **"Some System Updates Failed"**: 0.1.5 has no update source (guide) |
| [19](19-met-on-virtual-tpm.png) | `sudo tgos status` | **MET_ON_VIRTUAL_TPM** |
| [20](20-clock-and-disks.png) | `/etc/adjtime`, `systemctl --failed`, `lsblk` | The hardware clock is on local time, because there is a Windows partition. No failed service. The other disk is not mounted |
| [21](21-lost-parameter-and-advice.png) | `rpm-ostree kargs --delete=intel_iommu=on`, restart, `tgos status` | NOT_MET because of IO-1, as it must be. The advice names the lost parameter and the right command |
| [22](22-ujust-tgos-restore-parameters.png), [23](23-met-again.png) | `ujust tgos-restore-parameters`, restart | **MET_ON_VIRTUAL_TPM** again |
| [24](24-rescue-entry-of-the-stick.png), [25](25-rescue-shell-with-the-encrypted-system.png) | The stick again: "Troubleshooting", "Rescue a TGOS system", option 1 | **A shell, with the installed system mounted.** It asks for the passphrase first, with the US keyboard layout. The user's files are in `/mnt/sysimage/home`. With the earlier ISO this option ended in an error |
| | After three starts of TGOS and the rescue mode: SHA-256 of the whole 32 GB disk again | **Still unchanged** |
