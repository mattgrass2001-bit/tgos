# Round 3: installing, the first starts and disks (E-822)

### IN-04 Windows on a built-in eMMC disk is 'repaired' by root at each start of TGOS, also while it is asleep

holds a release, rare, shown by a run, 0.1.10 has it

- **State:** repaired in pull request 364, seen in a VM ([E-870](../../DEVELOPMENT.md)); not in 0.1.10
- **When:** A PC with a built-in eMMC disk (mmcblk0) that holds an unencrypted Windows, and TGOS on the same or another disk. Windows was shut down the usual way, so Fast Startup left it asleep. The player starts TGOS and logs in.
- **What happens:** A PC has an unencrypted Windows on a built-in eMMC disk (mmcblk*), left asleep by Fast Startup. At the first login after each start (in 0.1.10 already before the login) root runs ntfsfix on it, which empties the journal and marks the volume as damaged, and then asks for a writable mount; nobody is asked.
- **Smallest repair:** Let the rule or block-device-event.sh go on only when the disk's type in sysfs (/sys/block/mmcblkN/device/type) is SD, through image/build/card-wait.py, which already pins and patches these files. That also keeps fsck away from TGOS's own /boot and EFI partition on an eMMC disk.
- **Test:** UNIT: the patched scripts with a made-up sysfs type MMC and SD; for MMC neither ntfsfix, fsck nor udisks may be called. VM: QEMU's emmc device with an NTFS partition, its checksum before and after two starts with a login.
- **Seen in:** Rule base usr/lib/udev/rules.d/99-steamos-automount.rules:4-8 asks only for KERNEL mmcblk* and ID_FS_USAGE filesystem. block-device-event.sh:41-48 asks only for the 30 seconds; steamos-automount.sh:106-133 runs `ntfsfix`; nothing reads the card's type. The 30 seconds hold at a start: udisks 2.10.1 udiskslinuxdrive.c, set_media_time_detected, gives a disk that is not removable the time since udev found it. Own run of the base's two scripts, patched by card-wait.py and card-folders.py, with stand-ins for udisks, lsblk, the login and the paths, and the base's real ntfsfix on an NTFS image with hiberfil.sys ('hibr') and a filled $LogFile: 'Windows is hibernated, refused to mount. FAILED. Attempting to correct errors... Setting required flags on partition... OK. Going to empty the journal ($LogFile)... OK ... Remount failed: Operation not permitted', then 'fstype s lowntfs-3g options ... rw' to udisks. SHA-256 before 30f82293..., after f27c5b5b...; about 2 MB (the whole journal) and the volume's dirty flag had changed. The VM record evidence/fixes/card-when-unlocked/vm/this-build.txt shows the same chain for a QEMU SD card that is in at the start: mounted after the login. No word about eMMC in docs, evidence or the earlier rounds; the guide does not mention Fast Startup. Not shown: a real eMMC disk, and files of Windows that were damaged afterward.

### IN-01 After TGOS's partitions are deleted in Windows, the PC stops at 'grub>', and the guide does not say how to remove TGOS

high, now and then, shown by a run, 0.1.10 has it

- **When:** TGOS is installed next to Windows, on the same disk or on a disk of its own, and is first in the firmware's boot order, as the guide asks. The person wants only Windows again, deletes TGOS's two large partitions in Windows' Disk Management (which does not offer to delete an EFI partition) and restarts.
- **What happens:** TGOS is first in the boot order, and its /boot and system partitions are deleted from Windows: shim and GRUB still start from the EFI partition, find no /boot and stop at 'grub>' without a time limit. Nothing of Windows is lost and it still starts from the firmware's one-time boot menu, but no page says so for this screen.
- **Smallest repair:** Add a section 'Remove TGOS and keep Windows' to the guide and the help page (Windows first in the boot order and started once, then delete the partitions, then EFI/fedora and the entry), and a row for a screen that shows only 'grub>'. High and not holds_release: a step outside TGOS makes the state, no data is lost, Windows starts from the boot menu, and text settles it. Rows 737 and 738 are not a cause: the installer had stopped before it changed boot files.
- **Test:** VM: a TGOS disk with a second entry for a stand-in of bootmgfw.efi. Follow the new section word for word and restart after each step; then delete the partitions first and follow the 'grub>' row.
- **Seen in:** Ran it again in a separate folder (QEMU/OVMF, Secure Boot off): the base's shim 16.1-7, GRUB 2.12-84 and grub-static-efi.cfg on an EFI partition, a bootuuid.cfg that names a missing partition, and a second firmware entry for EFI/Microsoft/Boot/bootmgfw.efi (a stand-in). Screen: 'BdsDxe: starting Boot0000 "file shimx64.efi"', 'no such device: 11111111-2222-4333-8444-555555555555', 'you need to load the kernel first', 'grub>'. It stood there until the 50 s limit and the second entry was not tried. Control with only the Windows entry: 'STAND-IN-FOR-WINDOWS-STARTED'. The case with empty firmware variables was not run again. No heading for leaving toward Windows in docs/install-and-recovery.md (7.1 is only Bazzite, line 787) or docs/when-something-goes-wrong.md. 'Nothing starts at all' (line 347) sends the person to a TGOS stick. No known record names the case. v0.1.10's guide has the same gap.

### IN-07 Giving TGOS the second disk can delete the EFI partition that Windows starts from, and nothing warns

high, now and then, read in the code, 0.1.10 has it

- **When:** Windows is on an SSD, but its EFI partition is on another, older disk. That happens when both were connected while Windows was installed, often when an SSD was added later. The person gives TGOS that older disk, as README and guide recommend, perhaps unplugs the Windows disk first, marks the older one and presses Reclaim space, Delete all.
- **What happens:** Windows is on one disk and its EFI partition on another, older one. The person gives TGOS the older disk as guide and README recommend and presses Delete all: Windows' files stay intact, but Windows no longer starts until its boot files are written again (bcdboot), and neither the pre-check, the guide nor the installer says so before or after.
- **Smallest repair:** Let check-windows-pc.py compare the disk of the EFI system partition with the disk of C: and say 'do not give disk N to TGOS'. Add one sentence to section 1 and to step 4 on how to see 'EFI System Partition' in Disk Management, and a recovery row with bcdboot.
- **Test:** UNIT: the new part of the pre-check with made-up disk lists (same disk, two disks, no EFI partition). VM: an EFI partition with EFI/Microsoft on disk 1 and NTFS on disk 2, install onto disk 1 with Delete all, note what is said. Real Windows for the bcdboot recipe.
- **Seen in:** docs/install-and-recovery.md:94-96 ('a disk of its own for TGOS is the simplest', unplugging the Windows disk is described as normal), :186-189 ('Disks without a mark are not touched') and :211-213 (Reclaim space, Delete all) do not mention that Windows' EFI partition can be on the other disk. README.md:103 says the same. tools/check-windows-pc.py collect() 358-432 reads firmware type, ACPI tables, registry, graphics cards and TPM, and no disk. image/installer/shared-efi.ks is a %pre-install section, so it runs after the partitions were changed, and looks only at EFI/fedora and the free space. No known record names the case: criterion 3.5 (E-417) had Windows complete on its own disk. Correction, run with a stand-in efibootmgr that still lists 'Boot0000* Windows Boot Manager': the base's boot-windows prints 'would set BootNext 0000' and 'would reboot'. So it says 'Cannot find Windows boot in EFI' only when the firmware has dropped the entry. Otherwise it restarts and Windows does not come. No installation was run.

### IN-12 Started the old BIOS way, the installer installs a TGOS that can never meet the requirements, and does not say so

high, now and then, shown by a run, 0.1.10 has it

- **State:** waits in part in pull request 374 (E-872, E-873): on a disk with an MBR a TGOS that was installed the old way still takes the place of Windows' start code (KI-509)
- **When:** The firmware has CSM on and starts the stick the old way (the stick is listed twice, or only once without 'UEFI'), often on a PC whose Windows is on an MBR disk. The person installs. Or a Bazzite that starts the BIOS way is changed with tools/switch-from-bazzite.py.
- **What happens:** The stick was started the old BIOS way (CSM on) and the person did not follow the guide's line about the UEFI entry. The installer finishes without a word, and afterward SB-1 and the switch script advise to turn Secure Boot on, which this installation cannot start with; on an MBR disk shared with Windows, GRUB takes the place of Windows' start code (read, not run).
- **Smallest repair:** Stop in a %pre of the installer when /sys/firmware/efi is missing, with the words 'start the stick by its UEFI entry, switch CSM off'. The switch script should stop there too, and SB-1 needs its own text for a start without EFI.
- **Test:** VM with SeaBIOS: start the ISO, and expect the stop before a disk is chosen. UNIT for SB-1's text and for the switch script without EFI variables.
- **Seen in:** Own runs. kernel_key.py without EFI variables: 'queued False off False', so the page before the restart says nothing (gui/spokes/kernel_key.py, refresh). switch-from-bazzite.py secure_boot_notes('EFI variables are not supported on this system') returns only 'Secure Boot is off ... enroll the kernel's key first, then turn Secure Boot on'; the file has no test of /sys/firmware/efi. `tgos status` on this machine, which has no /sys/firmware/efi: 'SB-1 ... efivar SecureBoot=None' with the advice 'Enable Secure Boot in firmware setup ... run ujust enroll-secure-boot-key first'. Read: interactive.ks writes 'legacy BIOS boot' into a log only; lab/iso-interactive-finish.sh keeps the BIOS boot menu; the base has /usr/lib/grub/i386-pc and bootupd's BIOS.json, and bootupd's program has 'System boot method:' and 'i386-pc'; boot-windows looks only at efibootmgr. Partly handled: the guide says 'UEFI only, CSM off' (docs/install-and-recovery.md:76) and 'take the entry with UEFI in its name' (163-164), and the Windows pre-check prints [FIX ] 'This PC starts in legacy BIOS (CSM) mode' (tools/check-windows-pc.py:103). No installation in BIOS mode was run.

### IN-02 The dashboard's advice to update Secure Boot's lists, the BIOS or keys does not say that a disk opened by the security chip will ask for its passphrase again

high, rare, shown by a run, 0.1.10 has it

- **When:** Encrypted disk, PIN set with `ujust setup-luks-tpm-unlock`, passphrase not used for months. The dashboard warns that Secure Boot's list of blocked programs, a 2023 certificate or the BIOS is old, or names an extra key. The person follows its step (`fwupdmgr update`, 'Install the newest BIOS', `mokutil --delete`) and restarts.
- **What happens:** On a PC whose encrypted disk opens with the chip or a PIN, the dashboard and `tgos status` tell the person to run `fwupdmgr update`, install a BIOS or delete a key, and warn about Windows' BitLocker key only. The next start then refuses the PIN and wants the passphrase; whoever no longer has it loses the files, although the setup and the guide had said to keep it.
- **Smallest repair:** Add one sentence next to BITLOCKER in simple.py and BITLOCKER_NOTE in checks.py, sbcerts.py and tpminfo.py: 'If this PC's disk is encrypted, have its passphrase ready: the start may ask for it instead of the PIN.' Name fwupd, a BIOS update and a removed key in when-something-goes-wrong.md:266-268 too.
- **Test:** UNIT: every advice that contains fwupdmgr, BIOS or `mokutil --delete` must also name the passphrase. VM: the case an-encrypted-disk-and-the-security-chip with a dbx entry added between two starts.
- **Seen in:** Ran simple.py of dev on a copy: NOTES DBX-OLD, UEFI-CA-2023, KEK-2023 and advice(REMEDIATION['mok']) printed the steps (`fwupdmgr update`, a newer BIOS, `mokutil --delete`) with 'passphrase: False'; 21 sentences with BIOS, fwupdmgr or mokutil lack the word; src/tgos/status/sbcerts.py has it nowhere. Key bound to PCR 7+14: image/files/usr/libexec/luks-enable-tpm2-autounlock:31. evidence/fixes/lab-checks/vm/an-encrypted-disk-and-the-security-chip.txt: '+++ ok: with Secure Boot off the PIN is not enough: the start asks for the passphrase after it' (a dbx update itself was not run). fwupdmgr does not fill the gap: fwupd 2.1.10 fu-engine.c:604-613 drops its 'have the volume recovery key' prompt unless it finds BitLocker, snapd or systemd-pcrlock (read). NOT true that TGOS never mentions it: luks-enable-tpm2-autounlock:151-152 says at the setup to keep the passphrase because of changes of Secure Boot's keys or lists or the mainboard; docs/install-and-recovery.md:209 says the same, :781 names a firmware update; docs/when-something-goes-wrong.md:207 names it before a BIOS update.

### IN-03 In the installer's text mode 'Use All Space' is preselected, and pressing Continue erases Windows on the same disk

high, rare, shown by a run, 0.1.10 has it

- **State:** waits in pull request 374 (E-872)
- **When:** The graphical installer does not start (for example an unusual graphics card) and Anaconda falls back to text mode; no network is connected (KI-24 stops it otherwise). The PC has one disk with Windows and empty space prepared for TGOS. The person accepts the preselected answers.
- **What happens:** The graphical installer does not start, no network is connected, and the PC's one disk has Windows and empty space: the page 'Partitioning Options' has 'Use All Space' marked, with 'Use Free Space' one line below, and Continue plans the removal of every partition. No later page names the disk or what is deleted; the guide does not mention text mode, but it does say to back up first.
- **Smallest repair:** Put `clearpart --none` into image/installer/interactive.ks: with that start value the same page came up with '[x] Use Free Space' (ran). lab/iso-interactive-finish.sh:31 refuses every clearpart line, so it has to allow exactly this one; add two sentences about text mode to the guide.
- **Test:** VM: the interactive ISO with inst.text and no network on a disk with Windows' four partitions and 70 GB free; press only the preselected answers and compare the partition table and the NTFS partition afterward. UNIT: the line is in the kickstart and the finishing script accepts only `--none`.
- **Seen in:** Ran PartTypeSpoke from Anaconda 45.30's own source (pyanaconda/ui/tui/spokes/storage.py:485-493, 535-543; D-Bus stubbed) with the module's start value DEFAULT. Screen: '2) [x] Use All Space / 3) [ ] Use Free Space'; after pressing only c: 'InitializationMode = ALL', and Anaconda's can_remove() says True for all four partitions of a Windows-like GPT, but False with 'Use Free Space' (the graphical page always sets NONE, ui/gui/spokes/storage.py:253-256). image/installer/interactive.ks has no clearpart line, so DEFAULT holds. TGOS's text page (tui/spokes/kernel_key.py refresh, prompt) names no disk. Text mode without a network is reachable: evidence/fixes/real-pc/installer/text-mode.txt (VIRTUAL). No whole installation was played with these answers.

### IN-05 TGOS mounts the partitions of a hibernated second Linux read-write at each start

high, rare, shown by a run, 0.1.10 has it

