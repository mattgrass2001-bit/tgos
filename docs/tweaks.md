# Settings that are on by themselves, and settings that stay off

Bazzite and TGOS bring about 190 settings: the commands of `ujust`, the list in Setup Portal, and settings of KDE, KWin, Proton, the graphics drivers and the kernel. This page says which of them are on without
anybody having to find them, which stay off, and why. It was made on 2026-12-28 from the unpacked base (Bazzite 45.20261221) and the sources of the programs behind each switch ([record](../evidence/fixes/tweaks-on-by-default/README.md), [every entry](../evidence/fixes/tweaks-on-by-default/settings.md)).

A setting is on by itself when all of this is true ([D-553](decisions.md#d-553)):

1. **It gives something that works now**: a function that is missing without it, or a fault that goes away. What only promises more speed, smoothness or a shorter delay is measured first ([D-054](decisions.md#d-054)).
2. **The PC can tell whether it is right here.** Where only some hardware needs it, that hardware is recognized for certain, and every other PC stays as it is.
3. **Nobody loses something they would miss**: no picture that flickers, no microphone that goes away, no way into the PC that opens, no program of another maker that is loaded without a question.
4. **What a person chose stays**, on or off, through every update.

## Turned on by TGOS

| Setting | On which PCs | How to turn it off | Record |
|---|---|---|---|
| **FSR 4** in Windows games that bring FSR 3.1, with GE-Proton and Proton-EM. Proton-CachyOS has it on by itself. [More below](#fsr-4) | Radeon RX 9000 cards | Setup Portal, "Configure FSR 4 Upscaling", "Turn the FSR 4 Setting Off", or `ujust global-fsr4 disable`. For one game: `PROTON_FSR4_UPGRADE=0 %command%` as its launch option in Steam | [D-550](decisions.md#d-550) |
| **Stars while you type a password** in a terminal | All. Somebody who had turned them on and off again before version 0.9 gets them once | `ujust password-feedback off` | [D-551](decisions.md#d-551) |
| **Wi-Fi with newer Broadcom cards** (BCM4350, BCM4356, BCM43602 and the others that the driver `brcmfmac` knows). With some of them the PC does not go to sleep ([KI-702](known-issues.md)) | PCs with such a card, unless Broadcom's own driver was chosen (`ujust configure-broadcom-wl enable`), or `/etc/modprobe.d` or `modprobe.blacklist=` names `brcmfmac` | `sudo ln -s /dev/null /etc/udev/rules.d/72-tgos-broadcom-wifi.rules`, then restart | [D-552](decisions.md#d-552) |
| **Wi-Fi with USB adapters that have MediaTek's MT7612U** (Alfa AWUS036ACM, ASUS USB-AC55, Netgear A6210 and nine more) | PCs with such an adapter, unless `/etc/modprobe.d` or `modprobe.blacklist=` names `mt76x2u` | `sudo ln -s /dev/null /etc/udev/rules.d/72-tgos-mediatek-wifi.rules`, then restart | [D-552](decisions.md#d-552) |
| **Sleep on Gigabyte B550 and A520 boards**, on some of which the port of the NVMe disk wakes the PC at once | PCs with such a board, unless a unit or script of one's own already writes to `/proc/acpi/wakeup` | `sudo ln -s /dev/null /etc/udev/rules.d/72-tgos-disk-wakes-nothing.rules`, then restart | [D-552](decisions.md#d-552) |
| **Steam rests behind a game**: its windows are minimized while a full-screen game covers them, and come back afterward. Steam draws behind the game otherwise ([KI-695](known-issues.md)) | All, from 0.9 on. The gain on a real card is not measured yet | System Settings > Window Management > KWin Scripts | [D-545](decisions.md#d-545) |

For the two drivers it is the same story: the driver is in the system, and a list of the base kept it from loading, each time for the sake of another device. TGOS loads it for these devices only.

Changes take effect at the next sign-in, or at the next restart where the table says so.

## FSR 4

What turns FSR 4 on depends on the version of Proton that a game uses (Steam: Properties of the game, Compatibility). The names and defaults below are from the source of each version, read on 2026-12-28.

| Proton | Radeon RX 9000 | Radeon RX 7000 | Older Radeon cards, integrated graphics |
|---|---|---|---|
| Valve's Proton, all versions | No setting gives FSR 4. `FSR4_UPGRADE=1` makes games show "FSR 4.1.1" and draw with FSR 3; the repair is proposed and not yet in ([KI-700](known-issues.md)) | On by itself in Proton Experimental. In Proton 11.0 with `FSR4_UPGRADE=1 %command%` | Off |
| GE-Proton, Proton-EM | **On by itself in TGOS** | `PROTON_FSR4_UPGRADE=1 %command%`. Up to GE-Proton 11-1 it is `PROTON_FSR4_RDNA3_UPGRADE=1` | Off. The file that GE-Proton fetches (4.1.1) is from before AMD's support for the RX 6000 series (4.1.2) |
| Proton-CachyOS | On by itself, its own default | On by itself, its own default | RX 6000: on by itself, its own default. Integrated graphics: off |

- GE-Proton comes from ProtonPlus (Setup Portal, "ProtonPlus"). It fetches AMD's file, 66 MB, at the first start of a game and keeps it. Without a network the game starts without FSR 4.
- In the game, choose FSR as the upscaler. A game that brings FSR 3.1 then draws with FSR 4. A game without FSR 3.1 is not changed.
- The setting belongs to TGOS and Bazzite. Where a version of Proton turns FSR 4 on by itself, a launch option turns it off for a game: `FSR4_UPGRADE=0 %command%` with Proton Experimental, `PROTON_FSR4_UPGRADE=0 %command%` with Proton-CachyOS.
- **Two Radeon cards:** with an RX 9000 card in the PC the setting counts for every game, also for one that runs on the other card. Up to GE-Proton 11-1 the picture can have faults on an RX 7000 card then. `PROTON_FSR4_UPGRADE=0 %command%` turns it off for that game.
- **Dying Light: The Beast** stutters heavily with it on an RX 9070, says [one report to GE-Proton](https://github.com/GloriousEggroll/proton-ge-custom/issues/418). `PROTON_FSR4_UPGRADE=0 %command%` turns it off for that game ([KI-701](known-issues.md)).
- FSR 4 costs more time on the graphics card than FSR 3.1 and gives a sharper picture. AMD's driver for Windows has a switch for the same exchange, which [AMD tells people to turn on](https://gpuopen.com/news/amd-fsr4-over-85-games/). TGOS has not measured it on a card.
- Bazzite's switch deleted its file when somebody turned FSR 4 off, so the PC could not tell "off" from "never chosen". With an RX 9000 card it now writes the "off" down. Somebody who had turned it on and off again before this version left no trace, and a line with a `#` in front counts as none: there it comes on, and one "off" is enough from then on.

## Stays off

"Measure first" means that the only gain is speed, smoothness or delay, that nobody has shown it on this system, and that `bench/gameperf.py` can ([how](game-performance-measurement.md)).

### Picture and games

| Setting | Why it stays off |
|---|---|
| Newer DLSS for all games (`ujust global-dlss`), and the same for XeSS and Streamline | It exchanges files of the game, in games with anti-cheat too, and fetches about 87 MB for each PC and 161 MB for each game from a private person's page, on PCs without an NVIDIA card as well. Valve's Proton does not know it. The newer model costs speed on RTX 20 and 30 cards |
| HDMI 2.1 on Radeon cards (`ujust configure-amd-hdmi21`) | The kernel's makers keep it off in Linux 7.3 and turned it on in 7.4, with the repairs for variable refresh rate. With 7.3 there are reports of black screens at 4K and 120 Hz. It comes with the base's step to 7.4 |
| Variable refresh rate (FreeSync, G-Sync) on the desktop | KDE turned it off for everybody because the brightness of many VA and OLED screens flickers. Settings, Display, has it for each screen |
| HDR | It is right only on good HDR screens, and a PC can't tell them from the others. Settings, Display, has it for each screen |
| Proton's Wayland driver, HDR in Proton | Steam Input does not work with it, and there are open reports of lost focus and stuck keys |
| Shorter delay with `low_latency_layer` (Anti-Lag 2, Reflex) | Version 0.2.0, the one in the system, can hang the graphics card with the Radeon driver ([its issue 39](https://github.com/Korthos-Software/low_latency_layer/issues/39); GE-Proton carries a repair of its own). After a repaired version: measure first, because it changes when each picture is sent, in every game |
| gamescope around every game, ScopeBuddy's automatic values | Measure first. The automatic size also overrides one that somebody has set |
| MangoHud, vkBasalt, OBS's game capture in every game | They add code to every game, for something that a person asks for in one |
| Frame generation (LSFG-VK), OptiScaler | Programs of other makers that add delay or exchange files in the game's folder |
| Experimental driver settings (`RADV_PERFTEST`, `mesa_glthread`), a driver from Mesa's daily work | Measure first. What is ready is on by itself |
| Cursor drawn by software (`ujust tgos-tweaks software-cursor`) | A full-screen game loses its direct way to the screen while the pointer shows, and no list of cards that need it exists ([D-050](decisions.md#d-050)) |
| Hiding a laptop's second graphics card (cardwire) | A hidden card means a slow game or none |

### Speed, power and memory

| Setting | Why it stays off |
|---|---|
| Another scheduler (`scx_lavd` and others), TuneD's profile for performance, `bpftune`, huge pages for everything, `irqbalance`, KDE's boost for the window in front, Steam's shader work in the background | Measure first ([D-053](decisions.md#d-053), [D-054](decisions.md#d-054)) |
| The processor writes a Radeon card's page tables (the kernel parameter `amdgpu.vm_update_mode=3`), which players report against the stutter of games that rebind sparse memory | It acts on every game, one of the driver's maintainers calls this way one for testing, and a fault that can lose an update is open. Not measured by us. A person can set it on their own PC, and [KI-782](known-issues.md) says how to take it back ([D-625](decisions.md#d-625)) |
| PCIe ports that never save power (`ujust manage-pcie-power`) | Measure first. It also keeps a laptop's second graphics card awake |
| No power saving for Intel's network chips I225-V and I226-V (`ujust manage-intel-ethernet`) | The kernel's driver already avoids the state that made trouble. The switch would take that away |
| The kernel's watchdog off (`ujust configure-watchdog`) | It restarts a PC that hangs, and says why |
| Btrfs: searching for equal files, checking, balancing, defragmenting on a timer | Hours of work for the disk, which can fall into a game. TGOS tells of the errors that Btrfs counts ([D-395](decisions.md#d-395)) |
| Snapshots of the home folder (`ujust configure-snapshots`) | Deleted games would go on filling the disk. The system has its own way back through the older version |

### Sound, controllers and input

| Setting | Why it stays off |
|---|---|
| A Bluetooth headset without its microphone (`ujust tgos-tweaks bluetooth-headset`, `ujust toggle-bt-mic`) | Many people buy a headset for its microphone ([D-050](decisions.md#d-050)) |
| Sound that never sleeps (`ujust tgos-tweaks sound-idle`) | The two common cases are repaired already ([D-145](decisions.md#d-145), and the base keeps HDMI sound awake). It costs power on every other PC |
| Virtual surround, extra sound channels, AC3 | Right for one pair of headphones or one receiver, wrong for speakers |
| Turning a TV on and off with the PC (HDMI-CEC) | It would turn a TV off that somebody else is watching |
| A pointer without acceleration | A matter of taste ([D-147](decisions.md#d-147)) |
| Num Lock on from the start | Some keyboards type digits with letter keys while it is on, Apple's wireless ones among them, and then no password can be typed at the sign-in. Settings, Keyboard, "NumLock on startup" has it for each account |
| Bluetooth LE Audio | Its makers call it experimental in BlueZ and in the kernel, and headphones that speak both kinds can sound worse with it |
| Access to all input devices (`ujust add-user-to-input-group`), to the mainboard's bus (`ujust tgos-mainboard-bus`) | Every program could read every key, passwords included; or damage memory modules ([D-237](decisions.md#d-237)) |
| US International with dead keys (`ujust configure-us-intl-dead-keys`) | For one keyboard layout, and it needs an input method that TGOS does not have |
| Lights of mice, keyboards and fans, fan curves, drivers for drawing tablets and USB monitors | Programs of other makers for one device each |

### The system

| Setting | Why it stays off |
|---|---|
| The drivers for older Broadcom Wi-Fi cards, such as BCM4360 and BCM4313 (`ujust configure-broadcom-wl`) | Broadcom's own takes other makers' cards too, and which one is right depends on the card. `enable` lets Broadcom's load, `disable` the kernel's |
| The older power setting for Intel's graphics in sleep (`ujust toggle-i915-sleep-fix`) | It costs battery on every laptop, and no list of the ones that need it exists |
| Crash reports in reserved memory (`ujust toggle-save-panics`), the emergency keys (`ujust reisub`) | TGOS has both in a safer form ([D-250](decisions.md#d-250), [D-290](decisions.md#d-290)) |
| The boot menu hidden or without a wait (`ujust configure-grub`, `ujust grub-timeout`) | It is the way back from an update that does not start |
| Waking the PC over the network, or with a Bluetooth controller | PCs would wake up that nobody has called |
| SSH, Cockpit, Tailscale, Sunshine, file sharing | Each opens a way into the PC |
| Virtual machines, Waydroid, more programs in the terminal | Each loads a system or programs of other makers, and is there when somebody sets it up |
| The disk opened by the security chip | It needs the password of the disk once, and a decision about who may read it ([D-269](decisions.md#d-269)) |
| Every drive mounted as soon as it is plugged in | The kernel would read a stranger's stick without a question. One click on the message does it |
| Hibernation, a swap file on the disk | Protected Gaming Mode's kernel refuses hibernation, and the start with it is one that TGOS can't check. Compressed memory is on instead |
| Notices about new firmware | They would name a command, and not say that BitLocker or the disk may ask for its password afterward |

A command that does something once (`ujust benchmark`, `ujust clean-system`), a program to install, and what belongs to Bazzite's console editions is not a setting and is left out here. [The whole list](../evidence/fixes/tweaks-on-by-default/settings.md) has the place of each and the reason.

## On already

The base or an earlier version of TGOS has these on: the disk check and trimming for SSDs, compressed memory, `split_lock_mitigate=0` and the large number of memory maps for games, NTSYNC, larger shader caches ([D-091](decisions.md#d-091)), more
threads for Steam's shaders, tearing in full-screen games when the game asks for it ([D-208](decisions.md#d-208)), the stronger graphics card for games on laptops, video decoding on the graphics card, Wi-Fi without power saving, analog sound that does not pop, a
controller that keeps the screen on, and the ports for Steam Remote Play at home. [Everyday annoyances](linux-annoyances.md) has the details.
