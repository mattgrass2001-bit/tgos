<div align="center">

<img src="packaging/dashboard/org.tgos.Dashboard.svg" width="96" alt="">

# TGOS

**A free operating system for gaming PCs.**<br>
Built on Linux, for the online games that check your PC before they let you play.

[**Download**](https://github.com/mattgrass2001-bit/tgos/releases/tag/v0.1.10) ·
[**How to install**](#install-tgos) ·
[**Games**](#will-my-games-work) ·
[**Help**](docs/when-something-goes-wrong.md)

<img src="evidence/M5/0.1.4/by-hand/11-login-screen.png" width="720" alt="The TGOS login screen: a clock, your name and a password box">

</div>

> [!NOTE]
> **Install TGOS on a spare PC, not on the one you depend on.** The installation erases the disk you choose. Version 0.1.10 has run on
> one real PC, with an Intel processor and an AMD graphics card, which got it as an update. Its installer and many of its features
> were tested in virtual PCs only.

## What is TGOS?

An operating system is the program that runs your PC. Windows is one. TGOS is another: you switch the PC on, log in, open
Steam and play.

Many online games come with an **anti-cheat**, a guard that wants to know that nobody has tampered with the PC. Epic Games, the
maker of Fortnite, has published what a Linux PC has to show for that. TGOS is made to meet these rules: it starts in a
protected mode, and the PC's own security chip records how it started. TGOS does not trick an anti-cheat or work around one.

It is built on [Bazzite](https://bazzite.gg), a Linux system made for gaming.

## What you get

- **A desktop that feels familiar.** A bar at the bottom, a menu with your programs, windows, and a store for apps.
- **What you need every day.** Photos, videos, music, PDF files and a calculator are there from the start, and Firefox comes by itself (from version 0.9 on).
- **Console mode.** Your games, big on the TV, with a controller. It's there when you want it, and out of the way when you don't (from version 0.9 on).
- **Steam, ready for you to sign in.** Its Proton feature runs many games that were made for Windows.
- **Protected Gaming Mode.** It closes ways to tamper with the running system, and it is on from the first start.
- **A clear answer about your PC.** TGOS Security checks the PC against Epic's published rules and says what to
  change if something is missing.
- **Updates in the background.** TGOS looks for a new version once a day and starts it the next time you restart.
- **A way back.** If an update causes trouble, you can return to the version before. Your files and games stay.

<div align="center">
<img src="docs/images/go-back-after-an-update.png" width="720" alt="A part of the page Updates: Did something stop working after an update? Below it is a button: Go back to TGOS 0.1.8">
</div>

## Will my games work?

It depends on the game, because its maker decides. This is where 138 well-known online games stand:

| | Games | For example |
|---|---|---|
| **Played on TGOS** | 1 | Fortnite ([8 online matches](evidence/physical/fortnite-2026-12-13-and-14.md) with version 0.1.7, no kick). Epic doesn't let Linux PCs into tournaments |
| **Likely to work.** It runs on other Linux PCs | 71 | Counter-Strike 2, Marvel Rivals, Overwatch, Rocket League, HELLDIVERS 2 |
| **Does not work.** Only its maker can open it for Linux | 23 | Rust, Destiny 2, Rainbow Six Siege X, GTA Online (GTA V's story mode does run on other Linux PCs) |
| **Needs Windows** | 34 | VALORANT, League of Legends, Call of Duty, Battlefield 6, Apex Legends, EA SPORTS FC 27, Madden NFL 27, Roblox |
| **Not known** | 9 | DayZ, Genshin Impact |

[**Look up your game**](docs/game-compatibility-matrix.md#matrix). The list uses longer names for the same five groups, in the
same order: fully verified, platform requirements satisfied, pending publisher authorization, blocked, and not tested.

If you mostly play a game that needs Windows, stay on Windows or keep both on the PC. Games without an anti-cheat are not in this
list; [ProtonDB](https://www.protondb.com) shows how they run on Linux.

## Is my PC ready?

You need:

- a PC with an **Intel or AMD processor**, not a Steam Deck or another handheld
- an **AMD or Intel graphics card**. NVIDIA cards are untested, so do not start with a PC that has one
- **not one of these ASUS boards**: PRIME B350-PLUS, PRIME A320M-K, PRIME A320I-K, PRIME 450-PLUS. Version 0.1.10
  can stop there right after the boot menu, with a dark screen. Other ASUS boards for older AMD Ryzen processors may do the same. The
  [release page](https://github.com/mattgrass2001-bit/tgos/releases/tag/v0.1.10) says what to do
- **64 GB** of free disk space or more, best on a disk of its own
- **Secure Boot**, a **TPM 2.0** security chip, and **VT-d** (Intel) or **IOMMU** (AMD). PCs made for Windows 11 usually have all
  of these, but they may be switched off. The guide says where to find them
- a **USB stick** with 8 GB or more, with nothing on it that you need, for the installation

Not sure? The guide has [a check that you can run on Windows](docs/install-and-recovery.md#1-what-the-pc-needs). It needs the
free program Python and changes nothing.

## Install TGOS

1. **Save what you need,** to another disk or the cloud, not to the stick that becomes the installer. The installation erases
   the disk that you choose, unless you give TGOS an empty part of it. If Windows stays on the PC, have its
   [BitLocker recovery key](docs/install-and-recovery.md#11-windows-recovery-key) ready. Another encrypted drive, such as `D:`, has
   a key of its own: write it down too, even if Windows goes. Without Windows, that drive asks for it. If Windows goes but you keep
   one of its drives, first turn off Windows' [Fast Startup](docs/install-and-recovery.md#1-what-the-pc-needs) and shut Windows
   down, or TGOS can only read that drive. If Windows goes and you may want it back, note its edition (Settings, System, Activation)
   and first make a Windows installation stick on a second stick ([how](docs/install-and-recovery.md#77-getting-windows-back-after-tgos-got-its-disk)).
2. **Download TGOS** from the [release page](https://github.com/mattgrass2001-bit/tgos/releases/tag/v0.1.10). It comes in four parts.
   The guide shows how to join them.
3. **Put it on the USB stick.** This erases the stick. The guide names the free programs that do it.
4. **Start the PC from the stick,** with Secure Boot switched on. Choose your language, the disk, your name and a password. Allow
   15 minutes or more for it.
5. **Say yes to the key.** After the restart, a blue screen asks whether the PC may trust TGOS. It is not a crash. Do not just
   press Enter: the guide shows which answers to choose.
6. **Log in and play.**

[**Open the full guide, with pictures**](docs/install-and-recovery.md#2-install-from-the-iso). Do you have Bazzite already? Then
you can [switch without a USB stick](docs/install-and-recovery.md#21-from-an-installed-bazzite-instead-of-the-iso).

## Questions

**Can I keep Windows?**
Yes. A second disk for TGOS is the easiest way. Check first that Windows does not start from that disk (the guide says how). TGOS
can also go into empty space on the disk of Windows. Follow the guide closely then, because a wrong click can delete Windows.

**What does it cost?**
Nothing. TGOS is free and its source code is open.

**Can I use it as my everyday PC?**
Put it on a second PC for now. Security fixes come from Bazzite and can reach TGOS weeks later.

**Is TGOS approved by Epic Games or an anti-cheat company?**
No. TGOS follows the rules that Epic has published, and no anti-cheat company has reviewed it.

**Can I get banned for using it?**
Each game's maker decides that, so it is possible. We saw no ban and no kick in the games that we ran, and TGOS never hides that it is Linux.
Do not try a game that needs Windows.

**Something does not work. What now?**
Start with [When something goes wrong](docs/when-something-goes-wrong.md). To tell us about a problem,
[open an issue](https://github.com/mattgrass2001-bit/tgos/issues). Please report a security weakness
[in private](SECURITY.md).

## For developers and researchers

TGOS is also a research project. It asks whether a Linux PC can prove its state to a game server as well as a Windows PC can, with
the signed boot chain that Linux already has and without tricks. The results, their limits and their records are in this
repository.

| You want to | Read |
|---|---|
| Get the technical overview, and see what has been shown and what has not | [Technical overview](docs/overview.md) |
| See the current state in detail, and what comes next | [Status](docs/status.md), [Roadmap](docs/roadmap.md) |
| Understand the design and its limits | [Architecture](docs/architecture.md), [Threat model](docs/threat-model.md) |
| Compare anti-cheats, and what each asks of a PC | [Anti-cheat requirements](docs/anti-cheat-trust-gap.md) |
| Follow every experiment and decision | [Development log](DEVELOPMENT.md), [Decisions](docs/decisions.md) |

### Quick start (lab)

The test lab runs in one container on a Linux PC. Setting it up and starting a first virtual PC takes a few commands:
[Quick start of the lab](docs/build-and-test.md#quick-start).

## License

TGOS is under the [Apache License 2.0](LICENSE). Copyright 2026 The TGOS Authors. Some files come from other projects and keep
their own terms, listed in [NOTICE](NOTICE). TGOS is not affiliated with Bazzite, Fedora, Epic Games or any anti-cheat company.