- **State:** waits in pull request 374 (E-871)
- **When:** A second Linux on a built-in disk (its own, or the same as TGOS's) was hibernated, not shut down. Its ext4 or btrfs partitions have a label or a partition name, as many installers give them. The person starts TGOS once and then wakes the other Linux.
- **What happens:** A second Linux on a built-in disk is hibernated, and its ext4 or btrfs partition (number 1 to 9) has a label or a partition name: TGOS mounts it read-write at the start without looking for the hibernation image. On ext4 the kernel then replays the journal and deletes files that the sleeping system still holds open; damage after waking is what the kernel's documentation warns of, but it was not seen in four small tries.
- **Smallest repair:** In the build, change the base's script so that it leaves out every partition on a disk that also has a 'swsuspend' partition, and stop the build when the script has changed. Add one sentence to section 1 of the guide: shut the other Linux down, do not hibernate it.
- **Test:** UNIT: the script with DRY_RUN=1 and a stand-in lsblk with 'root' (ext4), a 'swsuspend' partition and 'home' (btrfs) on one disk: no mount line may come, and a normal games disk must still get one. VM: a small second Linux with swap, hibernate it, start TGOS, wake it, then e2fsck or btrfs check.
- **Seen in:** Ran the base's base usr/libexec/ublue-os-media-automount.py with DRY_RUN=1 and a stand-in lsblk: "Skipping /dev/sda2: unsupported filesystem type 'swsuspend'", then "DRY_RUN ['systemd-mount', ... '--options=defaults,noatime,errors=remount-ro,nofail,rw,users,exec,x-gvfs-show', '/dev/sda1']" and the same with rw for the btrfs /dev/sda3. TGOS ships the script unchanged and it runs at each start (evidence/fixes/real-systemd/vm-ki186/run-3/C3-first-start-journal.txt:1929). Then tried on loop devices: an ext4 that a first mount still held was mounted a second time with these options. The kernel wrote to it: 'EXT4-fs (loop1): 1 orphan inode deleted', 'recovery complete', and the checksum of the image changed. After the first mount went on and was closed, e2fsck found no error in 4 of 4 small tries, and the files written through the second mount were gone. A cleanly synced btrfs was mounted and unmounted with the script's options: '0 blocks of 16 KiB differ'. A real hibernation was not run. The kernel's Documentation/power/swsusp.rst says 'If you touch anything on disk between suspend and resume... kiss your data goodbye'. The guide, the help page, known-issues and the round lists do not name another Linux that is hibernated.

### IN-06 A TGOS installed from its ISO has no web browser, so the dashboard's help and news links open no page

medium, common, shown by a run, 0.1.10 has it

- **State:** repaired for 0.9 ([D-531](../../docs/decisions.md#d-531)); Firefox came by itself in a VM ([record](../everyday-programs/README.md))
- **When:** Install from TGOS's ISO, log in, and press 'Help page: when something goes wrong' or 'What's new in this version' in the dashboard, or any other web link.
- **What happens:** After an installation from TGOS's ISO no program is registered for web links, so 'Help page' and 'What's new in this version' open no page until the person installs a browser from the shop (Bazaar). PCs that came over from Bazzite's own installer are not affected, because that one brings Firefox.
- **Smallest repair:** When no program opens https links, let the dashboard say so beside the link and offer to install Firefox from Flathub, with the size of the download. Add one sentence to the guide after the first login; a local copy of the help page would also settle UP-29.
- **Test:** VM: install from the ISO, log in, run `xdg-mime query default x-scheme-handler/https`, click the help link and take a picture. UNIT: the page Updates with no handler for https shows the hint.
- **Seen in:** Ran the base's own programs (the base, mounted read-only): `xdg-mime query default x-scheme-handler/https` prints nothing. GTK 4.24 says 'default for https: None all: []'. A Gtk.LinkButton like the one at src/tgos/dashboard/app.py:968 opened no window of the app itself after a click, and the link was marked as visited. The desktop portal was started and had a call to its backend open, so KDE may show a dialog to choose a program; that was not seen. usr/share/applications/mimeapps.list:53 names org.mozilla.firefox.desktop, which is not in the base. The ISO's contents are the TGOS container, one inline file and 970 installer packages (evidence/M4/0.1.10/iso/bib-manifest-summary-iso-interactive.txt), with no Flatpak. bazzite-flatpak-manager only sets overrides. evidence/handoff/setup-test.txt says 'web browser before: [] | flatpak apps: []'. DEVELOPMENT.md:627 and evidence/handoff/review.md RP-1 already say that a fresh TGOS has no browser, but no known issue does, and only tools/set-up-this-pc.sh was changed. README, guide and help page do not say it. v0.1.10 has the same links (app.py:647 and 672) and the same base.

### IN-24 After Windows' Fast Startup or hibernation its drives are read-only in TGOS, and no text of TGOS says why

medium, common, shown by a run, 0.1.10 has it

- **When:** Windows 10 or 11 with Fast Startup on, its default, or hibernated, stays on the PC. The person shuts Windows down, starts TGOS, opens the NTFS drive with games or files, adds it to Steam or runs `ujust check-game-drives`.
- **What happens:** The base's NTFS driver finds the mark that Windows left and opens the drive read-only; its explanation goes only to the driver's own output. `ujust check-game-drives` says that the drive is unsupported and mounted read-only, without the cause or the step in Windows.
- **Smallest repair:** In tgos-game-drives, for a read-only NTFS or fuseblk drive, say first that Windows did not let go of it: start Windows, turn off Fast Startup, shut down fully, and do not force the drive. Put the same two sentences into section 1 of the guide under 'If another system stays on the PC'.
- **Test:** UNIT: a mount table line 'ro ... fuseblk' must give the new sentence, and a read-only ext4 drive must not. VM: an NTFS disk with a hiberfil.sys that begins with 'hibr', opened from the desktop through udisks.
- **Seen in:** Ran the base's own ntfs-3g on a small NTFS image with a hiberfil.sys that begins with 'hibr': 'Windows is hibernated, refused to mount. Falling back to read-only mount because the NTFS partition is in an unsafe state ... trying read-only', rc=0, mounted ro, and touch says 'Read-only file system'. Ran a copy of tgos-game-drives with a 'ro ... fuseblk' line: 'PROBLEM: This drive is handled by a FUSE driver ...' and 'PROBLEM: The drive is mounted read-only: Steam cannot install or update games here.' Neither README.md, docs/install-and-recovery.md nor docs/when-something-goes-wrong.md contains 'Fast Startup'; only docs/linux-annoyances.md:77 and 624 do. The base's notice when an NTFS drive is mounted (usr/libexec/ntfs-exfat-monitor-script) says that games from Windows drives cause problems and nothing about read-only. v0.1.10 has the same read-only text. Not run: a real Windows disk opened from the desktop.

### IN-27 The guide does not say where to get the folder for the Windows check, and the project's ZIP has file names too long for Windows' Explorer

medium, common, shown by a run, 0.1.10 has it

- **When:** A newcomer follows 'If Windows is on the PC, check the PC first': 'Copy the project folder to the PC'. They press Code, Download ZIP on GitHub and unpack it with Windows' Explorer in the Downloads folder.
- **What happens:** A newcomer who follows 'check the PC first' has to find GitHub's ZIP of about 280 MB alone, and unpacking it in the Downloads folder meets four to nine paths over Windows' limit before it reaches src and tools. The check is optional, but it is the only one that finds a switched-off TPM, Secure Boot or IOMMU before the installation.
- **Smallest repair:** Shorten the nine names in evidence/fixes/prover2-reruns and let a unit test refuse repository paths over about 180 characters. Name the source in the guide's step 2, best a small ZIP with src, tools and data on the release page.
- **Test:** UNIT: a limit on path lengths over `git ls-files`. By hand once: unpack the ZIP with the Explorer on Windows 11 and run the check.
- **Seen in:** `git archive --format=zip --prefix=tgos-main/`: 279,387,460 bytes, 11,971 files, 407 MB unpacked. Below C:\Users\<name>\Downloads\tgos-main\ 4 paths (short name) to 9 paths (long name with OneDrive) are over 259 characters, all in evidence/fixes/prover2-reruns; evidence comes before src and tools in the archive. src, tools and data alone are 6.4 MB, and tools/check-windows-pc.py started from only these three. The guide already says that these three folders are enough (docs/install-and-recovery.md:56), but not where to get them. Unpacking on Windows was not tried, so whether the Explorer offers 'Skip' there is open.

### IN-29 A second built-in drive for games without a name, or with NTFS or XFS, is not there after a start

medium, common, shown by a run, 0.1.10 has it

- **State:** waits in part in pull request 374 (E-871): a drive without a name is told, but such a drive, and one with NTFS or XFS, is still not mounted at the start (KI-507)
- **When:** The player adds a built-in drive for games and formats it without giving a name, or without a partition table, or as XFS or NTFS, or encrypts it. They open it once in the file manager and add it to Steam. At the next start Steam opens before anybody opened the drive.
- **What happens:** A built-in drive has no label or partition name, no partition table, or a format other than ext4 and btrfs: TGOS does not mount it at the start, and Steam's library on it is missing until somebody opens the drive and starts Steam again. No game is lost, and `ujust check-game-drives` says that the drive has to be mounted, but nowhere that a name is enough, or that the drive's place then changes to /run/media/system/NAME.
- **Smallest repair:** Let check-game-drives name the simple way: give the drive a name in KDE Partition Manager, restart, then add the library in Steam from /run/media/system/NAME. Put the same steps into the guide as 'A second drive for games' (btrfs or ext4, with a name).
- **Test:** UNIT: check-game-drives with a stand-in lsblk that has an unmounted built-in partition without a name, and one with a name whose library path is under /run/media/PLAYER. VM with a SATA or NVMe disk (the script skips vda): format it without a name, then with one, two starts each.
- **Seen in:** Ran the base's ublue-os-media-automount.py with DRY_RUN=1 and a stand-in lsblk: 'Skipping /dev/sdb1: no label or partlabel', "Skipping /dev/sdc1: unsupported filesystem type 'xfs'", the same for 'ntfs' and 'crypto_LUKS'; a disk without a partition table is not named at all. Ran tgos-game-drives with a library in /run/media/player/1234-abcd: 'PROBLEM: The folder is not there. If it is on another drive, mount that drive (open it in the file manager, or give it a place in /etc/fstab with the option nofail ...)'. So the check names the right cause and one lasting way, but not the simple one. More than claimed: a name alone does not settle it. systemd-mount of the base uses /run/media/system (string in the program; 80-bazzite.just:583 says the same), so a library that was added under /run/media/PLAYER/NAME is not found at the next start either (read, not run).

### IN-08 The guide does not say how to install TGOS again beside Windows on the same disk

medium, now and then, read in the code, 0.1.10 has it

- **When:** TGOS shares one disk with Windows and no longer starts. The person follows 'Nothing boots: Boot the installer USB and reinstall'. There is no free space, so the installer opens the window about missing space.
- **What happens:** TGOS and Windows share a disk without free space, and the person follows 'Boot the installer USB and reinstall'. Section 2 only says to press Cancel in the window about missing space (beside Windows) or Delete all (disk may be erased); it never says to delete only TGOS's own two partitions.
- **Smallest repair:** Add one paragraph to step 4 and link it from 'Nothing boots' and 'Nothing starts at all': delete only TGOS's two partitions (about 2 GB ext4, and the large btrfs or encrypted one), in Windows' Disk Management or with Delete on each line of the Reclaim window, then install into the free space.
- **Test:** VM: the disk of lab/beside-windows-test.sh with TGOS on it, then the interactive ISO again by hand after the new text; the checksums of Windows' partitions must be unchanged and TGOS must start.
- **Seen in:** docs/install-and-recovery.md:192-194, 211-213, 741 and docs/when-something-goes-wrong.md:356-358 have no step for this case; v0.1.10 has the same text. Ran the %pre-install part of image/installer/shared-efi.ks with stub programs: with the old /boot still there it prints 'another Linux on this PC (/dev/nvme0n1p5) starts from the same boot partition' and exits 1; with the old partitions deleted it exits 0. Overdrawn: 'the only button that leads on is Delete all' is wrong. The Reclaim window has Preserve, Delete and Shrink for each partition (picture evidence/M5/0.1.5/by-hand/12-delete-all-lists-only-this-disk.png), the guide says in the same step '"Delete all" would delete Windows', and line 741 and the help page warn too. Rows 736-738 already say, for an installation that stopped, to delete TGOS's two partitions (2 GB and the rest) first; row 736 does it in Windows' Disk Management.

### IN-09 The firmware's RAID (Intel RST) mode hides the NVMe disk from the installer, and neither the pre-check nor the guide says so

medium, now and then, read in the code, 0.1.10 has it

- **When:** An Intel PC, often from Dell, HP or Lenovo, whose firmware runs the storage in 'RAID', 'Intel RST' or 'RST with Optane' mode. The PC also has a hard disk with the person's files, or an external drive is plugged in. The person opens Installation Destination.
- **What happens:** On such a PC the installer shows no disk, or marks the only other visible one (a data disk or a USB drive). Nothing is erased by itself: a used disk needs 'Reclaim space', 'Delete all' and 'Begin Installation', the page shows its name and size, and the guide says to compare them and to unplug other disks; so the usual end is a person who sees no disk and finds no help.
- **Smallest repair:** Add a row 'the installer shows no disk, or a disk is missing' with the safe order for changing to AHCI when Windows stays, and add 'stop if your disk is not in the list' to the sentence about one disk. Later, a %pre section that reads /sys/bus/pci/drivers/ahci/*/remapped_nvme.
- **Test:** UNIT: the new section with a made-up sysfs file remapped_nvme=1. Real hardware: a PC with Intel RST and a second disk, stopping before 'Begin Installation'.
- **Seen in:** The kernel hides such disks: the base's vmlinuz (CONFIG_SATA_AHCI=y) holds 'Found %u remapped NVMe devices.', 'Switch your BIOS from RAID to AHCI mode to use them.' and 'remapped_nvme' (unpacked and searched). Anaconda 45.30 has no word about it (grep 'remapped' in its source: nothing), and selection.py marks the disk when len(available_disks) == 1. Ran tools/check-windows-pc.py with its tests' honest facts: 'No setting has to be changed for TGOS', exit 0; collect() reads no storage controller. docs/install-and-recovery.md:188 'If the PC has one disk, it is marked already'; no row for a missing disk in either guide. evidence/fixes/hands-on/interactive-iso-review.md:49 names only the marking and accepts it. The effect itself needs hardware and was not seen.

### IN-11 The installer accepts far too little free space and fails only after it has changed the disk

medium, now and then, shown by a run, 0.1.10 has it

- **State:** waits in pull request 374 (E-872)
- **When:** A nearly full Windows disk, a 32 GB eMMC, a shrink of C: that gave less than planned, a gap that the PC's maker left, or a person who frees one small partition with 'Reclaim space'. The installer's window says that about 600 MiB are enough.
- **What happens:** With for example 5 GB of free space the disk page asks nothing, the installer makes its partitions, and the copy then stops for lack of room; the new partitions stay and nothing is installed. The guide says so in one line, Windows' own partitions are not touched, and a later update that does not fit is told to the player ('The last update didn't work, because the disk is full').
- **Smallest repair:** Add to 90-tgos.conf a section [Storage Constraints] with req_partition_sizes for / (for example 40 GiB): the disk page then shows an error and nothing is written. Keep the guide's line.
- **Test:** UNIT: the setting is in the file. VM: the interactive ISO on disks with gaps of 5, 20 and 70 GB: the first two must be refused on the disk page before any write.
- **Seen in:** Ran the test of pyanaconda/ui/gui/spokes/storage.py:694-698 with blivet 3.14.2 on a 100 GiB Windows-like disk with a gap: 'free=5.1 GiB ... disk_free >= required_space: True -> RESPONSE_OK, no window'. The need is fixed at 500 MB (modules/payloads/source/rpm_ostree/rpm_ostree.py required_space). The unpacked base alone is 11 GB (du the base). image/installer/product/etc/anaconda/conf.d/90-tgos.conf has only password rules. Anaconda 45.30 reads 'req_partition_sizes = / 40 GiB' as {'/': Size (40 GiB)} (ran), and checker/utils.py:138 makes it an error. Partly on record: interactive-iso-review.md P-9 and guide lines 80, 192, 214-215. The failing copy itself was not run.

### IN-13 Installing TGOS on its own disk removes the firmware's start entry of a Bazzite or TGOS on another disk

medium, now and then, shown by a run, 0.1.10 has it

- **When:** A PC with Bazzite, or an earlier TGOS, on disk A (firmware entry 'Bazzite'). The person follows the guide, gives TGOS a disk B of its own and marks only that one. The other way around too: Bazzite is installed or reinstalled on another disk later, and TGOS loses its entry.
- **What happens:** The PC has Bazzite or another TGOS on disk A and TGOS is installed on disk B: the installer deletes the entry 'Bazzite' of disk A and makes one with the same name for disk B, without a word. The files and boot files on disk A stay as they are; firmware that lists the disk itself can still start it, and shim's fallback program then writes an entry 'Fedora' for it (that step was seen in a VM here).
- **Smallest repair:** Say it in section 1 of the guide, 'Another Linux', with the way back: choose the other disk in the firmware's one-time boot menu once. Later, let the installer note entries with this name that point to another partition and write them again after the installation.
- **Test:** VM: stock Bazzite on the first disk, TGOS from the ISO onto the second, `efibootmgr -v` before and after, then start the first disk through the firmware's menu; the same the other way around. UNIT: the section that saves and restores entries, with a stand-in efibootmgr.
- **Seen in:** Ran the base's bootupd 0.3.2 in an overlay of the base with stand-ins for efibootmgr and lsblk. The sandbox kernel has no FAT, so in the copy of the program only the file system's name, mount options and magic number were exchanged for ext4. `bootupctl backend install -vv --auto --write-uuid --update-firmware --device /dev/sdb /` printed: "Get product name: 'Bazzite'", 'Deleting matched target BootEntry { id: "0001", name: "Bazzite" }', 'Executing: "efibootmgr" "-b" "0001" "-B"', then '--create --disk /dev/sdb ... --label Bazzite'. Entry 0001 pointed to a partition of another disk. Source: bootupd v0.3.2 src/efi.rs:829-849 compares only the name. Anaconda 45.30 pyanaconda/modules/payloads/payload/rpm_ostree/installation.py:615-631 passes --update-firmware. base etc/system-release says 'Bazzite release 45 (Kinoite)', and TGOS's build does not change it. Known records cover one disk only (evidence/edge-cases-1.0/vm/installed-again-over-itself.txt, criterion 11.10).

### IN-14 The passphrase is forgotten while the PIN still opens the disk, and no text says that a new passphrase can still be made

medium, now and then, shown by a run, 0.1.10 has it

- **When:** The person sets a PIN in the first week and types only that for a year. They notice that they no longer know the passphrase, while the PIN still works.
- **What happens:** The person can still start the PC with the PIN but no longer knows the passphrase, and TGOS's program and help page offer only ways that need the passphrase. After the next change of Secure Boot's keys, a cleared TPM or a new mainboard the disk can no longer be opened, although systemd-cryptenroll could have made a new passphrase with the PIN.
- **Smallest repair:** Add a row to the help page, 'we have the PIN but not the passphrase', with the command `systemd-cryptenroll --unlock-tpm2-device=auto --password DISK`, or a menu point in the program that does it for each disk. Offer a recovery key when the PIN is set.
- **Test:** UNIT: the LUKS2 file and the software TPM as run here. VM: the case an-encrypted-disk-and-the-security-chip, with a new passphrase made by PIN and then a start with Secure Boot changed.
- **Seen in:** Ran the base's systemd-cryptenroll 262.2 on a LUKS2 file with a software TPM and a key with a PIN on PCRs 7+14. With the chip and the PIN only, `--unlock-tpm2-device=... --recovery-key` ended with 'New recovery key enrolled as key slot 2' (exit 0). `--unlock-tpm2-device=... --password` ended with 'New password enrolled as key slot 3', and cryptsetup opened the file with that new passphrase. A wrong PIN was refused. image/files/usr/libexec/luks-enable-tpm2-autounlock, main(), always starts systemd-cryptenroll without an unlock option, so it asks for the passphrase. docs/when-something-goes-wrong.md covers 'You forgot the PIN' and 'neither the PIN nor the passphrase', not this case. The program and the guide do say to keep the passphrase, and while the PC still starts the files can be copied. v0.1.10 uses Bazzite's recipe, and its help page has nothing about it.

### IN-16 The guide's way to keep /home assumes a partition of its own, which the installer's normal layout does not have

medium, now and then, read in the code, 0.1.10 has it

- **When:** TGOS was installed with the installer's normal choice. It no longer boots, or the person wants to install again over it and keep /home. They read the row 'Nothing boots' and the paragraph 'Custom partitioning'.
- **What happens:** With the normal choice /home is a btrfs subvolume on the same partition as the system. The guide says that Custom can keep /home 'if it is a partition of its own' and never says that a normal installation has none, so the reader either gives up or tries by hand something that was never tried.
- **Smallest repair:** Say in both places that the normal installation has /home on the system's own partition, so the files must be copied off first with the rescue console. Describe the subvolume way (keep the volume and home, delete only root, format /boot) only after it was tried.
- **Test:** VM: normal layout, a file in /home, then a second installation that keeps the subvolume home, first with an answer file (btrfs --useexisting, --noformat), then once by hand on the installer's pages.
- **Seen in:** docs/install-and-recovery.md:293-298 and 741 (same condition in v0.1.10). The layout is seen in evidence/M5/0.1.5/by-hand/20-clock-and-disks.png: vda1 vfat, vda2 2G ext4 /boot, vda3 with one btrfs that carries /var/home, /var, /sysroot and /etc; docs/decisions.md:8340 says 'the installer makes a btrfs subvolume for it'. E-416 used a separate ext4 partition and an answer file (lab/install-cases.py, KEEP). Partly on record: KI-35 lists custom partitioning that keeps /home as untried, and the paragraph is marked [UNTESTED], but neither says that it does not fit the normal layout. Softened by the text itself: both places say to back up first, and the row above gives the rescue console for saving the files. That a wrong tick formats the shared btrfs partition was not tried.

### IN-23 A good stick that Windows has touched can fail the recommended media test, and the guide has no word about it

medium, now and then, read in the code, 0.1.10 has it

- **When:** The person writes the stick on Windows with Fedora Media Writer, Rufus or Etcher, or puts it into Windows once more, and then picks 'Test this media & install TGOS 45', as the guide advises.
- **What happens:** Windows changes a few bytes of the partition table on a stick that is larger than the ISO, for example when it is plugged in again or was written with an older writer. 'Test this media' then says that the check failed and stops for 12 hours although the installer is fine, and the guide does not say what to do.
- **Smallest repair:** Add a row 'The test of the stick failed': if the SHA-256 of the ISO was right, write it again with Fedora Media Writer 5.3.0 or newer, pull the stick out and do not put it into Windows again; if it still fails at about 5 %, start 'Install TGOS 45' without the test.
- **Test:** VM: change the backup-LBA fields of the primary GPT header in a copy of the ISO on a larger disk, start 'Test this media', take a picture. Real hardware: a stick written on Windows 11 with the current Fedora Media Writer, tested once directly and once after it was plugged into Windows again.
- **Seen in:** The project's own record shows the mechanism: evidence/physical/usb-stick-0.1.7.txt says 'media check of the untouched ISO: It is OK to use this media.; with the third partition: It is not recommended to use this media. (implantisomd5's checksum covers the partition tables)'. evidence/fixes/hands-on/interactive-iso-review.md:62: a flipped byte in MBR, GPT or EFI partition is noticed. Red Hat bug 2420697 (open): Windows rewrites three GPT fields (0x210, 0x220, 0x230) when the stick is larger than the ISO, and the test fails at 4.8%. Bug 2448757 (closed 2026-04-07): Fedora Media Writer on Windows is repaired in 5.3.0. Anaconda 45.30 dracut/anaconda-diskroot:27-31: 'Media check failed! ... System will halt in 12 hours'. docs/install-and-recovery.md:155-170 recommends writer and test; section 7 has no row for a failed test. KI-35 only lists the writer as untried. Overdrawn: with today's Fedora Media Writer the direct path is repaired. Left are sticks put into Windows again, older versions, and probably Rufus and Etcher (one commenter names them). Not run here.

### IN-25 On a large disk updates stop below 3 percent free, and the message says only 'the disk is full'

medium, now and then, shown by a run, 0.1.10 has it

- **When:** A system disk of 2 TB or more with less than 3 percent free (60 GB of 2 TB, 120 GB of 4 TB). The daily update runs.
- **What happens:** With less than 3 percent free (60 GB of 2 TB, 120 GB of 4 TB) ostree refuses to write the update, although the file manager shows tens of GB free. The version being built calls the disk full and names neither the free space nor the amount that is needed, so deleting one small game may not help.
- **Smallest repair:** Name the numbers in the text for 'full': how much is free and how much TGOS needs on this disk (disk_short() in tgos-keep-version computes both). Or set core.min-free-space-size to a few GB, and change RESERVE in tgos-keep-version with it.
- **Test:** UNIT: judged() with ostree's line and a stand-in statvfs of 2 TB with 42 GB free: the text must name both numbers. VM: a pull with the image's ostree into a btrfs with 2 percent free.
- **Seen in:** Ran the base's own ostree 2026.4 on an 800 MB file system with 17 MB (2 percent) free and its default config: 'error: Writing content object: min-free-space-percent '3%' would be exceeded, at least 1.0 MB requested'; with min-free-space-size=5MB the same commit went through. judged() with such a line gives 'full': "The last update didn't work, because the disk is full.", 'Delete something big, a game for example' (tgos-failed-updates:235, 245). No file of the image sets min-free-space; tgos-keep-version:42 counts with 3 percent. 0.1.10 stops in the same way, but has no message about it (no TROUBLE table in its program); the misleading words are only on dev. The Bluefin issue that is named was not found by a search and is not confirmed.

### IN-26 Nobody warns before a filling disk stops the updates; KDE's own warning comes at 200 MB

medium, now and then, shown by a run, 0.1.10 has it

- **When:** The system disk fills slowly with games, shader files, containers and recordings.
- **What happens:** Below 3 percent free (60 GB on a 2 TB disk) ostree refuses every update, and the version after 0.1.10 tells the player only after two weeks, 0.1.10 not at all. KDE's general warning comes below 200 MiB, which a download fills in seconds.
- **Smallest repair:** Say it at the next login when an update failed for lack of room, instead of after two weeks, with the free space and the space it needs. Also ship /etc/xdg/freespacenotifierrc with a larger minimumSpace; to come before the updates stop on big disks it must be over 3 percent of them, so 20000 MiB is too little for 1 TB and more.
- **Test:** VM: fill the disk to 5 percent, 2.5 percent, 1 GB and 150 MB, run the daily update at each step and write down which notice comes. UNIT: a failed update with the reason 'full' gives a notice at the next login.
- **Seen in:** Base: freespacenotifier.kcfg minimumSpace 200, minimumSpacePercentage 5, no freespacenotifierrc in /etc/xdg or image/files; KDE plasma-workspace v6.8.4 freespacenotifier.cpp: `limit = qMin(fixedLimit, percLimit)`, so 200 MiB (read). Ran the base's ostree on a small file system: 'error: Writing content object: min-free-space-percent '3%' would be exceeded', so updates stop at 3 percent. Overdrawn: TGOS does say it by itself, late. tgos-failed-updates:745-753 with STALE = 14 (line 224) shows a notice after two weeks without a working update, and line 235 gives the reason 'the disk is full'; docs/when-something-goes-wrong.md:324 has the step. That notice is not in v0.1.10 (no STALE there).

### IN-28 The warning about a SATA disk does not say when its damaged spots grow; only the number in the text changes

medium, now and then, shown by a run, 0.1.10 has it

- **When:** A SATA disk that replaced one sector years ago and has been stable since. Or a disk whose count grows from 8 to 40,000 within weeks.
- **What happens:** A SATA disk with one old replaced spot gives the same title, urgency and advice at every login of Protected Gaming Mode as a disk whose count went from 8 to 40,000. Only the number in the text differs, so a player who has learned to close the notice can miss the growth until the disk's own check fails or files can't be read.
- **Smallest repair:** Keep the last counts for each person, as errors() in the same program does, and add one sentence with stronger words when a count has grown since the last login.
- **Test:** UNIT: notify() over ten made-up starts with a stable count and with a growing one.
- **Seen in:** Own run of judge() and messages() from image/files/usr/libexec/tgos/tgos-disk-health: 1 replaced spot gives ('normal', 'The disk M (sda) shows warning signs', 'It has replaced 1 damaged spot. Keep a copy of your files on another disk.'); 40000 and 900 give the same title, urgency and advice with 'It has replaced 40000 damaged spots. It still has to replace 900 damaged spots.' So the number is told; that it has grown is not. notify() keeps no note (371-385). Partly handled: that this notice comes again at each login is accepted in KI-431 (i); a disk whose own check fails is told as 'critical'; and from 0.9 on a read error that btrfs counts gives a second notice in stronger words (D-395). v0.1.10 has the same judge and messages.

### IN-32 No TGOS text says how to get back in after a forgotten or mistyped login password

medium, now and then, read in the code, 0.1.10 has it

- **When:** The person mistyped the password in the installer twice in the same way, chose another keyboard layout there than the one at the login, or forgets it after some days. There is one account, and root is locked, as the guide advises.
- **What happens:** The PC is healthy, but its only account is not accepted and root is locked, as the guide advises. The help page has a section for the disk's PIN only, so the nearest advice is to install again, which erases the files.
- **Smallest repair:** Add a section 'My password is not accepted': check Caps Lock and the layout shown on the login screen; then in the boot menu press e on the General line, add the word rescue at the end of the line that begins with linux, press Ctrl+X, run passwd NAME and restart. Publish it after one VM run.
- **Test:** VM: an installed TGOS with an unknown password; do the new steps on the General entry, log in, restart, and compare `sudo tgos status` with before; once more with an encrypted disk and a German keyboard.
- **Seen in:** A search of README.md, docs/install-and-recovery.md, docs/when-something-goes-wrong.md, docs/known-issues.md and both release-criteria files finds no step for a lost login password; docs/when-something-goes-wrong.md:261-282 is about the disk only. Corrected: a simple way seems to exist on the PC itself. The base has usr/lib/systemd/system-generators/coreos-sulogin-force-generator, which opens a root shell for the words rescue, single or systemd.unit=rescue.target although root is locked, and docs/decisions.md (D-040, 'Considered and not changed') records that on a General-mode line they give a root shell. GRUB asks for a password only if the owner set one (configs.d/01_users.cfg). So changing the boot line does fit TGOS, and the USB stick is not needed. Changing the password that way was not tried.

### IN-34 After three wrong passwords the blue screen ends in 'Continue boot', which the guide's table and the installer's page do not show

medium, now and then, read in the code, 0.1.10 has it

- **When:** The person types the invisible password universalblue wrongly three times. That is easy on a Turkish keyboard: the key marked i gives an apostrophe there. The guide and the installer's page name only the French Q and A. The menu 'Perform MOK management' then comes again.
- **What happens:** After three wrong passwords, likely on a Turkish keyboard, the first menu comes back with 'Continue boot' marked where the table promises 'Reboot'. Enter drops the request and TGOS does not start; its boot menu then shows the longer way back with the key file.
- **Smallest repair:** Add one line below the table and to HOW in kernel_key.py: 'If the last screen says Continue boot instead of Reboot, the password was wrong: choose Enroll MOK again.' Name the Turkish key (for i press the key marked ı) beside the French one.
- **Test:** UNIT: the page's text and the guide have the line. VM: lab/mokmanager-enroll.py types a wrong password three times, then chooses Enroll MOK again and enrolls.
- **Seen in:** shim 16.1 MokManager.c (the base ships shim 16.1-7, and its mmx64.efi has the same texts): match_password() 779-852 returns EFI_ACCESS_DENIED after three tries; mok_enrollment_prompt() 988-991 says 'Failed to enroll keys'; enter_mok_menu() 2305-2310 then shows 'Continue boot' because nothing changed, with 'Enroll MOK' still there; leaving deletes the request (2532, 2639). Not run here (no QEMU). base usr/share/X11/xkb/symbols/tr: AD08 is idotless, AC11 is i, so the key marked i types an apostrophe on a US layout. docs/install-and-recovery.md:248 and kernel_key.py:14-23 know only the ending 'Reboot'. Partly handled: guide line 251 says 'Continue boot' drops the request and TGOS then does not start, and since 0.1.8 the failed start opens the help for the way back by itself (section 7.2).

### IN-37 The health check does not warn about replaced or waiting blocks on SSDs whose counters have other names

medium, now and then, shown by a run, 0.1.10 has it

- **When:** A SATA SSD whose counters smartctl names differently, for example Crucial MX500 (Reallocate_NAND_Blk_Cnt, Current_Pending_ECC_Cnt), SK hynix, SandForce, Phison (Retired_Block_Count) or Maxio (New_Bad_Blk_Count). Or any disk with only Reported_Uncorrect above 0. The disk's own verdict is still 'passed'.
- **What happens:** A SATA SSD of Crucial, SK hynix, SandForce, Phison or Maxio has replaced or waiting damaged blocks while its own verdict is still 'passed': TGOS calls it ok, although it warns about the same count on other brands. The person learns of it only when the disk calls itself failing or, from 0.9 on, when btrfs has met an error.
- **Smallest repair:** Add the names with the same meaning to COUNTERS (Reallocate_NAND_Blk_Cnt, Reallocated_Block_Count, Realloc_Flash_Blocks_Ct, Retired_Block_Count, Pending_Sector_Count, Uncorrectable_Sector_Ct). Leave Current_Pending_ECC_Cnt out or ask for more than 1, because drivedb.h says that it may flip between 0 and 1 on the MX500.
- **Test:** UNIT: judge() with one report for each of these names, a report with Current_Pending_ECC_Cnt 1 that stays ok, and the existing cases with other meanings of 197 and 198.
- **Seen in:** Ran judge() of a copy of image/files/usr/libexec/tgos/tgos-disk-health: Crucial's names with 400 replaced, 60 pending and 900 Reported_Uncorrect gave ('ok', []); Retired_Block_Count 700 gave ('ok', []); the usual names with Reported_Uncorrect 900 gave ('ok', []). Control: Reallocated_Sector_Ct 3 gave a warning. The names are real in the base's drivedb.h ('Crucial/Micron Client SSDs' with the MX500, line 534 on: 5 Reallocate_NAND_Blk_Cnt, 197 Current_Pending_ECC_Cnt; Retired_Block_Count for SK hynix, SandForce, Phison; New_Bad_Blk_Count for Maxio), and the initramfs carries that file (99tgos-pin/module-setup.sh:54). Partly handled: Crucial keeps the name Offline_Uncorrectable for 198, which is counted (3 gave a warning), the disk's own 'failing' always counts, and from 0.9 on btrfs's own error counts are told in both modes (KI-425, D-395). The v0.1.10 program counts the same three names (line 62).

### IN-41 The games drive is mounted at another path than Steam's list says, and the check tells the player to mount it

medium, now and then, shown by a run, 0.1.10 has it

- **State:** waits in pull request 374 (E-871)
- **When:** The games drive got a new name, or the file manager mounted it (/run/media/PLAYER/Games) and not the start (/run/media/system/Games), or it became 'Games1' because another drive has its name. Steam's list still has the old path. Run `ujust check-game-drives`.
- **What happens:** A library that was added while the file manager had mounted the drive is at another path once the start mounts it, and the other way around, or after a new name. The check then says that the drive is not mounted, although it is, and does not name the path where the games are now; only its hint to /etc/fstab can lead out.
- **Smallest repair:** When a folder of the list is missing, look on the mounted drives for a folder with the same end of the path and 'steamapps' in it, and say: this library is now at PATH, add that path in Steam's Storage settings.
- **Test:** UNIT: tgos-game-drives with a missing library path and a mount table with a drive that holds steamapps at another path: the new path must be named. Without such a drive today's text must stay.
- **Seen in:** Ran tgos-game-drives with a list that names /run/media/system/Games/SteamLibrary and a mount table that has the drive at another path, with SteamLibrary/steamapps on it: 'PROBLEM: The folder is not there. If it is on another drive, mount that drive (open it in the file manager, or give it a place in /etc/fstab with the option nofail ...) and run this again', exit 1. The table is read (read_mounts) but not searched for the library (tgos-game-drives:145-147). The base's ublue-os-media-automount.py mounts fixed ext4 and btrfs drives by 'systemd-mount DEVICE' without a folder, which gives /run/media/system/NAME; the file manager gives /run/media/PLAYER/NAME (systemd's and udisks' rule, not run). KI-76 is about other limits. 0.1.10 has the same advice (line 146).

### IN-47 On a PC with an NVIDIA card the desktop edition never says that TGOS has an NVIDIA edition

medium, now and then, read in the code, 0.1.10 has it

- **When:** A person with an NVIDIA card installs TGOS from the ISO although the README advises against it. Or the AMD card of a TGOS PC is replaced by an NVIDIA one years later.
- **What happens:** The only ISO is the desktop edition, so a PC with an NVIDIA card runs the free driver until the person finds `ujust tgos-updates nvidia` in the guide. No notice, no page of the dashboard and no line of the help page says it, also not when an AMD card is replaced by an NVIDIA one later.
- **Smallest repair:** At the login, on the desktop edition, run the base's bazzite-detect-nvidia-support-status and show one notice when it says 'supported', with the command `ujust tgos-updates nvidia`. For 'legacy' and 'unsupported' say that TGOS has no driver from NVIDIA for this card, and add a row to the help page.
- **Test:** UNIT: the check with a stand-in lspci (TU, GA, GP, AMD only) and image-info.json of both editions. Real hardware for how a game runs before and after.
- **Seen in:** grep for nouveau, 10de and 'NVIDIA edition' in src/tgos and image/files finds no text for the player: only the command itself (60-custom.just:204-205) and image/files/usr/bin/bazzite-rollback-helper:18. The help page has no word on NVIDIA. The guide (section 1, lines 83-88) and tools/check-windows-pc.py:175-176 name the edition, both before the installation. The base has /usr/libexec/bazzite-detect-nvidia-support-status, which prints supported, legacy, unsupported or unknown, but nothing in the base starts it (grep over etc, usr/lib/systemd, usr/libexec, usr/bin and usr/share). KI-338 mentions nouveau only for messages of a card that hangs. Partly overdrawn: the desktop image has nouveau's Vulkan driver and the GSP firmware for tu102 and ga102, so newer cards should draw and run some games slower; how games run there was not seen. README.md:72 advises against NVIDIA cards.

### IN-10 Two extra drives with the same label or partition name: the second and all later ones are not mounted at the start

medium, rare, shown by a run, 0.1.10 has it

- **State:** waits in pull request 374 (E-871)
- **When:** Two or more extra built-in drives (ext4 or btrfs, not in /etc/fstab) of which two have the same label, for example both 'Games', or no label but the same partition name such as 'primary'. A games drive copied to a bigger one with the old one still in the PC is such a pair. Start the PC.
- **What happens:** The base's mounting service stops with an error at the second of two built-in ext4 or btrfs drives that share a label, so it and every later drive stay unmounted at each start, and only the journal says so. Steam's games there are missing until the person opens the drive in the file manager; no data is lost.
- **Smallest repair:** In build.sh replace `subprocess.check_call(_cmd)` by a call that goes on after an error, and for a name that is taken pass a mount folder with the partition's UUID. Let check-game-drives say when two drives carry one label. Draft a report for the base.
- **Test:** UNIT: the base's systemd in namespaces with three loop devices, two labeled alike (write the udev data before systemd starts). VM: three extra disks.
- **Seen in:** Ran the last loop of the base's /usr/libexec/ublue-os-media-automount.py under the base's systemd 262 with three ext4 loop devices (udev's data written by hand): 'Started unit run-media-system-Games.mount', then 'Failed to start transient mount unit: Unit run-media-system-Games.mount was already loaded or has a fragment file.', CalledProcessError, exit 1; only the first was mounted; the third ('Other') mounted at once when tried by itself. The same with only the partition name 'primary' on both. No file in image/ or build.sh changes this script. tgos-twin-disk looks at copies of /boot only. Correction: tgos-game-drives:145-146 does not only say 'The folder is not there', it goes on 'mount that drive (open it in the file manager, or give it a place in /etc/fstab with the option nofail ...)'.

### IN-15 When Windows' setup makes the shared EFI partition anew, TGOS no longer starts, and the guide knows no repair but reinstalling

medium, rare, shown by a run, 0.1.10 has it

- **When:** TGOS shares the EFI partition of the Windows disk. Later the person reinstalls Windows and deletes or formats the small 'System' partition in Windows' setup, or a maker's recovery program writes the EFI partition anew. TGOS's /boot and / are still there.
- **What happens:** TGOS shares the EFI partition of the Windows disk, and the person deletes or formats that small partition while reinstalling Windows. TGOS's boot files are gone although the system is whole; the guide offers only saving the files from the repair console and a reinstallation, and even with the boot files put back the old UUID in /etc/fstab leads to emergency mode after 90 s.
- **Smallest repair:** Add a warning to the guide: keep the small EFI partition when you reinstall Windows next to TGOS. Add a recipe tried in a VM: from the repair console write the boot files again, put the new UUID into /etc/fstab, make the firmware entry.
- **Test:** VM: an installed TGOS, format the EFI partition again (new UUID), show that the guide's steps do not help, then the recipe up to the desktop. UNIT: the fstab generator with TGOS's lines, as run here.
- **Seen in:** Ran the base's own systemd-fstab-generator (systemd 262) with 'UUID=ABCD-1234 /boot/efi vfat umask=0077,shortname=winnt 0 2', the form that installed VMs have (evidence/fixes/lab-checks/vm/a-new-grub-with-the-update.txt:3): output out/local-fs.target.requires/boot-efi.mount. The base's local-fs.target has OnFailure=emergency.target, etc/shadow has 'root:*', and 90-tgos-device-timeout.conf sets 90 s. The rest was read: docs/install-and-recovery.md:784 only changes the boot order, :740 is only for saving files, :741 'Nothing boots' is reinstalling, which erases the disk. docs/when-something-goes-wrong.md:284-288 and 347-358 say the same. No document speaks of reinstalling Windows. The general emergency mode for a missing fstab device is known (round 2, UP-05), but not for /boot/efi. No whole start was run.

### IN-17 An update that restarts itself for a kernel parameter before its check does not go back to the old version by itself

medium, rare, shown by a run, 0.1.10 has it

- **When:** A new TGOS version N brings a newer Bazzite hardware setup, or another Fedora version, and this PC needs a new kernel parameter (for example `tsc=directsync`, or one for a Framework laptop). In N's first start the setup runs `rpm-ostree kargs` and `reboot` before greenboot's check has passed. N then does not work on this PC. The disk has enough free space.
- **What happens:** N's first start adds a kernel parameter and restarts before greenboot's check, so the boot menu holds N twice and the old version O third. When N does not work, the PC ends in N's second line and never starts O; choosing O by hand still works. The base's setup number is the same as in 0.1.10 (93), so this waits for a later base or a Framework laptop (D-243).
- **Smallest repair:** Repair it with UP-04, but also for a version that never passed its check: at the setup's restart, or when the count ends, put the first entry of another image that is not on the skip list second. Medium like UP-04 and UP-08, because the cause and the way out are the same.
- **Test:** UNIT: a case in tests/softboot.py with an update whose first start loads itself again before the check: O must be reached for 'dies' and 'fails'. VM: an update with a raised HWS_VER, a needed parameter and a failing check.
- **Seen in:** Ran tests/softboot.py with the real tgos-failed-updates in a copy: update N restarts itself before the check, then the menu is N', N, O. At that restart arm() says 'greenboot's check has not passed in this start ... not counted', and the count of the shutdown before goes on with 3. N dies: N' three times, then N in all 21 further starts (boot_counter=-1), never O. N fails its check: N', N', N' 'back', then N 'stays' for good. Control without the setup's restart: N four times, then 'O healthy'. If only the parameter is bad, N comes back healthy. v0.1.10's files give the same. The order comes from bazzite-hardware-setup:336-354 (reboot) and greenboot-healthcheck.service. UP-04 has the same menu and UP-08 the same trigger, but UP-04's repair 'at the shutdown' would not run here, because count_next needs a passed check.

### IN-18 With 'Custom' and a second EFI partition on the disk, the firmware's start entry points to the first one, where TGOS's files are not

medium, rare, shown by a run, 0.1.10 has it

- **When:** The chosen disk has two EFI partitions and the installer mounts the second at /boot/efi: with 'Custom', a new EFI partition made for TGOS next to Windows' one, or a first one that Anaconda does not take (for example too small).
- **What happens:** The boot files, the key file and both checks go to the partition that is mounted at /boot/efi, as they should. But bootupd makes the entry 'Bazzite' for the first EFI partition of the disk, so the entry leads to a file that is not there and TGOS does not start from it; nothing says so, exit code 0.
- **Smallest repair:** In shared-efi.ks's %pre-install stop with a plain sentence when the partition at /boot/efi is not the first EFI partition of its disk (lsblk PARTTYPE, PARTN). Say in the guide's paragraph on Custom partitioning to use the EFI partition that exists.
- **Test:** VM: a disk with two EFI partitions, custom partitioning with the second; read `efibootmgr -v` afterward and start. UNIT: the new check with a made-up list of partitions.
- **Seen in:** The claim's run had a stand-in error: its shim faked `fstatfs` only, but bootupd asks `statfs` whether /boot/efi is FAT, so it did not see the mounted partition. With both faked, the base's bootupd 0.3.2 (`backend install --auto --write-uuid --update-firmware --device`, as Anaconda 45.30 calls it), partition 4 mounted at /boot/efi: 'Mounted at "/run/t/boot/efi"', 'on EFI partition 1 (p1): 0 files', 'on EFI partition 2 (p4): 15 files', and 'efibootmgr --create --disk /dev/loop2 --part 1 --loader \EFI\fedora\shimx64.efi'. The source agrees: efi.rs:114-181 and 505-513 (reuses the mount), 250 (get_esp_partition_number). So shared-efi.ks and tgos-boot-loader-room look at the right partition; the firmware's entry is what is wrong. lsblk and efibootmgr were stand-ins and ext4 played FAT. Anaconda's EFI rules have no smallest size (platform.py, stage1_constraints), so a small first partition alone does not cause it; 'Custom' does (docs/install-and-recovery.md:293, [UNTESTED], for experts).

### IN-19 A disk whose content Linux does not recognize, such as a whole-disk VeraCrypt volume, is shown as free and is erased without the extra window

medium, rare, shown by a run, 0.1.10 has it

- **When:** A disk without a partition table that Linux can read is marked: a VeraCrypt volume over a whole disk, perhaps a console's external drive or a single member of an old RAID. It is marked by a wrong click, or by itself when it is the only disk that the installer sees.
- **What happens:** The person marks such a disk, or it is the only one that the installer sees: its tile shows the full size as free, 'Done' opens no window, and 'Begin Installation' overwrites it. Disks with a partition table, a known file system or LUKS still open the window about space, and a second disk is never marked by itself.
- **Smallest repair:** One sentence in the guide's step 'Installation Destination': a disk that is encrypted as a whole with VeraCrypt looks empty here and is erased without another question, so unplug it. A page of TGOS's own is not needed for this.
- **Test:** VM: a disk of random bytes without a partition table next to an empty one: look at the tile, mark it, press Done, and see whether a window comes.
- **Seen in:** Ran blivet 3.14.2 with Anaconda 45.30's disk_initialization/configuration.py on a 60 GiB file with random bytes at its start: 'blkid TYPE=None PTTYPE=None ... format.type=None, is_empty=True, free=60 GiB ... RESPONSE_OK, no window ... can_initialize = True', the same answer as for a blank disk. The disk's tile would say '60 GiB free' (ui/gui/spokes/storage.py:500-507). Counter-check: a whole-disk LUKS volume and a FAT file system without a partition table gave 'is_empty=False, free=0 B -> window'. Console drives and RAID members were not settled. The review's section 'Careless clicks' has the fact, but the guide does not.

### IN-20 Marking two disks makes one system across both: if either one fails, TGOS does not start and about half of the files are gone

medium, rare, shown by a run, 0.1.10 has it

- **When:** A PC with two empty or freed disks, for example a small SSD and a large hard disk. The person wants to use both for TGOS and marks both on Installation Destination. Or Windows' disk is marked by mistake beside an empty one.
- **What happens:** Somebody marks two disks in the installer, against the guide's bold line, for more room or by mistake. TGOS lies on both without a second copy of the files; when one disk fails or is taken out, the system does not mount, and only an expert's degraded mount still reads what lies on the other disk.
- **Smallest repair:** One sentence in step 4 of the guide: two marks make one system that needs both disks; mark one, and add the other later as a drive for games. A question in TGOS's own installer add-on when more than one disk is marked can come later.
- **Test:** VM: two empty disks, mark both, install, `btrfs filesystem usage /sysroot`, then take the second one out and start.
- **Seen in:** Read in Anaconda's main branch, automatic/utils.py: schedule_implicit_partitions (215-260) makes one btrfs or LUKS partition on each marked disk, and _schedule_btrfs_volumes (572-590) makes one volume over all of them, without a level for the data. Own run with the base's mkfs.btrfs on two devices: 'Data: single', 'Metadata: RAID1'. With 24 files on it and the second disk taken away: 'normal mount: refused', 'degraded,ro: mounted', 12 files good, 12 unreadable. So not everything is lost, as was claimed. The guide says in bold 'Only the disk for TGOS may have the black check mark' (docs/install-and-recovery.md:187), not what two marks do; with two disks none is marked at first (evidence/fixes/hands-on/interactive-iso-review.md:74-76). That Done asked nothing with Windows' disk marked too was the old medium, which marked both by itself. Not run: an installation with two marks, and Anaconda 45.30 itself.

### IN-21 A damaged file of TGOS itself stays damaged after an update and after going back a version

medium, rare, shown by a run, 0.1.10 has it

- **When:** A weak disk or bad memory damaged one file of TGOS itself, for example a graphics library. The notice 'Some data from the disk came back damaged' comes. The person follows the help page, updates TGOS, or goes back a version.
- **What happens:** A weak disk or bad memory has damaged a system file that several versions share: ostree keeps the one copy that it has, so the next version and the version before have the same damage. The help page names games, the person's own files, memory and the disk, but not TGOS's own files, so an installation from the beginning is the only way that a person finds.
- **Smallest repair:** Find a repair that works with bootc in a VM first (delete the bad object and the refs of its layers, then load the version again), then add it to the help page's row 'came back damaged'. Until then say there that going back a version does not repair a damaged TGOS file.
- **Test:** UNIT: the base's ostree with a damaged object and a next version that shares it. VM: damage one library's data on the btrfs of an installed TGOS from outside, update, go back, run the repair, then compare the files with their checksums and run `tgos status`.
- **Seen in:** Ran the base's ostree 2026.4 with a small repository. One object was damaged in place, then the next version was pulled: '2 metadata, 1 content objects imported; 3 bytes content written', and the new version's libgood.so had the damaged checksum (23ca12ad... instead of 137b4a25...). A commit of the good tree into the same repository gave the damaged file too. After `ostree fsck --delete` and another pull the good file was back. Not shown: a whole PC with bootc. Two corrections. (1) docs/decisions.md:6341 and 7587 do name `ostree fsck --delete`, but no page for players does. (2) 'One command would do' is wrong: bootc's store.rs (v1.17.0, query_layer, lines 453-464, and layers_to_fetch, line 422) skips a layer whose ref exists, so after the deletion an unchanged layer would not be loaded again. When the disk itself caused the damage, btrfs answers with a read error instead of wrong content.

### IN-22 A games drive did not mount, and the check advises to change the owner of an empty folder in memory

medium, rare, shown by a run, 0.1.10 has it

- **When:** The file system of a labeled built-in games drive is damaged or one of its disks is missing, but its type is still recognized. The mount at the start fails. The player runs `ujust check-game-drives` and follows it.
- **What happens:** If Steam's library is the top folder of a built-in drive and the mount fails, `ujust check-game-drives` takes the empty folder in /run for the drive and advises a chown, after which it finds no problem and Steam could put games into memory that is gone at the restart. A library in a subfolder of the drive gets the right message.
- **Smallest repair:** For a folder in DRIVE_FOLDERS whose mount is tmpfs, say that the drive is not mounted and may be damaged, and print no chown advice.
- **Test:** UNIT: an existing empty folder below /run/media/system and a mount table that has only '/run tmpfs' for it; the text names the missing drive and contains no chown.
- **Seen in:** Ran tgos-game-drives as a normal user with /run as tmpfs and empty folders of root below /run/media/system. For a library that is the drive's top folder: 'Drive: tmpfs mounted at /run, file system tmpfs, read-write' and 'PROBLEM: You cannot write in this folder ... sudo chown "$USER" /run/media/system/Broken'. After that chown the library had no PROBLEM anymore. For a library in a subfolder (/run/media/system/Other/SteamLibrary) it rightly says 'The folder is not there. If it is on another drive, mount that drive'. Code: SYSTEM_MOUNTS = {"/", "/var"} (line 27) and the check of m.point in SYSTEM_MOUNTS. v0.1.10 has the same list and the same chown advice. KI-76 says only in general that the test for an unmounted drive never ran on a PC. That systemd leaves the empty folder after a failed mount was not repeated here.

### IN-36 The installer's page 'Secure Boot is off' leaves out the step that a firmware without Microsoft's third-party certificate, or without keys, needs first

medium, rare, shown by a run, 0.1.10 has it

- **When:** The firmware accepts only Microsoft's own Windows certificates (common on business laptops) or is in Setup Mode without keys. The stick did not start, so the person switched Secure Boot off and installed.
- **What happens:** The stick did not start because the firmware accepts only Windows' certificates, and the person turned Secure Boot off instead of allowing the third-party certificate, as the guide says. The installer's three steps then end with Secure Boot on, and the firmware refuses TGOS until it is off again or the setting is found; without any keys the last step does not work.
- **Smallest repair:** Have kernel_key.py look for Microsoft's two UEFI certificates in db and for an empty PK, and put one step before 'Turn Secure Boot on there': allow the 3rd Party UEFI CA, or restore the factory keys.
- **Test:** UNIT: the page's steps with a db without the two certificates and with an empty PK. VM: OVMF with a db of Windows' certificates only.
- **Seen in:** Own run with made-up efivars. db with only Windows' certificates: the installer's secure_boot_off() is True, so the page with OFF_STEPS comes; sbcerts.read_linux on the same folder gives 'warn THIRD-PARTY-CA ... TGOS's shim, does not start while Secure Boot is on. Look for "Allow Microsoft 3rd Party UEFI CA"'. Setup mode without keys: again True, while sbcerts gives 'NO-KEYS ... Restore the factory keys in firmware setup'. None of the page's texts has '3rd', 'factory' or 'Setup Mode'. Partly handled: the guide says at the stick 'Do not turn Secure Boot off ... If the firmware refuses the stick, allow the Microsoft 3rd-party UEFI CA' (docs/install-and-recovery.md:165-166 and :77), the Windows pre-check gives [FIX ] for both cases (tools/check-windows-pc.py:141-144), `tgos status` and the dashboard warn, and SB-1's advice names 'standard/Microsoft keys' and Setup Mode (src/tgos/policy/checks.py:255).

### IN-39 A block-by-block copy of a games drive, or of the system partition alone, is not told while both are connected

medium, rare, shown by a run, 0.1.10 has it

- **When:** The player copies the second drive (not the system's) block by block to a larger one and leaves the old one in the PC. The same if only the system's large partition was copied.
- **What happens:** A second drive was copied block by block and both copies stay in the PC with the same UUID and label. Only one can be mounted at the usual place, no notice says so, and games and saves can go to either copy.
- **Smallest repair:** Let tgos-twin-disk look at the UUID of every mounted ext4 or btrfs partition too, and report one that is on two disks when the file system says that it has one device (btrfs: number of entries below /sys/fs/btrfs/UUID/devinfo). Use a text of its own, because the disk is not TGOS's.
- **Test:** UNIT: tgos-twin-disk with a stand-in lsblk: data UUID on two disks (told), a btrfs of two devices (not told). VM: a data disk and its copy, five starts, note which one is mounted.
- **Seen in:** Ran tgos-twin-disk with a stand-in lsblk and findmnt: the same games UUID on sdb and sdc gave no output and exit 0; the same system UUID on sda and sdc without a second /boot gave no output and exit 0; the same /boot UUID on two disks gave 'Two disks hold the same TGOS'. The program compares only `findmnt -no UUID /boot`. KI-231, D-195 and the help page (when-something-goes-wrong.md:330-345) speak only of TGOS's disk. D-195 rejected the system's UUID because a btrfs may be on several disks; a data drive was not considered. The base's ublue-os-media-automount mounts every labeled partition in lsblk's order and does not compare UUIDs. That the mounted copy changes between two starts was not shown.

### IN-50 When the firmware has no room for a start entry, the installation breaks off at its very end

medium, rare, shown by a run, 0.1.10 has it

- **When:** The firmware has no room for a new start entry, for example after years of entries or stored crash reports. TGOS is installed next to Windows or over an older TGOS.
- **What happens:** bootupd deletes an older 'Bazzite' entry, copies its files, cannot add the new entry and stops before it writes GRUB's menu. The installer ends with 'failed to write boot loader configuration' after the whole copy; TGOS does not start, and installing again ends the same way. Windows' own entry and folder stay.
- **Smallest repair:** In shared-efi.ks's %pre-install write and delete a throwaway EFI variable of about 2 KB, and stop there with a plain sentence when that fails. Add a row to section 7 of the guide for the installer's message.
- **Test:** VM: OVMF with a variable store filled beforehand, then the ISO. UNIT: the new check against a folder that refuses the write.
- **Seen in:** Ran the base's bootupd 0.3.2 with a stand-in efibootmgr that answers 'No space left on device': 'Deleting matched target BootEntry { id: "0001", name: "Bazzite" }', then 'Updating EFI firmware variables: Adding new EFI boot entry: Failed to run command', 'bootupctl exit code: 1'; 13 files on the EFI partition with EFI/BOOT/BOOTX64.EFI among them, no grub.cfg, no bootupd-state.json, the old entry gone. Anaconda 45.30 installation.py:620-635 passes --update-firmware and raises 'failed to write boot loader configuration' on any exit code; that ending was seen in a VM for a full EFI partition (evidence/edge-cases-1.0/vm/a-nearly-full-efi-partition-0.1.8.txt). shared-efi.ks checks only the partition's room; section 7 of the guide has no row for it. shared-efi.ks and the base are the same in v0.1.10. Whether a real firmware frees the room of the deleted entry in time was not seen.

### IN-51 The installer takes a Linux whose disk is unplugged for gone and replaces its boot files

medium, rare, shown by a run, 0.1.10 has it

- **When:** A Fedora or Bazzite has its boot files on the EFI partition of the chosen disk, but its own /boot is on a second disk that is unplugged during the installation, as the guide says for disks that must not be touched, or is encrypted and locked. TGOS is installed into empty space on the first disk.
- **What happens:** Another Fedora-based Linux has its boot files on the EFI partition of the disk chosen for TGOS and its /boot on a disk that is unplugged during the installation: the section goes on without a visible word, and TGOS's files replace those in EFI/fedora. That Linux no longer starts afterward; its own data is untouched and its boot files can be repaired.
- **Smallest repair:** When the number is not found, copy EFI/fedora to another folder name on that partition if there is room. Add to the guide's 'Another Linux' point that its disk has to be connected during the installation for this check.
- **Test:** UNIT: the section with a stand-in blkid that finds nothing: a copy of the old folder must exist afterward. VM: two disks, detach the second during the installation, attach it again and start the other Linux.
- **Seen in:** Ran the %pre-install section of image/installer/shared-efi.ks (unchanged since v0.1.10) on a copy with stand-ins. blkid finds nothing: 'the boot partition has files of a Linux that is no longer on this PC (0f6d8a5e-...); TGOS replaces them', rc=0. blkid finds it: 'another Linux on this PC (/dev/sdb2) starts from the same boot partition', rc=1. The line goes only to /tmp/tgos-ks-pre-install.log. Guide line 116 says to unplug disks that must not be touched; lines 109-111 promise that the installer stops. The locked disk is overdrawn: the number is that of /boot, which Fedora's installer leaves unencrypted by default, so it is found.

### IN-52 Nothing warns that erasing one disk of a Windows drive that spans two disks also loses the files on the other

medium, rare, read in the code, 0.1.10 has it

- **When:** Two disks form one Windows drive (Storage Spaces, a dynamic volume across two disks, or a RAID set). The person sees two disks in the installer and gives one to TGOS.
- **What happens:** Windows shows one drive made of two disks (a simple or striped Storage Space, or a spanned volume), and the person gives one of the two disks to TGOS with 'Delete all'. The files on the other disk are then lost too, although the guide says that disks without a mark are not touched.
- **Smallest repair:** One sentence before 'Installation Destination' in the guide: if Windows joins several disks into one drive, do not give TGOS one of them. A line in the Windows pre-check that lists such drives can follow.
- **Test:** VM: two disks with partitions of the type Storage Spaces, and what the installer shows for them. UNIT for the pre-check with a made-up list of pools and dynamic disks.
- **Seen in:** No text and no tool names such drives: a search for Storage Spaces, dynamic, spanned and RAID in docs/install-and-recovery.md, docs/known-issues.md, the release criteria, README.md and tools/check-windows-pc.py finds nothing about them, and the pre-check reads no disks. The base's libblkid has names for Intel's, AMD's and other RAID sets (isw_raid_member, ddf_raid_member and so on) but none for Storage Spaces; own run on partitions of the types 'Microsoft Storage Spaces' and 'Microsoft LDM data': blkid and lsblk name no content. So the installer has little to go by. Not run: Anaconda's own page with such disks, or a real pool. A RAID set of the board has a signature that Linux knows, so that part of the claim is doubtful. A mirrored drive keeps its files on the other disk.

### IN-53 On firmware that forgets start entries, or starts only the fallback loader, TGOS restarts again and again

medium, rare, shown by a run, 0.1.10 has it

- **When:** The firmware drops foreign start entries at each start, or starts only EFI/BOOT/BOOTX64.EFI. TGOS is alone on the disk.
- **What happens:** The firmware drops TGOS's start entry each time or ignores it and starts EFI/BOOT/BOOTX64.EFI: shim shows 'Boot Option Restoration' for five seconds and restarts the PC, at every start. Pressing a key in these seconds and choosing 'Continue boot' starts TGOS, but no document says so.
- **Smallest repair:** Add a row 'Boot Option Restoration, and the PC restarts again and again' to section 7 of the guide and to the help page: press a key within five seconds, choose 'Always continue boot', then put 'Bazzite' or 'Fedora' first in the firmware's boot order or update the firmware.
- **Test:** VM: OVMF with a virtual TPM and a variable store that is put back before each start: count the resets, then choose 'Always continue boot' with a store that is kept and with one that is not, and read what `tgos status` says about MB-2 after such a start. Real hardware: only on a PC whose firmware does this.
- **Seen in:** Ran it in QEMU (OVMF without Secure Boot, virtual TPM, a disk with the base's shim 16.1-7 and GRUB) with a fresh variable store at each start, as a firmware that forgets. Three of three starts ended in a reset after 9 to 10 s: 'Boot Option Restoration / Press any key to stop system reset / Booting in 5 seconds ... Reset System'. Control with the store kept: 'BdsDxe: starting Boot0003 "Fedora"', then GRUB. shim 16.1 fallback.c (efi_main) resets each time when a TPM is there, whether or not it wrote a new entry. The way out is on the screen: after a key press the menu has 'Reset system', 'Continue boot' and 'Always continue boot' (strings in the base's fbx64.efi); the last choice is also kept in the firmware's variables, so a firmware that forgets everything asks again. Neither guide nor help page names the screen; only evidence/update-recovery-edges/README.md does.

### IN-54 A games drive stops taking data after an error, nobody is told, and for ext4 the drive check says nothing is wrong

medium, rare, shown by a run, 0.1.10 has it

- **When:** A second drive with games stops taking data because btrfs found damage in its own lists (this raises no count), or because an ext4 drive met an error (the start mounts it with errors=remount-ro). The home folder is on the healthy system disk.
- **What happens:** TGOS looks for a read-only file system only at the home folder, so a second drive that stopped writing gives no notice. For an ext4 drive `ujust check-game-drives` even says 'Nothing wrong found', because the kernel marks this state with 'emergency_ro' and not with 'ro'.
- **Smallest repair:** Look in /proc/self/mountinfo at every file system of a real disk whose mount options say rw while the file system's say ro or emergency_ro, and tell it once with the drive's name. Let tgos-game-drives treat emergency_ro as read-only.
- **Test:** UNIT: mount tables with 'rw - btrfs ... ro' and 'rw - ext4 ... rw,emergency_ro' for the notice and for tgos-game-drives. VM: a second ext4 drive and /sys/fs/ext4/DEVICE/trigger_fs_error.
- **Seen in:** Mounted an ext4 file with errors=remount-ro at /run/media/system/Games and triggered an ext4 error through /sys (Linux 6.18). Writing then failed with 'Read-only file system', and `tgos-disk-health errors` said nothing, exit 0. The same with a btrfs that was made read-only with all counts at 0: no message. tell_read_only() asks os.statvfs(home) only. New: after an ext4 error the mount table shows 'rw,errors=remount-ro,emergency_ro' and statvfs has no read-only flag, so `ujust check-game-drives` said 'read-write' and 'Nothing wrong found' for that drive. Linux 7.3 has the same word (fs/ext4/super.c:3106, and the comment 'We don't set SB_RDONLY' near line 743). KI-425 names 'ext4 and XFS are not looked at', but not a second btrfs that is read-only, nor the wrong answer of check-game-drives. v0.1.10 has no check for read-only at all.

### IN-56 The switch from a newer Bazzite does not say that the system becomes some weeks older

low, common, shown by a run, 0.1.10 has it

- **When:** A PC whose Bazzite updated itself last night runs switch-from-bazzite.py, while the published TGOS is built on a Bazzite that is some weeks older. This is the usual order of things, because TGOS follows Bazzite later.
- **What happens:** The script compares only the Fedora numbers. For a Bazzite that is weeks newer it prints both versions in one neutral note and goes on, without saying that the kernel, graphics driver and desktop go back.
- **Smallest repair:** Compare the dates in the two version numbers and add a note when Bazzite's is newer: 'TGOS is built on a Bazzite that is N days older; until the next TGOS you go back by that much.' One sentence in section 2.1, step 2. A second question is not needed.
- **Test:** UNIT: plan() with 45.20270128 against 45.20261221-tgos.0.1.10 must give a note with 38 days; equal or older dates and a version without a date must give none.
- **Seen in:** Ran plan() of a copy of tools/switch-from-bazzite.py with Bazzite 45.20270128 and TGOS 45.20261221-tgos.0.1.10: no problems, one note 'TGOS 45.20261221-tgos.0.1.10 will replace Bazzite 45.20270128.', the same form as for equal dates. v0.1.10 has the same line. Overdrawn: 'nobody says so' is not quite true. Both dates stand in the note, the guide's introduction (docs/install-and-recovery.md:27-28) says that a Bazzite fix reaches TGOS with the next version, 'which can take weeks', and the script and section 2.1 name the way back (`sudo bootc rollback`). Section 2.1 itself does not say it.

### IN-35 Step 5 of the guide does not say what to do when Windows starts instead of the blue screen after the installation

low, now and then, read in the code, 0.1.10 has it

- **When:** A firmware that keeps Windows first or puts new entries last. The installation next to Windows was successful, the person unplugs the stick, and Windows simply starts.
- **What happens:** A firmware that keeps Windows first starts Windows after a good installation. Step 5 gives two other reasons for the missing blue screen and no link to the row and the help page that have the answer, so it can look as if the installation failed.
- **Smallest repair:** Add one line to 'No blue screen?': Windows started? TGOS is installed; put 'Bazzite' first in the firmware's boot order, and the blue screen comes at that start (link to section 7).
- **Test:** UNIT: step 5 links to the row. VM: install beside a Windows boot file, put its entry first in OVMF before the restart, start it once, then put TGOS first: the key request must still come.
- **Seen in:** docs/install-and-recovery.md:266-269 ('No blue screen?') names only a key that is already there and Secure Boot off. The answer is in three other places: guide section 1, lines 96-97 ('Make TGOS the first entry ... it is called "Bazzite" there'), section 7, line 784, and the help page's own heading 'Windows starts instead of TGOS' (docs/when-something-goes-wrong.md:284-287), which the claim does not mention. All three are in v0.1.10 too. The installer asks the firmware to put TGOS first (Anaconda's rpm_ostree/installation.py runs bootupctl with --update-firmware). The words for the installer's last page (org_tgos_kernel_key/kernel_key.py) do not cover the case.

### IN-42 After a firmware reset the start entry is called 'Fedora', but the help says 'Bazzite'

low, now and then, shown by a run, 0.1.10 has it

- **When:** A firmware update, an empty CMOS battery or a reset removes the firmware's entries, or TGOS's disk moves to another PC. The firmware starts the fallback loader on the disk once, or the person looks into the firmware's list.
- **What happens:** When the firmware has forgotten its entries, or the disk moves to another PC, the fallback loader makes a new entry with the name 'Fedora'. The help page and the guide tell the person to look for 'Bazzite', which is not there.
- **Smallest repair:** Write in the three places: 'The entry is called "Bazzite", or "Fedora" after the firmware has lost its settings.'
- **Test:** UNIT: the help page and the guide name both labels, the CSV's and the product name's. VM: start an installed disk with an empty variable store and read efibootmgr.
- **Seen in:** Decoded the base's file usr/lib/efi/shim/16.1-7/EFI/fedora/BOOTX64.CSV: 'shimx64.efi,Fedora,,This is the boot entry for Fedora'. The project's own VM record: evidence/update-recovery-edges/out/bios-reset-the-start.txt, 'Boot0002* Fedora HD(1,GPT,...)/\EFI\fedora\shimx64.efi', and README.md:125. The texts say only 'Bazzite': docs/when-something-goes-wrong.md:287, docs/install-and-recovery.md:98 and 784 (784 is about a firmware update itself). bootupd names the entry 'Bazzite' only at the installation (efi.rs update_firmware, called from install). v0.1.10 has the same texts (lines 95, 107, 810). That people delete the entry is a guess.

### IN-43 A Bluetooth keyboard cannot type the disk password at the start, and no text says so

low, now and then, shown by a run, 0.1.10 has it

- **When:** The person installs with a cable keyboard and 'Encrypt my data', then uses only a Bluetooth keyboard and puts the cable keyboard away. The next start asks for the passphrase or the PIN.
- **What happens:** On an encrypted PC with only a Bluetooth keyboard the start waits at the password prompt without a time limit and takes no key; the boot menu depends on the firmware in the same way. Plugging in a cable keyboard or one with a USB receiver solves it at once, and nothing is lost.
- **Smallest repair:** One sentence at 'Encrypt my data' in the guide, in the PIN program and on the help page: keep a keyboard with a cable or a USB receiver for the start. Adding Bluetooth to the initramfs is not worth it.
- **Test:** UNIT: the three texts name it. Real hardware: an encrypted PC with only a paired Bluetooth keyboard, then plug in a cable keyboard at the prompt.
- **Seen in:** Listed the base's initramfs (base usr/lib/modules/7.3.9-ogc1.1.fc45.x86_64/initramfs.img, 5,271 names): no bluetooth, btusb, hidp or bluetoothd, only uhid.ko and USB HID drivers. dracut's 70bluetooth check() ends with 'return 255' (only on request), and image/build/build-initramfs.sh asks only for --add "fido2 tgos-pin", as v0.1.10 does. 'Bluetooth' does not occur in luks-enable-tpm2-autounlock, the help page or the guide's encryption step. TGOS's own built initramfs was not at hand. release-criteria-0.9.md case 5.1 is only the empty battery.

### IN-57 The first lines of write-usb.ps1 show a command that an ordinary Windows refuses to run

low, now and then, read in the code, 0.1.10 has it

- **When:** On Windows 11 with its normal settings a person opens a terminal as administrator and runs tools\write-usb.ps1 as its first lines say.
- **What happens:** Windows' normal setting blocks script files, so the command from the script's first lines ends with 'running scripts is disabled on this system'. The guide names Fedora Media Writer first, and the stick's own entry 'Test this media' checks the copy too, so this is an extra way that fails and not the only check.
- **Smallest repair:** Write the whole command into the script's first lines: 'powershell -NoProfile -ExecutionPolicy Bypass -File tools\write-usb.ps1 ...', and before it 'Get-Disk | Format-Table Number, FriendlyName, SerialNumber, Size'.
- **Test:** Real Windows 11 or a Windows VM with normal settings: follow the first lines word for word up to the check of the serial number. UNIT: a test that the header names -ExecutionPolicy Bypass.
- **Seen in:** tools/write-usb.ps1:4 shows only 'write-usb.ps1 -DiskNumber N -ExpectSerial SERIAL -Iso FILE -ExpectSha256 HEX -Log FILE'; all five are mandatory (lines 10-14), and nothing says how to find the number and the serial. tools/windows-devices.ps1:4 does show '-ExecutionPolicy Bypass'. grep for 'Bypass' or 'execution policy' in docs, tools and README finds no other place for a person. Microsoft's page about_Execution_Policies: without a setting the policy is 'Restricted for Windows clients', which 'doesn't allow scripts'. Not run on a Windows. The file is the same in v0.1.10, and its guide has the same sentence.

### IN-58 The texts about a full disk say 'delete something big' and do not say that the trash must be emptied

low, now and then, shown by a run, 0.1.10 has it

- **When:** The disk is full. TGOS says 'Delete something big'. The player deletes recordings or a game's folder in the file manager with the Delete key.
- **What happens:** Whoever deletes recordings or a game's folder with the Delete key in the file manager only moves them to the trash on the same disk, so nothing gets free and the next update fails again. Uninstalling a game in Steam frees the room.
- **Smallest repair:** Change the words to 'Uninstall a game in Steam, or delete something big and empty the trash', in the four texts and on the help page.
- **Test:** UNIT: each text about a full disk names the trash or uninstalling. VM: delete a 5 GB file with the Delete key in Dolphin, compare the free space, then empty the trash.
- **Seen in:** Ran the base's `kioclient move file:///run/h/video.mkv trash:/` on a 1 GB file system: 81 MB used before and 81 MB after, the file in .local/share/Trash/files; after `ktrash6 --empty` 1 MB. The base's /etc/xdg/ktrashrc is only for HOME/deck. `grep -i trash` in docs, src and image finds no text. Texts: tgos-failed-updates:235 and 2172, notice.py:176, tgos-journal-room:16, when-something-goes-wrong.md:324. Corrections: most of them name a game, src/tgos/dashboard/app.py:1032 says 'uninstalling a game', which frees the room at once; the 0.1.8 paragraph (374-377) is typed on a text console, where nothing goes to the trash. That Dolphin's Delete key moves to the trash is KDE's default, not run here. v0.1.10 has the same advice in tgos-journal-room and on the help page (line 110).

### IN-59 TGOS shows nowhere that a disk's health could not be read

low, now and then, shown by a run, 0.1.10 has it

- **When:** A SATA disk with SMART switched off, a disk that is asleep at every start, the last disks of a PC with many slow ones, or a disk behind a USB case, a SAS card or a RAID controller, in Protected Gaming Mode.
- **What happens:** A SATA disk that is asleep at every start or has SMART switched off is 'unknown' in Protected Gaming Mode, and USB and SAS disks are not looked at; the desktop stays silent, exactly as for a healthy disk. The reason stands only in the journal and in /run/tgos-disk-health/disk-health.json; from 0.9 on, read and write errors of btrfs disks are told all the same.
- **Smallest repair:** Show the last result per disk (healthy, warning, not checked and why) in `tgos status` or on a page of the dashboard. A notice of its own is not needed.
- **Test:** UNIT: the new list with a healthy, a sleeping, a SMART-off and an unlisted disk. Real hardware: a second hard disk that the firmware leaves asleep.
- **Seen in:** Ran tgos-disk-health's functions: judge({},2) -> 'unknown' (asleep), judge with SMART off and exit 4 -> 'unknown', messages() for one unknown and one ok disk -> [], for a failing one a critical message. No file in src/tgos reads disk-health.json. Partly on record: KI-34 ('a disk the firmware left asleep is not woken and reads unknown'), KI-425 ('reads SATA disks only, and only in Protected Gaming Mode'), D-056 (no USB, no SAS). Softened by two things the claim leaves out: tgos-disk-errors (dev) warns of btrfs's error counts, and the base has KDE's Info Center page for disks (kinfocenter/kcm_disks.so), which TGOS does not mention.

### IN-61 The installer says 'nothing of it was changed' about an old Linux whose main partition was just deleted

low, now and then, shown by a run, 0.1.10 has it

- **When:** A person replaces an old TGOS, Bazzite or Fedora and deletes only its large partition in 'Reclaim space'; the old /boot of 1 to 2 GB stays.
- **What happens:** Somebody deletes only the large partition of an old Fedora, Bazzite or TGOS in 'Reclaim space' and leaves its small /boot: the installer stops and says that another Linux is there and that nothing of it was changed. The system partition is gone already, and the step that helps, deleting the small /boot partition too, is not named.
- **Smallest repair:** Change the second line to: 'Its boot files were not changed. If you have just deleted that Linux, delete its small partition (the one named above) too and install again; otherwise give TGOS a disk of its own.' Put the same words into the row in section 7 of the guide.
- **Test:** UNIT: the section with a stand-in blkid that finds only the old /boot: the message must name the partition as a possible rest and must not say 'nothing of it was changed'.
- **Seen in:** Ran the %pre-install section of image/installer/shared-efi.ks with a stand-in blkid that still finds the old /boot, and an EFI/fedora/bootuuid.cfg with its id: 'TGOS: another Linux on this PC (/dev/nvme0n1p5) starts from the same boot partition, and TGOS would replace its boot files.' and 'TGOS: nothing of it was changed. Give TGOS a disk of its own ..., or remove the other Linux first.', exit 1. The section looks only for the id, not for a system partition (lines 18-25), and it runs after the partitions have been made (its own comment, and the row in docs/install-and-recovery.md:737: 'TGOS's two new partitions are in the empty space already'). The screen does name 'remove the other Linux first', but not that the small partition is what is left of it. The guide's own way ('Delete all', lines 212-213) does not lead here. The file is identical in v0.1.10. No record names this state.

### IN-63 An SSD that has used up its rated life is not named: NVMe wear is read by nobody, SATA wear only where the maker set a limit

low, now and then, shown by a run, 0.1.10 has it

- **When:** An SSD after years of heavy writing: a SATA SSD with 99 percent of its life used, or an NVMe disk with 'percentage used' at 100 or more or with media errors, while the disk's own verdict is still 'passed'.
- **What happens:** An NVMe disk reports 100 percent used, or a SATA SSD without a wear limit reports 99 percent, while the disk's own verdict is still 'passed'. TGOS and the base say nothing until the disk calls itself failing or btrfs sees errors; many SSDs go on working long after that point.
- **Smallest repair:** Read `smartctl --json -H -A` of NVMe disks too (no raw commands needed) and the field endurance_used for SATA. Say once per disk at 100 percent, in calm words, that it has used the life its maker promises and that a copy of the files is wise.
- **Test:** UNIT: judge() with made-up reports of a worn NVMe disk, a worn SATA SSD and a new one, and that the notice comes once. Real hardware for a real worn disk.
- **Seen in:** Ran read_disk() of tgos-disk-health on a made-up SATA report with 99 percent used, wear attributes at 1 and 50 uncorrectable errors, exit status 0: verdict 'ok', reasons []. ata_disks() with an NVMe and a SATA disk: ['sda']. The base's smartd.conf is 'DEVICESCAN -H ... -n standby,10,q'. Correction 1: SATA SSDs whose maker set a limit for wear are told. The same report with attribute 202 at its threshold and exit status 32 gave 'warning', 'One of its health values has been past its limit'. Correction 2: NVMe's overall verdict also turns bad when the disk reports reduced reliability after media errors, not only for spare blocks, heat and read-only. Correction 3: in the version being built, read errors that reach a mounted btrfs are told on NVMe too (KI-425, D-395, error_counts()). KDE's own monitor (smart.so) has no text about wear either.

### IN-64 After a move to a larger disk the guide does not say how to use the added room

low, now and then, read in the code, 0.1.10 has it

- **When:** The disk is full, the player copies it block by block to a larger one, unplugs the old one as the guide says, and starts.
- **What happens:** A block-by-block copy keeps the partition and the btrfs at their old size, so the system still sees a full disk. The guide's row about the move ends with unplugging one disk.
- **Smallest repair:** Add the steps to that row after one VM run: make the last partition larger with parted, with an encrypted disk then `sudo cryptsetup resize`, then `sudo btrfs filesystem resize max /var/home`. A change of the notice is not needed.
- **Test:** VM: copy the 40 GB disk of an installed TGOS to one of 80 GB, start without the old one, follow the written steps, with and without encryption, and look at df and the next start.
- **Seen in:** docs/install-and-recovery.md:739 and docs/when-something-goes-wrong.md:344-345 stop at 'unplug'; a search for resize, growfs, growpart and 'larger disk' in docs, README.md, image and src finds no step for the person. Nothing in the base does it by itself: usr/lib/repart.d and etc/repart.d do not exist in the base, so systemd-repart has nothing to do. The base has parted, sfdisk and cryptsetup, but no growpart, sgdisk or graphical partition program among the ones looked for. v0.1.10 has the same row. That df stays the same after such a copy is known behavior and was not run.

### IN-67 No text says how to erase a TGOS disk before it is sold, given away or sent back

low, now and then, read in the code, 0.1.10 has it

- **When:** The player sells the PC, gives the old disk to somebody after moving to a new one, or sends a failing disk back to the shop. TGOS was installed without encryption, the usual choice.
- **What happens:** A player who sells the PC or replaces a disk finds only 'replace the disk' or 'erase it', without a way to do it and without the warning that deleting files or installing anew can leave old data readable. This holds for any system; TGOS only lacks the advice.
- **Smallest repair:** A short section 'Before you give a PC or disk away' on the help page: sign out of Steam, then erase the whole disk from another system or the installer stick with one tried command each for an SSD, a hard disk and an encrypted disk. Link it from the notice about a failing disk.
- **Test:** VM: follow the section word by word on a disk with a known text in a file, then search the whole disk for that text; the same with an encrypted disk.
- **Seen in:** grep for erase, wipe, sell, give away, warranty, sign out, blkdiscard and secure erase in README.md, docs/install-and-recovery.md, docs/when-something-goes-wrong.md, docs/known-issues.md and both release-criteria files finds no text about giving a PC or disk away. Nearest: docs/when-something-goes-wrong.md:332 ('Then replace the disk') and docs/install-and-recovery.md:739 ('erase it while it is connected to another system', without how); section 7.1 'What stays' is only about going back to Bazzite. Not in the known-case files either.

### IN-31 On PCs switched over from Bazzite, later changes of other registries' rules in policy.json never arrive

low, rare, shown by a run, 0.1.10 has it

- **When:** A Bazzite PC became TGOS with tools/switch-from-bazzite.py. Later an image changes /etc/containers/policy.json, for example because Universal Blue or TGOS changes a rule or a key path, or the person goes back to Bazzite.
- **What happens:** The switch tool writes the same rules as the image in another order, so /etc/containers/policy.json counts as changed by hand and every update keeps it. TGOS's own rule is still kept right at each start, but a changed rule for Universal Blue or another registry does not arrive, and K-14 (from 0.9 on) names the file as changed.
- **Smallest repair:** Let with_rule() in the switch tool put TGOS's rule first, so that the bytes equal the image's. Let tgos-update-rule write the image's exact bytes when the file has the same meaning as /usr/etc's.
- **Test:** UNIT: both writers on the base's policy.json, compare bytes; tgos-update-rule on a file with the same rules in another order. VM: switch a Bazzite, update to an image with one more rule, look for it in /etc.
- **Seen in:** Ran switch-from-bazzite.py install_rule(), update-source.py with_rules() and tgos-update-rule fix_policy() on the base's policy.json: 'bytes equal after switch: False same meaning: True', 'fix_policy -> (True, False)' (nothing written), 'bytes equal after tgos-update-rule: False'. With a later image that has one more rule: 'new rule there: False'. The order differs: the tool puts ghcr.io/mattgrass2001-bit last, the image first. Two points of the claim are wrong. TGOS's own rule and keys do follow each version (tgos-update-rule repair() and keys()), so the protection of TGOS's updates is not frozen, only the other registries' rules. And in the version being built K-14 does name the file: tgos-read-settings.sh compares /etc with /usr/etc and lists containers/policy.json as kind 'rights', src/tgos/policy/checks.py:1096-1111 shows the names. So every switched PC gets a K-14 warning for a file that nobody changed. ostree's merge itself was not run.

### IN-33 After a failed checksum, parts downloaded again into the same folder get another name, and the lines join the old ones

low, rare, shown by a run, 0.1.10 has it

- **When:** One of the four parts was cut short, so the check prints False. The guide says 'download the parts again'. The person does that in the same folder. Browsers do not overwrite: the new file is called '... (1).part1'. Then the two lines are pasted again.
- **What happens:** The browser saves the new file with '(1)' in its name, so the two lines join the old bad part again and say False or FAILED again. This needs a damaged part under its final name, which is rare because browsers keep a broken-off download under another name; for a missing part or a full disk an error text comes before the check.
- **Smallest repair:** Change the sentence to: delete the old parts and the joined file first, then download again, and do not use a file with (1) in its name. Name SHA256SUMS on the release page for finding the one bad part.
- **Test:** UNIT: a folder with a cut part1 and a good '(1)' copy: the documented lines fail, and after the new sentence's steps they pass. By hand once on Windows with Edge.
- **Seen in:** Ran the guide's Linux lines with small stand-in files: a cut 't.iso.part1' beside a good 't.iso (1).part1' gives 't.iso: FAILED', also after the new download; with a part missing, 'cat: t.iso.part3: No such file or directory' and then 't.iso: FAILED'. docs/install-and-recovery.md:150 has only 'download the parts again and do not use the file' and does not name SHA256SUMS; release/notes-0.1.10.md:67 on the download page does ('to find a part whose download broke off'). evidence/fixes/guide-join/review.md, point 9, notes that a browser may rename the parts and calls it optional. The Windows lines and a real browser were not tried. v0.1.10's guide has the same sentence (line 178).

### IN-38 Two disks of one model, one of them failing or a copy: no text says how to tell which one to pull

low, rare, shown by a run, 0.1.10 has it

- **When:** A PC with two disks of the same model, for example two 4 TB hard disks. One fails its health check, or btrfs counts errors on it. Or a disk was copied to an equal one.
- **What happens:** The notice names the model and a letter such as sda, which stands on no disk, and the help page has no step that leads from the letter to the disk. The person can pull or erase the wrong one of two equal disks.
- **Smallest repair:** Add one step to the help page: `lsblk -do NAME,MODEL,SERIAL,TRAN` or the program Disks shows the serial number of the named disk, and the same number is printed on its label. Say in the notice when two connected disks have the same model.
- **Test:** UNIT: messages() and tgos-twin-disk with two disks of one model and size name the step. Real hardware or VM: somebody else finds the named disk with the help page alone.
- **Seen in:** Ran messages() of tgos-disk-health with two disks of one model: 'The disk EXAMPLE HDD 4TB (sda) is failing ... Copy your files to another disk now, then replace this one.' Ran tgos-twin-disk with stand-ins: 'They're /dev/sda (EXAMPLE HDD 4TB, 4.0TB) and /dev/sdb (EXAMPLE HDD 4TB, 4.0TB).' The help page says only 'The notice names both by model and size'. Serial numbers stay out of notices on purpose (docs/decisions.md:8778). The base has GNOME's program Disks (gnome-disks, org.gnome.DiskUtility.desktop), but no text names it for this. v0.1.10 is weaker: its health notice gives only the model when there is one (line 333), and its notice about two copies only sda and sdb.

### IN-40 An older TGOS on a second disk can start instead of the new one, and nothing says that the PC has two installations

low, rare, shown by a run, 0.1.10 has it

- **When:** The player buys a new SSD, installs TGOS on it from the ISO, and leaves the old disk with the old TGOS in the PC. Later a firmware update, an empty mainboard battery or a wrong choice in the boot menu starts the old disk.
- **What happens:** TGOS was installed anew on a second disk and the old TGOS disk stayed in the PC; after a change of the boot order the old one starts. The person sees old files and settings, and no notice or help entry names this state.
- **Smallest repair:** Add a short help entry, 'My files are from last year': another disk with an older TGOS has started; choose the other disk in the firmware's boot menu, and erase or unplug the old one. A login notice can wait.
- **Test:** VM: two disks with one installation each, change the boot order, and look at what the desktop says; UNIT for tgos-twin-disk if a notice is added.
- **Seen in:** Ran a copy of image/files/usr/libexec/tgos/tgos-twin-disk with stub findmnt and lsblk: two installations with different /boot ids give no output, rc=0; a copy with the same id gives 'Two disks hold the same TGOS'. That is by design (its lines 9-13, D-195). No entry in docs/install-and-recovery.md section 7 or the help page names two separate installations. v0.1.10 decides by /boot's UUID too. Overdrawn: nothing is lost, both disks keep their files; it needs an old disk that was left in and a changed boot order; and the old system still has its daily update, so it does not stay old for long once it runs.

### IN-44 When a later shim has only Microsoft's signature of 2023, the Windows pre-check would still say OK on a PC with only the certificate of 2011

low, rare, shown by a run, 0.1.10 has it

- **When:** Fedora ships a shim that is signed only under Microsoft's 2023 certificate, because Microsoft no longer signs under the one of 2011. A PC whose firmware has only the 2011 certificate runs tools/check-windows-pc.py, gets OK, and starts the stick of a new TGOS.
- **What happens:** This cannot happen with today's shim. Once Fedora ships a shim signed only under the 2023 certificate and TGOS takes it, a PC without that certificate still gets 'OK' for its keys, with only an INFO line that a future shim may not start, and then its firmware refuses the stick.
- **Smallest repair:** One unit test that compares THIRD_PARTY_CAS with 'microsoft_signed_under' of the image's shim in the reference list, and a check in lab/image-iso.sh that the ISO's shim is in that list with the same signatures.
- **Test:** UNIT: change the recorded signatures of the image's shim to 2023 only; the test has to fail until the pre-check asks for that certificate.
- **Seen in:** Own run of the pre-check's assess() on the lab's log with only the certificates of 2011 in db and KEK: 'OK | Secure Boot keys | the firmware accepts Microsoft's key for other systems, which signed TGOS's first boot program'. The same output also says 'INFO ... a future shim may not start here while Secure Boot is on' and, at the end, 'That does not stop TGOS today, but Windows Update adds them on most PCs ... look for a BIOS update'. Today the OK is right: the shim 16.1-7 has both signatures. Overdrawn: the image's build stops at a shim that is not in data/reference/shim-allowlist.json (lab/image-build.sh:248-271), and that list records 'microsoft_signed_under' for each shim. But nothing ties the list to THIRD_PARTY_CAS (tools/check-windows-pc.py:48), the digest that is compared does not cover the signatures, and lab/image-iso.sh:277-279 only prints the version of the ISO's own shim. v0.1.10 has the same line (its line 45).

### IN-46 write-usb.ps1 prints nothing on the screen, neither progress nor the reason of a failure

low, rare, shown by a run, 0.1.10 has it

- **When:** The person uses the project's own tool on Windows, as the guide offers, with the name of the ISO as it stands in the folder, or with a stick that has no serial number.
- **What happens:** All messages go into the log file, so a run that works looks like a run that hangs, and a failure ends without a word and with exit code 1. In the failures seen, nothing on the stick was changed.
- **Smallest repair:** Let Say also print each line with Write-Host, and end with 'The stick is ready' or 'Nothing was written, because ...'. Turn -Iso and -Log into full paths with Resolve-Path at the start.
- **Test:** UNIT with pwsh and -TestFile: a relative name, a wrong checksum and an empty serial each show their reason on the screen. Windows PowerShell 5.1 on a real Windows: one full run with a stick.
- **Seen in:** Ran tools/write-usb.ps1 with PowerShell 7.4.6 on Linux and -TestFile. After a change into the folder, with only the ISO's name: exit 1, screen empty, the log has 'RESULT: FAIL: Exception calling "OpenRead" ... Could not find file'. A wrong checksum: exit 1, screen empty, the reason only in the log. An empty serial: 'Cannot bind argument to parameter 'ExpectSerial' because it is an empty string'. The test drive stayed untouched. The writing itself was not run, because CreateFile needs Windows; Say (line 19) writes only to the log, so a run that works prints nothing either (read). The relative name fails only where PowerShell was started in another folder than the current one, which is usual after 'run as administrator'. The guide names Fedora Media Writer first and this tool second, and the tool is not among the release's files as the guide describes them. v0.1.10 has the same file.

### IN-48 When the request for the kernel's key cannot be stored, the installer's last page says nothing

low, rare, shown by a run, 0.1.10 has it

- **When:** Secure Boot is on, and `mokutil --import` fails during the installation because the firmware does not store the request, for example with a full variable memory.
- **What happens:** With Secure Boot on and a failing `mokutil --import` the installer writes a warning into a log and restarts without its page about the blue screen. The first start then stops at 'bad shim signature', after which TGOS's boot menu entry opens by itself and leads to the key on the disk.
- **Smallest repair:** Give the page a third case: Secure Boot on, key neither trusted nor requested. Let the %post write its result into a file, and show the steps of 'Enroll key from disk' (section 7.2) before the restart.
- **Test:** UNIT: SecureBoot=1, no MokNew and the 'could not queue' result must give a page, and an already trusted key must give none. VM: an installation from the ISO with a nearly full variable store, followed through the blue screen.
- **Seen in:** Ran the first %post of image/installer/interactive.ks with a mokutil that fails: 'TGOS: WARNING: could not queue the MOK enrollment ...', exit 0. Ran kernel_key.py on made-up firmware files: key_is_queued False, secure_boot_off False, secure_boot True, so gui/spokes/kernel_key.py refresh() ends in 'nothing to say'. Overdrawn: the start is not a dead end since 0.1.8. The installer writes the key file and the boot menu's entries itself (second %post of interactive.ks; protected-kargs.ks, tgos-ks-bootentries), src/tgos/bootentries.py _key_entry sets the fallback, and the same state with a dropped request was seen in a VM (evidence/fixes/real-pc/menu/README.md:58, 'the entry opens by itself, the key is enrolled from disk, the TGOS kernel starts'). Steps are in section 7.2 of the guide and on the help page. The text installer shows its page before the installation whenever Secure Boot is on. v0.1.10 has the same code. Not settled: whether MokManager can store the key when the firmware's memory is full.

### IN-49 If the firmware's variables cannot be written, the installer makes no boot entry and does not say so

low, rare, shown by a run, 0.1.10 has it

- **When:** The firmware's variables cannot be written from Linux: efivarfs is read-only or empty, for example when the kernel runs without the firmware's runtime services. Windows is on the PC too.
- **What happens:** bootupd skips the firmware entry and reports success, so after 'Complete!' the PC can start Windows again as if nothing had been installed. Choosing TGOS's disk in the one-time boot menu starts it, and shim then makes the entry, but the guide's row 'Windows starts instead of TGOS' speaks only of an entry 'Bazzite' that is not there.
- **Smallest repair:** Add one sentence to that row: if there is no entry 'Bazzite', choose the disk with TGOS in the one-time boot menu. A check after the installation that says so on the page before the restart would be better.
- **Test:** UNIT: the new check with an empty efivars folder and with entries that do not name the new EFI partition. VM: start the installer with efi=noruntime on the kernel's line and look at the last page and the next start.
- **Seen in:** Ran the base's bootupd in a private overlay of the base with an empty /sys/firmware/efi/efivars, a stand-in efibootmgr, and ext4 in place of FAT: 'bootupctl backend install --auto --write-uuid --update-firmware' ends with 'bootupctl exit code: 0', efibootmgr was never called and the entries stayed as they were; without -v no word says so. Its binary holds 'Skipped EFI variables update: efivars not writable or empty'. Anaconda stops only on an exit code other than 0 (installation.py:620-635). No %post section or page in image/installer looks at the entries, and kernel_key.py then logs 'nothing to say'. Mitigation: the EFI partition also got EFI/BOOT/BOOTX64.EFI and fbx64.efi, shim's fallback, which makes the entry when the disk is chosen in the firmware's boot menu (records E-451, E-452, VIRTUAL).

### IN-55 A restart while Homebrew is unpacked at the very first start leaves it broken for good, without a message

low, rare, shown by a run, 0.1.10 has it

- **When:** The very first start copies Homebrew's 6,196 files into HOME/linuxbrew. A restart by the person, a power loss, a full disk or the hardware setup's own restart in the same start stops that copy. A HOME/linuxbrew kept from another Linux with another owner has the same effect.
- **What happens:** The first start is cut off in the seconds in which the base copies Homebrew into HOME/linuxbrew. The half copy belongs to root, brew-setup.service is skipped at every later start because the folder exists, and `brew` never appears; TGOS's daily service calls that 'nothing to do'.
- **Smallest repair:** A drop-in for brew-setup.service that first deletes HOME/linuxbrew/.linuxbrew when /etc/.linuxbrew is missing and the folder belongs to root, in place of the condition on the folder. Let tgos-homebrew-update name a folder that is root's as damaged.
- **Test:** UNIT: the unit's commands with the real archive in a folder, the copy ended by SIGTERM, then the conditions and commands once more. VM: `systemctl reboot` while brew-setup.service is active in the first start.
- **Seen in:** Ran the copy step of the base's brew-setup.service with the real homebrew.tar.zst and ended it with SIGTERM after 0.15 s: 'cp ended with 143', 1601 of 5367 files there, no bin/brew. Then systemd-analyze condition: 'ConditionPathExists=!.../.linuxbrew failed'. tgos-own-homebrew as account 1000: exit 1. tgos-homebrew-update: 'Homebrew is not there, or belongs to another account than number 1000: nothing to do', exit 0. No other unit or program of the base or TGOS repairs the folder. The window is short: the whole copy (229 MB) took under a second here. bazzite-hardware-setup restarts only on PCs that need extra kernel parameters or hibernation, and after a slow `rpm-ostree kargs`. /etc/.linuxbrew is written last and is not what blocks here; the folder is.

### IN-60 The disk PIN is typed with the desktop's keyboard layout and asked for with the installer's, and nobody says so

low, rare, shown by a run, 0.1.10 has it

- **When:** The installer's keyboard page stayed on the language's usual layout, or the person changed the layout later in System Settings. In Konsole they set a PIN with letters, or with digits on a layout whose digits need Shift.
- **What happens:** Somebody changed the keyboard layout in System Settings after the installation, then sets a PIN with letters, or with digits on a layout that needs Shift for them. The start uses the installer's layout, so the right keys give a wrong PIN and count in the security chip; the passphrase still opens the disk.
- **Smallest repair:** Add one sentence to with_pin(): the start uses the keyboard layout chosen at the installation (name it from vconsole.keymap), so take a PIN whose keys are the same there. The help page can say the same.
- **Test:** UNIT: a stand-in /proc/cmdline with vconsole.keymap=us; the text has to name it. VM: the disk-unlock case with another layout on the desktop.
- **Seen in:** Own run of disks() and with_pin() from image/files/usr/libexec/luks-enable-tpm2-autounlock with a stand-in command line 'vconsole.keymap=us' and a kxkbrc with 'fr': it prints 'Six digits or more; letters work too', and 'names the layout: False'. The installed system has vconsole.keymap on the kernel's line (evidence/M4/0.1.10/cases/release-build/a-german-keyboard-and-an-encrypted-disk.txt), and the keys of a wrong layout do not open the disk (E-361). Neither the program nor docs/when-something-goes-wrong.md:261-282 names the layout. Eased: the guide has the person set and try the right layout first in the installer (docs/install-and-recovery.md:181-183), the desktop starts with that one, and the passphrase still opens the disk. 0.1.10 has Bazzite's program of the same name, which offers a PIN and says nothing about the layout either. Not run: a start with two layouts.

### IN-62 boot-windows takes the Windows entry with the lowest number, also one of a disk that is gone

low, rare, shown by a run, 0.1.10 has it

- **When:** The firmware lists 'Windows Boot Manager' twice: Windows was reinstalled or moved to a new disk and the old entry stayed, or two Windows disks are in the PC. The person types `boot-windows`, as the guide recommends.
- **What happens:** With two 'Windows Boot Manager' entries in the firmware, `boot-windows` sets the next start to the first one listed and restarts, also when its partition no longer exists. The PC then most likely comes back to TGOS or starts the other Windows; the firmware's own boot menu still works.
- **Smallest repair:** One sentence in the guide is enough: if `boot-windows` comes back to TGOS, use the firmware's one-time boot menu. Better is a TGOS version of the script that skips entries whose partition is not there and follows BootOrder.
- **Test:** UNIT: the script with a stand-in efibootmgr with two Windows entries, the first with a partition id that does not exist. VM: OVMF with such a dead entry.
- **Seen in:** Ran base usr/bin/boot-windows with stand-ins for efibootmgr, sudo and reboot. The list had Boot0001 'Windows Boot Manager' on a partition that is gone and Boot0003 on the present one, with BootOrder 0004,0003,0001. Output: 'BootNext set to 0001', then the restart. Line 4 takes the first match (`head -n1`), and nothing looks at the boot order or the partition. What the firmware does with a dead entry was not seen. docs/install-and-recovery.md:99-105 recommends the command, marks it [UNTESTED] and names the firmware's one-time boot menu as the other way. 0.1.10 is built on the same base, 45.20261221.

### IN-65 Neither the Windows pre-check nor the installer says that the chosen disk already reports its own failure

low, rare, read in the code, 0.1.10 has it

- **When:** The person follows 'a second disk for TGOS is the easiest way' and takes an old spare disk whose own health check has failed for months, or that has many damaged spots.
- **What happens:** TGOS installs on a disk whose own health check has failed, without a word. The first notice comes at the first login, from TGOS for SATA disks in Protected Gaming Mode or from KDE's disk monitor otherwise; Fedora's installer does not look either, so this is a missing help and not a fault.
- **Smallest repair:** One sentence in section 1 of the guide: do not take an old disk that Windows or its maker's program calls unhealthy. Optional: a %pre section that runs 'smartctl -H' on each disk with a short time limit and names a failing one.
- **Test:** UNIT: the new section with a stand-in smartctl that answers FAILED, one that hangs and one that answers PASSED. VM: the same stand-in in the installer's product.img.
- **Seen in:** tools/check-windows-pc.py collect() reads the TPM, the log, the registry and graphics names, no disk; grep for smartctl or SMART in image/installer's .ks and .py files: nothing. smartmontools is in the installer's own list (bib-defs/fedora/imagetypes.yaml:2946 in bootc-rpm-installer; line 21, which the claim names, is an exclude list of another image). The claim about the first word is overdrawn: the base has KDE's disk monitor (usr/lib64/qt6/plugins/kf6/kded/smart.so with kded-smart-helper), which tgos-disk-health's text says stays in use for NVMe disks and in General mode, and the version being built also tells of btrfs error counts. No stand-in was run. The same in v0.1.10.

### IN-66 A PC name of 20 letters or more is replaced by 'bazzite' without a word

low, rare, shown by a run, 0.1.10 has it

- **When:** The person gives the PC a name such as annas-gaming-computer, in the installer or with hostnamectl. The hardware setup then runs: at the first start, and again after an update with a newer setup or Fedora version.
- **What happens:** The base's hardware setup renames a PC whose name has 20 letters or more to 'bazzite', at the first start and again after some updates. Only the PC's name on the network changes; nothing tells the person.
- **Smallest repair:** In build.sh, beside the change of the same script, raise the limit from 20 to 64, which is what distrobox itself needs, and stop the build when the line is not found. Correct the sentence in docs/linux-annoyances.md:244.
- **Test:** UNIT: run the changed script's part, as tests/test_framework_keyboard.py does, with a stand-in `hostname` of 20, 63 and 70 letters.
- **Seen in:** Ran the lines of base usr/libexec/bazzite-hardware-setup:324-329 with a real host name in its own namespace and a stand-in hostnamectl: 19 letters, nothing; 'annas-gaming-computr: 20 letters' gives 'hostnamectl set-hostname bazzite'; 21 letters the same. build.sh:171-184 edits this script for another line and leaves this one. It runs again when the setup's version, the image's name or branch, or Fedora's version changes (lines 31-37). distrobox-create in the base refuses only over 64 letters (line 509), so the limit of 20 is far too strict. image/files/usr/lib/NetworkManager/conf.d/90-tgos-hostname.conf:6 and docs/linux-annoyances.md:244 say that a chosen name stays. The guide tells people to leave the installer's name page alone.

### IN-68 A copied btrfs drive gets the same old disk warning at each start on which both drives are mounted

low, rare, shown by a run, new since 0.1.10

- **When:** A btrfs drive that once had errors was copied block by block, often because it had errors. Both are connected and both get mounted, for example the copy is opened in the file manager after each start.
- **What happens:** A btrfs drive that once had errors was copied block by block, and the copy is mounted while the original is mounted too. Linux gives the copy a new id each time, so the notice 'Some data from the disk ... came back damaged' comes at every such start and names the new disk, and the limit of once in seven days does not hold.
- **Smallest repair:** Where the file temp_fsid says 1, use metadata_uuid together with the disk's model or serial number as the key. Or leave such a file system out.
- **Test:** UNIT: errors() with a made-up /sys tree whose id changes at each start and temp_fsid 1; one notice at most in seven days. VM: two disks with one image.
- **Seen in:** Own run on Linux 6.18 with two loop devices, one a copy of a btrfs that had been damaged on purpose: in three rounds of mounting both, the first kept its id 058d3615..., and the copy had temp_fsid=1 with a new id each time (7ea33545..., bc087e34..., 26041bf8...), each with corruption_errs 3; metadata_uuid and the label stayed the same. Own run of errors() over four made-up starts, with a new id for the copy at each: the notice about the copy came at every start, and the note had 5 entries at the end. error_counts() takes the folder's name in /sys/fs/btrfs as the key (tgos-disk-health:395-412). v0.1.10 has no errors(). D-395 and evidence/disk-errors/README.md do not name the case; tgos-twin-disk looks only at /boot's id. Not run on TGOS's own kernel 7.3.9.

### IN-69 Windows' own loader in EFI/BOOT stops GRUB updates on firmware without Microsoft's 2023 certificate

low, rare, shown by a run, 0.1.10 has it

- **When:** TGOS shares the EFI partition with Windows. The PC's firmware does not have the certificate Microsoft UEFI CA 2023. Windows' setup, a repair or bcdboot writes Windows' own loader to EFI/Boot/bootx64.efi, over TGOS's. Then a TGOS version with a newer GRUB arrives.
- **What happens:** TGOS shares the EFI partition with Windows, the firmware lacks the 2023 certificate, and something has put Windows' loader at EFI/BOOT/bootx64.efi: TGOS leaves the update to bootupd, which refuses it, so a newer GRUB does not arrive. The service fails at each start and SB-5 warns, until the certificate is in the firmware, which Windows Update adds on many such PCs.
- **Smallest repair:** Let the script write one line to the journal that names the file that differs, and let the guide's row for SB-5 say that Windows Update or a firmware update with the 2023 certificate is the way when the warning stays. The rule itself can stay as it is.
- **Test:** UNIT: the stand-ins of tests/test_boot_loader_update.py with another EFI/BOOT/BOOTX64.EFI and a newer GRUB: the call stays 'update' and the output names the file. VM with the 2011 certificates only: replace that file, start twice, read `bootupctl status` and SB-5.
- **Seen in:** Ran tgos-boot-loader-update with the stand-ins of tests/test_boot_loader_update.py and a newer GRUB. Control: ['update --skip-ms-2023-cert-check']. With another file at EFI/BOOT/BOOTX64.EFI: ['update'], the path that bootupd 0.3.2 refuses with Secure Boot on and without Microsoft's 2023 certificate (src/secureboot.rs:52-69, read; KI-260). It is the safe side on purpose: test_a_shim_file_on_the_partition_that_differs_is_left_to_bootupd has this very file, and D-217 says 'In every other case ... bootupd decides'. The advice is not useless: where the certificate is missing, SB-5's detail says why bootupctl refuses and that Windows Update adds the certificate on many PCs that also run Windows (src/tgos/policy/checks.py:2248-2256). NOT MET follows only with a GRUB whose listed flaws have a day of refusal; a PC that already got the GRUB of 0.1.10 loses nothing until a later one is listed. That Windows writes its loader there again was not shown. The script is identical in v0.1.10.

### IN-70 When the firmware's revocation level rises, the installer stick can be refused like the installed system, and no text says so

low, rare, read in the code, 0.1.10 has it

- **When:** The person keeps the stick from the installation. Years later a newer shim or a Windows update has raised the revocation level (SBAT) in the firmware. TGOS does not boot, and the guide says to start the stick.
- **What happens:** If a later shim or Windows update stores a higher revocation level (SBAT), shim refuses the GRUB on an older stick, and the rescue that the help page describes stops before its menu. Today every TGOS stick has the same GRUB generation as the installed system, so KI-211 would hit both at once.
- **Smallest repair:** Add to KI-211 that the stick is refused too. Add to the rows 'Nothing boots' and 'Nothing starts at all': if the stick stops with 'Verification failed', make a new one from the newest release; this helps once Fedora's GRUB has the higher generation.
- **Test:** VM with Secure Boot: store SbatLevel 2025112400 in the variable store, start the oldest and the newest ISO, and take pictures of the message.
- **Seen in:** Read, not run. The ISOs of 0.1.7 and 0.1.10 carry shim 16.1-7 and Fedora's GRUB 2.12-83 and 2.12-84 (installer-rpm-signatures.txt), and KI-211 says that both declare grub,5. shim's SbatLevel_Variable.txt asks for grub,6 from level 2025112400 on and grub,7 from 2026092500 on. With such a level in the firmware shim refuses the stick's GRUB: it prints 'Verification failed' (pe.c:594) and starts MokManager (shim.c:447-449), so the message is not the one in the claim. KI-211 names this risk for the installed system and gives 'switch Secure Boot off' as the way out; it does not say that the stick fails too. The help page says to start the stick with Secure Boot on. A stick from the newest release is refused as well as long as Fedora's GRUB declares grub,5, so the claim's advice helps only later. v0.1.10 has the same text.

### IN-71 The installer accepts a root password without any user account

low, rare, read in the code, 0.1.10 has it

- **When:** On the installer's overview the person sets 'Root Account' and does not open 'User Creation'. The orange signs go away, and the installation can start.
- **What happens:** The person fills in only 'Root Account' on the overview and starts the installation, although the guide says to leave it alone. TGOS is then installed without a normal account, and no program makes one at the first start; what the login screen offers was not seen.
- **Smallest repair:** Add one line to image/installer/product/etc/anaconda/conf.d/90-tgos.conf, `hidden_spokes = PasswordSpoke`, as Fedora's own KDE profile hides that page. Then only 'User Creation' can make the page complete.
- **Test:** VM: the ISO with that line; the overview has no 'Root Account', the installation cannot start without an administrator, and text mode too. Before it: install with only a root password once and take a picture of the login screen.
- **Seen in:** Anaconda 45.30 pyanaconda/ui/gui/spokes/root_password.py: mandatory is 'not CheckAdminUserExists()' and completed is IsRootPasswordSet; user.py:463-508 has the same rule. evidence/fixes/hands-on/interactive-iso-review.md:40 ran these rules with the real UsersService: 'only a root password = can start'. image/installer/product/etc/anaconda/conf.d/90-tgos.conf sets only password_policies; org_tgos_user_password's _without_password() looks only at users who exist, and only in text mode. The base has no plasma-setup or initial-setup unit, and bazzite-user-setup:3-6 ends for numbers below 1000. docs/install-and-recovery.md:222 says to leave Root Account alone. What the login screen shows was not seen. Fedora's own profiles fedora-kde.conf and fedora-workstation.conf hide this page (hidden_spokes with PasswordSpoke).

### IN-72 Each account's first login turns network time on again and, where Tailscale is in use, hands its control to that account

low, rare, shown by a run, 0.1.10 has it

- **When:** The first person uses Tailscale without sudo, or has switched off the automatic time. A second account, also one without administrator rights, logs in for the first time. The same happens at each account's first login after a newer Bazzite user setup.
- **What happens:** Bazzite's setup at the first login runs a root script that asks nobody. It switches network time on for the whole PC and makes the account that logs in Tailscale's operator, in place of the one before; the same happens after a newer setup version or a new Fedora.
- **Smallest repair:** Replace the base's script in the image with one that sets the operator only when none is set and leaves the time setting alone after the PC's first account. Otherwise add the network time to the recorded limit.
- **Test:** VM: network time off, a Tailscale operator set, a second account without administrator rights logs in; `timedatectl` and Tailscale's operator must be as before.
- **Seen in:** Ran the base's usr/libexec/bazzite-privileged-user-setup with stub programs and the name 'child': 'RAN timedatectl set-ntp true' and 'RAN tailscale set --operator=child'. usr/libexec/bazzite-user-setup keeps its version file in each account's home folder and calls the script with pkexec; org.bazzite.privileged.user.setup.policy says yes to any, inactive and active. No rule of TGOS changes that (49-tgos-ask-first.rules does not name it). The Tailscale half is on record as an accepted limit: evidence/fixes/ask-first/README.md:61 and image/build/polkit-asks-nobody.txt:20-22, and Tailscale is off until the owner switches it on. New is only the network time, which is on by default (chronyd is enabled), so it matters only to somebody who turned it off on purpose. v0.1.10 is built on the same base version.

## Checked, and nothing to do

- IN-45 A newer Fedora installer could drop TGOS's page about the blue screen without stopping the ISO build (covered): KI-52 and D-087 name the consequence and accept it: 'an installation by a person shows no blue-screen answers (the guide still has them, 7.2)'. evidence/fixes/anaconda-flags/README.md says 'The ISO's Anaconda comes from Fedora's current updates when the ISO is built (KI-40), so a newer Anaconda can arrive without a change in TGOS'. Read and right in the claim: lab/image-iso.sh:54 uses updates/45 a
- IN-30 TRIM on an encrypted SSD: the installer already allows it in the disk's own header (handled): Read, a chain without a run of the whole. The ISOs of 0.1.7 and 0.1.10 carry anaconda-core-45.30-1 (installer-rpm-signatures.txt). Anaconda 45.30 sets `blivet_flags.discard_new = True` (pyanaconda/modules/storage/initialization.py:55), takes luks2 by default (data/anaconda.conf:224) and requires python3-blivet >= 3.14.1 (anaconda.spec.in). blivet 3.14.0, formats/luks.py:478-482, then stores the fl
