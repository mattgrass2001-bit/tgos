TGOS 0.9.0 is a gaming system built on Bazzite, made to meet the platform requirements that anti-cheat vendors publish, legitimately. The [README](https://github.com/mattgrass2001-bit/tgos#readme) says what it is for, and the [install guide](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/install-and-recovery.md) how to install it. Use a spare PC: the installation erases the disk you choose unless TGOS goes into free space next to Windows.

**This version gives TGOS its own look, a console mode for the TV, and the programs you need every day.** It explains crashes in plain words, closes more ways into a running PC, and trusts new update keys. An installed TGOS loads it by itself and starts it at the next restart. The installer for a new PC is at the end of this page. Coming from 0.1.8 or 0.1.9, read the [notes of 0.1.10](https://github.com/mattgrass2001-bit/tgos/releases/tag/v0.1.10) too.

## Before you update

- **Some ASUS boards for AMD Ryzen (AM4) freeze with it.** 0.9.0 has the kernel of 0.1.10, which stops right after the boot menu on PRIME B350-PLUS, PRIME A320M-K, PRIME A320I-K and a "PRIME 450-PLUS" (KI-276). Other AM4 boards from ASUS may do the same; `cat /sys/class/dmi/id/board_name` names yours. If your PC runs 0.1.10, this does not concern it. On such a board stay on 0.1.9: `ujust tgos-updates hold` keeps it. If the PC froze already, pick the previous version in the boot menu and run `hold` there. For a new installation take [0.1.9](https://github.com/mattgrass2001-bit/tgos/releases/tag/v0.1.9), and run `hold` right after its first start.
- **Fanatec wheels and pedals have no driver,** as in 0.1.10: force feedback, rotation range, display and tuning menu don't work. For the driver, stay on 0.1.9 the same way; you then get no later fixes (KI-277).
- **The way back to 0.1.10 is the page Updates or the boot menu.** "Go back to TGOS 0.1.10" works for as long as that version is on the disk. Loading 0.1.10 again from the internet ends with an error about the signature, because 0.9.0 trusts the new keys only. If 0.9.0 ever has to be taken back, a new version comes as an ordinary update (D-362).

## What's new

**The desktop has its own look**

- One floating bar, a new start menu, and one panel for network, sound and power, in light and dark. Windows, notices, the calendar, the Store, sign-in, lock screen and startup match (D-415, D-510).
- Your files, programs, settings and pinned icons stay. A bar that you arranged yourself stays as you left it. KDE's plain desktop is [three clicks away](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/when-something-goes-wrong.md#the-desktop-looks-different-after-an-update).
- System programs are named after what they do: Files, Terminal, Settings, Security. The old names still find them.
- **Right-click menus have the entries you know from Windows 10,** in the same order: shortcuts on the desktop, for games too, "Pin to Start" and "Pin to Taskbar", "Open File Location" (D-581).
- **"End Task" in the bar's menu** ends a program that no longer reacts, at once. What isn't saved in it is lost. A program with administrator rights needs the administrator's password (D-583, D-624).

**Console mode**

- Your games on the TV, with a controller and without a desktop behind them. Open "Console Mode" from the start menu, or hold the controller's home button for three seconds. Settings can also start the PC in it after you sign in.
- It shows the installed games of Steam, Heroic, Lutris and Epic's launcher. The home button opens the menu over a game; held for half a second, it shows everything that is open.
- Wi-Fi, Bluetooth, sound, picture, updates and power work with the controller. "Desktop" brings the desktop back, with everything that was open. [How it works](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/console-mode.md).
- Games that you added to Steam by hand don't show up in it.

**Everyday programs**

- Photos, videos, music, PDF files and a calculator are there from the start. On a new installation Firefox comes by itself as soon as the PC is online: up to about 700 MB, or 1.1 GB with an NVIDIA card. On a PC that you update, Firefox is in the Store, and your files keep opening in the programs you use now (D-530 to D-532).
- An `.exe`, `.msi`, `.deb`, `.rpm` or an office file no longer opens nothing: TGOS says what opens it and where to get it.
- Typing in Japanese, Korean and Chinese works from the first sign-in.

**Drives**

- Files lists the drives that you have, each with a plain name, and leaves out the system's own parts. A USB drive or a card gets an icon on the desktop while it is plugged in, and its notice opens it (D-590, D-591, D-597).
- **"Format…" is in the menu of a drive.** For a USB drive or a card it deletes everything on the whole drive, after a question that names the drive, and makes one that TGOS, Windows and macOS can use. The disks that TGOS runs from don't have the entry (D-592).

**Games**

- **FSR 4 is on by itself** on Radeon RX 9000 cards, in Windows games that bring FSR 3.1 and run with GE-Proton or Proton-EM. [What it does, and how to turn it off](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/tweaks.md#fsr-4).
- **TGOS keeps memory back for a running Steam game,** so that a program that takes too much is closed and not the game (KI-325).
- **The PC stays awake while it works:** no sleep in the middle of a download or a login queue (D-475).
- Steam's windows are minimized while a full-screen game covers them, and come back afterward. System Settings, Window Management, KWin Scripts turns that off (D-545).
- TGOS no longer keeps the Xbox Elite Series 2 from games over Bluetooth, and treats USB pedals and handbrakes without buttons as controllers (KI-570, KI-571).
- Wi-Fi with newer Broadcom cards and with USB adapters that have MediaTek's MT7612U works without a command (D-552).

**When something goes wrong**

- **When a game or another program crashes, a notice names the reason,** or says that there is no record of one. The page Problems in Security keeps the details, and [the help page](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/when-something-goes-wrong.md#my-game-closed-and-i-dont-know-why) has the next step for each reason.
- **A dead screen has a way out:** hold the left Ctrl, the left Alt and Del for five seconds, once, and wait two minutes. The PC closes everything and restarts (D-290).
- After a crash of the system the PC restarts by itself, and a notice tells you what happened (D-250).
- TGOS tells you when a disk had errors, when the graphics card stopped responding, and when updates haven't worked for two weeks.
- **A PC whose security chip doesn't answer no longer restarts without end.** It says why and starts in General mode (KI-535).

**Updates**

- You can restart at any moment while an update loads. In 0.1.10 that could leave the disk read-only until the next start (KI-285).
- A version that you pick in the boot menu for one start no longer costs you the settings of the newer one, if you restart within a week (KI-490). That holds for 0.9.0 and later. When you pick 0.1.10, its daily update can still replace the newer version, and a password or an account from there is gone then: [the rule for that](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/install-and-recovery.md#61-an-older-version-for-one-start).
- An older version never comes by itself as an update (D-304).

**The installer, Windows and other disks**

- The installer stops before it writes when there is too little room, when the PC started the stick the old BIOS way, or when a user name can't be used (D-442). In text mode it no longer suggests erasing the disk. **It doesn't warn when the disk you erase is the one that Windows starts from:** [check that first](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/install-and-recovery.md#1-what-the-pc-needs).
- **TGOS leaves a Windows on a built-in eMMC disk alone** (small laptops, tablets, mini PCs). Up to 0.1.10 it could empty the journal of a sleeping, unencrypted Windows there at each start (KI-505).
- An SD card with damaged files opens read-only, and nothing on it is deleted to repair it (D-443). The drives of another Linux that hibernates are left alone (D-441).
- **An encrypted disk can open with a short PIN,** checked by the PC's security chip: `ujust setup-luks-tpm-unlock`. Keep the passphrase, because the start asks for it again after a change of Secure Boot, which Windows updates bring too (D-269).

## Security

- **New update keys.** The new key for tested versions is not on GitHub: each version is signed by hand. PCs with 0.1.6 to 0.1.10 take 0.9.0 with the key they know, and trust only the new ones from then on ([the keys](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/update-keys.md), D-360, D-363).
- **New devices wait while the PC is locked.** A USB, Thunderbolt or PCI Express device, an SD card or a FireWire device works once you unlock. Keyboards, mice and hubs work at once, and a message names a keyboard that came meanwhile (D-273 to D-275, D-303).
- **In Protected Gaming Mode the kernel lets no program open the memory of one that it didn't start,** with `sudo` too (D-345). [What an administrator can still do](https://github.com/mattgrass2001-bit/tgos/blob/main/evidence/fixes/memory-guard/README.md#what-an-administrator-can-still-do) is in the record.
- Fewer parts of the kernel answer ordinary programs: performance counters, the kernel's encryption service, multipath TCP, Android's driver, network tools in containers (D-241, D-264, D-341). Services that read what strangers send have fewer rights (D-306).
- On a Wi-Fi network without a password the firewall lets nobody in to your games and programs (D-262).
- **Xwayland,** which draws Steam and most games, is the repaired 24.1.15 and no longer a test version with known flaws (KI-735). The three flaws in parts of Bazzite that the page of 0.1.10 named are repaired (KI-345, KI-347, KI-110).
- **Still open:** the kernel is 7.3.9, as in 0.1.10. Flaws that Linux 7.3.10 repairs, in the drivers for Intel and AMD graphics and in IPv6 among others, stay until TGOS moves to a Bazzite with a newer kernel (KI-278). A line in Security says since when a repair is missing.

**For anti-cheat makers and everyone who runs a verifier**

- Update the verifier with the PCs. The one of 0.9.0 refuses results that an older one accepted: a start without TGOS's mark (D-330), and a PC that only claims its IOMMU protection (D-331).
- The security chip now certifies its own attestation key, against CVE-2026-6726. A PC with a version before 0.9 is `not met` for a verifier of 0.9.0 until it is updated (D-365).
- A proof can be tied to one player's connection, account and question: `tgos session` ([how it works](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/one-pc-one-player.md), D-350).
- More genuine certificates of AMD, Intel and Nuvoton chips are accepted (KI-540, KI-541, KI-547, KI-548).
- A virtual PC that shows a sign of being one doesn't get `met`, also when it uses a real security chip (D-355).
- The record of the start also counts the system settings that were changed (K-14, D-335), and a verifier sees which published repairs the kernel lacks (K-15, D-340). Both are shown and don't count.

## What you may notice

- **After January 21, 2027, a boot loader from before 0.1.10 is `NOT MET`** (D-332). Check SB-5 warns about it until then. The first start of 0.1.10 or later brings the newer one, except on three kinds of PCs: one whose boot menu ostree still writes (KI-233), one with less than about 14 MB free on its EFI partition (KI-230), and one whose firmware lacks Microsoft's 2023 certificate and whose EFI partition holds another shim than TGOS's, or a GRUB that you put there yourself (D-217).
- A tool that reads a running game (automatic splits, some overlays) or attaches to a running program finds nothing in Protected Gaming Mode, with `sudo` too. In General mode one setting allows it.
- That setting, virtual machines that you start without root, AI programs that use the processor's NPU, and `vsock` need one command each: [the table](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/when-something-goes-wrong.md#a-vpn-a-network-bond-an-old-disk-or-a-special-program-stopped-working).
- In a network with two routers, the computers behind the second one may need a route in the network's settings (D-270).
- A terminal shows a star for each character of a password. `ujust password-feedback off` hides them.
- TGOS's own windows, console mode among them, are in English only.
- AMD processors with built-in graphics of the newest kind (Radeon 860M, Strix Point, Strix Halo): a game or the desktop can hang until the graphics reset, as in 0.1.10 (KI-280).
- With HDR on, games can look less smooth than their frame rate on AMD cards (KI-695). If you see it, turn HDR off in Settings, Display.

**What was tested.** {{TESTED: "0.9.0 passed every step of its release run in virtual PCs" with the links to judged-stages.txt and to the cases, once that is so}} {{REAL PC: which build of 0.9 the real PC with an Intel processor and an AMD graphics card ran, since when, and what both checks gave}} The whole state is in [docs/status.md](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/status.md). The numbers in parentheses lead to the records: KI- to the [known issues](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/known-issues.md), D- to the [decisions](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/decisions.md).

**Not shown on real hardware:** the NVIDIA edition with an NVIDIA card, PCs with an AMD processor, PCs with a separate TPM chip.

## The installer

**The ISO comes in four parts**, because GitHub takes no file of 2 GiB or more. The ISO is {{ISO-GB}} GB. Download `tgos-45.20261221-tgos.0.9.0-x86_64-installer.iso.part1`, `.part2`, `.part3` and `.part4` into one folder. Joining needs about {{TWICE-ISO-GB}} GB of free space; delete the parts afterward. Join them in order and check the result against the ISO's SHA-256, `{{ISO-SHA256}}`:

- **Windows** (PowerShell in that folder):
  ```powershell
  cmd /c copy /b tgos-45.20261221-tgos.0.9.0-x86_64-installer.iso.part1 + tgos-45.20261221-tgos.0.9.0-x86_64-installer.iso.part2 + tgos-45.20261221-tgos.0.9.0-x86_64-installer.iso.part3 + tgos-45.20261221-tgos.0.9.0-x86_64-installer.iso.part4 tgos-45.20261221-tgos.0.9.0-x86_64-installer.iso
  (Get-FileHash tgos-45.20261221-tgos.0.9.0-x86_64-installer.iso).Hash -eq '{{ISO-SHA256}}'
  ```
  The second line must print `True`.
- **Linux:**
  ```sh
  cat tgos-45.20261221-tgos.0.9.0-x86_64-installer.iso.part1 tgos-45.20261221-tgos.0.9.0-x86_64-installer.iso.part2 tgos-45.20261221-tgos.0.9.0-x86_64-installer.iso.part3 tgos-45.20261221-tgos.0.9.0-x86_64-installer.iso.part4 > tgos-45.20261221-tgos.0.9.0-x86_64-installer.iso
  echo "{{ISO-SHA256}}  tgos-45.20261221-tgos.0.9.0-x86_64-installer.iso" | sha256sum -c
  ```
  The second line must print `tgos-45.20261221-tgos.0.9.0-x86_64-installer.iso: OK`.

If the check fails, download the parts again and do not use the file. `SHA256SUMS` lists the ISO's and the parts' checksums, to find a part whose download broke off; the ISO's SHA-256 above, written on this page, is the one that counts. It has been in the repository since the release run ([build record](https://github.com/mattgrass2001-bit/tgos/blob/main/evidence/M4/0.9.0/iso/artifacts.txt)).

**GitHub's signature.** After publication, the project's workflow `iso.yml` joins the parts that this page serves, compares them with that SHA-256 and with the build record, and has GitHub sign the result ([D-100](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/decisions.md#d-100)). With GitHub's command line tool `gh`, signed in to any GitHub account, check it:

```sh
gh attestation verify tgos-45.20261221-tgos.0.9.0-x86_64-installer.iso --repo mattgrass2001-bit/tgos --signer-workflow mattgrass2001-bit/tgos/.github/workflows/iso.yml --source-ref refs/heads/main --predicate-type https://github.com/mattgrass2001-bit/tgos/blob/main/docs/decisions.md#d-100
```

Then write the ISO to a USB stick, boot it in UEFI mode with Secure Boot on, and follow [the guide's section 2](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/install-and-recovery.md#2-install-from-the-iso). At the first start a blue screen (MokManager) asks you to enroll the Universal Blue kernel key; the guide shows which fingerprint to compare.

An installed TGOS updates itself once a day from `ghcr.io/mattgrass2001-bit/tgos:stable`, and only with the project's signature.
