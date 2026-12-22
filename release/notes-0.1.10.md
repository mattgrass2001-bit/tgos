<!-- DRAFT for the release page of 0.1.10, not published. Words in CAPITALS with dashes are placeholders that the release run fills;
     the open points are in HANDOFF-release-0.1.10.md. Raise a level only from the release run's own record. -->

TGOS 0.1.10 is a research prototype: a Linux gaming system built on Bazzite, made to meet the platform requirements that anti-cheat vendors publish, legitimately. Read the [README](https://github.com/mattgrass2001-bit/tgos#readme) and the [install guide](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/install-and-recovery.md) before you install it. Use a spare PC: the installation erases the disk you choose unless TGOS goes into free space next to Windows.

**This is a security update.** It brings a kernel and a boot loader in which published flaws are repaired. It is small on purpose. Coming from 0.1.8, read the [notes of 0.1.9](https://github.com/mattgrass2001-bit/tgos/releases/tag/v0.1.9) too.

**Do not take it yet if your mainboard is one of these.** The new kernel freezes right after the boot menu on some ASUS boards for AMD Ryzen (AM4): the screen stays dark and nothing answers. Named in reports to Red Hat, with Fedora's kernel: PRIME B350-PLUS, PRIME A320M-K, PRIME A320I-K and a "PRIME 450-PLUS", with processors of the 2000G and 3000G series (KI-276). No TGOS was tried on such a board.

- **To see your board:** `cat /sys/class/dmi/id/board_name`.
- **Before the update:** `ujust tgos-updates hold` keeps the version you run. Updates load by themselves; if this one is loaded already, `hold` names it and asks: answer yes, then restart.
- **The PC froze already:** switch it off and on, choose the previous version in the boot menu (it shows for five seconds), and run `ujust tgos-updates hold` there. If the update came from 0.1.9, the PC should go back by itself at the fifth start (VIRTUAL with another fault, not seen with this one); run `hold` then too, or a later version with this kernel is loaded. If the update came from 0.1.8, it does not go back by itself.
- **Still on 0.1.8:** `sudo bootc switch --enforce-container-sigpolicy ghcr.io/mattgrass2001-bit/tgos:0.1.9` (NVIDIA: `tgos-nvidia:0.1.9`) and a restart bring 0.1.9 and keep it **[UNTESTED]**. 0.1.9 closes the way to the flaw "Dirty Wrap" on most PCs. If you stay on 0.1.8, close it by hand ([guide, §7.4](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/install-and-recovery.md#74-close-the-kernels-tls-module-on-018-dirty-wrap)).
- **A new installation:** install 0.1.9 on such a board, not 0.1.10, and run `ujust tgos-updates hold` right after the first start **[UNTESTED]**.
- A later version is to have the repaired kernel, as soon as a stable Bazzite has one. `ujust tgos-updates` then follows the updates again.

**What was tested.** The results of 0.1.10's release run in lab VMs with a virtual TPM (VIRTUAL) are in its summary (RELEASE-RUN-SUMMARY-LINK). What is shown, and at which level, is in [docs/status.md](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/status.md). The known issues are in [docs/known-issues.md](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/known-issues.md).

**What changed since 0.1.9.** The level after each point says how far it was tried. UNIT: tests and build checks only, nothing booted. VIRTUAL: seen in a VM. PHYSICAL: seen on one real PC, the development PC. **[UNTESTED]**: nobody has tried it.

**Security**

- **Kernel 7.3.9.** It repairs CVE-2026-145930 ("Dirty Wrap"), with which any program on the PC could become root. 0.1.9 closed the way to it on most PCs, but not where the network card's driver needs the module `tls`; now the flaw itself is gone (KI-261; read in the kernel's machine code; the exploit was not run).
- **GRUB 2.12-84**, Fedora's boot loader with 16 repaired flaws. The PC takes it at the first start of 0.1.10, also where the firmware lacks Microsoft's 2023 certificate. From the start after that, check SB-5 should no longer warn (KI-275, D-230; VIRTUAL, from 0.1.8). `sudo bootupctl status` shows which GRUB the PC has.
- **89 rarely used parts of the kernel** can no longer be loaded by a program without root: network protocols of data centres, tunnels, rare queues for network packets, test devices. Three of them have flaws that 7.3.9 still carries (D-221; VIRTUAL).
- **Only root may use `io_uring`**, a part of the kernel with 73 published flaws in two years, and 64-bit programs start at less predictable places in memory (D-222; VIRTUAL: Steam starts, and Windows programs ran in a Proton; no game was started). A program that insists on `io_uring` fails, for example Ghostty before 1.2.0 or a virtual machine whose disk is set to `io='io_uring'`; the file `/usr/lib/sysctl.d/60-tgos-io-uring.conf` says how to give it back.
- **Two programs of the new base lose root's rights.** One of them opened every USB device, keyboards included, to any program of the person at the screen (D-231; UNIT).
- **Still open:** flaws in the drivers for Intel and AMD graphics, `tun`, `perf` and IPv6 that Linux 7.3.10 repairs. No Bazzite with that kernel existed when this version was made. 0.1.8 and 0.1.9 have them too, so they are no reason to wait (KI-278).

**What you may notice**

- **Fanatec wheels and pedals:** the driver is missing, because the Bazzite below this version was built without it. Force feedback, rotation range, display and tuning menu are not expected to work **[UNTESTED]**. If you need the wheel, stay on 0.1.9 with `ujust tgos-updates hold`, or, if you have 0.1.10 already, choose the previous version in the boot menu and run it there. You then get no later fixes either (KI-277).
- **AMD processors with built-in graphics of the newest kind** (Radeon 860M, Strix Point, Strix Halo): people report that a game or the desktop can hang until the graphics reset. This is not new, 0.1.8 and 0.1.9 have the same code, and no released Linux 7.3 had the repair for these chips when this version was made (KI-280).
- Opening a disk image (ISO) from the file manager asks for an administrator's password. That is a change of the program behind it, udisks 2.12 (read in its files, **[UNTESTED]**).
- TVs and receivers on HDMI or DisplayPort should no longer swallow the first seconds of a sound, because the output stays awake. The graphics card may draw a little more power while the monitor sleeps (D-232; UNIT).
- The page "Game Controller" in KDE's System Settings should be gone, because Bazzite hides it (read, **[UNTESTED]**). Steam's own controller settings do not depend on it.
- Bazzite's updater app is now called "System Updater" and has a switch for automatic updates (read, **[UNTESTED]**). With it off, no fix arrives by itself.
- HORI's truck wheel: the new driver can give the wheel's buttons keys of the keyboard. Setting them needs `sudo` (D-231; **[UNTESTED]** with a wheel).
- KDE's remote desktop client can no longer hand a USB device of this PC to a virtual machine over SPICE (D-231; **[UNTESTED]**).
- Two network cards joined into one connection (a "bond") do not work, as in 0.1.9. A few uncommon programs, Docker Swarm and MACsec networks for example, now need `sudo modprobe NAME` after each start; [D-221](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/decisions.md#d-221) names them and the way back.
- By the notes of their own projects, not tried here: Mesa 26.3.2 repairs the water in Far Cry 6 on Radeon RX 9000 cards and figures in Death Stranding 2. The kernel repairs FreeSync above 255 Hz and FreeSync with HDR in KDE, and knows more controllers of GameSir, Hori, 8BitDo and Hyperkin.
- **The first start is calmer.** The program that goes through every file of the system once, two minutes after the start, now writes a sixth as much and leaves the disk to others in between. In a VM with a slow disk a login meanwhile took 2.2 seconds at worst, where it had taken 10.4 (KI-270, D-238; VIRTUAL, **[UNTESTED]** on a PC). Start a game after it has finished, as with 0.1.9.
- As on 0.1.9, `tgos status` shows check K-11 as failed and K-13 as unknown, because the list they compare with is inside the image and cannot name the image that it is in. Neither changes the verdict.
- After an update that failed and was taken back, with the power cut in between, the first login no longer waits up to a minute for the cleaning up (KI-281, D-234; @@NOTES501@@).
- Lines "fs-verity ... FILE CORRUPTED!" in the kernel's log of 0.1.8 and 0.1.9 were false alarms where the hash was that of an empty block and no program got a read error. If you see one now, test the disk (KI-279; VIRTUAL: none with the new kernel, where the old one wrote 41).

**The installer ISO.** ISO-LINES (as in the notes of 0.1.9)
