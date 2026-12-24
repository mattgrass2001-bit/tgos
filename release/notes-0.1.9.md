TGOS 0.1.9 is a research prototype: a Linux gaming system built on Bazzite, made to meet the platform requirements that anti-cheat vendors publish, legitimately. Read the [README](https://github.com/mattgrass2001-bit/tgos#readme) and the [install guide](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/install-and-recovery.md) before you install it. Use a spare PC: the installation erases the disk you choose unless TGOS goes into free space next to Windows.

**What was tested.** The results of 0.1.9's release run in lab VMs with a virtual TPM (VIRTUAL) are in its summary ([judged results](https://github.com/mattgrass2001-bit/tgos/blob/main/evidence/M5/0.1.9/judged-stages.txt), [E-286 in the log of experiments](https://github.com/mattgrass2001-bit/tgos/blob/main/DEVELOPMENT.md)). This ISO was installed by hand once on an empty disk in a lab VM before it was published (E-286, VIRTUAL): the installation, the kernel key's enrollment, `tgos status` and an attestation (`met_on_virtual_tpm`, as a VM must give) passed. No real PC has been installed from it yet. The development PC, updated from 0.1.8 to the published 0.1.9, started it twice in Protected Gaming Mode; `tgos status` and an attestation gave `met` both times (E-492, PHYSICAL, [record](https://github.com/mattgrass2001-bit/tgos/blob/main/evidence/M5/0.1.9/real-pc/README.md)). What is shown, and at which level, is in [docs/status.md](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/status.md). The known issues of this version and of its installer are in [docs/known-issues.md](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/known-issues.md).

**What changed since 0.1.8.** The level after each point says how far it was tried. UNIT: tests and build checks only, nothing booted. VIRTUAL: seen in a lab VM. PHYSICAL: seen on one real PC, the development PC. **[UNTESTED]**: nobody has tried it.

**Going back from a bad update, and power outages**

- `ujust tgos-updates back` goes back to the version before with one command, and updates skip only the version you left. `ujust tgos-updates status` says what updates do on this PC and changes nothing (D-085, D-111; `back` VIRTUAL, `status` UNIT).
- A version whose starts stop before the start-up check, for example at a hang or an emergency shell, is left after four starts and the one before starts. A kernel panic before that check restarts the PC after 30 seconds (D-112, D-113, D-130, D-135; UNIT, parts VIRTUAL; other hangs **[UNTESTED]**).
- Power outages during the way back, also several in a row, should end in a version that works. A PC on which no version passes the check stays in one that can be used (KI-207 to KI-209, KI-227, D-176; UNIT, GRUB's part VIRTUAL; a whole run with power outages **[UNTESTED]**).
- When `/boot` or the disk is full and an update cannot be written into the boot menu, the login notice, the page Updates and `ujust tgos-updates status` now say so, with the reason, instead of loading the same update every day (KI-250, D-210; UNIT with the image's real programs). While an update waits for its first good start, the boot menu's entry that helps with the kernel's key now opens by itself after both versions, for example after a BIOS update that forgot the keys (KI-251, D-211; VIRTUAL).
- A completely full disk no longer makes the start-up check fail, so it no longer sends the PC back to the version before (KI-252, D-212; UNIT, **[UNTESTED]** on a PC).
- A shutdown during an update no longer brings a skipped version back, and the start-up check's own tool no longer undoes `back` (KI-55, KI-116, D-086, D-089; VIRTUAL).

**Updates on PCs with added packages, and who may change them**

- On a PC with packages added by `rpm-ostree install`, a version that fails its start-up check can be taken back again. If GRUB had to fall back, the version that works becomes the default (KI-186, KI-192, D-158, D-162; VIRTUAL, with SELinux enforcing). This works from 0.1.9 on; see below for the update from 0.1.8.
- An added package or a kernel setting no longer pushes the older version off the PC: it stays as a third line in the boot menu until the next update, if there is room (KI-180, KI-181, D-157; VIRTUAL, **[UNTESTED]** on a PC). Such a PC also gets a new version's kernel settings without a false error message (KI-165; UNIT).
- A program on the desktop now needs an administrator's password to change what the next start runs with `rpm-ostree`, or to stop root's update. The update keys and the update rule are put back at every start (KI-96, KI-100, KI-101, D-071, D-072; UNIT).
- A daily update that was put off, for example during a download, is tried again after an hour. There is now a written way to change the update signing keys (KI-188, D-163, D-177; UNIT, test keys only; no key was ever changed).

**The start of Protected Gaming Mode, and what it measures**

- TGOS now builds its own start image (initramfs). It requires a check of the system's files (fs-verity) once a program in the background has given it to every file, and reports which system it started. So the first start of 0.1.9 does not require it yet; an update that is loaded later gets its mark while it waits for the restart (D-214, KI-254; VIRTUAL). A start that cannot go on restarts instead of freezing or opening a root shell (D-115, KI-151, KI-152; earlier builds VIRTUAL, the root shell fix UNIT). The reported system is shown and not counted (check K-11, D-121). 0.1.9 was built before its own system could be on the list that K-11 and K-13 compare with, so on 0.1.9 itself `tgos status` shows K-11 as failed and K-13 as unknown. Neither changes the verdict.
- **The first start of 0.1.9 can have some slow minutes.** Two minutes in, that program goes through every file of the system, once. On the development PC (NVMe SSD) it took 35 seconds (PHYSICAL). In VMs it took 2 to 13 minutes, and logins meanwhile took 3 seconds instead of a quarter, at worst 46 (KI-270; VIRTUAL). A hard disk was not measured **[UNTESTED]**. Start a game after it has finished: `systemctl status tgos-verity-migrate` then says "inactive (dead)". A restart in between is safe, and the work begins again at the next start.
- The lock that keeps programs from switching off the IOMMU's protection is now set before the real system starts, and the Protected Gaming Mode entry no longer takes systemd credentials from the firmware or a virtual machine (D-129, D-122; VIRTUAL; **[UNTESTED]** on a PC).
- New check K-12 names kernel modules that were loaded and are not the release's own, and can name a module that a release withdrew. It is shown and not counted (D-133, D-134; UNIT, no start with the new setting **[UNTESTED]**).
- New check K-13 reads what was in force at the start (lockdown, module signatures, kexec, IOMMU, and the devices of IOMMU groups that do no translation). It is shown and not counted. An AMD APU's GPU on Linux 7.4 and later is exempted as IO-1 exempts it (D-180, D-216, KI-210; UNIT; the first version of the measured word was seen in a lab VM, VIRTUAL; the version that 0.1.9 measures was seen on the development PC, PHYSICAL, but K-13 could not judge it there).

**Attestation and the verifier**

- On a Protected Gaming Mode start the verdict now needs the kernel and initrd of a published release (check K-10), and it refuses the known ways around that through GRUB (D-106, D-124, D-125, KI-147, KI-149, KI-150; UNIT; K-10 passed on the development PC, on 0.1.8 and in both starts of 0.1.9, PHYSICAL; no failing case on a real PC).
- Signed attestation results now carry TGOS baseline 1 (`verdicts.tgos_baseline_v1`) beside the EAC v2 verdict: 19 checks that must pass on a basis the TPM binds. `tgos verify-result --require-baseline 1` asks for it, and `tgos attest` prints it. The verdict and the exit codes are unchanged (D-215; UNIT, not seen on a PC or in a lab VM).
- A relying party can require the verdict or single checks, and refuse an older release. An empty expected value is no longer skipped (`tgos verify-result --require-met`, `--require-pass`, `--require-min-release`; D-128, D-131, KI-137; UNIT).
- `tgos attest` no longer sends firmware data that names the PC, and signed results hide file-system identifiers (D-181; UNIT, **[UNTESTED]** on a real firmware log).
- Other verifiers can check TGOS's evidence with tpm2-tools and OpenSSL alone: tools/evidence-files.py and tools/check-evidence-files.py (D-218). The check shows that the files agree; only a credential activation shows that a TPM made the quote.
- Signed attestation results no longer carry the TPM's clock or its reset and restart counters, the boot digests over PCR 0 to 9, or the subjects of the EK certificate and of CA certificates the TPM supplied, so two services that each get a result cannot link the PC through them. In place of the counters a result carries `quote.counters_tag`, which differs between verifiers and changes when the TPM is reset or the PC resumes from sleep (D-184; UNIT, not seen on a PC or in a lab VM).
- An old result, one dated in the future or one from a PC whose TPM stopped answering no longer counts. A verifier that cannot write gives no result and limits its disk use. The agent checks who owns a local verifier before it sends anything (D-070, D-108, D-175, KI-200 to KI-206; UNIT).

**Firmware and TPM checks**

- A boot program on Microsoft's list of revoked programs (dbx) now fails check K-1 (D-078; UNIT). `tgos status` and the dashboard also show how the firmware's own list compares, and whether it has Microsoft's 2023 certificates; these two are not part of the verdict (D-080, D-081; UNIT).
- The verifier refuses TPM certificates that their makers revoked, keys with the ROCA weakness and elliptic-curve attestation keys. A known test platform key gives a warning (D-117 to D-120; UNIT).
- One TPM now has one identity at a verifier, and the checks of TPM certificate chains are stricter or corrected in several places (D-123, D-105, D-044, KI-91; UNIT).

**The installer ISO**

- The installer now has the firmware for AMD, Intel and NVIDIA graphics cards and for MediaTek Wi-Fi (KI-06, KI-118, D-114; an unattended install VIRTUAL, **[UNTESTED]** on a real PC).
- With Secure Boot off, the installer says how to turn it on without locking TGOS out. An installation that stops puts Windows' time back into the clock chip (E-137, KI-51; UNIT).
- The installer stops with a clear message when the EFI partition it shares with Windows has less than 30 MB free, and an update of the boot loader is put off when it does not fit there (KI-230, D-179; VIRTUAL with the real ISO, **[UNTESTED]** on a PC).
- Two smaller faults are fixed: the copy of the kernel key, and pages lost when the Fedora installer renames a setting (KI-52, KI-93, D-087; UNIT).

**Games and launchers**

- `tgos games` and the dashboard now find games from Epic's launcher, Lutris, GOG, Bottles, Faugus Launcher, itch and more, not only Steam and Heroic (KI-70, D-200, D-201; UNIT; Fortnite in Epic's launcher PHYSICAL; most other launchers' real files were never read, KI-240).
- The game list has 124 titles. `tgos games --find TITLE` answers for one title, installed or not. Titles that only Valve's SteamOS may run are named, and so is what publishers say about Secure Boot and TPM (D-095, D-096, D-150; UNIT, from public sources).
- A game played only with a controller counts as activity, so the desktop should not lock or sleep. A `game-performance` command from online guides now starts the game unchanged instead of being missing (D-057, D-053; UNIT).

**Everyday fixes**

- The picture no longer stalls when a game fills the graphics card's memory (KI-245, D-206). The stall, and that a share for the desktop stops it, were measured with a test program on one Radeon (PHYSICAL). The service that sets the share at each login: UNIT. No game was measured.
- A full disk no longer keeps the desktop from opening: KDE's cache files are now changed in place on btrfs, so they need no free room. The login screen opens too, in 40 of 43 VM starts without a free byte. In the other three it stayed away, because systemd's journal got stuck on the full disk; a restart helped (KI-229, D-178; VIRTUAL, **[UNTESTED]** on a PC). btrfs no longer compresses or checks new files in `~/.cache`.
- A PlayStation controller on a cable no longer takes over sound and microphone for someone who chose no device, and some sound chips no longer pop after a pause on AC power (D-145, D-146, KI-170; UNIT, **[UNTESTED]** on a PC).
- Programs can no longer read keyboards, mice and touchpads through the base's device rules. The cost: OpenRGB and Solaar lose Logitech G mice, and Logitech keyboards behind a receiver or on Bluetooth. `input-remapper`'s window still opens a way to read keys while it runs (KI-83, KI-84, KI-109, D-075 to D-077; KI-110 open; UNIT).
- A slow disk gets 90 seconds instead of 45, two programs hold up a shutdown for less time, public time servers are used next to the router's, and the disk health check runs once per start (KI-22, KI-187, KI-189, D-160, D-164, E-329; UNIT).
- `ujust regenerate-grub` and `ujust grub-timeout` now write a boot menu that keeps the verdict, and one crash dump is cut at 2 GiB (KI-185, D-161, D-052; UNIT, no start from such a menu **[UNTESTED]**).
- When a copy of TGOS's disk is connected beside the original, a notification at the login says so and asks you to unplug one of them (KI-231; UNIT).

**The dashboard and notices**

- A new page, Updates, shows the running version, a loaded update and skipped versions, and has a button to go back (D-155; VIRTUAL: drawn by the image's GTK and its step run as root in a lab VM; polkit's password window and a click on the button **[UNTESTED]**).
- A notice at the login says that TGOS was updated, that it went back, or that the previous version was started. A click opens the page Updates (D-110, D-156; the note for "updated" at a real first start VIRTUAL, the desktop notice itself UNIT).
- The dashboard starts its tasks in a narrower way, does not trust result files named on its command line, and an open window notices a result that expired (KI-95, KI-98, KI-99, KI-106, KI-205, D-073, D-074; UNIT).

**A flaw in the kernel**

- The kernel (7.3.6, the same as in 0.1.8) has a flaw that lets any program on the PC become root: CVE-2026-145930, "Dirty Wrap". A program that uses it has been public since 2026-12-16. 0.1.9 closes the way in: programs can no longer make the kernel load the module `tls`, nor four network protocols with flaws of their own that no game uses (SCTP, RDS, RxRPC, PF_KEY) (KI-261, D-220; VIRTUAL; the exploit itself was not run). On a PC with a Mellanox/NVIDIA, Chelsio, Netronome or Fungible network card the driver itself loads `tls`, so the flaw stays open there. The next version is planned with kernel 7.3.9, which has the fix.

**Things to know before you update.**

- Two network cards joined into one connection (a "bond") do not work in 0.1.9, because the kernel's bonding needs the module `tls`. `sudo touch /etc/modprobe.d/tgos-closed-tls.conf` brings the bond back and leaves the flaw above open (D-220).
- In Protected Gaming Mode the kernel's debugfs and configfs are not mounted (D-129). Tools that read them (for example umr) work in General mode.
- Protected Gaming Mode now records critical data in IMA's list (D-133): the kernel's version, modules loaded from memory, SELinux's state, and the name and UUID of each device-mapper volume, for example an encrypted disk's LUKS UUID or LVM names. `tgos attest` sends that list to the verifier. No key material is recorded. (The kernel's version and a module loaded from memory were seen in a lab VM, VIRTUAL; the device-mapper part is from the kernel's source, since the VM had no such volume.)
- `tgos attest` now uses its own attestation key for each verifier, so the AK name in a PC's results changes once, at its first attestation with 0.1.9. A verifier URL with a query, a fragment or a port that is no number is refused (D-182).
- While 0.1.8 is still the other entry in the boot menu: choosing 0.1.8 there makes it the default until the next update brings 0.1.9 back. To stay on 0.1.8, run `ujust tgos-updates hold` there. If 0.1.9 fails its start-up check four times in a row, the PC goes back to 0.1.8, and updates skip that 0.1.9 build until a newer one comes or `sudo bootc upgrade` loads it (on a PC with added packages: `sudo rpm-ostree upgrade`).
- The update from 0.1.8 to 0.1.9 itself still runs 0.1.8's code: on a PC with packages added by `rpm-ostree install`, a 0.1.9 that fails its start-up check may not be taken back by itself (KI-186). The way out: choose 0.1.8 in the boot menu, then run `ujust tgos-updates hold`.
- On every PC, 0.1.8 does not count a start that stops before the login. If 0.1.9 stopped there at its first start, the PC would try 0.1.9 again each time (KI-10; seen in a VM with an update made to stop, VIRTUAL; no 0.1.9 start stopped so in the lab). The way out is the same: choose 0.1.8 in the boot menu, then run `ujust tgos-updates hold`. From 0.1.9 on, the PC goes back by itself after four such starts.
- A boot menu rebuilt with `ujust regenerate-grub` before the update must be rebuilt once after it.
- Signed results now write file-system identifiers as `<uuid>` (D-181), and `tgos attest` sends no firmware data that names the PC.
- `tgos attest --json` no longer prints `boot_id` or `received_at`; they stay in `latest.json` (D-184). A script that read them from the output must read the file.
- A new check, SB-5, warns that the PC's boot loader (GRUB 2.12-83) lacks 16 security fixes that Fedora published on 2026-12-21 (D-183). It does not change the verdict. 0.1.9 is built on the same Bazzite base as 0.1.8 and still brings GRUB 2.12-83, so SB-5 warns on every PC until a later version brings the fixed one, 2.12-84 (D-225).
- A newer GRUB now also reaches PCs whose firmware lacks Microsoft UEFI CA 2023 in its list of allowed keys (db); a shim update there waits until the firmware has that certificate. SB-5 says which (KI-260, D-217; VIRTUAL, a VM with the 2011 certificates only). Up to 0.1.8 bootupd refused every update of the boot loader on such a PC, and `bootloader-update.service` failed at each start (VIRTUAL, E-369). On a PC with an older installation, whose GRUB menu is still the one that ostree writes (`/boot/grub2/grub.cfg` is a link), the boot loader is not updated yet (KI-233; VIRTUAL). `tgos status` shows whether db has that certificate (D-080); a firmware update, or Windows' own update of the Secure Boot certificates, adds it. `sudo bootupctl status` shows which GRUB the EFI partition holds.
- A risk that TGOS shares with Bazzite and Fedora, not seen on any PC (KI-211): Fedora's GRUB, also 2.12-84, still declares SBAT generation `grub,5`. If a shim, firmware or Windows update raises the PC's SBAT level to revoke it, shim refuses Fedora's GRUB and TGOS does not start until Secure Boot is switched off or the level is reset. Nothing in TGOS can change a signed GRUB's SBAT.

**The installer ISO comes in four parts**, because GitHub takes no file of 2 GiB or more. The ISO is 6.96 GB. Download `tgos-45.20261207-tgos.0.1.9-x86_64-installer.iso.part1`, `.part2`, `.part3` and `.part4` into one folder. Joining needs about 14 GB of free space; delete the parts afterward. Join them in order and check the result against the ISO's SHA-256, `0a4b74371cde190bdd04c80420b1f190b132b2a3726337edcd88d67e352b6633`:

- **Windows** (PowerShell in that folder; tried on GitHub's Windows Server 2025 machine, not yet on a Windows 10 or 11 PC):
  ```powershell
  cmd /c copy /b tgos-45.20261207-tgos.0.1.9-x86_64-installer.iso.part1 + tgos-45.20261207-tgos.0.1.9-x86_64-installer.iso.part2 + tgos-45.20261207-tgos.0.1.9-x86_64-installer.iso.part3 + tgos-45.20261207-tgos.0.1.9-x86_64-installer.iso.part4 tgos-45.20261207-tgos.0.1.9-x86_64-installer.iso
  (Get-FileHash tgos-45.20261207-tgos.0.1.9-x86_64-installer.iso).Hash -eq '0a4b74371cde190bdd04c80420b1f190b132b2a3726337edcd88d67e352b6633'
  ```
  The second line must print `True`.
- **Linux:**
  ```sh
  cat tgos-45.20261207-tgos.0.1.9-x86_64-installer.iso.part1 tgos-45.20261207-tgos.0.1.9-x86_64-installer.iso.part2 tgos-45.20261207-tgos.0.1.9-x86_64-installer.iso.part3 tgos-45.20261207-tgos.0.1.9-x86_64-installer.iso.part4 > tgos-45.20261207-tgos.0.1.9-x86_64-installer.iso
  echo "0a4b74371cde190bdd04c80420b1f190b132b2a3726337edcd88d67e352b6633  tgos-45.20261207-tgos.0.1.9-x86_64-installer.iso" | sha256sum -c
  ```
  The second line must print `tgos-45.20261207-tgos.0.1.9-x86_64-installer.iso: OK`.

If the check fails, download the parts again and do not use the file. `SHA256SUMS` lists the ISO's and the parts' checksums, to find a part whose download broke off; the ISO's SHA-256 above, written on this page, is the one that counts. It has been in the repository since the release run ([build record](https://github.com/mattgrass2001-bit/tgos/blob/main/evidence/M4/0.1.9/iso/artifacts.txt)).

**GitHub's signature.** After publication, on 2026-12-22, the project's workflow `iso.yml` joined the parts that this page serves, compared them with that SHA-256 and with the build record, and had GitHub sign the result ([D-100](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/decisions.md#d-100)). With GitHub's command line tool `gh`, signed in to any GitHub account, check it:

```sh
gh attestation verify tgos-45.20261207-tgos.0.1.9-x86_64-installer.iso --repo mattgrass2001-bit/tgos --signer-workflow mattgrass2001-bit/tgos/.github/workflows/iso.yml --source-ref refs/heads/main --predicate-type https://github.com/mattgrass2001-bit/tgos/blob/main/docs/decisions.md#d-100
```

Then write the ISO to a USB stick, boot it in UEFI mode with Secure Boot on, and follow [the guide's section 2](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/install-and-recovery.md#2-install-from-the-iso). At the first start a blue screen (MokManager) asks you to enroll the Universal Blue kernel key; the guide shows which fingerprint to compare.

An installed TGOS updates itself once a day from `ghcr.io/mattgrass2001-bit/tgos:stable`, and only with the project's signature. 0.1.9 fixes KI-116, which could make a failed version the default again on a PC with local rpm-ostree changes (for example a package from `rpm-ostree install`). A PC that still runs 0.1.8, also after going back to it, can meet it; see [docs/known-issues.md](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/known-issues.md). The way out is in [the guide's section 6](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/install-and-recovery.md#6-updates).
