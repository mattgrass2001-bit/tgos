# E-208: one installation by hand from the released 0.1.8 installer ISO (VIRTUAL, 2026-12-15)

Step 8 (b) of the 0.1.8 release run, never done before: the interactive installer ISO that the release run built and recorded, installed
as a person would, in a lab VM. Level: **VIRTUAL**, one run on an empty disk and one next to Windows' partitions on one disk.

## The file and the VM

- **The file:** `/srv/tgos-lab/images/tgos/tgos-45.20261207-tgos.0.1.8-x86_64-installer.iso`, 6,214,385,664 bytes, sha256
  `84d4999516961606bf7b9a962fd7936f8fd8a6a849fe54b363fc2c32f206a2a2`: the size and checksum of
  [artifacts.txt](../../../M4/0.1.8/iso/artifacts.txt) and `release/` (read at 23:57:45 UTC by [e208-start.sh](e208-start.sh); its
  console lines and the VMs' later starts are in [start-log.txt](start-log.txt)).
  It was not rebuilt.
- **The VM:** a new lab VM `iso-hand`, one empty 64 GB disk, 4 GB of memory. Secure Boot is on with Microsoft's keys only, no MOK.
  It has a software TPM and an emulated IOMMU, as in [handoff-8a](../handoff-8a/README.md), plus a USB tablet for the mouse. The
  screen was driven through QEMU's control socket with `lab/vm-display.py`, and a picture was taken at every step. The user's
  password was generated in the lab and typed from a file (`typefile`). **Once it was typed into the shell by mistake:** sudo had not
  asked for it, so the shell printed it back. The first version of picture 25 showed it, and it was on GitHub on this branch until
  01:36 UTC. The two lines are now blacked out, the branch's history was rewritten so that no commit holds the first version (GitHub
  may keep the old commits by their hashes), and the lab user's password was locked in both VMs (`passwd -l`, 01:39 and 01:43 UTC;
  `passwd -S`: `L`). The password was used only in these two lab VMs, which can be reached only from the lab PC itself.

## The installation

