<!-- DRAFT for the release page of 0.1.10, not published. Words in CAPITALS with dashes are placeholders that the release run fills;
     the open points are in HANDOFF-release-0.1.10.md. Raise a level only from the release run's own record. -->

TGOS 0.1.10 is a research prototype: a Linux gaming system built on Bazzite, made to meet the platform requirements that anti-cheat vendors publish, legitimately. Read the [README](https://github.com/mattgrass2001-bit/tgos#readme) and the [install guide](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/install-and-recovery.md) before you install it. Use a spare PC: the installation erases the disk you choose unless TGOS goes into free space next to Windows.

**This is a security update.** It brings a kernel and a boot loader in which published flaws are repaired. It is small on purpose. Coming from 0.1.8, read the [notes of 0.1.9](https://github.com/mattgrass2001-bit/tgos/releases/tag/v0.1.9) too.

**Do not take it yet if your mainboard is one of these.** The new kernel freezes right after the boot menu on some ASUS boards for AMD Ryzen (AM4): the screen stays dark and nothing answers. Named in reports to Red Hat, with Fedora's kernel: PRIME B350-PLUS, PRIME A320M-K, PRIME A320I-K and a "PRIME 450-PLUS", with processors of the 2000G and 3000G series (KI-276). No TGOS was tried on such a board.

- To see your board: `cat /sys/class/dmi/id/board_name`.
- To stay on the version you have, before the update: `ujust tgos-updates hold`. A later version will have the repaired kernel; `ujust tgos-updates` then follows the updates again.
- If the PC already froze: switch it off and on, choose the previous version in the boot menu (it shows for five seconds), and run `ujust tgos-updates hold` there. If the update came from 0.1.9, the PC should go back by itself at the fifth start (VIRTUAL with another fault, not seen with this one). If it came from 0.1.8, it does not.
- 0.1.9 keeps the way to the flaw "Dirty Wrap" closed on most PCs, 0.1.8 does not. So hold 0.1.9 rather than 0.1.8, if you can.

**What was tested.** The results of 0.1.10's release run in lab VMs with a virtual TPM (VIRTUAL) are in its summary (RELEASE-RUN-SUMMARY-LINK). What is shown, and at which level, is in [docs/status.md](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/status.md). The known issues are in [docs/known-issues.md](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/known-issues.md).

**What changed since 0.1.9.** The level after each point says how far it was tried. UNIT: tests and build checks only, nothing booted. VIRTUAL: seen in a VM. PHYSICAL: seen on one real PC, the development PC. **[UNTESTED]**: nobody has tried it.

**Security**

- **Kernel 7.3.9.** It repairs CVE-2026-145930 ("Dirty Wrap"), with which any program on the PC could become root. 0.1.9 closed the way to it on most PCs, but not where the network card's driver needs the module `tls`; now the flaw itself is gone (KI-261; read in the kernel's machine code; the exploit was not run).
- **GRUB 2.12-84**, Fedora's boot loader with 16 repaired flaws. The PC takes it at the first start of 0.1.10, also where the firmware lacks Microsoft's 2023 certificate. From the start after that, check SB-5 should no longer warn (KI-275, D-230; GRUB-UPDATE-LEVEL). `sudo bootupctl status` shows which GRUB the PC has.
- **89 rarely used parts of the kernel** can no longer be loaded by a program without root: network protocols of data centres, tunnels, rare queues for network packets, test devices. Three of them have flaws that 7.3.9 still carries (D-221; CLOSED-MODULES-LEVEL).
- **Two programs of the new base lose root's rights.** One of them opened every USB device, keyboards included, to any program of the person at the screen (D-231; UNIT).
- **Still open:** flaws in the drivers for Intel and AMD graphics, `tun`, `perf` and IPv6 that Linux 7.3.10 repairs. No Bazzite with that kernel existed when this version was made. 0.1.8 and 0.1.9 have them too, so they are no reason to wait (KI-278).

**What you may notice**

- **Fanatec wheels and pedals:** the driver is missing, because the Bazzite below this version was built without it. Force feedback, rotation range, display and tuning menu are not expected to work **[UNTESTED]**. If you need the wheel, stay on 0.1.9 with `ujust tgos-updates hold`; you then get no later fixes either (KI-277).
- Opening a disk image (ISO) from the file manager asks for an administrator's password. That is a change of the program behind it (udisks 2.12).
- TVs and receivers on HDMI or DisplayPort should no longer swallow the first seconds of a sound, because the output stays awake. The graphics card may draw a little more power while the monitor sleeps (D-232; UNIT).
- The page "Game Controller" in KDE's System Settings is gone; Bazzite hides it. Steam's controller settings are not touched.
- Bazzite's updater app is now called "System Updater" and has a switch for automatic updates. With it off, no fix arrives by itself.
- KDE's remote desktop client can no longer hand a USB device of this PC to a virtual machine over SPICE (D-231).
- Network bonds and some rare network programs still need one command first ([D-221](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/decisions.md#d-221)).
- By the notes of their own projects, not tried here: Mesa 26.3.2 repairs the water in Far Cry 6 on Radeon RX 9000 cards and figures in Death Stranding 2. The kernel repairs FreeSync above 255 Hz and FreeSync with HDR in KDE, and knows more controllers of GameSir, Hori, 8BitDo and Hyperkin.
- Lines "fs-verity ... FILE CORRUPTED!" in the kernel's log of 0.1.8 and 0.1.9 were false alarms where the hash was that of an empty block. If you see one now, test the disk (KI-279).

**The installer ISO.** ISO-LINES (as in the notes of 0.1.9)
