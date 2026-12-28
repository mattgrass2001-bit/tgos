# TGOS 0.1.6 installed by hand from the delivered ISO (2026-12-10, VIRTUAL, DEVELOPMENT.md E-055)

The delivered installer ISO of 0.1.6 (SHA-256 `50fd4453b49b577116db5f3612c9ce3222694be1d8744c7699a020445cccd1af`, the file in `release/`, checked before the start) was installed and
used like a person would do it: only mouse and keyboard, sent to the virtual screen with `lab/vm-display.py`. This was automated input, no human tester ([what that means](../../../../docs/overview.md#method)).
VM `tgos-try`: 6 GB memory, 4 CPUs, OVMF with Secure Boot on and only Microsoft's keys, virtual TPM, emulated VT-d, no GPU, the ISO attached as a USB stick.
Local time 00:16 to 00:55 (CST). A virtual PC proves nothing about a real one.

**Two disks:** an empty 64 GB disk for TGOS, and a 32 GB disk "Windows-SSD" with the partitions that Windows 11 makes and our own test files in them (`lab/windows-disk.sh`, no Microsoft
software), which must stay as it is. English system, US keyboard, encrypted disk. The account, its password and the passphrase exist only in this VM.

**When:** GitHub signed 0.1.6 while this installation was running (00:34, [record](../../../M4/0.1.6/github-publish.txt)), but the packages were still private and the tag `stable` did not
exist. So this run shows the installer, the first start and what TGOS does with Bazzite's own tools. It does not show an update.

| Picture | Step | Result |
|---|---|---|
| [01](01-menu-of-the-stick.png), [02](02-media-check.png) | Start from the stick with Secure Boot on, "Test this media & install TGOS 45" | The stick is checked, then the installer starts ("Supported ISO: no" is normal) |
| [03](03-language.png) | Language page | English was already chosen |
| [04](04-overview-no-disks-selected.png) | Overview | **"No disks selected"**. Keyboard English (US). The VM had a network, so the installer had looked up the time zone |
| [05](05-two-disks-none-marked.png), [06](06-only-the-disk-for-tgos-marked.png) | Installation Destination: the 64 GB disk clicked, "Encrypt my data" | **Neither disk was selected before the click.** After it only the 64 GB disk has the mark |
| [07](07-passphrase.png) | Done, passphrase twice, "Save Passphrase" | Accepted. The disk was empty, so no "Reclaim space" window came (the 0.1.5 record shows that window) |
| [08](08-overview-ready.png) | User Creation (an administrator with a password), back to the overview | "Begin Installation" can be pressed |
| [09](09-finished.png) | "Begin Installation" | "Complete!" after about 14 minutes (00:21:28 to 00:35:37), while other lab jobs were using the same disk |
| | "Reboot System". The VM stopped at the blue screen, before TGOS had ever started: SHA-256 of the whole 32 GB disk | **Unchanged, bit by bit:** `c02a04bcd1a07331f58e1f072c0c0809bd911f8296631b1d7e5fbb8d92170719` before and after |
| [10](10-key-confirmed.png) | Blue screen: Enroll MOK, Continue, Yes, `universalblue`, then Reboot | Works as in the guide. **The stick was still plugged in at this restart** (the VM restarts in two seconds, and the lab's command that pulls the stick had a fault of its own), so the blue screen came from the stick's start program. It is the same program and the same question. The stick was pulled before "Reboot" |
| [11](11-boot-menu.png) | First start: boot menu | On screen for five seconds: the protected entry first, "UEFI Firmware Settings", the General (developer) entry |
| [12](12-passphrase.png) | Passphrase | The screen shows the layout "us", and the passphrase opens the disk |
| [13](13-desktop-and-its-messages.png) | Login | Right local time. Bazzite's welcome window and one of Bazzite's announcements come up, and Steam begins to download its client. No "Some System Updates Failed" message came in the 14 minutes between this login and the end of the session |
| [14](14-terminal-banner-names-bazzite.png) | A terminal | **Finding 1:** Bazzite's welcome text names `ghcr.io/ublue-os/bazzite:stable` as the image. That is not where this PC gets its updates. The tip under it advertises Bazzite's rollback helper (known since the fourth review) |
| [15](15-met-on-virtual-tpm.png) | `sudo tgos status` | **MET_ON_VIRTUAL_TPM**, every check passes, and VIRT-1 says that this is a virtual machine |
| [16](16-update-helper-source-and-password-window.png) | `rpm-ostree status`, `/etc/os-release`, `systemctl --failed`, `ujust tgos-updates` | The system follows `ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos:stable`. **Its digest `sha256:6f0df29a09950a0e...` is the one that GitHub signed.** No failed service. The helper names the source, and the desktop's normal password window comes up |
| [17](17-update-helper-nothing-to-load.png) | The password | "Image specification is unchanged." The helper then says "Restart the computer now." although nothing was loaded (known issue of 0.1.6, changed for 0.1.7) |
| [18](18-hold-before-the-packages-are-public.png) | `ujust tgos-updates hold`, the password | The registry answers "unauthorized" and the helper ends with an error. Nothing is changed. That is right while the packages are private, but **finding 2:** the helper passes the registry's long message on and says nothing in plain words |
| [19](19-portal-manage-tab.png), [20](20-portal-update-track-gives-the-tgos-way.png) | Bazzite Portal, "Manage Bazzite", "Move to the stable update track" (on Bazzite: a rebase to stock Bazzite) | **A terminal with TGOS's explanation and commands. Nothing is rebased** |
| [21](21-portal-troubleshoot-tab.png), [22](22-portal-rollback-gives-the-tgos-way.png), [23](23-no-restart-after-it.png) | Bazzite Portal, "Troubleshoot", "Rollback to the prior Bazzite deployment" (on Bazzite: a rollback and a restart) | **The same explanation. After Enter the PC does not restart** |
| [24](24-updater-app-without-a-rollback-card.png), [25](25-updater-app-menu-without-a-rebase-page.png) | Bazzite Portal, "Update your system", "Update Now": the Bazzite Updater | **One card only: no "Rollback Last Update". The menu has no Rebase page** |
| [26](26-updater-app-names-bazzite-and-the-base-date.png) | The updater's page "Other Utilities" | **Finding 3:** it calls the image "bazzite:stable" and gives "25 November, 2026" as the last update. Both come from Bazzite: its description file, and the date of the Bazzite base that the image's own date field still carries. `rpm-ostree status` shows the same date |
| | After the first start and a quarter of an hour of use: SHA-256 of the whole 32 GB disk again | **Still unchanged** |

**Not done in this run:** an update, a successful `hold`, the updater's "Start update", General mode, the rescue entry of the stick, another keyboard layout, the dashboard by hand. The
0.1.5 record has the rescue entry and the German layout; the update and `hold` wait for the publication (DEVELOPMENT.md section 5a).

**The three findings** change nothing about what is installed or what an update must carry. They are wrong or unclear words on the screen. The greeting and the message are fixed for 0.1.7; the date stays the Bazzite base's on purpose (DEVELOPMENT.md section 5a), and the name "bazzite:stable" belongs to the open item about Fedora's and Bazzite's names. The VM was
switched off at the end; its disk is kept for the steps that need the published packages.
