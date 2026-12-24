# When something goes wrong

This page is for a PC with TGOS that does not work as it should. Find your problem below and follow the steps in order.
TGOS has run on one physical PC so far, and most steps here were tried only in virtual PCs. **[UNTESTED]** marks a step that
nobody has tried on a real PC.
The page is for version 0.1.10. If your PC has 0.1.8, read [Still on 0.1.8?](#still-on-018) first.

## Three things to know first

**The boot menu** shows for five seconds at every start. Tap an arrow key and it waits. Pick a line with the arrows, then Enter.

| Line in the menu | What it starts |
|---|---|
| `TGOS (Bazzite-based) (ostree:0)` | Protected Gaming Mode, the normal start |
| The same, ending in `General (developer) mode` | General mode: the same system without the gaming protections |
| Lines with `(ostree:1)` | The one before, in either mode. It appears after the first change, such as an update |
| Lines with `(ostree:2)` | An older version. It is there only sometimes, for example after you installed an extra package |

**A terminal** is a window where you type commands. It is the program Konsole: the dark icon with `>` in the bottom bar.
Type a command and press Enter. To paste, use the window's **Paste** button (Ctrl+V does not work). When it asks for your
password, nothing shows while you type.

**Going back a version keeps your home folder:** your files, and the games and saves in it. System settings changed since the
update (a new password, a Wi-Fi network saved for all users) go back to how they were.

## "A game (or something else) stopped working after an update"

1. Open the **TGOS Security Dashboard** (click the first icon in the bottom bar and type `TGOS`) and choose **Updates** at the top.
2. Press **Go back to TGOS ...** **[UNTESTED]**. It names both versions and asks before it changes anything, then asks for your
   password. The previous version is then the one that starts, and updates skip only the version you left.
3. Restart. Later updates arrive as usual, starting with the next version that is published. If one is loaded before you restart, that
   newer version starts instead.

Until the next version comes, this PC doesn't have the fixes in the version you left, and a game that asks for a newer version may turn this PC away.

The same in a terminal: `ujust tgos-updates back` **[UNTESTED]**, then restart.

If there is no such button, the page says why. For example, another update is waiting for a restart: restart, then try again. Other
reasons: [Updates](install-and-recovery.md#6-updates).

## "The PC does not reach the desktop after an update"

1. Restart the PC. If it hangs, hold the power button until it is off, then switch it on.
   In the boot menu, pick `TGOS (Bazzite-based) (ostree:1)`. If that has the same trouble and the menu has a line with
   `(ostree:2)`, do it again with that one.
2. There, open the dashboard's page **Updates** (as above) and press **Keep TGOS ...** **[UNTESTED]**, or run
   `ujust tgos-updates back` in a terminal **[UNTESTED]**. It keeps this version. No second restart is needed.
   If that version is 0.1.8, it has neither: follow [Still on 0.1.8?](#still-on-018).
   **If 0.1.10 stops with a dark screen right after the boot menu and the PC has an ASUS board for AMD Ryzen (AM4),** run `ujust tgos-updates hold` instead and restart:
   the next version may have the same kernel ([KI-276](known-issues.md)).

By itself, after four starts that do not finish, the fifth runs the previous version **[UNTESTED]** (not after the update from
0.1.8, which does not start this count). A black screen on a system
that otherwise runs is not noticed, so do not wait for this.

**If you added a kernel parameter yourself** (`rpm-ostree kargs`) and the PC does not start with it, the fifth start works too, but the four dead
ones come again at every restart, and no message says so. The page **Updates** shows the command that ends this. In the version after 0.1.10 it is
`sudo /usr/libexec/tgos/tgos-failed-updates put-first` **[UNTESTED]**.

## "The PC hangs or the screen stays black" (no update before)

1. Hold the left **Ctrl**, the left **Alt** and the **Del** key (not the one on the number pad) down together for five seconds, once. Then wait two minutes. The PC should close
   everything and restart, also when the screen shows nothing. If an update was waiting or running, give it up to ten minutes.
   If nothing happens, press the three keys once more: then the PC restarts at once, and what is not saved is lost. This needs a version after 0.1.10. **[UNTESTED]** on a real PC.
   Do not do it while a firmware update (BIOS) is running. If the PC did not restart and works again, restart it from the menu soon: until then even a short press of these three keys
   restarts it at once, and what is not saved is lost.
2. If that does not help, hold the power button until the PC is off, then switch it on.
3. If it hangs again at the next start: in the boot menu, pick the line ending in `General (developer) mode`. You have to choose it again at every start.
   Games with Easy Anti-Cheat for Linux may refuse to start in General mode. A normal restart returns to Protected Gaming Mode.

More, including a screen that stays dark after the monitor was off: [Recovery](install-and-recovery.md#7-recovery).

## My game is frozen, or a notice says "The graphics card stopped responding"

The graphics card hung, and the system restarted it. That can happen on any PC once in a while, and usually costs only the game.
The notice needs a version after 0.1.10. **[UNTESTED]** on a real PC.

1. Close the game with **Alt** and **F4**, and start it again. If it does not close, press **Stop** in Steam, or say yes if the system asks whether to end it.
   Do the same with Steam if it froze or is gone.
2. If the picture does not come back, or the notice says so, restart the PC. With a black screen, use the three keys of the
   [section above](#the-pc-hangs-or-the-screen-stays-black-no-update-before).
3. If it happens again and again, undo any overclock or undervolt of the graphics card and any memory profile (XMP or EXPO). In the game, try it without ray tracing
   and without frame generation. If it began with an update, go back a version ([above](#a-game-or-something-else-stopped-working-after-an-update)).

The page **Problems** of the TGOS Security Dashboard keeps the report of each such notice, with the driver's own words. Not every stop gives one.

## "The picture stood still for seconds, and then a program was gone", or a notice says "Memory Shortage Avoided"

A program used up the PC's memory (RAM), and the system ended a program to get some back. The notice names it.

1. If it was not your game, play on. Start the program again after the game, or when others are closed.
2. If it happens again, open **System Monitor** from the app menu before you play. It lists the programs by how much memory they use. Close what you do not need,
   web browsers with many pages first.
3. If the same program takes more and more each time, it has a fault. Look for an update of it.

After 0.1.10, TGOS keeps the memory of a running Steam game back from other programs, so the game should go on. That was tried in virtual PCs only.

## "The PC crashed: a screen with an error text, or it restarted while I played"

This needs a version after 0.1.10. **[UNTESTED]** on a real PC. Before that version the PC stays on the crash screen: hold the power button.

1. Wait ten seconds. The PC usually restarts by itself. If it does not, hold the power button until it is off, then switch it on.
2. After you log in, a notice says that the PC crashed. Click it, or open the **TGOS Security Dashboard** and choose **Problems** at the top. The report
   says when it was, which part of the system reported the error, as far as TGOS can tell, and what you can do.
3. One crash needs nothing from you. If it happens again and began with an update, go back a version ([above](#a-game-or-something-else-stopped-working-after-an-update)).
   If not, look at heat and overclocking first, including memory profiles (XMP or EXPO) in the firmware setup (BIOS).

After three crashes, power cuts or held power buttons in a row the next crash stays on the screen, so that the PC does not restart for ever. A normal restart
or shutdown sets that back. A PC that freezes without an error text does not restart by itself: try the
[three keys](#the-pc-hangs-or-the-screen-stays-black-no-update-before), else hold the power button.

## "bad shim signature", or a blue screen about MOK

This is not a crash. The PC is asking whether to trust the key that TGOS's system is signed with. Do not switch it off.

**Right after installing:** follow [step 5 of the installation](install-and-recovery.md#2-install-from-the-iso).

**"bad shim signature" later** (for example after a firmware reset):

1. Read the steps on the screen and take a photo. Press **Esc** once. On the blue screen, press any key within 10 seconds.
2. Choose **Enroll key from disk**, then the disk that has `TGOS-KERNEL-KEY.cer`, then that file.
3. **Check the key before you add it.** Choose **View key 0** and compare its fingerprint with the two rows in
   [section 7.2](install-and-recovery.md#72-bad-shim-signature-the-kernels-key-is-missing), on another device. Do not trust only
   the text on the PC. If it differs, do not add it: follow section 7.2.
4. If it matches, choose **Continue**, **Yes** and **Reboot**.

No such screen or menu line? Use the other way in
[section 7.2](install-and-recovery.md#72-bad-shim-signature-the-kernels-key-is-missing).

## "A game closes right after it starts, and says nothing"

This needs a version after 0.1.10. **[UNTESTED]**

1. About ten seconds after the game has closed (after many quick tries: about a minute), TGOS shows a notice with the reason, as far as it can tell. Click it, or open the **TGOS Security
   Dashboard** and choose **Problems** at the top. In a terminal: `ujust tgos-why`.
2. The report says what TGOS saw, why the game closed, how sure that is, which security checks this PC passed and failed, and what you can do.
3. The checks are TGOS's own. A game does not tell which of its checks failed. If the report says "Most likely reason", it is not proven.
4. Words in quotation marks where a game's name belongs are the name that a file on this PC gives it, not advice from TGOS.

If it says that the anti-cheat runs on Windows only, nothing on this PC helps: play that game on Windows. If it says that the game crashed,
start it again; if it crashes every time, let Steam check its files (the game's Properties, Installed Files, Verify integrity).

You do not want these notices? `ujust tgos-why notices-off`, or the button at the bottom of the page Problems.

## "A game says my PC does not meet the requirements" or TGOS says NOT MET

Click the first icon in the bottom bar, type `TGOS` and open the **TGOS Security Dashboard**. It says at the top whether this PC meets the
security requirements, and under "What needs your attention" what to do. Up to version 0.1.10 it shows MET or NOT MET instead, and what to
do stands under "Failed and warning checks". The three usual causes:

1. **It says General mode.** Restart. General mode never meets the requirements.
2. **A firmware update switched something off:** Secure Boot, the TPM (the PC's security chip) or the IOMMU (VT-d or AMD-Vi).
   Switch it on again in the firmware setup (BIOS). **If Windows is on this PC, first get its BitLocker recovery key**, usually at
   <https://aka.ms/myrecoverykey>. How to get in: [What the PC needs](install-and-recovery.md#1-what-the-pc-needs).
3. **A kernel parameter** (start option) was added or removed, for example by a tuning guide. Do what the dashboard says. If it
   says a parameter was lost, run `ujust tgos-restore-parameters` and restart.

Other failed checks: [the table of checks](install-and-recovery.md#7-recovery).

## "The security chip is missing a security fix"

From version 0.9 on, TGOS can say this in the dashboard or in `sudo tgos status`. In August 2026 two flaws in the program of many security chips (TPMs) became public. Your PC and your games
go on as before. But somebody with administrator rights on a PC could use such a chip to give false answers to an anti-cheat, so a game may one day ask for the repair.

1. **If Windows is on this PC, first get its BitLocker recovery key**, usually at [aka.ms/myrecoverykey](https://aka.ms/myrecoverykey). If TGOS opens an encrypted disk by itself or with a PIN, have the disk's passphrase ready too.
2. Look on the support page of the PC's or mainboard's maker, and install what you find there the way the maker describes **[UNTESTED]**:
   - on a PC with an AMD processor, the newest BIOS;
   - on a PC with an Intel processor, the newest BIOS, and an update called "Intel ME" or "CSME" firmware if there is one. It is often a program for Windows;
   - on a PC with a security chip of its own (the message then speaks of the TPM's firmware), the update for the TPM's firmware.
3. Start TGOS and look again. On an Intel PC the warning goes away when the repair is there. On an AMD PC it goes away with a BIOS from 8 May 2026 or later. TGOS cannot read there whether that BIOS really has the repair; the maker's list of
   changes may say so.

No update yet? Then there is nothing to do but wait for one. TGOS's own result does not change because of this message.

## "A VPN, a network bond, an old disk or a special program stopped working"

From version 0.1.9 on, TGOS keeps programs away from parts of the kernel that games do not need and that attacks have used (bonds and some protocols first, the rest in the version after it). A few uncommon programs need one of them. Open only what you need: write the file, then restart the PC. **[UNTESTED]** on a PC.

| What does not work | What brings it back |
|---|---|
| A VPN that uses IPsec (IKEv1, IKEv2, L2TP/IPsec, Check Point) and that you added, or an encrypted network of Docker Swarm (WireGuard, OpenVPN, OpenConnect and Tailscale are not affected) | `sudo touch /etc/modprobe.d/tgos-closed-ipsec.conf` |
| Two network cards joined into one (a "bond") | `sudo touch /etc/modprobe.d/tgos-closed-tls.conf`; for a bond with `balance-slb` also `sudo touch /etc/modprobe.d/tgos-closed-firewall.conf` |
| A tool for car networks, Docker Swarm, an uncommon network protocol | the file `/usr/lib/modprobe.d/tgos-closed-protocols.conf` says how, for each module |
| A firewall script of your own: iptables says that a match or target is missing in the kernel, or nft says "Could not process rule: No such file or directory". Until it is solved, none of the script's rules may be in force | the same, in `/usr/lib/modprobe.d/tgos-closed-firewall.conf`; an empty file of that name in `/etc/modprobe.d` opens all of these parts |
| Virtual CD drives (CDEmu) | `sudo touch /etc/modprobe.d/tgos-closed-virtual-drives.conf` |
| OpenRGB does not find your memory modules or your mainboard | `ujust tgos-mainboard-bus on` (every program can then write to these parts; `off` takes it back) |
| A disk or stick with a rare file system (NILFS2, HFS of old Macs, Minix, UFS, Amiga, BeOS, OCFS2, GFS2): "unknown filesystem type" | `sudo modprobe nilfs2` (or `hfs`, `minix`, `ufs`, `affs`, `befs`, `ocfs2`, `gfs2`) until the next restart, or `sudo touch /etc/modprobe.d/tgos-closed-file-systems.conf` for good. If such a disk has a line in `/etc/fstab`, make that file before the update, or the PC may not start with the new version and goes back to the old one |
| An uncommon queue or filter for network traffic (`tc`) | the same, in `/usr/lib/modprobe.d/tgos-closed-traffic-control.conf` |
| A program that names `io_uring`, or a virtual machine that is set to `io='io_uring'` | `echo 'kernel.io_uring_disabled = 0' \| sudo tee /etc/sysctl.d/60-tgos-io-uring.conf` |
| A virtual machine that you start without root says that it may not open `/dev/vhost-net` or `/dev/vhost-vsock`, or has a slow network over a bridge, from the version after 0.1.10 on (GNOME Boxes and quickemu use neither as they come) | `grep -q '^kvm:' /etc/group \|\| grep '^kvm:' /usr/lib/group \| sudo tee -a /etc/group`, then `sudo usermod -aG kvm $USER`, then restart. To take it back: `sudo gpasswd -d $USER kvm` and a restart |
| A program for AI does not find the PC's AI processor (NPU), or says "permission denied" about `/dev/accel/accel0`, from the version after 0.1.10 on | `grep -q '^render:' /etc/group \|\| grep '^render:' /usr/lib/group \| sudo tee -a /etc/group`, then `sudo usermod -aG render $USER`, then restart. A container of Podman also needs `--group-add keep-groups`. To take it back: `sudo gpasswd -d $USER render` and a restart. **[UNTESTED]** |
| A USB or Thunderbolt device or an SD card that you plug in while the PC is locked does nothing, from the version after 0.1.10 on | unlock the PC, and it works. Keyboards and mice work at once; if a new one does not, wait half a minute, or restart the PC with it plugged in **[UNTESTED]**. After the unlocking a message names a new keyboard: pull it out if you do not know it. For a PC at whose screen nobody logs in: `sudo systemctl mask --now tgos-devices-while-locked.service` |
| A program says "Address family not supported" for a "vsock" socket, or `ss --vsock` shows nothing, from the version after 0.1.10 on | `sudo touch /etc/modprobe.d/tgos-closed-vm-sockets.conf`, then `printf '%s\n' vsock_loopback vsock_diag \| sudo tee /etc/modules-load.d/vsock.conf`, then restart |
| `machinectl`, `importctl`, `portablectl`, `updatectl`, `storagectl` or `ssh .host` says "Permission denied" or "Access denied", from the version after 0.1.10 on | put `sudo` before it |
| A profiler (`perf`, `rr`, Tracy) says "Permission denied" or "Operation not permitted", from the version after 0.1.10 on | put `sudo` before it; inside a container that you start without root (Distrobox, podman) that does not help: `sudo mkdir -p /etc/tgos && sudo touch /etc/tgos/programs-may-use-perf` |
| `tcpdump`, `tc`, `ip xfrm`, a tunnel, a route with a tunnel or a DHCP client says "Operation not permitted" (or "Unknown device type") inside a container without root, or one of `systemd-nspawn` or Incus; or in Protected Gaming Mode a container says "netavark: nftables error" (`podman network create`, podman-compose, Docker without root), from the version after 0.1.10 on | `sudo mkdir -p /etc/tgos && sudo touch /etc/tgos/programs-may-use-network-tools`. An uncommon kind of tunnel or device (`geneve`, `macsec`, `vcan`) also needs what the file `/usr/lib/modprobe.d/tgos-closed-protocols.conf` says |
| `curl --mptcp` does not connect, or a program that uses the kernel's encryption (`AF_ALG`) or multipath TCP says "Address family not supported" or "Protocol not supported", from the version after 0.1.10 on | `sudo mkdir -p /etc/tgos && sudo touch /etc/tgos/programs-may-use-crypto-sockets` (or `programs-may-use-mptcp`) |
| `homectl` says "Could not activate remote peer 'org.freedesktop.home1': unit failed", from the version after 0.1.10 on (a PC that has a home area already is not affected) | `sudo mkdir -p /etc/tgos && sudo touch /etc/tgos/home-areas` |
| `gssproxy` with settings of your own and a key in another place than `/etc/krb5.keytab` does not start, from the version after 0.1.10 on | `sudo mkdir -p /etc/systemd/system/gssproxy.service.d && sudo touch /etc/systemd/system/gssproxy.service.d/50-tgos-when-used.conf` |
| A debugger does not attach to a program that runs already | start it with `sudo`. In Protected Gaming Mode that does not help from the version after 0.1.10 on: start the program from the debugger, or start General Mode |
| A tool that reads a running game does not find it (automatic splits, positional audio, some overlays), from the version after 0.1.10 on | `echo 'kernel.yama.ptrace_scope = 0' \| sudo tee /etc/sysctl.d/60-tgos-attach.conf`. It counts in General Mode only |
| In a network with two routers (a VPN box beside the internet router, for example) the computers behind the second one stopped answering, from the version after 0.1.10 on | a route to them in the network's settings: System Settings, Wi-Fi & Internet, the network, IPv4 (or IPv6), Routes. Or as before: `sed 's/ = 0$/ = 1/' /usr/lib/sysctl.d/60-tgos-redirects.conf \| sudo tee /etc/sysctl.d/60-tgos-redirects.conf` |

To close it again, delete the file (or the files) and restart.

## "My PC no longer finds another computer by its name"

From the version after 0.1.10 on, your PC does not ask every device of the network who has a name such as `nas`, because any of them could answer. Write `.local` behind the name, for example `nas.local`, or use the address **[UNTESTED]**. Network drives in the file manager (`smb://nas`) look for the name in a second way, which has not changed.

To bring the old way back: `sudo mkdir -p /etc/systemd/resolved.conf.d && sudo touch /etc/systemd/resolved.conf.d/90-tgos-no-llmnr.conf`, then restart the PC **[UNTESTED]**.

## "On this Wi-Fi another device does not find my PC"

From the version after 0.1.10 on, TGOS treats a Wi-Fi network without a password as a public place. Other devices there cannot reach games that you host, Remote Play or KDE Connect on your PC. Online games and everything that your PC starts itself work as always.

Is it your own network? Give it a password; that is the better way. Or say that you trust it: System Settings, Wi-Fi & Networking, your network, "Firewall zone": `FedoraWorkstation`. Or in a terminal, with the network's name:
`nmcli connection modify "NAME" connection.zone FedoraWorkstation`. Then connect again. TGOS leaves a zone alone that you chose yourself (seen in a VM).

## "The start asks for a PIN, and I forgot it", or it wants the disk's passphrase again

This is about a PC with an encrypted disk on which you ran `ujust setup-luks-tpm-unlock` (from the version after 0.1.10 on it gives you a PIN).
Your passphrase is the one that you chose when you installed the PC. It always opens the disk. (Seen in a VM: the passphrase after a change of Secure Boot, and the words for a forgotten PIN, added in another way than in the boot menu. On a PC: **[UNTESTED]**)

**It takes your PIN and then asks for the passphrase.** The PC's security chip (TPM) no longer knows this PC, so it keeps the disk's key to itself. That happens
after a Windows update that changes Secure Boot's lists, after a change of Secure Boot in the firmware settings, or with another mainboard. Type the passphrase. To use the PIN
again, run `ujust setup-luks-tpm-unlock` once more. If it happens and you have changed nothing and installed no update, ask somebody before you go on: somebody else may have.

**It asks for the passphrase and not for the PIN.** After many wrong PINs the chip makes everybody wait, Windows on the same PC too. Type the passphrase. The PIN works again
after some hours; until then a new one cannot be set.

**You forgot the PIN.**

1. Restart. In the boot menu, stay on the entry that you want and press `e`.
2. Go to the line that begins with `linux` and press the End key. Type a space and then
   `systemd.setenv=SYSTEMD_CRYPTSETUP_USE_TOKEN_MODULE=0`. The keyboard is an American one here: on a German keyboard `_` is Shift and `ß`, and `=` is the
   key to the right of `ß`.
3. Press Ctrl and X together. The start asks for the passphrase.
4. Run `ujust setup-luks-tpm-unlock` and choose a new PIN. Then restart: until then TGOS says NOT MET (check K-6), because of the word that you typed.

**You have neither the PIN nor the passphrase.** Then nobody can open the disk, and TGOS cannot either.

## "Windows starts instead of TGOS"

1. Get the BitLocker recovery key first (link above).
2. In the firmware setup, put TGOS first in the boot order. The entry is called "Bazzite".

## "A notice says TGOS was updated, went back, started the previous version, or could not install an update"

A click on the notice opens the dashboard's page **Updates**.

- **"TGOS was updated to ..."**: nothing to do. If something stopped working since then, go back as described above.
  After an update from 0.1.8, and after a new installation, the PC can be slow for some minutes, once (measured on 0.1.9: 35 seconds on a PC with an NVMe SSD, 2 to 13 minutes in VMs). Wait with
  a game until `systemctl status tgos-verity-migrate` says "inactive (dead)"; look from the third minute on, because before it begins it says the same ([KI-270](known-issues.md)).
- **"TGOS went back to the previous version"** and it says **"Updates skip"**: nothing to do **[UNTESTED]**. If it names a package that you
  added, that is gone too: add it again if you need it (`sudo rpm-ostree install NAME`, then restart). Up to 0.1.10 the message does not name it.
- The same without "Updates skip": if it ends with "without that change", the PC did not start with a package or another change of yours, and runs
  without it now: nothing to do. Otherwise press **Keep TGOS ...** on that page **[UNTESTED]**.
- **"TGOS started the previous version"**: if you chose it in the boot menu, nothing is wrong. Otherwise the newer version did
  not start, and updates may load it again. To skip it, press **Keep TGOS ...** on that page **[UNTESTED]**. If it says the version
  failed to start several times in a row and this happens again, see [Recovery](install-and-recovery.md#7-recovery).
- **"TGOS couldn't install the last update"** ("could not" up to 0.1.10): TGOS works as before, but newer versions do not arrive. If it says that something is
  full, make room: for "the disk", delete a game you no longer play; for "the boot partition", see
  [Recovery](install-and-recovery.md#7-recovery). The daily update then tries again **[UNTESTED]**.

## "Nothing starts at all"

You need a USB stick with the TGOS installer. No stick any more? Make one on another PC:
[Install from the ISO](install-and-recovery.md#2-install-from-the-iso), steps 1 and 2. Start the broken PC from the stick with
its one-time boot menu key (often F8, F11 or F12), with Secure Boot on.

**If you want your files first:** choose "Troubleshooting", "Rescue a TGOS system", type `1`, press Enter. An encrypted disk
asks for its passphrase (US keyboard layout). Press Enter again for a command line. Your files are in `/mnt/sysimage/home`.
Copying them off needs some Linux knowledge, so ask for help. `exit` restarts.

**Reinstalling erases the disk you choose, with all files on it.** With Windows on the same disk, a wrong click can delete
Windows. Read [Install from the ISO](install-and-recovery.md#2-install-from-the-iso) before you start.

## Still on 0.1.8?

> To see your version, run `rpm-ostree status` and look for `tgos.0.1.8`.
> 0.1.8 has no page Updates, no `ujust tgos-updates back` or `status`, and no notice at the login about updates. To leave a bad
> update:
>
> 1. In the boot menu, pick `TGOS (Bazzite-based) (ostree:1)`.
> 2. Run `ujust tgos-updates hold` and answer yes. Then restart.
> 3. The PC now gets no updates. Once a version newer than the bad one is out, run `ujust tgos-updates` **[UNTESTED]**.
>    Running it earlier would load the bad version again.
>
> If you installed extra packages with `rpm-ostree install`, read [Updates](install-and-recovery.md#6-updates) first: both lines of the
> boot menu can then be the same version, and that section says how to keep an older one.
>
> **The screen stays black instead of the login screen, or after the login:** the disk may be full (KI-229; 0.1.9 has a fix, but in about one of
> fifteen starts with a completely full disk the login screen still stays away, KI-235, fixed in 0.1.10: then restart once). Press
> `Ctrl`+`Alt`+`F3`, log in with your name and password, and type `df -h /var/home`. If it says 100 %, delete something large, for example a
> game's folder below `~/.local/share/Steam/steamapps/common`, and KDE's picture cache with `rm ~/.cache/*.kcache`. Then type
> `systemctl reboot`. **[UNTESTED]** on a PC.

## What to send when you ask for help

These commands only look. They change nothing.

- `ujust tgos-updates status`: versions and updates (not on 0.1.8; use `rpm-ostree status`).
- `sudo tgos status`: every security check.
- `journalctl -b -1 -p err`: errors from the start before this one.

The output can contain your PC's name, your user name and other details, and on a PC with several accounts also what other people's programs did.
Read it before you post it in public.

The full guide, with its test records: [Installing, updating and recovering TGOS](install-and-recovery.md).
