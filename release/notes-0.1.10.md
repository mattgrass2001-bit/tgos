<!-- DRAFT for the release page of 0.1.10, not published. Words in CAPITALS with dashes (PC-START, KI-284-REPEATS, ISO-SIGNED) are placeholders for results that are still to come;
     the open points are in HANDOFF-release-0.1.10.md. Raise a level only from the release run's own record. -->

TGOS 0.1.10 is a research prototype: a Linux gaming system built on Bazzite, made to meet the platform requirements that anti-cheat vendors publish, legitimately. Read the [README](https://github.com/mattgrass2001-bit/tgos#readme) and the [install guide](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/install-and-recovery.md) before you install it. Use a spare PC: the installation erases the disk you choose unless TGOS goes into free space next to Windows.

**This is a security update.** It brings a kernel and a boot loader in which published flaws are repaired. It is small on purpose. Coming from 0.1.8, read the [notes of 0.1.9](https://github.com/mattgrass2001-bit/tgos/releases/tag/v0.1.9) too.

**Do not take it yet if your mainboard is one of these.** The new kernel freezes right after the boot menu on some ASUS boards for AMD Ryzen (AM4): the screen stays dark and nothing answers. Named in reports to Red Hat, with Fedora's kernel: PRIME B350-PLUS, PRIME A320M-K, PRIME A320I-K and a "PRIME 450-PLUS" (KI-276; a processor is named for two of them, Ryzen 3 3200G and Ryzen 5 2400G). How many other boards freeze is not known. No TGOS was tried on such a board. By the kernel's own text, the same change also makes some PCs start again by themselves after they were switched off; what follows helps there too.

- **To see your board:** `cat /sys/class/dmi/id/board_name`.
- **Before the update:** `ujust tgos-updates hold` keeps the version you run. Updates load by themselves; if this one is loaded already, `hold` names it and asks: answer yes, then restart.
- **The PC froze already:** switch it off and on, choose the previous version in the boot menu (it shows for five seconds), and run `ujust tgos-updates hold` there. If the update came from 0.1.9, the PC should go back by itself at the fifth start (VIRTUAL with another fault, not seen with this one); run `hold` then too, or a later version with this kernel is loaded. If the update came from 0.1.8, it does not go back by itself.
- **Still on 0.1.8:** `sudo bootc switch --enforce-container-sigpolicy ghcr.io/mattgrass2001-bit/tgos:0.1.9` (NVIDIA: `tgos-nvidia:0.1.9`) and a restart bring 0.1.9 and keep it **[UNTESTED]**. 0.1.9 closes the way to the flaw "Dirty Wrap" on most PCs. If you stay on 0.1.8, close it by hand ([guide, §7.4](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/install-and-recovery.md#74-close-the-kernels-tls-module-on-018-dirty-wrap)).
- **A new installation:** install 0.1.9 on such a board, not 0.1.10, and run `ujust tgos-updates hold` right after the first start **[UNTESTED]**. That the installer of 0.1.10 starts proves nothing: it runs Fedora's own kernel 7.3.10, which has the repair already (read in the packages' list and in Fedora's change log). The TGOS that it installs has not, and after a new installation there is no previous version to go back to.
- **Added packages:** neither way takes along what you added with `rpm-ostree` (packages, a TPM disk unlock). Note it first with `rpm-ostree status` and add it again after the restart. `hold` names it and asks a second time; the `bootc switch` command does not ask.
- **The BIOS:** a newer one helped on two of these boards, but on one of them the kernel of 0.1.8 and 0.1.9 then no longer started. So do not update the BIOS while you stay on 0.1.9.
- A later version is to have the repaired kernel, as soon as a stable Bazzite has one. `ujust tgos-updates` then follows the updates again.

**What was tested.** 0.1.10 passed every step of its release run in lab VMs with a virtual TPM (VIRTUAL; [judged results](https://github.com/mattgrass2001-bit/tgos/blob/main/evidence/M5/0.1.10/judged-stages.txt), [E-506 in the log of experiments](https://github.com/mattgrass2001-bit/tgos/blob/main/DEVELOPMENT.md)). The installer below was used in VMs too: on the second of two equal disks, and next to Windows' files on a nearly full EFI partition (VIRTUAL, [outputs](https://github.com/mattgrass2001-bit/tgos/blob/main/evidence/M4/0.1.10/cases/README.md)). PC-START What is shown, and at which level, is in [docs/status.md](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/status.md). The known issues are in [docs/known-issues.md](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/known-issues.md).

**What changed since 0.1.9.** The level after each point says how far it was tried. UNIT: tests and build checks only, nothing booted. VIRTUAL: seen in a VM. PHYSICAL: seen on one real PC, the development PC. **[UNTESTED]**: nobody has tried it.

**Security**

- **Kernel 7.3.9.** It repairs CVE-2026-145930 ("Dirty Wrap"), with which any program on the PC could become root. 0.1.9 closed the way to it on most PCs, but not where the network card's driver needs the module `tls`; now the flaw itself is gone (KI-261; read in the kernel's machine code; the exploit was not run).
- **GRUB 2.12-84**, Fedora's boot loader with 16 repaired flaws. The PC takes it at the first start of 0.1.10, also where the firmware lacks Microsoft's 2023 certificate. From the start after that, check SB-5 should no longer warn (KI-275, D-230; VIRTUAL, from 0.1.8). `sudo bootupctl status` shows which GRUB the PC has. Three kinds of PCs keep the old GRUB for now, and SB-5 goes on warning there: one whose boot menu ostree still writes (`/boot/grub2/grub.cfg` is a link; KI-233, VIRTUAL), one whose EFI partition has less than about 14 MB free (KI-230), and one whose firmware lacks the 2023 certificate and whose EFI partition holds another shim than TGOS's, or a GRUB that you put there yourself (D-217). As with every version so far, a later shim, firmware or Windows update could revoke this GRUB, and TGOS would then not start with Secure Boot on (KI-211; not seen on any PC).
- **81 more rarely used parts of the kernel**, 89 with those of 0.1.9, can no longer be loaded by a program without root: network protocols of data centres, tunnels, rare queues for network packets, test devices. That puts four flaws that 7.3.9 still carries out of reach; one of them, a crash in `tls`, stays possible where the network card's driver loads that module (D-221, KI-278; VIRTUAL).
- **Only root may use `io_uring`**, a part of the kernel with 73 published flaws in two years, and 64-bit programs start at less predictable places in memory (D-222; VIRTUAL: Steam starts, and Windows programs ran in a Proton; no game was started). A program that insists on `io_uring` fails, for example Ghostty before 1.2.0 or a virtual machine whose disk is set to `io='io_uring'`; the file `/usr/lib/sysctl.d/60-tgos-io-uring.conf` says how to give it back.
- **Two programs of the new base lose root's rights.** One of them opened every USB device, keyboards included, to any program of the person at the screen (D-231; UNIT).
- **Still open:** flaws in the drivers for Intel and AMD graphics, `tun`, `perf`, IPv6 and the sockets between a PC and its virtual machines (KI-214) that Linux 7.3.10 repairs. No Bazzite with that kernel existed when this version was made. 0.1.8 and 0.1.9 have them too, so they are no reason to wait (KI-278).

**What you may notice**

- **Fanatec wheels and pedals:** the driver is missing, because the Bazzite below this version was built without it. Force feedback, rotation range, display and tuning menu are not expected to work **[UNTESTED]**. If you need the wheel, stay on 0.1.9 with `ujust tgos-updates hold`, or, if you have 0.1.10 already, choose the previous version in the boot menu and run it there. You then get no later fixes either (KI-277).
- **AMD processors with built-in graphics of the newest kind** (Radeon 860M, Strix Point, Strix Halo): people report that a game or the desktop can hang until the graphics reset. This is not new, 0.1.8 and 0.1.9 have the same code, and no released Linux 7.3 had the repair for these chips when this version was made (KI-280).
- Opening a disk image (ISO) from the file manager asks for an administrator's password. That is a change of the program behind it, udisks 2.12 (read in its files, **[UNTESTED]**).
- TVs and receivers on HDMI or DisplayPort should no longer swallow the first seconds of a sound, because the output stays awake. The graphics card may draw more power while the monitor sleeps (not measured; D-232; UNIT).
- The page "Game Controller" in KDE's System Settings should be gone, because Bazzite hides it (read, **[UNTESTED]**). Steam's own controller settings do not depend on it.
- Bazzite's updater app is now called "System Updater" and has a switch for automatic updates (read, **[UNTESTED]**). With it off, no fix arrives by itself.
- HORI's truck wheel: the new driver can give the wheel's buttons keys of the keyboard. Setting them needs `sudo` (D-231; **[UNTESTED]** with a wheel).
- KDE's remote desktop client is new to SPICE, a way to reach virtual machines. Handing over a USB device of this PC does not work there (D-231; read, **[UNTESTED]**).
- Two network cards joined into one connection (a "bond") do not work, as in 0.1.9. A few uncommon programs, Docker Swarm and MACsec networks for example, now need `sudo modprobe NAME` after each start; [D-221](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/decisions.md#d-221) names them and the way back.
- By the notes of their own projects, not tried here: Mesa 26.3.2 repairs the water in Far Cry 6 on Radeon RX 9000 cards and figures in Death Stranding 2. The kernel repairs FreeSync above 255 Hz and FreeSync with HDR in KDE, and knows more controllers of GameSir, Hori, 8BitDo and Hyperkin.
- **After an update from 0.1.8 and after a new installation, the first start is calmer.** The program that goes through every file of the system once, two minutes after the start, now writes a sixth as much and leaves the disk to others in between. In a VM with a slow disk a login meanwhile took 2.2 seconds at worst, where it had taken 10.4 (KI-270, D-238; VIRTUAL, **[UNTESTED]** on a PC). Start a game after it has finished: from the third minute after the start on, `systemctl status tgos-verity-migrate` says "inactive (dead)" once it is done (before that, it says the same because it has not begun). A PC that comes from 0.1.9 should have this work behind it.
- As on 0.1.9, `tgos status` shows check K-11 as failed and K-13 as unknown, because the list they compare with is inside the image and cannot name the image that it is in. Neither changes the verdict.
- **On a completely full disk the login screen comes up at every start.** On 0.1.9 it stayed away in about one start in fifteen. With less than 64 MB free, the system's log of that start now stays in memory and is gone after a restart, unless you make room and run `sudo systemctl start systemd-journal-flush` (KI-235, D-198; VIRTUAL: 120 of 120 starts, on the base of 0.1.9).
- When a later update fails and the PC goes back to 0.1.10, with the power cut in between, the first login no longer waits up to a minute for the cleaning up (KI-281, D-234; VIRTUAL). Going back to 0.1.9 still takes that long.
- **Seen once, and not explained:** in one VM an update that was loaded right after the installation was gone after the restart. The PC started the version that it had before, with every file in place. KI-284-REPEATS (KI-284; VIRTUAL). `rpm-ostree status` marks the version that runs with a dot. If that is still the old one after an update and a restart, the next daily update loads the new one again.
- Lines "fs-verity ... FILE CORRUPTED!" in the kernel's log of 0.1.8 and 0.1.9 were false alarms where the hash was that of an empty block and no program got a read error. If you see one now, test the disk (KI-279; VIRTUAL: none with the new kernel, where the old one wrote 41).

**The installer ISO comes in four parts**, because GitHub takes no file of 2 GiB or more. The ISO is 6.91 GB. Download `tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso.part1`, `.part2`, `.part3` and `.part4` into one folder. Joining needs about 14 GB of free space; delete the parts afterwards. Join them in order and check the result against the ISO's SHA-256, `d80dbdb2ce5f44e6b2793adb16c1e2719a8bad4f562ff9017483268db69b8144`:

- **Windows** (PowerShell in that folder; tried on GitHub's Windows Server 2025 machine, not yet on a Windows 10 or 11 PC):
  ```powershell
  cmd /c copy /b tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso.part1 + tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso.part2 + tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso.part3 + tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso.part4 tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso
  (Get-FileHash tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso).Hash -eq 'd80dbdb2ce5f44e6b2793adb16c1e2719a8bad4f562ff9017483268db69b8144'
  ```
  The second line must print `True`.
- **Linux:**
  ```sh
  cat tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso.part1 tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso.part2 tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso.part3 tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso.part4 > tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso
  echo "d80dbdb2ce5f44e6b2793adb16c1e2719a8bad4f562ff9017483268db69b8144  tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso" | sha256sum -c
  ```
  The second line must print `tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso: OK`.

If the check fails, download the parts again and do not use the file. `SHA256SUMS` lists the ISO's and the parts' checksums, to find a part whose download broke off; the ISO's SHA-256 above, written on this page, is the one that counts. It has been in the repository since the release run ([build record](https://github.com/mattgrass2001-bit/tgos/blob/main/evidence/M4/0.1.10/iso/artifacts.txt)).

**GitHub's signature.** After publication, on ISO-SIGNED, the project's workflow `iso.yml` joined the parts that this page serves, compared them with that SHA-256 and with the build record, and had GitHub sign the result ([D-100](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/decisions.md#d-100)). With GitHub's command line tool `gh`, signed in to any GitHub account, check it:

```sh
gh attestation verify tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso --repo mattgrass2001-bit/tgos --signer-workflow mattgrass2001-bit/tgos/.github/workflows/iso.yml --source-ref refs/heads/main --predicate-type https://github.com/mattgrass2001-bit/tgos/blob/main/docs/decisions.md#d-100
```

Then write the ISO to a USB stick, boot it in UEFI mode with Secure Boot on, and follow [the guide's section 2](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/install-and-recovery.md#2-install-from-the-iso). At the first start a blue screen (MokManager) asks you to enroll the Universal Blue kernel key; the guide shows which fingerprint to compare.

An installed TGOS updates itself once a day from `ghcr.io/mattgrass2001-bit/tgos:stable`, and only with the project's signature.