| # | Seen | Done |
|---|---|---|
| [0](pictures/00-start.png) | GRUB of the stick: "Install TGOS 45" (marked), "Test this media & install TGOS 45", "Troubleshooting" | Enter |
| [1](pictures/01-grub-menu-enter.png) | "WELCOME TO TGOS 45.", the language list, English (United States) marked | Continue |
| [2](pictures/02-after-language.png) | "INSTALLATION SUMMARY": Keyboard English (US), Time & Date Americas/Chicago, Installation Destination "Automatic partitioning selected" (marked), User Creation "No user will be created" (marked), Root Account disabled; "Begin Installation" off | Installation Destination |
| [3](pictures/03-destination.png) | the 64 GiB Virtio disk selected, Storage Configuration "Automatic", Encryption off | Done |
| [4](pictures/04-destination-done.png) | the summary, the disk no longer marked | User Creation |
| [5](pictures/05-user-page.png) | "CREATE USER": "Add administrative privileges" on, **"Require a password to use this account" on and greyed out** (0.1.8's required password; KI-07 was the account without one), "empty password" | full name "Lab Tester", the password twice |
| [6](pictures/06-user-filled.png) | user name `ltester` filled in by itself; the password "Strong" | Done |
| [7](pictures/07-after-user.png) | the summary: "Administrator ltester will be created"; "Begin Installation" on | Begin Installation |
| [8](pictures/08-begin-installation.png) | "Deployment starting: /run/install/repo/container" | wait |
| [9](pictures/09-installation-end.png) | "Complete!", "TGOS is now successfully installed and ready for you to use!", "Reboot System" | Reboot System |
| [10](pictures/10-kernel-key-page.png) | **TGOS's page "ONE QUESTION AFTER THE RESTART"**: the five screens of the blue screen and their answers (Enroll MOK, Continue, Yes, the password `universalblue`, Reboot), "Write this down now, or take a photo of this screen.", "the PC restarts by itself after 30 minutes"; "Restart now" off at first | wait 5 s |
| [11](pictures/11-restart-button-on.png) | "Restart now" on | Restart now |

## The first start: MokManager

| # | Seen | Done |
|---|---|---|
| [12](pictures/12-after-restart.png) | "Perform MOK management": Continue boot (marked), **Enroll MOK**, Enroll key from disk, Enroll hash from disk | Down, Enter |
| [13](pictures/13-enroll-mok.png) | "[Enroll MOK]": View key 0 (marked), Continue | Enter on **View key 0** |
| [14](pictures/14-view-key-0.png) | [Issuer] and [Subject] `CN=ublue kernel, O=Universal Blue`, valid Jul 11 2024 to Jun 17 2124, **[Fingerprint] `2B E9 91 E3 B1 B5 40 70 F4 3D` / `80 BB 13 EB C6 57 E5 A3 78 0D`**: the two rows of [install-and-recovery.md](../../../../docs/install-and-recovery.md) (§2 step 5 and §7.2). E-144 saw the same screen first ([handoff-8a](../handoff-8a/README.md)) | any key |
| [15](pictures/15-back-to-enroll-mok.png) | back at "[Enroll MOK]" | Down, Enter on **Continue** |
| [16](pictures/16-enroll-the-keys.png) | "Enroll the key(s)?": No (marked), Yes | Down, Enter on **Yes** |
| [17](pictures/17-password-prompt.png) | "Password:" | `universalblue`, Enter |
| [18](pictures/18-after-password.png) | "Perform MOK management": Reboot (marked), Enroll key from disk, Enroll hash from disk | Enter on **Reboot** |
| [19](pictures/19-after-reboot.png) | **the installer's welcome page again**: the stick was still in (the guide says to take it out when the screen goes dark), and the VM started from it | the stick taken out: the VM stopped and started from its disk |
| [20](pictures/20-start-from-disk.png) | TGOS's lock screen, 6:25 PM, Tuesday, December 15, 2026 (Chicago time) | Ctrl+Alt+F3 |
| [21](pictures/21-text-console.png) | "TGOS (Bazzite-based)", kernel `7.3.6-ogc4.1.fc45.x86_64`, "tgos login:" | `ltester`, the password |
| [22](pictures/22-logged-in.png) | "TGOS 0.1.8 · updates: ujust tgos-updates", "Boot Status: Healthy" | the checks |

Picture 19: the stick was left in at "Restart now", against the guide: [install-and-recovery.md](../../../../docs/install-and-recovery.md#2-install-from-the-iso)
§2 step 4 says "Remove the stick when the screen goes dark". TGOS's own page before the restart (picture 10) does not mention the stick.
The guide's step 5 has the way out: "If the menu of the stick appears after this, the stick is still plugged in: remove it and
restart." So this shows what happens to a person who misses that step:
the first restart still went to MokManager, but after MokManager's Reboot the firmware started the stick again and the installer came
a second time. Taking the stick out then was all that was needed: the enrolment was done, and the next start from the disk went
straight to TGOS. Whether a real PC does the same depends on its boot order.

## The checks after the login

All of them ran as root in one command ([23](pictures/23-command-typed.png), [24](pictures/24-checks-ran.png)), with the output written
to the VM's serial console: [checks-after-login.txt](checks-after-login.txt).

| Check | Seen | |
|---|---|---|
| The version | `IMAGE_VERSION="45.20261207-tgos.0.1.8"` | as expected |
| Secure Boot and the keys | `SecureBoot enabled`; MOKs: Fedora's CA and `CN=ublue kernel`, SHA1 `2b:e9:91:e3:...:78:0d` | as expected |
| `sudo tgos status` | **MET_ON_VIRTUAL_TPM, exit 3**: TPM-1 and VIRT-1 WARN (virtual), every other check PASS, PM-2 among them | as expected |
| `sudo tgos bootentries status` | **exit 0**: the protected entry, its General entry and the key entry; `/boot/efi/TGOS-KERNEL-KEY.cer: up to date` | as expected |
| `bootc status` | booted `ghcr.io/mattgrass2001-bit/tgos:stable`, digest `sha256:f02beaea5abb...` (0.1.8's), version `45.20261207-tgos.0.1.8`; signature `containerPolicy` ([bootc-images.txt](bootc-images.txt)); `policy.json` asks for `sigstoreSigned` with `tgos-updates.pub` and the backup key for `ghcr.io/mattgrass2001-bit` | as expected |
| `sudo bootc upgrade --check` | **reached ghcr.io and found 0.1.8, `sha256:f02beaea...`, the booted digest, but says "Update available"**; its diff: "Total new layers: 258 Size: 5.0 GB", "Removed layers: 0", "Added layers: 0 Size: 0 bytes" | **not as expected**; the update itself: see below |
| The command line | `lockdown=integrity module.sig_enforce=1 ... tgos.mode=protected` | as expected |
| Failed units | none | |

**The update check after an installation from the ISO.** The image that the installation stored is
`oci:/run/install/repo/container`, the copy on the stick. bootc's own record of the booted image is the registry
`ghcr.io/mattgrass2001-bit/tgos:stable` ([bootc-images.txt](bootc-images.txt): `ostree container image list` and
`bootc status --format=json`). So the check finds no image stored under the registry's name and says "Update available" for the
version that runs. "Total new layers: 258, Size: 5.0 GB" is the size of the whole image, which bootc prints for every update (the
release's real 0.1.7 to 0.1.8 update printed the same line with "Added layers: 103 Size: 3.1 GB", [github-update.txt](../github-update.txt));
here its own diff says "Added layers: 0 Size: 0 bytes". The same check after the 0.1.7 ISO was seen on the development PC on
2026-12-10 (E-064, PHYSICAL, [journal](../../../physical/first-start-2026-12-10/journal.txt), line 54: "Update available", 258 layers,
"Added layers: 0"), followed by a 25-second update. So this is how bootc behaves after an installation from the ISO, not a fault of
0.1.8.

## The first update, as the daily update runs it

The daily update (`uupd` 1.5.10 on this image) runs `/usr/bin/bootc upgrade --quiet --progress-fd 3` on bootc's path (its log in the
release's update test, [github-update.txt](../github-update.txt)). The same command without the progress channel, `bootc upgrade
--quiet`, ran once as root in the VM of the first run, after a restart, at 00:41:46 UTC ([first-update.txt](first-update.txt), pictures
[26](pictures/26-started-again.png) to [29](pictures/29-update-started.png)):

| | Seen |
|---|---|
| Time | **28 s** ("bootc upgrade exit 0 after 28 s") |
| Downloaded | **147,324 bytes** received on the VM's network card during the run (`/proc/net/dev`: 18,917 before, 166,241 after); `/sysroot` grew by 51,130,368 bytes |
| What bootc said | "Fetching", "Pulling new image", "Successfully imported image: ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos:stable", then **"No update available."** |
| Staged | **nothing**: one deployment, 0.1.8, `sha256:f02beaea...` (`bootc status`, `rpm-ostree status`). `ostree container image list` now lists `docker://ghcr.io/mattgrass2001-bit/tgos:stable` next to the stick's copy |
| The signature | the import used `ostree-image-signed`, which takes `/etc/containers/policy.json`; that policy accepts `ghcr.io/mattgrass2001-bit` only `sigstoreSigned` with TGOS's two keys. No log line names the check itself, so that it ran is read from the policy and the transport, not seen |

Only 147,324 bytes came over the network: enough for the image's description and, if the policy check ran (as the transport says),
its signature, but not for any of the 258 layers. Which objects were fetched is not logged; that the layers were already in the
repository is read from these numbers and from the check's "Added layers: 0".

**After a restart** ([after-update-restart.txt](after-update-restart.txt), pictures [31](pictures/31-reboot-typed.png) and
[32](pictures/32-checks-after-restart.png)): a new start (`journalctl --list-boots`), the same deployment, `tgos status`
**MET_ON_VIRTUAL_TPM (exit 3)** with only TPM-1 and VIRT-1 warning, `tgos bootentries status` **exit 0**, no failed unit, and
`bootc upgrade --check` **"No changes in: ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos:stable"**. Picture
[30](pictures/30-tty4.png) is a second console from which the lock was to be looked at; by then the update had ended. In the starts
before this restart every bootc command first printed "Waiting for sysroot lock..." ([checks-after-login.txt](checks-after-login.txt),
[first-update.txt](first-update.txt)); which process held ostree's lock was not found. After the restart no command waited.

## The second run: next to Windows' partitions

A new VM `iso-hand-win` ([e208-win-start.sh](e208-win-start.sh)) with the same settings, whose 112 GB disk was made by
[disk.sh](../../../fixes/real-pc/installer/tools/disk.sh) `clean`: an EFI partition of 100 MB with a test file where Windows' boot
manager would be (no Microsoft software), Microsoft's reserved partition, NTFS "Windows" (8 GB, with a 16 MB file), 100 GB unallocated,
NTFS "Recovery" ([run2-disk-before.txt](run2-disk-before.txt): disk.sh's output for this disk, with the checksums of partitions 3 and
4; disk.sh writes random data, so they belong to this one disk). The VM was first started at 00:33:57 UTC and stopped at 00:36:19 while the installer was still loading (the order of
the work changed); nothing had been chosen, and nothing is written before "Begin Installation". The run below started at 00:51:39
with `lab/vm-start.sh` and the ISO as its CD ([start-log.txt](start-log.txt)).
The guide was followed for a disk with Windows: §2 step 4, "Next to Windows on the same disk": mark the disk, leave "Automatic", Done.

| # | Seen | Done |
|---|---|---|
| [3](pictures/win-03-destination.png) | the 112 GiB disk marked, **102.96 GiB free**, Automatic, "Free up space ..." off | Done |
| [4](pictures/win-04-destination-done.png) | the summary: **no window about missing space**; Installation Destination: "Warning checking storage configuration" | Installation Destination |
| [5](pictures/win-05-destination-warning.png), [6](pictures/win-06-warning-details.png) | "Your /boot/efi partition is less than 500 MiB which is lower than recommended for a normal TGOS install." (not fatal; the EFI partition is Windows' own 100 MB one). The page says "1007 KiB free": the automatic layout fills the free space | OK, Done |
| [8](pictures/win-08-user-filled.png), [9](pictures/win-09-summary-ready.png) | the user page as in the first run; "Begin Installation" on | Begin Installation |
| [11](pictures/win-11-complete.png) | "Complete!" | Reboot System |
| [12](pictures/win-12-kernel-key-page.png), [13](pictures/win-13-restart-button-on.png) | TGOS's page with the five answers | Restart now |
| [14](pictures/win-14-screen-dark.png) | 8 s later MokManager was already on the screen: the screen had been dark only briefly. **The stick was taken out then** (the VM's CD drive emptied through QEMU's control socket, [qmp.py](qmp.py)) | Down, Enter |
| [16](pictures/win-16-enroll-mok.png) to [21](pictures/win-21-after-password.png) | Enroll MOK, View key 0 with the same subject and fingerprint rows as in the first run ([17](pictures/win-17-view-key-0.png)), Continue, Yes, `universalblue`, "Perform MOK management": Reboot | Enter on Reboot |
| [22](pictures/win-22-after-reboot.png) | **TGOS's lock screen**, straight from the disk | Ctrl+Alt+F3, login, the checks |

The checks as root ([run2-checks.txt](run2-checks.txt), picture [23](pictures/win-23-checks.png)):

| Check | Before (disk.sh) | After the installation |
|---|---|---|
| NTFS "Windows" (`vda3`), sha256 of the whole partition | `1e59a2eb6c07ec05` | **`1e59a2eb6c07ec05`**, unchanged |
| NTFS "Recovery" (`vda4`) | `a8a3bc7ea0b93d1a` | **`a8a3bc7ea0b93d1a`**, unchanged |
| `EFI/Microsoft/Boot/bootmgfw.efi` (the test file) | `99bf2c631359f6ac` | **`99bf2c631359f6ac`**, unchanged |
| The partitions | starts 2048, 206848, 239616, 232935424 (EFI, MSR, NTFS, recovery), 100 GB unallocated | **the same four at the same start sectors** ([run2-after-review.txt](run2-after-review.txt)), then **`vda5` 2 GB ext4 `/boot` (start 17016832) and `vda6` 101 GB btrfs (21211136)** in the free space |
| `EFI/Boot/bootx64.efi`, the firmware's fallback loader | the test file | **shim** (`351e131d...`, the same as `EFI/fedora/shimx64.efi`), with `fbx64.efi`, `BOOTIA32.EFI` and `fbia32.efi` added |

`tgos status` MET_ON_VIRTUAL_TPM (exit 3, only TPM-1 and VIRT-1 warn), `tgos bootentries status` exit 0 with the key entry and
`/boot/efi/TGOS-KERNEL-KEY.cer: up to date`, booted 0.1.8 (`sha256:f02beaea...`), Secure Boot on, no failed unit. The firmware's
boot list starts with the new entry `Bazzite` (`\EFI\fedora\shimx64.efi` on the EFI partition).

**The fallback loader.** The installer put shim in `EFI/Boot/bootx64.efi`, where Windows keeps a copy of its boot manager. Windows'
own folder `EFI/Microsoft` was not changed, and a PC starts Windows from its firmware entry "Windows Boot Manager", which this VM does
not have (no real Windows). The same happened on the development PC with an older Linux, which the clean-up of E-062 undid
([record](../../../physical/first-install-2026-12-10.md)). Whether a real Windows then still starts was not run here; on the
development PC it did (E-062, E-063). This is KI-130 (in the documents of the publication).

**The clock chip.** The installer took the disk for one with Windows: the new system's `/etc/adjtime` says `LOCAL`, and TGOS's clock
section wrote local time into the chip: "the new system takes the clock chip for LOCAL, its time zone is America/Chicago", "it comes
from the network", "the chip says 2026-12-15 19:11:48 now, as the new system expects it" (`/root/tgos-ks-clock.log`, read after the
review: [run2-after-review.txt](run2-after-review.txt)). `timedatectl` then said "RTC in local TZ: yes". QEMU had started the chip on
UTC, not on Windows' local time, and `rtc-watch.py` was not run, so the case of the development PC (a chip on local time when the
installer starts, KI-03) was not repeated here.

## The review

An independent review of these records found 25 points: 23 confirmed, 2 refuted ([review.md](review.md)). The first was the
password in picture 25 (above). The others are changed here, or passed on where they concern the publication's own documents (the
guide's wording, `docs/status.md`).

## Not shown

- A real Windows next to TGOS in a VM, and its start afterwards (the disk holds test files only).
- The clock chip on Windows' local time when the installer starts (`-rtc base=localtime`, `rtc-watch.py`; KI-03).
- A real PC (PHYSICAL), a real TPM, and the remote attestation.
- `uupd` itself (its other modules: Flatpak, Homebrew, distrobox), and a first update when a newer version is waiting.
- The graphical desktop beyond its lock screen.
