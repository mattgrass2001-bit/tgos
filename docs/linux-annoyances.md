# Everyday Linux gaming annoyances, ranked

**As of 2026-12-22.** This page lists the complaints that Linux desktop and gaming users repeat most, says which ones the
base (Bazzite) already handles, and ranks the rest by how many people they hit and how easily TGOS can fix them in its
image. It is about everyday use, not about platform trust. The anti-cheat side is in
[anti-cheat-trust-gap.md](anti-cheat-trust-gap.md).

No fix here was tried on a TGOS that was started on a PC. Item 19's setting was measured on the development PC with a program that fills the graphics card (E-444). Item 16's service ran on the development PC with a made-up controller, the effect of item 14's limit was tried there with a made-up crashing program (E-117), and readings of that PC are labeled PHYSICAL (the KWin plugin, E-127; memory settings and `ds-inhibit`, E-118 and E-119); some statements cite TGOS's own earlier VM runs and are labeled VIRTUAL. Every change listed as done is **UNIT**: a test reads the file that goes into
the image (or runs the helper program; the base's own programs also read the files of most items in a cloud container, for items 6, 10, 17 and 18 with made-up devices: E-290, E-291) ([status.md](status.md#verification-levels)). Whether the fix works on a PC is **[UNTESTED]** and each item
says how to check it.

**Before a default here is changed to make games faster, measure it.** The rule, and the tool that measures frame times,
shader-compile stalls and boot time, are in [game-performance-measurement.md](game-performance-measurement.md) (D-054, E-114).
The changes in this list that were made before that rule (the shader-cache sizes, Wi-Fi power saving and the rest) were not
measured and are not shown to help; the harness is how to find out.

## How the list was made, and what it cannot show

The research was done on 2026-12-15 (items 17 and 18: 2026-12-21 and 22) from public pages: Bazzite's own documentation of known problems, Universal Blue's
forum, KDE's forum and bug tracker, Fedora's forum, NVIDIA's developer forum, Arch and Manjaro forums, GamingOnLinux and
Mesa's documentation. Bazzite's page of
[common issues and resolutions](https://docs.bazzite.gg/General/issues_and_resolutions/index.html) and
[common gaming issues](https://docs.bazzite.gg/Gaming/Common_gaming_issues/) were the best single sources, because
every entry there is a problem that users hit often enough for the maintainers to write it down.

- No complaints were counted. The rank is a judgment from how often a problem shows up in those places, how badly it
  spoils a game session, and how small the fix is.
- In that research, for items 1 to 13 only the base's documentation was read, not its files; for the DualSense and memory-pressure notes and items 14 and 16, Bazzite's build scripts, systemd's source and TGOS's own records of the base were read as well; for item 15 and the notes of round 4, the CachyOS script, Flatpak's source and manual, the Flathub pages of Heroic and Discord, Bazzite's own sysctl file, and TGOS's own records of the development PC (E-125) were read as well; for section C (E-115), Bazzite's page, Fedora's `rawhide` policy source, the package source of the base's SELinux workaround and openSUSE's article; for the notes added in E-116 (item 1, the memory maps, the shutdown wait and section D), the package lists of the base of 0.1.8, Bazzite's `timeout.conf` and systemd v262's `50-default.conf`. Where this page says "the base does not do it", it means that
  its documentation lists the fix as something the user must do. Each item gives a command that checks it on a running TGOS.
- Problems that need a particular GPU, board or headset cannot be settled in a cloud container. They are listed below,
  under "Not done".
- **Since E-291 (2026-12-22) the base's own files were read** for the statements marked E-291: the pinned base of 0.1.8 (45.20261207) was unpacked in a cloud container, and its own programs read the files of items 1 to 6, 10, 11, 14 and 15
  ([record](../evidence/fixes/everyday-on-the-base/README.md)). That shows that a file is found and gives the intended value (for item 14 only that it is found: systemd-coredump itself did not run), not that the symptom goes away on a PC.

## Ranking

Impact is how many users meet it and how much it spoils a session. Effort is the work for TGOS in its image.

| Rank | Annoyance | Impact | Effort | State |
|---|---|---|---|---|
| 1 | Holding a letter key in a game opens a pop-up of accented characters (Plasma 6.7 and later); movement stops | High: every KDE user who holds W, A, S or D | One config file | In 0.1.8, UNIT: [1](#1-the-hold-a-key-pop-up-interrupts-games) |
| 2 | A game closes at once after it was started, because its launch options begin with `gamemoderun` | High: the line is copied from guides and videos | One small script | In 0.1.8, UNIT: [2](#2-games-that-close-at-once-because-of-gamemoderun) |
| 3 | Shader stutter comes back because the shader caches are full (1 GB by default in Mesa and in NVIDIA's driver) | Medium to high | One config file | In 0.1.8, UNIT, for programs outside Steam. By Steam's client, games that Steam starts do not get the Mesa value (read, not seen on a PC): [3](#3-shader-stutter-from-full-shader-caches) |
| 4 | Lag spikes on Wi-Fi from the adapter's power saving | Medium: only Wi-Fi users | One config file | In 0.1.8, UNIT: [4](#4-wi-fi-lag-spikes) |
| 5 | The PC's name changes while the session runs: with no static hostname NetworkManager renames it after DHCP, once or twice per start | Medium: broken sessions are possible, and no stable name on the network | One config file | In 0.1.8, UNIT: [5](#5-the-pcs-name-changes-during-a-session) |
| 6 | A Bluetooth headset drops to the low-quality "call" sound when a game or an app opens a microphone | Medium | One small file, but a trade-off: opt-in | In 0.1.8, opt-in, UNIT: [6](#6-a-bluetooth-headset-drops-to-low-quality-sound) |
| 7 | A game library on a Windows (NTFS) drive: Bazzite calls it unsupported, with compatibility problems or data loss | Medium: dual-boot users | A read-only check and a message | In 0.1.8, UNIT: [7](#7-games-on-a-windows-drive) |
| 8 | Source engine games: missing sound and custom maps, from an SELinux denial (one post says `execheap`; that MP3 decoding is the cause was not shown) | Low to medium | An SELinux policy: touches a security boundary | Not done, decided: no module ([D-090](decisions.md#d-090), a working default, still to be confirmed): [C](#c-source-engine-games-and-selinux) |
| 9 | Commands from guides that the image does not have (`prime-run` and others) | Low | Needs an NVIDIA laptop to check | Not done: [D](#d-other-commands-from-guides) |
| 10 | Sound pops, crackles or starts late after a pause, because WirePlumber puts a sound device to sleep after 5 seconds (for the PC's own analog sound see 18) | Medium: some hardware, TVs in particular | One small file, a trade-off: opt-in | In 0.1.8, opt-in, UNIT: [10](#10-sound-that-pops-after-a-pause) |
| 11 | The mouse cursor flickers or disappears on some graphics cards (Plasma) | Low to medium: depends on the card | One small file, may cost power: opt-in | In 0.1.8, opt-in, UNIT: [11](#11-a-cursor-that-flickers-or-disappears) |
| 12 | A second game drive that is not mounted at login, is read-only, belongs to root or is full: Steam cannot install there (the person's own words are in threads that were not read) | Medium to high: everybody with a second drive | The same read-only check | In 0.1.8, UNIT: [12](#12-a-game-drive-that-is-not-mounted-read-only-without-permission-or-full) |
| 13 | A game library under `/var`, which Steam's container may not see (one news report) | Low: one report, **[UNTESTED]** on TGOS | A note in the same check | In 0.1.8, UNIT: [13](#13-a-library-under-var) |
| 14 | A desktop that stands still for a while after a program crashes, while systemd-coredump copies, compresses and reads its memory (one thread: Brave or Kodi; a native game's core on the development PC was 1.86 GiB; Windows games under Proton usually leave none) | Low to medium: one thread, cause not found | One small config file | In 0.1.9, UNIT; the limit's effect tried on the development PC (E-117): [14](#14-a-desktop-that-stands-still-after-a-program-crashes) |
| 15 | A guide for CachyOS puts `game-performance %command%` in a game's launch options; Bazzite has no such command, so the game does not start | Low: one forum thread found in which a mistyped copy of the line stopped a game; no report of the CachyOS line itself | One small script that only starts the game | In 0.1.9, UNIT: [15](#15-game-performance-from-cachyos-guides) |
| 16 | The screen locks, dims or the PC sleeps during a game played only with a controller: Plasma counts only keyboards, mice and touch as activity, and KWin's controller plugin is off by default (on only in 6.7.0) | Low to medium: controller play where neither Steam, the launcher nor the game holds the screen awake | A small user service | In 0.1.9, UNIT; the service also tried on the development PC with a made-up controller, and in a VM at Plasma's own lock (VIRTUAL, E-740): [16](#16-the-screen-locks-during-a-game-played-with-a-controller) |
| 17 | A PlayStation controller on a USB cable takes over the sound: the game plays through the controller, and voice chat hears its microphone | Medium: everybody who plays with a DualSense or DualShock 4 on a cable and never chose an output | One small file | In 0.1.9, UNIT; the base's own WirePlumber tried with made-up devices: [17](#17-a-playstation-controller-that-takes-over-the-sound) |
| 18 | A pop or click from the speakers or headphones when sound starts after a pause: the kernel powers the PC's analog sound chip down after 1 to 10 seconds | Medium: some mainboards and laptops, all day | A small script in Bazzite's TuneD profiles | In 0.1.9, UNIT; the base's own TuneD tried with made-up chips: [18](#18-a-pop-when-sound-starts-after-a-pause) |
| 19 | The picture stutters or stands still when a game fills the graphics card's memory: since Linux 7.3 the game pushes the desktop's pictures off the card | Medium to high: large textures, or many programs open next to the game | A small user service | In 0.1.9. Its setting was measured on a Radeon with a test program (PHYSICAL): 5 of 5 turns bad without it, 0 of 5 with it; the service itself is UNIT: [D-206](decisions.md#d-206), [record](../evidence/fixes/vram-full/README.md) |
| 20 | The picture stands still for seconds, and a program closes, when something takes all the memory while a game runs | High when it happens; how often it does is not known | A small user service | For the version after 0.1.10, VIRTUAL, with stand-ins for the game: [D-280](decisions.md#d-280), [record](../evidence/fixes/memory-shortage/README.md) |
| 21 | The PC goes to sleep in the middle of a download, a login queue or a long cutscene: Plasma counts 15 minutes without input and doesn't look at what the PC does | High: every long Steam download on a PC with Plasma's defaults | A small user service | For version 0.9, VIRTUAL: [D-475](decisions.md#d-475), [record](../evidence/fixes/stay-awake/README.md) |

## Already handled by the base or by Fedora

These came up in the research and need nothing from TGOS. "Seen" means TGOS has evidence of its own.

- **Too few memory maps** (games such as The Finals, Hogwarts Legacy, DayZ and Counter-Strike 2 crashed with the old limit
  of 65530). Fedora's change to 1048576 was accepted for Fedora 39 in 2023 (the page says to add the new default to `/usr/lib/sysctl.d/` and does not say that it shipped;
  [change page](https://fedoraproject.org/wiki/Changes/IncreaseVmMaxMapCount)), and Arch followed in 2024
  ([GamingOnLinux](https://www.gamingonlinux.com/2024/04/arch-linux-changes-vmmax-map-count-to-match-fedora-ubuntu-for-better-gaming); its address ends "to-match-fedora-ubuntu"). Both pages were read through a tool that summarizes a page.
  The development PC shows 2147483642 (PHYSICAL, 0.1.7 on Bazzite 45.20261125, [settings read](../evidence/physical/settings-2026-12-15.txt)), far above 65530 and above Fedora's value. Two files of the
  base of 0.1.8 set it: `/usr/lib/sysctl.d/10-map-count.conf` (1048576) and, later in the order and so the one that counts, `70-gaming.conf` (2147483642) (E-291). Nothing to do. Check on a running TGOS of 0.1.8: `sysctl vm.max_map_count`. [UNTESTED]
- **NVIDIA does not wake from sleep** after the card's memory was not saved. The NVIDIA image loads the driver with
  `NVreg_PreserveVideoMemoryAllocations=1` (seen in the boot of the NVIDIA variant, VIRTUAL, without an NVIDIA card:
  [record](../evidence/M5/nvidia-variant-boot-0.1.1.txt)). Other sleep problems of NVIDIA cards (the "flip event timeout"
  and a frozen desktop shell) have no known fix in the image.
- **No network or a lost Windows clock next to Windows:** the installer of 0.1.8 sets the clock chip right (KI-03), and
  `tools/check-windows-pc.py` checks a Windows PC before the install. Windows' Fast Startup can only be turned off in Windows.
- **NVIDIA runtime in Flatpak apps out of date after an update,** HDMI-CEC, a hybrid
  laptop that runs games on the weak GPU, and the abandoned `iwd` back end: Bazzite has a service or a switch for each
  (its [issues page](https://docs.bazzite.gg/General/issues_and_resolutions/index.html)).
- **`/dev/ntsync` for Proton:** Bazzite ships it (research note R7-11).
- **The screen locks or the PC sleeps while a game is played with a controller.** Not handled by the base: items 16 and 21. (An earlier version of this page said
  Plasma 6.6 had fixed it. KWin's `gamecontroller` plugin, which counts controller input, is off by default in 6.6, on in 6.7.0 only, and off again from
  6.7.1; its activity counting comes with the pointer emulation below. KDE bug 328987 is closed as fixed in 6.6.0 "when using the 'allow using as pointer
  and keyboard' setting".)
- **Controllers that move the pointer and press keys on the desktop** ("Allow using as pointer and keyboard", on in Plasma 6.7.0; Start opened the menu, the sticks moved the mouse). The KDE maintainer called it an oversight and
  turned it off by default in 6.7.1 ([KDE forum](https://discuss.kde.org/t/controller-setting-allow-using-as-pointer-and-keyboard-should-not-be-default/47983)); one user in that thread says an update turned it on again.
  The base of 0.1.7 has Plasma 6.8.3, where the switch is KWin's `gamecontroller` plugin and is off (PHYSICAL on the development PC, E-127); the base pinned
  for 0.1.8 has 6.8.4, where the plugin is off by default too (its `metadata.json`). Check on a running TGOS:
  `busctl --user get-property org.kde.KWin /Plugins org.kde.KWin.Plugins LoadedPlugins` does not list `gamecontroller`.
- **Shutdown that waits 90 seconds for a service** ("a stop job is running"). Fedora's change for Fedora 38 cut the wait to 45 seconds
  ([change page](https://fedoraproject.org/wiki/Changes/Shorter_Shutdown_Timer)); a Fedora forum thread is titled "45 second timeout at shutdown". Bazzite goes further: its source has
  `etc/systemd/system.conf.d/timeout.conf` in the desktop build with `DefaultTimeoutStopSec=15s`
  ([file](https://raw.githubusercontent.com/ublue-os/bazzite/main/system_files/desktop/shared/etc/systemd/system.conf.d/timeout.conf), read on 2026-12-15 on the `main` branch, as the second audit also read it; the pinned base of 0.1.8 has the file with that line, E-291).
  Nothing to do there, except that a unit with its own longer limit keeps it: `uupd` and `uupd-manual` have 600 s and `tgos-bootentries-finalize` 2 minutes, on purpose
  (`image/files/usr/lib/systemd/system/`). Check on a running TGOS: `systemctl show -p DefaultTimeoutStopUSec`. [UNTESTED]
  The pinned base has the 15 s for the system and for the user's session (its files, read on 2026-12-22, E-326). One part TGOS adds after all: KDE's `plasmashell`
  brings its own 40 s, and one of nine shutdowns of the development PC waited 41 s for it (PHYSICAL, 0.1.8). Since 0.1.9 it gets 15 s, and `usbmuxd`, which
  held another shutdown for 15 s, gets 5 s (UNIT, KI-187).
- **The file indexer (Baloo) reading the whole home folder.** Fedora's package narrows the default folders to Documents, Music, Pictures, Videos and Downloads (a participant in
  [KDE's forum](https://discuss.kde.org/t/discussion-on-baloo-defaults/39526); their role is not named there). In the base KDE's own default (`usr/share/config.kcfg/baloosettings.kcfg`) is
  the same four without Downloads, and the rest of the home folder is left out; Bazzite's `baloofilerc` only repeats that. The reviewer of E-291 ran the base's indexer: a file in `~/Documents` was indexed, one in `~` was not.
- **A PlayStation controller's touchpad that moves the desktop pointer.** Handled in Steam, as far as one forum answer says; not known elsewhere (KI-77, c). Bazzite's build script installs the package `ds-inhibit` and enables `ds-inhibit.service` in the desktop build
  (`build_files/bazzite/07-install-packages.sh` and `12-finalize.sh` on the `main` branch, read on 2026-12-15). TGOS has seen it: the package is in the base's list of packages
  ([manifest](../evidence/fixes/real-pc/base/prover/logs/desktop-manifest.json)) and a process `ds-inhibit` runs in the runtime checks of 0.1.3 to 0.1.5 (VIRTUAL, for example
  [status-a-masked.json](../evidence/M5/0.1.5/runtime-checks/status-a-masked.json)). An answer in Universal Blue's forum thread of September 2024 says that it detects Steam and turns off the touchpad, and that the Deck image has it
  ([thread](https://universal-blue.discourse.group/t/disable-ps5-controller-touchpad/4140)); the build script of 2026 installs it in the desktop build too, so that answer is probably out of date. The original poster of that thread (September 2024, desktop image) had the touchpad
  act as a mouse in a game, and was told to blacklist a kernel module. **Its source, read on the development PC (E-119, [record](../evidence/physical/ki77-2026-12-16/README.md)):** it switches off
  the touchpad's kernel input device (`inhibited`) only while a process named exactly `steam` holds the controller's `/dev/hidraw` node open. Then the desktop pointer and every program that reads the
  touchpad through the kernel get nothing from it, whoever started the game; Steam and programs that read `/dev/hidraw` still get it, and Steam may make it a mouse by its own controller settings (not checked).
  With Steam closed it is never switched off, so then the touchpad moves the pointer and acts as a mouse in Lutris, Heroic or a game started from a terminal. The research found no newer upstream version
  that does otherwise, and Valve's Rust port in `steamos-manager` has the same rule. No PlayStation controller was connected to that PC since 2026-12-10 (its journal), so the touchpad itself was not seen. A post of August 2025 says that people who
  want the touchpad as a mouse on the desktop image disable that service, so there it is what keeps the touchpad from acting as a mouse. A udev rule that makes libinput ignore the touchpad for good (`ENV{LIBINPUT_IGNORE_DEVICE}="1"`, the rule that users post) would make
  that permanent, also for people who use the touchpad as a pointer, and the gap that it would close is not shown, so none was added. `image/build/udev-check.py` accepts such a rule (tried on a draft: it passes), so the earlier note that a rule needs a change of that check
  was too careful. Check on a running TGOS: `systemctl status ds-inhibit`, then connect a DualSense and move a finger on its touchpad with Steam running and not running: by the source, the pointer
  moves only with Steam closed, unless Steam's own controller settings move it. [UNTESTED] with a controller.
- **Games on a second drive in Lutris and Heroic.** Lutris is an RPM in the base (the manifest's layers `rpm/lutris` and `rpm/umu-launcher`, [manifest](../evidence/fixes/real-pc/base/prover/logs/desktop-manifest.json)), so it is not
  sandboxed and sees every folder the person can. Heroic is a Flatpak if the person installs it from Flathub; its manifest opens `/run/media`, `/mnt`, `/media`, `~/Games/Heroic`, Documents and Desktop
  ([manifest](https://raw.githubusercontent.com/flathub/com.heroicgameslauncher.hgl/master/com.heroicgameslauncher.hgl.yml), read on 2026-12-15). A drive mounted somewhere else (say `/games`) is not visible to it:
  `flatpak override --user --filesystem=/games com.heroicgameslauncher.hgl`. Check: `flatpak info --show-permissions com.heroicgameslauncher.hgl`. [UNTESTED] Steam is another case ([item 12](#12-a-game-drive-that-is-not-mounted-read-only-without-permission-or-full)).
- **Games and programs cannot tell Discord what a person does (Rich Presence), because its Flatpak keeps the socket to itself.** Flathub's page asks for a link made by hand ([below](#needs-hardware-or-work-upstream)). Bazzite puts it in the settings of every
  new account (`/etc/skel/.config/user-tmpfiles.d/discord-rpc.conf`, E-291). An account that is older than that file does not get it; then copy the file to `~/.config/user-tmpfiles.d/` and log in again. [UNTESTED]
- **`switcherooctl launch %command%` from guides for laptops with two graphics cards.** Bazzite's `/usr/bin/switcherooctl` is a script that says it was replaced by `cardwire` and starts the program with `cardwire launch` (E-291, read, not run). In Protected Gaming Mode one part of `cardwire`,
  blocking a graphics card, may not work ([protected-gaming-mode.md](protected-gaming-mode.md)). [UNTESTED]
- **A slowdown from the kernel's split-lock handling.** Unless `kernel.split_lock_mitigate` is 0, the kernel makes a program that does a split lock wait and lets one core at a time do it; the kernel's text adds that 0 "will also
  increase system exposure to denial of service attacks from split lock users" ([sysctl text](https://github.com/torvalds/linux/blob/master/Documentation/admin-guide/sysctl/kernel.rst)). A player on Fedora 44 reports 60 to 80
  jittery frames per second in The Division 2 that rose "to the 180's" with `sudo sysctl -w kernel.split_lock_mitigate=0` (one poster, no logs, nobody else tried it: [thread](https://discussion.fedoraproject.org/t/poor-performance-in-just-one-game/197907)). Bazzite already sets it:
  its file [`60-kernel.conf`](https://raw.githubusercontent.com/ublue-os/bazzite/main/system_files/desktop/shared/usr/lib/sysctl.d/60-kernel.conf) is the one line `kernel.split_lock_mitigate=0`, and the development PC
  shows 0 (PHYSICAL, [settings read](../evidence/physical/settings-2026-12-15.txt), E-125). Nothing to do. Check: `sysctl kernel.split_lock_mitigate`.

## The five fixes

Each fix is a file in `image/files/`, which the build installs as it is (`image/build/build.sh`, step 3). Each has its own
test file, and each of its tests fails on the old image, which has no such file. The table above says which version
has each of them.

### 1. The hold-a-key pop-up interrupts games

- **What people see.** Plasma 6.7 added "Alternate characters: Show popup when holding a key". Holding S in a game opens a
  pop-up of ś š ş ß §, and the character stops. A Fedora user reported it for games on KDE 6.7.2
  ([Fedora Discussion](https://discussion.fedoraproject.org/t/keyboard-presses-are-broken-in-games-due-to-os-wanting-me-to-choose-between-literals/197704)).
  KDE's forum has more threads
  ([one](https://discuss.kde.org/t/how-do-i-disable-the-hold-key-for-accents-feature-on-plasma-6-7/47848)).
  Bazzite lists the manual fix under "Desktop environment" on its issues page. A KDE bug report about the same component
  (plasma-keyboard 6.7.6) says the switch also stops a stuck-key fault
  ([bug 529307](http://www.mail-archive.com/kde-bugs-dist@kde.org/msg1235675.html)).
  The base has the component: its package list of 0.1.8 holds `plasma-keyboard` 6.8.4 next to `plasma-workspace` 6.8.4
  ([list](../evidence/M4/0.1.8/base/logs/compare/rpm-new-desktop.txt)). The pop-up is still on by default there: the program's own list of settings
  (`usr/share/config.kcfg/plasmakeyboardsettings.kcfg` in the base) has `diacriticsPopupEnabled` with the default `true` (E-291).
- **The fix.** `image/files/etc/xdg/plasmakeyboardrc` sets `diacriticsPopupEnabled=false` in `[General]`. That is the
  key that the settings page writes when the box is cleared, in `~/.config/plasmakeyboardrc` (read from the same two
  sources above). `/etc/xdg` is the system-wide default of KDE's configuration, and the person's own file wins over it.
  The file does not lock the key. That the settings page writes an explicit `true` when someone turns the pop-up back
  on, and so overrides the system default, is how KDE's configuration classes behave in general; it was not checked
  for this component. [UNTESTED] Seen with the base's own `kreadconfig6` and `kwriteconfig6` (E-291): with TGOS's file the value is `false` for a person who set nothing, and a `true` in the person's own file wins.
- **Not covered.** The login screen has its own copy of the setting (Plasma Login Manager's home), which a game does not see.
- **Check on a running TGOS.** `kreadconfig6 --file plasmakeyboardrc --group General --key diacriticsPopupEnabled`
  prints `false`; hold a letter key in a text field: no pop-up. [UNTESTED]
- **Test.** `tests/test_keyboard_popup_default.py`.

### 2. Games that close at once because of `gamemoderun`

- **What people see.** Many guides tell people to put `gamemoderun %command%` in a game's launch options. Bazzite removed
  GameMode from its images (version 41.20250206, by a post on Universal Blue's forum), so the command does not exist and
  the game does not start. Bazzite's page of common gaming issues says that games will not launch with that option and
  that GameMode is neither installed nor supported ([page](https://docs.bazzite.gg/Gaming/Common_gaming_issues/));
  the forum post says that none of the poster's Steam games would launch
  ([thread](https://universal-blue.discourse.group/t/psa-gamemoderun-has-been-removed-from-bazzite/6687)).
- **The fix.** `image/files/usr/bin/gamemoderun` starts the command it is given with `exec`: the same process, arguments,
  environment (bash adds only `PWD`, `SHLVL` and `_`), signals, working directory and exit status. It says on standard
  error that GameMode is not part of TGOS. Bazzite's page says that GameMode usually does nothing on modern hardware
  and can lower performance, so little is lost. No library is loaded and no setting is changed. If a later base ships a
  `gamemoderun` of its own, the build leaves TGOS's file out and prints a note, so the stand-in never replaces the real
  program.
- **Settings behind it** (0.9, KI-573). `gamemoderun MANGOHUD=1 %command%` works: words of the form `NAME=value` with an ordinary variable name in front of the program are set for it, and so is what the variable
  `GAMEMODERUNEXEC` holds, such as `env DRI_PRIME=1`. In 0.1.8 to 0.1.10 such a line kept the game from starting.
- **Risk.** If a person layers the real `gamemode` package with `rpm-ostree`, this file may collide with the package's own
  `/usr/bin/gamemoderun`; Bazzite does not support layering it. [UNTESTED]
- **Seen in the base (E-291).** The base has no `gamemoderun`. With TGOS's file a program runs under the base's own bash and its exit status is kept.
- **Check on a running TGOS.** Put `gamemoderun %command%` in a game's launch options: it starts.
- **Test.** `tests/test_gamemoderun_shim.py` runs the script, and runs build.sh's install loop against a fake base with and
  without a `gamemoderun`.

### 3. Shader stutter from full shader caches

- **What people see.** Games compile shaders while they run, and the result is kept in a cache of limited size. Mesa's
  default is 1 GB ([Mesa documentation](https://docs.mesa3d.org/envvars)); NVIDIA's driver also stops at about 1 GB and
  then deletes cached shaders, so a game compiles them again at every start
  ([NVIDIA forum](https://forums.developer.nvidia.com/t/pre-compiled-shader-cache-cleaned-by-nvidia-driver-causing-stutter-when-launching-vulkan-apps/336196.md),
  reports on drivers of the 5xx and 6xx series). Ubuntu's gaming guide recommends 12 GB or more for a 2 TB drive
  ([page](https://discourse.ubuntu.com/t/gaming-on-26-04-lts/84950)).
- **The fix.** `image/files/usr/lib/environment.d/60-tgos-shader-cache.conf` sets `MESA_SHADER_CACHE_MAX_SIZE=10G` and
  `__GL_SHADER_DISK_CACHE_SIZE=10737418240` (the same 10 GiB) for the programs of the user's graphical session (systemd's
  `environment.d`; an ssh login does not get them). It does not set `__GL_SHADER_DISK_CACHE_SKIP_CLEANUP`, which would remove
  the limit altogether.
- **Doubt about NVIDIA.** The people in NVIDIA's thread set that variable too, and one of them wrote that the raised size
  alone still lost shaders between starts. So the NVIDIA line may not be enough. The Mesa line follows Mesa's documentation.
  In Steam's issue tracker a commenter (kisak-valve; the page does not state a role) writes that "Steam sets `__GL_SHADER_DISK_CACHE_SKIP_CLEANUP=1` when running games"
  ([issue 11392](https://github.com/ValveSoftware/steam-for-linux/issues/11392)), so for games that Steam starts NVIDIA's cleanup may already be off. That was not checked on a PC.
- **Cost.** Outside Steam a cache can now grow to 10 GB before shaders are dropped. Deleting `~/.cache/mesa_shader_cache` and NVIDIA's
  cache folder gives the space back. The cache of a game that Steam starts has no limit of ours (next point).
- **By Steam's client, games that Steam starts do not get the Mesa value** (read on 2026-12-28, E-1106, [MESA-03](../evidence/graphics-stack/mesa.md); not seen on a PC). Steam's client sets `MESA_SHADER_CACHE_MAX_SIZE=5G` and
  `MESA_DISK_CACHE_SINGLE_FILE=1` itself for a game it starts (one function of `steamclient.so` of client 1792618285 was read; whether Steam ever leaves a value that is already set was not traced). With the cache in one file,
  Mesa 26.3 applies no size limit at all (`docs/envvars.rst`, `src/util/disk_cache.c`), so neither Steam's 5 GiB nor our 10 GiB limits it: that cache grows until it is deleted. The Mesa line therefore serves
  games started by other launchers (Lutris, Heroic, umu) and native programs outside Steam, and the NVIDIA line serves NVIDIA's cache. To see it on a PC, read the names that begin with `MESA_` in the environment of a running Steam game.
  Flatpak passes the caller's environment on to an app unless `--clear-env` is given
  ([manual of `flatpak run`](https://github.com/flatpak/flatpak/blob/main/doc/flatpak-run.xml), read on 2026-12-15), so these variables should reach a launcher that is a Flatpak and was started from the session; that was not tried. [UNTESTED]
- **Seen with the base's systemd (E-291).** Its generator for a person's session prints both variables with these values.
- **Check on a running TGOS.** `systemctl --user show-environment | grep -E 'MESA_SHADER|__GL_SHADER'` after a login.
  [UNTESTED]
- **Test.** `tests/test_shader_and_wifi_defaults.py`.

### 4. Wi-Fi lag spikes

- **What people see.** Wi-Fi power saving makes the adapter sleep between packets, which shows as ping spikes in online
  games. Bazzite documents the fix as a manual file edit ([page](https://docs.bazzite.gg/General/issues_and_resolutions/index.html));
  a Fedora user wrote the same tip ([Fedora Discussion](https://discussion.fedoraproject.org/t/tip-lower-wifi-latency-by-disabling-wifi-power-management/74534)).
- **The fix.** `image/files/usr/lib/NetworkManager/conf.d/90-tgos-wifi-powersave.conf` sets `wifi.powersave = 2`
  (disabled) as the default of every connection that sets nothing itself.
- **Cost.** A laptop on battery uses a little more power. A person who wants power saving back writes a file of the same
  name in `/etc/NetworkManager/conf.d/` with `wifi.powersave = 3`, or sets it for one connection in the network settings.
- **Seen with the base's NetworkManager (E-291).** `NetworkManager --print-config` has no `wifi.powersave` without TGOS's file, so the base sets none, and `wifi.powersave=2` with it.
- **Check on a running TGOS.** `NetworkManager --print-config` shows `wifi.powersave=2` in `[connection]`; after a
  connection is up, `iw dev <name> get power_save` says `off`. [UNTESTED]
- **Test.** `tests/test_shader_and_wifi_defaults.py`.

### 5. The PC's name changes during a session

- **What people see.** A PC with an empty or missing `/etc/hostname` has no static name. NetworkManager then renames it
  after the name that DHCP or a reverse DNS lookup gives (its `hostname-mode` is `default`), when a network comes up and
  again when a lease changes ([bug 2120039](https://bugzilla.redhat.com/show_bug.cgi?id=2120039): the name changed at a
  lease renewal, and the maintainer called it intended). An image starts like that. A related Bazzite report is of a name that
  fell back to the image's default after an update, with an empty `/etc/hostname`
  ([Universal Blue forum](https://universal-blue.discourse.group/t/hostname-changed-on-update/7835)); that is another
  mechanism, which this fix does not change. On KDE a name that changed while the system started once broke the login screen
  and X programs, because X authority entries are tied to the name
  ([Red Hat bug 1370222](https://bugzilla.redhat.com/show_bug.cgi?id=1370222), fixed in KDE's login manager in 2017).
  On the development PC `hostnamectl` shows no static hostname, and the journal has NetworkManager setting the name "from
  DHCPv4" and systemd-hostnamed taking it as the transient name, once or twice per start
  ([note](../evidence/physical/hostname-renaming-2026-12-15.md): PHYSICAL, relayed; the raw output stays out of this public
  repository because it holds the PC's names).
- **When it helps.** Only if the PC has no static name. `hostnamectl` shows "Static hostname:" empty or unset in that case,
  as on the development PC. If it shows a name, NetworkManager already leaves the PC alone ("If a valid static hostname is
  set, NetworkManager will skip the update", NetworkManager.conf(5)), and the cause of a changing name is somewhere else.
- **The fix.** `image/files/usr/lib/NetworkManager/conf.d/90-tgos-hostname.conf` sets `hostname-mode=none` in `[main]`:
  "NetworkManager will not manage the transient hostname and will never set it"
  ([NetworkManager.conf(5)](https://networkmanager.dev/docs/api/latest/NetworkManager.conf.html)). The PC then keeps the
  name that os-release gives (`DEFAULT_HOSTNAME`, "tgos", written by `image/build/branding.py`). A name that the person set
  with `hostnamectl set-hostname` is static, and NetworkManager never replaced it, so it stays.
- **Cost.** Nobody gets a name from the router anymore, and two PCs with this image on one network have the same name until
  one gets another with `hostnamectl set-hostname`. Someone who wants the old behavior writes a file of the same name in
  `/etc/NetworkManager/conf.d` with `hostname-mode=default`.
- **Not done.** Writing a static name at install (the installer could ask for one) is a bigger change and needs a VM.
- **Seen with the base's NetworkManager (E-291).** `NetworkManager --print-config` shows `hostname-mode=none` in `[main]` with TGOS's file and nothing without it.
- **Check on a running TGOS.** `NetworkManager --print-config` shows `hostname-mode=none` in `[main]`; `hostnamectl` shows
  the same transient name for a whole session, and a renewed lease does not change it. [UNTESTED]
- **Test.** `tests/test_hostname_default.py` reads the file and models NetworkManager's rules for shadowing and order, so a
  file of `/etc` with the same name, or a later file, that undoes the setting fails it.

## The opt-in fixes

Three complaints have a fix that gives something up, so they are not defaults of the image. `ujust tgos-tweaks` turns each one on or off for the person who runs it:
`ujust tgos-tweaks` lists them, `ujust tgos-tweaks NAME` says what one does and costs, and `ujust tgos-tweaks NAME on` or `off` writes or removes its file.

- A tweak is one small file in the person's own settings folder (`~/.config`, or `$XDG_CONFIG_HOME` if it is an absolute path). Nothing is written below `/usr` or `/etc`, no password is asked, and the image does not change.
- The helper (`image/files/usr/libexec/tgos/tgos-tweak`) changes files only. It does not restart WirePlumber or log anybody out; it says what to do.
- Turning a tweak off removes only a file whose whole text is what the helper writes. A file of the same name that somebody else made or edited (also one that has the helper's mark), a link (a settings manager can make one; also as a folder
  above the file), and anything that is not a plain file are never changed or removed. The settings folder itself may be a link.
- The recipe refuses to run as root, because the files would go into root's settings.
- Everything the helper writes is [UNTESTED] on a PC. The base's own WirePlumber read the two sound files, on a made-up device, and systemd's generator the third (E-291, [record](../evidence/fixes/everyday-on-the-base/README.md)); KWin did not run. The checks below say how to see it.

### 6. A Bluetooth headset drops to low-quality sound

- **What people see.** A game or an app opens a microphone, and the headset changes from its music profile to the call profile (HSP/HFP), which sounds much worse. Reports:
  [Manjaro forum](https://forum.manjaro.org/t/bluetooth-headset-falls-into-headset-speech-optimised-low-quality-profile-when-running-games/179578),
  [KDE bug 491511](https://bugs.kde.org/show_bug.cgi?id=491511), [Fedora Discussion](https://discussion.fedoraproject.org/t/bluetooth-headphones-disable-pipewire-autoswitching/130312).
  WirePlumber's documentation says the setting `bluetooth.autoswitch-to-headset-profile` is on by default and that the device "is automatically switched to headset mode (HSP/HFP) when an application starts recording"
  ([settings](https://pipewire.pages.freedesktop.org/wireplumber/daemon/configuration/settings.html)).
- **The tweak `bluetooth-headset`.** `~/.config/wireplumber/wireplumber.conf.d/60-tgos-bluetooth-keep-quality.conf` sets `bluetooth.autoswitch-to-headset-profile = false` in `wireplumber.settings`. The headset stays in the music profile.
- **Cost.** In the music profile the headset offers no microphone. A person who needs the headset's own microphone chooses the call profile by hand in the sound settings, or uses another microphone.
- **Not known.** The thread on Fedora Discussion edits WirePlumber's system file instead; its first poster writes that they "managed to change the wireplumber config to disable this 'feature'" and gives no further result, and the one reply says it could not be tested.
  The form used here is WirePlumber's own for settings in a fragment ([its documentation](https://pipewire.pages.freedesktop.org/wireplumber/daemon/configuration/modifying_configuration.html) shows it for another setting). The base has WirePlumber 0.5.18, and with this file its `wpctl settings` shows the setting as `false`, without it as `true` (E-291; no headset).
  A value saved earlier with `wpctl settings --save` may win over a fragment (not checked). The setting for a single device (`bluetooth.disable-autoswitch` in `monitor.bluez.rules`) was not used.
- **Check on a running TGOS.** After `systemctl --user restart wireplumber`, `wpctl settings` lists `bluetooth.autoswitch-to-headset-profile` as `false`; then open a game or a recorder with a headset connected: the profile stays. [UNTESTED]
- **Test.** `tests/test_everyday_tweaks.py`.

### 10. Sound that pops after a pause

- **What people see.** WirePlumber puts a sound device to sleep after 5 seconds without sound; waking it can come with a pop, a crackle or a delay. A thread on Fedora Discussion (Fedora 40, after WirePlumber 0.5 changed its file format) describes delay, popping and cracking, and a reply gives the file below; the reply does not say whether it helped
  ([thread](https://discussion.fedoraproject.org/t/audio-delay-crackling-popping/102599/14)). A PipeWire issue
  ([pop on source start and stop, 2547](https://gitlab.freedesktop.org/pipewire/pipewire/-/issues/2547)) is about the same symptom, judging by its title; it was not read. WirePlumber's documentation names the default (5 seconds) and says that 0 disables the sleep and leaves the device busy
  ([ALSA configuration](https://pipewire.pages.freedesktop.org/wireplumber/daemon/configuration/alsa.html)). A summary of Bazzite's repository that was not checked against it says that Bazzite ships such a rule for its Steam Deck images only.
- **The tweak `sound-idle`.** `~/.config/wireplumber/wireplumber.conf.d/60-tgos-sound-no-idle-suspend.conf` adds a rule to `monitor.alsa.rules` that matches the nodes `~alsa_output.*` and `~alsa_input.*` and sets `session.suspend-timeout-seconds = 0`.
- **Cost.** The devices stay awake and busy while the session runs: a little more power. Devices that are not ALSA nodes (Bluetooth, for example) are not changed.
- **HDMI and DisplayPort from 0.1.10 on.** The base of 0.1.10 keeps these outputs awake by itself ([D-232](decisions.md#d-232)), so the tweak is then for USB and analog devices only. Seen with WirePlumber on a made-up output; [UNTESTED] on a PC.
- **Seen with the base's WirePlumber (E-291).** A made-up device that played a sound was `suspended` 7 seconds after its end without the file, and still `idle` after 10 seconds with it. So the 5 seconds are the base's default on the desktop image too.
- **Not every pop.** A poster on a [Manjaro thread](https://forum.manjaro.org/t/how-to-configure-pipewire-to-stop-speaker-continiously-popping-before-first-sound-played/145524) set the same timeout to 0 (in WirePlumber 0.4's Lua file) and
  still had a pop every second until the first sound played after login; a second file of the same kind did not help either, and the thread has no answer. So this tweak does not cure every pop.
  What was set there is the old file format; whether the new one behaves differently was not shown.
- **Check on a running TGOS.** After `systemctl --user restart wireplumber`, `pw-dump | grep suspend-timeout` shows `0` on the output node; a pause of ten seconds and then a sound starts without the pop. [UNTESTED]
- **Test.** `tests/test_everyday_tweaks.py`.

### 11. A cursor that flickers or disappears

- **What people see.** On some graphics cards the mouse cursor flickers or vanishes in Plasma. Bazzite's page of common issues gives the fix: a file `~/.config/environment.d/99-kwin-force-sw-cursor.conf` with `KWIN_FORCE_SW_CURSOR=1`, and says: "This fix may negatively affect the battery life of your laptop or handheld"
  ([page](https://docs.bazzite.gg/General/issues_and_resolutions/index.html)).
- **The tweak `software-cursor`.** `~/.config/environment.d/99-tgos-software-cursor.conf` has the same line. KWin then draws the cursor itself.
- **Cost.** It may use more power. While the pointer shows, KWin puts every picture together itself, so a full-screen game no longer goes to the screen directly (read in KWin's `workspacescene.cpp`, not measured). It helps only the people whose cursor misbehaves, which is why it is not a default.
- **Seen with the base's systemd (E-291).** Its generator for a person's session prints the variable while the tweak is on. KWin was not run.
- **Check on a running TGOS.** After the next login, `systemctl --user show-environment | grep KWIN_FORCE_SW_CURSOR` prints `KWIN_FORCE_SW_CURSOR=1`. That the cursor stops flickering needs the affected card. [UNTESTED]
- **Test.** `tests/test_everyday_tweaks.py`.

## The check of the game drives

`ujust check-game-drives` reads Steam's list of library folders (`libraryfolders.vdf`, in Steam's folder under `~/.local/share`, `~/.steam` or the Flatpak's) and the kernel's table of mounts (`/proc/self/mountinfo`), and says what is wrong with each
folder where games are kept. The helper is `image/files/usr/libexec/tgos/tgos-game-drives`.

- It is read-only: it changes no file, starts no program, and asks for no password. It prints what is wrong and what to do, and does not do it. The last line says "Nothing was changed."
- Exit status 0: nothing wrong found (a note is not a problem). 1: at least one problem. 2: the check could not be made (no list of libraries, a table of mounts that cannot be read, a list that is cut).
- It does not judge a drive by its name or label, and it does not know what is on it: it reads only the folder, the mount that contains it (`findmnt -T FOLDER` shows the same) and the free space.
- A drive that does not answer (a server that is off, a failing disk) is named after 10 seconds, and the other libraries are still checked (0.9, KI-576). Tried with a mount that never answers (UNIT, E-962).
- Everything it says about real PCs is **[UNTESTED]**: the tests use made-up lists and tables (UNIT).

### 7. Games on a Windows drive

- **What people see.** Bazzite's FAQ says that a Windows game library is unsupported there and can cause compatibility problems or data loss, that the same applies to FAT32 and exFAT, and that Btrfs or ext4 are
  recommended for gaming drives ([FAQ](https://docs.bazzite.gg/General/FAQ/); the wording here is a paraphrase, not a quotation). Its page of common gaming issues tells people to keep games off NTFS partitions
  ([page](https://docs.bazzite.gg/Gaming/Common_gaming_issues/)). TGOS is meant to run next to Windows, so its users meet this more than others.
- **The check.** It names a library on `ntfs`, `ntfs3`, `ntfs-3g` or `fuse.ntfs-3g`, on `fuseblk` (a FUSE driver; usually NTFS, but it can be exFAT, and the message says so), and on FAT and exFAT (`vfat`, `msdos`, `exfat`, `fuse.exfat`).
  For each of them it paraphrases Bazzite's FAQ (unsupported there, compatibility problems or data loss, Btrfs or ext4 recommended). For FAT and exFAT it adds that they have no Unix permissions and no symbolic links (a property of these file
  systems, not a claim from the FAQ). It does not say that a game will fail to start: the FAQ does not say so, and this check has not seen it happen. For NTFS it adds that the Storage page of Steam's settings adds a drive. [UNTESTED]
- **Not known.** Whether an NTFS drive mounted with options that give Unix permissions works for a given game was not tried; the check follows Bazzite's statement and does not judge options.
- **Check on a running TGOS.** Put a library on an NTFS drive in Steam, run `ujust check-game-drives`: one PROBLEM about NTFS, exit status 1. [UNTESTED]
- **Test.** `tests/test_game_drives.py`.

### 12. A game drive that is not mounted, read-only, without permission or full

- **What people see.** Two threads on Universal Blue's forum, found by title and not read: "Auto-Mounting Secondary Drives"
  ([thread](https://universal-blue.discourse.group/t/auto-mounting-secondary-drives/970)) and "[ISSUE] Drive dissappears after reboot"
  ([thread](https://universal-blue.discourse.group/t/issue-drive-dissappears-after-reboot/10099)). What Steam shows for a library on a drive that is not mounted (for example games as not installed) is **[UNTESTED]**: no source was read for it.
  A third thread, "Steam library broken with error message", turned out to be about `LD_PRELOAD`, and is not used.
- **The check.** For a folder that exists it says PROBLEM if: the drive is mounted read-only (in the mount's or the file system's options), or with `noexec`; the person cannot write in the folder or in one that Steam keeps in it (a drive mounted by root belongs to root; it prints
  `sudo chown -h "$USER" FOLDER` with the folder quoted, but not for NTFS and FAT, where the options of the mount decide whose a file is, not for a server or another drive on which a program decides, and not for a folder of the system or a link into it); or the folder is in a place for drives (`/mnt`, `/var/mnt`, `/media`, `/run/media`) but on the system's own drive (`/` or `/var`), which is what an unmounted drive's empty mount point looks like, and games installed
  there would fill the system drive. That last case is a PROBLEM when the folder has no `steamapps` folder in it, and only a NOTE when it has one (Steam has used it, so it may be a plain folder of a PC with one drive; the note says that then it does not apply).
  For a folder that is not there it says to mount the drive if the folder is on another one, and how (open it in the file manager; or an entry in `/etc/fstab` with the option `nofail`). A drive that mounts on first use (`x-systemd.automount`) is mounted by the check's
  first look at the folder, and the table is read again after that; if it is still `autofs`, a NOTE says to run the check again. A NOTE, not a problem, for less than 10 GiB free; from version 0.9 on a PROBLEM for less than 1 GiB, with one thing to do (E-760).
  Since 0.9 it also names a folder that belongs to another account, or that this account may not open, and the Windows folders of single games (`steamapps/compatdata/<number>`) that are not this person's: Wine starts nothing from those (KI-578). A `chown -R`
  is printed only for folders of root or of an account that this PC does not have, and only with `--from=OWNER`: then it changes nothing that belongs to somebody else, also where the check could not look. No `chown` at all is printed if
  another account owns any folder or link on the way to the place, if the place is on a read-only drive or locked with `chattr +i`, if a link that the person did not make leads to another drive, if the folder is the empty place of a drive that is not mounted, or if a link leads to something that is not about games: then the check says so in words and names Steam's own way to a new library. On a slow disk with
  hundreds of games it looks at the Windows folders for 5 seconds and says that it did not see them all. Tried with real files of four owners in 30 made-up libraries, running the check and its commands again and again until nothing was left to do (UNIT, as root).
- **Not done.** Setting up the mount. That changes `/etc/fstab` or a unit for a drive that this check cannot identify, so it only says what to do ([D-051](decisions.md#d-051)).
- **Not known.** That the empty-mount-point test fits how TGOS mounts drives (it was built from how the mount table looks on Fedora-family systems, where `/mnt` is a link to `/var/mnt`).
- **Check on a running TGOS.** `ujust check-game-drives` with a library on an unmounted drive, a read-only drive, and a drive owned by root: one PROBLEM each. [UNTESTED]
- **Test.** `tests/test_game_drives.py`.

### 13. A library under `/var`

- **What people see.** A news report about a Steam beta says that Steam's client runs in a container that can see only certain folders, `/var` not among them, so a library there vanishes and its games show an Install button; `/mnt`, `/srv`, `/media`,
  `/home` and `/opt` are named as working places ([mixed-news.com](https://mixed-news.com/en/steam-container-client-var-game-library-not-mounted-13743/)). The report does not mention Fedora's immutable systems. On them `/mnt` is a link to `/var/mnt`, so
  whether a library at `/var/mnt/...` is hidden on TGOS is **[UNTESTED]**.
- **The check.** For a library whose path in Steam's list starts with `/var/` and is not inside the person's home folder, a NOTE (not a problem): what the report says, and, if it happens to this library, to add it again by its `/mnt/NAME` path in Steam's Storage settings.
- **Test.** `tests/test_game_drives.py`.

## The core dump limit

### 14. A desktop that stands still after a program crashes

- **What people see.** One Fedora thread (tagged Fedora 42; Brave or Kodi having a problem) describes a desktop that cannot switch windows or type while `systemd-coredump` uses about 75% CPU (htop); a second poster reports the same freeze and that storage use grows a lot
  ([thread](https://discussion.fedoraproject.org/t/coredump-causing-computer-freeze/180064)). The cause was not found and no fix was confirmed there. No game and no core size is named. This is one source: the item is small on purpose.
- **What was read.** `coredump.conf(5)` of systemd 257 ([page](https://www.freedesktop.org/software/systemd/man/257/coredump.conf.html)): `ProcessSizeMax=` and `ExternalSizeMax=` default to 32 GiB on 64-bit systems, and a core is written to disk before it is processed.
  The source of systemd v258 (`src/coredump/coredump.c`, read from its repository): with the default `Storage=external` it copies at most `MIN(RLIMIT_CORE, MAX(ProcessSizeMax, ExternalSizeMax))` bytes of the crashed program's memory, compresses the copy into a second file, and reads it for a stack trace.
  A core cut at the limit is marked `COREDUMP_TRUNCATED=1` in the journal entry; the text "Core file was truncated to ... bytes" is logged only with `Compress=no`. The file system and the processor of the PCs in the thread are not known.
- **Seen on the development PC (E-117, PHYSICAL, [record](../evidence/physical/ki77-2026-12-16/README.md)).** A Steam game runs with no core size limit: the journal entry of a real crash of
  Civilization VI (native, 2026-12-15) says `COREDUMP_RLIMIT` is unlimited. Its core was 1.86 GiB (389 MiB on disk) and systemd-coredump took 3.4 s, so it would have stayed whole under this limit.
  In a test, a program of 3 GiB crashed while vkcube drew 240 frames a second: the whole core (as on TGOS 0.1.7) took 3.8 to 5.2 s, the core cut at 2 GiB (the program's own limit, which systemd
  honors the same way) 2.5 to 2.9 s, and vkcube had no hitch in either case (`gameperf.py compare`: no difference found; no monitor connected, so the desktop itself was not watched; 24 CPU threads and an NVMe drive). The cut cores' stack traces in the journal had one frame, `n/a`, against 17 for the whole ones: the cost below, seen on a PC.
  By the source of Wine and Proton (read, not tested), a crash in a Windows game's own code under Proton leaves **no** Linux core: Wine catches the signal and ends the process with an exit code;
  a core is written mainly for a crash on a thread that Wine did not make, such as a driver's own. So the big Proton games that this item worried about mostly do not reach systemd-coredump; native games do.
  systemd-coredump also keeps about 4 GiB of cores (plus the newest one) and deletes the oldest ones first (`coredump-vacuum.c`, systemd 262.1), so the storage that a second poster saw grow stays near that;
  on the development PC the test's cores pushed eight older ones out, six of them from the PC's everyday use.
- **The change** (since 0.1.9). `/usr/lib/systemd/coredump.conf.d/90-tgos-core-size.conf` sets both values to 2 GiB, so that one crash copies, compresses and reads at most 2 GiB of the program's memory (and writes the compressed copy besides) instead of up to 32 GiB.
  Cost: **a cut core has no stacks.** The kernel writes the stacks last, so the cut takes them first: in a test with a small native program (a 400 MiB heap), gdb could not read the call chain from a core that was cut 0.1% short
  ([record](../evidence/fixes/memory-and-cores/cut-core-experiment.txt); native, not Proton, not run through systemd-coredump). A crash of a program over 2 GiB stays recorded (program, signal, time) but gets no stack trace. Cores of smaller programs are whole.
  This is a default although it gives something up (D-050): what goes is the stack trace of the biggest crashes, which a player rarely needs (not measured), and the way back is one file. Storage, compression and the other limits are not touched.
  The way back: a file of the same name (or an empty one) in `/etc/systemd/coredump.conf.d`. A developer who needs the stack of a big program raises the limit that way for the run.
- **Not known.** That this removes the freeze (the thread's cause is not known, and on the development PC a running Vulkan program did not stall during a dump, with or without the limit, but the desktop was not watched), how a dump of more than 4 GiB or one on a smaller PC behaves, and how often a cut core matters. The file itself was not booted on a PC. [UNTESTED]
- **Seen with the base's systemd (E-291).** `systemd-analyze cat-config systemd/coredump.conf` lists the file, and no other file of the base sets a limit. That command joins the files and does not judge them; systemd-coredump did not run.
- **Check on a running TGOS.** `systemd-analyze cat-config systemd/coredump.conf` lists the file; `coredumpctl list` and `du -sh /var/lib/systemd/coredump` show what a crash left; after a crash of a big program `journalctl -t systemd-coredump -o verbose | grep COREDUMP_TRUNCATED` shows `COREDUMP_TRUNCATED=1` when the limit worked. [UNTESTED]
- **Test.** `tests/test_coredump_limit.py` (the file is read byte by byte, and the real `systemd-analyze` is asked which files it reads for the whole image tree), [record](../evidence/fixes/memory-and-cores/README.md).

## What a security fix costs: lighting of some keyboards and mice, input-remapper for other accounts

Not an annoyance that TGOS fixes, but one it causes. The base gave every program of the person at the screen the device nodes of hundreds of
keyboards and mice, so that RGB programs could reach them; any program could then also read every keystroke ([known-issues.md](known-issues.md),
KI-83). Since 0.1.9 `72-tgos-input-access.rules` keeps the nodes that carry keys or pointer movements away from those
programs: event nodes of keyboards, mice, touchpads, touchscreens, tablets and pointing sticks, and every hidraw or hiddev node whose report
descriptor declares keys. Interfaces that declare no keys stay as they were ([D-075](decisions.md#d-075)). Nothing below was tried on a PC: what
each program does was read in its sources, not run. [UNTESTED]

- **OpenRGB and Solaar lose Logitech's G mice.** These mice take lighting and DPI over HID++ on an interface that also declares a keyboard:
  - by cable: a G502 X's interface 1 declares a Keyboard collection beside its HID++ collections (a published descriptor);
  - through a Lightspeed receiver: Linux's `hid-logitech-dj` makes a HID device for the mouse that begins with a keyboard descriptor, and
    OpenRGB's detectors for these mice (for example `046d:407f`) open that one.

  The receiver's own HID++ interface declares no keys and stays; Solaar talks to receivers there. Whether Solaar then still reaches a paired
  mouse's settings was not checked.
- **OpenRGB and Solaar lose a Logitech keyboard's own HID device** behind a receiver (`hid-logitech-dj` begins it with a keyboard descriptor) and
  over Bluetooth (one HID device carries both the keys and HID++). Other keyboards lose their lighting where the lighting interface also declares
  keys. Which ones do (wired G keyboards, other makers) was not checked; the check below tells for one device.
- **Steam Input keeps Valve's controllers.**
  - By cable (the 2015 Steam Controller and its dongle, the Steam Deck): SDL reads the vendor interface, which declares no keys and stays, and the
    USB node stays. (The Steam client's code is closed; what it opens is inferred from SDL.)
  - Over Bluetooth, and the 2026 controller: one HID device carries the controller's reports and the keys of its "lizard mode". Its hidraw node
    stays by an exception for Valve's vendor number ([D-077](decisions.md#d-077)). Other programs can then read those lizard keys too (KI-109).
  - The keyboard and mouse event nodes that lizard mode makes lose the tag. The desktop still gets them through logind; Steam reads the hidraw node.
  - Not checked: the receivers of the 2026 controller (`28de:1304`, `28de:1305`).
- **Other game controllers stay.** Their event nodes (`ID_INPUT_JOYSTICK`) and their hidraw nodes, which declare no keys, keep the tag; so do the nodes of the one known
  controller that declares keys too, the Xbox Elite Series 2 over Bluetooth ([D-480](decisions.md#d-480); 0.1.9 and 0.1.10 took them, KI-570), and so do the
  DualSense's motion sensors. The DualSense's touchpad is a node of its own and loses the tag where a base rule gave it (OpenRGB's rule names the
  DualSense). Steam reads the touchpad through the controller's hidraw node; a game or emulator that opens the touchpad's event node itself loses it.
  `/dev/uinput`, where Steam Input makes its virtual controllers, is not touched.
- **Tablets, touchpads and touchscreens** lose the tag where a base rule gave it. KWin and gamescope open them through logind, as before. A program
  that opens them itself needs the way back below; which programs in the base do so was not checked.
- **OpenTabletDriver** (`ujust opentabletdriver install`; not in the image) reaches its tablets from 0.9 on: the recipe now puts that program's rules behind
  TGOS's. Up to 0.1.10 they came before it, TGOS took the USB node of many tablets away again, and the program did not find the tablet (KI-557).
  Where it was installed then, run `ujust opentabletdriver install` once more on 0.9 and restart. Seen with a made-up tablet in a small VM
  ([record](../evidence/fixes/yubikey-and-tablet-nodes/README.md)), with no real one.
- **YubiKeys** do challenge-response (KeePassXC, `ykchalresp`, `ykman otp`) from 0.9 on: they keep the USB node and the hidraw nodes that the base gives. The price: every
  program of the person can read what the key itself types, its one-time codes and a stored password ([D-474](decisions.md#d-474)). When another account comes to the screen, the nodes are that
  account's; a program that has had the key open since before keeps it until the key is unplugged, so on a shared PC take the key out when somebody else takes over. Up to 0.1.10
  these programs said "Access denied (insufficient permissions)" or did not connect (KI-556). Seen with made-up keys in the same VM, with no real one, and not with KeePassXC.
- **Check.** `/usr/libexec/tgos/tgos-hid-keyboard /sys/class/hidraw/hidrawN` prints `keyboard` for a node that is taken away (a YubiKey's stays), and `none`,
  `valve-controller` or `known-controller` for one that stays; `getfacl /dev/hidrawN` shows whether the person has it.
- **The way back for one device**, at the cost that every program of the person can read that device's keys again:
  1. Find the HID device: `udevadm info -q path /dev/hidrawN` ends in `.../BBBB:VVVV:PPPP.NNNN/hidraw/hidrawN` (bus, vendor, product).
  2. Write a rule file in `/etc/udev/rules.d` whose name sorts after `72-tgos-input-access.rules` and before `73-seat-late.rules`, for example
     `72-zz-local-lighting.rules` with `SUBSYSTEM=="hidraw", KERNELS=="0003:046D:407F.*", TAG+="uaccess"` (a G502 behind a Lightspeed
     receiver). For a device behind a receiver, name the device's own numbers, never the receiver's USB numbers (`ATTRS{idProduct}=="c539"`):
     those would also give back every keyboard paired with the same receiver. A program that uses the USB node (`libusb`) also needs
     `SUBSYSTEM=="usb", ATTR{idVendor}=="1a2b", ATTR{idProduct}=="3c4d", TAG+="uaccess"` with the device's USB numbers.
  3. `sudo udevadm control --reload`, then unplug the device and plug it in again. For a device that cannot be unplugged, restart.
- **OpenRGB and the lights of memory modules and mainboards** (the version after 0.1.10, [D-237](decisions.md#d-237), KI-265): these hang on a bus of the mainboard that the base gave
  to every program, and on which a wrong write can break the PC. Only root uses it now. Whoever has used OpenRGB when that version arrives keeps the access; whoever installs it later runs
  `ujust tgos-mainboard-bus on`. Lights of USB devices need nothing. [UNTESTED] on a PC.
- **input-remapper** works for the person at the screen as before (TGOS's installer puts that person into `wheel`), but no longer for another
  account outside `wheel`: only root and `wheel` may call its service ([D-076](decisions.md#d-076), KI-84). [UNTESTED] In the version after 0.1.10 its window asks for the password each time it starts its helper ([D-277](decisions.md#d-277))
- **Record:** [E-154](../evidence/input-devices-2026-12-15/README.md), with the independent review's fixes (section 9).

## Pasted commands

### 15. `game-performance` from CachyOS guides

- **What people see.** Guides for CachyOS put `game-performance %command%` in a game's Steam launch options. The program is CachyOS's
  ([script](https://raw.githubusercontent.com/CachyOS/CachyOS-Settings/master/usr/bin/game-performance)): it holds the `performance` profile of power-profiles-daemon with `powerprofilesctl launch` while the game runs, and by
  default wraps the game in `systemd-inhibit` so that the screen does not lock. Bazzite has no such command. In a thread on Universal Blue's forum a player asked "Does Bazzite have something similar?"; the answer wrote
  the profile switch by hand, a mistyped copy of it was tried, and the player wrote "I just tried that and the game failed to launch"
  ([thread](https://universal-blue.discourse.group/t/performance-mode-auto-apply-script/2875), July 2024). That a missing command stops a game from starting is what Bazzite's page says for `gamemoderun` (item 2).
  No report of the CachyOS line itself failing on Bazzite was found, so how many people meet it is not known.
- **The fix** (since 0.1.9). `image/files/usr/bin/game-performance` says on standard error that it is not part of TGOS and starts the program it is given with `exec`: the same process, arguments, environment, signals and working
  directory, as `gamemoderun` does. It asks no daemon, changes no setting and writes no file. If a later base ships a `game-performance` of its own, the build leaves this one out and prints a note.
- **Why it does not switch the profile.** On this base the power profile is kept by tuned-ppd: the image's default is `balanced`, and a profile chosen after installation stays across starts (the development PC
  was set to `performance` that way; [E-125](../DEVELOPMENT.md), [settings read on the PC](../evidence/physical/settings-2026-12-15.txt)). That read lists `tuned-adm` and `busctl` and no `powerprofilesctl`, and
  TuneD's spec file lists no `powerprofilesctl` in its `ppd` package ([`tuned.spec`](https://raw.githubusercontent.com/redhat-performance/tuned/master/tuned.spec), `%files ppd`, read on 2026-12-15). A first version of this file held
  the profile with `powerprofilesctl launch` when it was there and otherwise started the game. An independent reviewer pointed out that tuned-ppd's `HoldProfile` calls `switch_profile`, which sets TuneD's own profile
  (`tuned/ppd/controller.py`, read again on 2026-12-15): even the trial hold would change TuneD's profile twice before the real hold, for a client that is not there (E-291: the base of 0.1.8 has no `powerprofilesctl`). Whether a profile makes any game faster is not shown
  either (CachyOS's own forum has [a thread that asks](https://discuss.cachyos.org/t/what-does-setting-the-power-profile-accomplish-in-game-performance-script/27545)). So the stand-in only keeps the launch from
  failing. [UNTESTED] on a PC.
- **What it leaves out.** CachyOS's hold of the profile, and its `systemd-inhibit`, which keeps the screen from locking during the game.
- **Seen in the base (E-291).** The base has no `game-performance`. With TGOS's file a program runs under the base's own bash and its exit status is kept.
- **Check on a running TGOS.** Put `game-performance %command%` in a game's launch options: it starts, and the Steam log shows the note.
- **Test.** `tests/test_game_performance_shim.py` runs the script, and runs build.sh's install loop against a fake base with and without a `game-performance` and a `gamemoderun`.

## Activity from game controllers

### 16. The screen locks during a game played with a controller

- **What people see.** In a game played only with a controller, the screen dims, locks or turns off, or the PC goes to sleep, as if nobody were
  there: Plasma's defaults lock the screen after 5 minutes and, on a desktop, put the PC to sleep after 15. The request to count controllers is KDE's
  [bug 328987](https://bugs.kde.org/show_bug.cgi?id=328987), opened in 2013, with reports from 2026 (one with Wine in March) and a duplicate merged in
  August 2026.
- **Why.** KWin counts as activity only what libinput handles (keyboards, mice, touch); libinput does not handle game controllers. KWin's
  `gamecontroller` plugin counts controller input, but it also moves the pointer and types keys with the controller, and it is off by default except
  in 6.7.0 (the commit that turned it off again, KWin MR 9424, names a hotplug race). On the development PC, Plasma 6.8.3 has it off (PHYSICAL, E-127).
- **Who is left out.** Much of the time something else holds the screen awake. Steam, while it runs, does so for about 30 seconds after controller or
  mouse activity it sees (Valve in [steam-for-linux issue 5607](https://github.com/ValveSoftware/steam-for-linux/issues/5607)). Heroic holds it for the
  whole game (Electron's display-sleep blocker, in its `launcher.ts`), Lutris does by default ("Prevent sleep"), and many SDL games do. Left are games
  started without those (Wine, Proton or umu directly, some launchers and emulators), controllers that Steam does not see, and people who turned those
  options off. How many people that is was not measured, so the impact is rated low to medium.
- **The change** (since 0.1.9). A small user service, `tgos-controller-activity.service`, runs `/usr/libexec/tgos/tgos-controller-activity` in the desktop session.
  It reads a device only if udev marks it as a game controller and as nothing that types or points, and the kernel's list of what it has shows a
  controller button or a main stick, wheel or pedal axis, no letter keys and no pointer motion; it checks that list again on the opened file. It opens
  them read-only and without grabbing them, so games see every event as before. (From 0.9 on it also reads the Xbox Elite Series 2 over Bluetooth, which has letter
  keys beside its sticks and buttons; the kernel keeps those keys from it, KI-570.) The controllers of some kernel drivers are left alone, because the
  driver changes the device when the node is opened (read in Linux's source): hid-steam takes the 2015 Steam Controller out of its mouse and keyboard
  mode, and hid-wiimote turns on a Wii Remote's camera, motion sensor and extensions. That leaves out everything those drivers drive, the Steam Deck's
  controls, the Wii U Pro Controller and the Balance Board included. From 0.9 on it leaves Thrustmaster's force feedback wheels and HORI's truck wheel alone too: an opened
  Thrustmaster wheel draws more power and can run its fan, and HORI's sets the order of its axes by the program that opens it (KI-572). While one of these is in use, only
  Steam, the launcher or the game keeps the screen on. A button or d-pad press, or a stick, trigger or pedal moved by a twentieth of
  its range (a tenth of a centered stick's way to one side), counts; the jitter of an axis that rests off center does not, which KWin's plugin counts, nor does
  the first report of a stick after the controller came ([KI-413](known-issues.md), for the version after 0.1.10). From 0.9 on it sleeps between those
  calls and doesn't wake for each of a controller's up to 1000 reports a second ([KI-579](known-issues.md)). At
  most every 5 seconds, and once more at the end of those 5 seconds if a button or the d-pad was pressed, or if a stick, trigger or pedal is somewhere else by then, it calls
  `org.freedesktop.ScreenSaver.SimulateUserActivity`; in Plasma that is KWin, which restarts every idle timer of the session, as its own plugin does for
  a controller event. It needs no new rights: the person at the screen may already read their controllers (systemd's `uaccess`). Nothing of the input
  is kept or logged. [D-057](decisions.md#d-057).
- **Cost.** A bumped controller wakes the screen, as a bumped mouse does. A game held still with a stick pressed all the way (no new events) is not
  activity, as in KWin's plugin. A new controller is seen up to about 6 seconds after it appears. The way back for one person:
  `systemctl --user mask --now tgos-controller-activity.service`.
- **Shown.** On the development PC, the service from the repository with the unit's hardening and a made-up controller (`/dev/uinput`): a call at a
  button press, one 5 s later for a second press, one at a stick moved by 10 %, one at a d-pad press; none at jitter or at 3 % movements; KWin's idle
  notifications (those that the screen locker and PowerDevil follow) went from idle to resumed at each call and at nothing else; the service opened
  only the controller, not the keyboard and mouse nodes that the same user could read; 15 MB of memory (PHYSICAL,
  [record](../evidence/fixes/controller-activity/on-the-pc.txt)). Not shown: a lock or sleep timeout that did not fire, a real controller, and the
  unit started by an image. [UNTESTED]
- **Check on a running TGOS.** `systemctl --user status tgos-controller-activity`; with a controller connected, `journalctl --user -u
  tgos-controller-activity` names it ("watching game controller ..."). Set the screen lock to one minute, play with the controller only for two minutes,
  with Steam closed: the screen stays unlocked. [UNTESTED]
- **Test.** `tests/test_controller_activity.py`; 90 of 90 planted faults caught
  ([planted-faults.py](../evidence/fixes/controller-activity/planted-faults.py)).

## Sound

Both items are defaults of the image. For both, the base's own programs were run in a cloud container on the unpacked base (45.20261207), with TGOS's files and with devices that do not exist
([record](../evidence/fixes/everyday-sound/README.md), E-290). No sound was played and no PC was used.

### 17. A PlayStation controller that takes over the sound

- **What people see.** A DualSense, DualSense Edge or DualShock 4 on a USB cable is also a USB sound card: a small speaker or headphone socket, and a microphone. A person who never chose an output gets the game's sound on the
  controller when it is plugged in, and voice chat hears the controller's microphone. A Bazzite user asks "How do I prevent my audio output from defaulting to my Dualsense controller?"
  ([question](https://answeroverflow.com/m/1348401980351189182), no answer on the page); a Steam Deck owner writes "I noticed the audio settings defaulted to the Dualsense"
  ([thread](https://steamcommunity.com/discussions/forum/11/4406291330027169590), 2024). Two reports; how many people meet it was not counted.
- **Why.** WirePlumber gives a USB sound device a higher priority than the mainboard or the monitor (`scripts/monitors/alsa.lua` in the base: 1100 for the controller's speaker, 1009 for the mainboard's output, 696 for a monitor; 2100
  against 2009 for the microphones). With no choice by the person, the highest wins. Reproduced with the base's WirePlumber 0.5.18, with a plain device and with the split devices that the base's ALSA profile makes of a DualSense.
- **The fix.** `image/files/usr/share/wireplumber/wireplumber.conf.d/60-tgos-controller-sound.conf` gives the sound devices of these controllers the priority 100, below every other device. The names are Sony's controllers and the DualShock 4 USB
  adapter only; Sony's headsets and other makers' controllers and headsets are not touched. [D-146](decisions.md#d-146).
- **What stays.** The controller can still be chosen: a choice in the sound settings wins over every priority (tried with `wpctl set-default`, speaker and microphone). When it is the only sound device, it is used. A PC with no other
  microphone still gets the controller's.
- **Who sees a difference.** A person who wants the sound on the controller and never chose it must choose it once.
- **Not covered.** A person who chose the controller once, on purpose or not, keeps that choice. A controller on Bluetooth has no sound device of this kind. The device names are from public reports of these controllers, not from a TGOS PC. [UNTESTED]
- **Way back.** An empty file of the same name in `~/.config/wireplumber/wireplumber.conf.d` (tried).
- **Check on a running TGOS.** With the controller on a cable, `wpctl status` shows the star at another output, and this shows 100 for each of the controller's devices:
  `pw-dump | jq -r '.[].info.props? | select(."node.name"? // "" | test("^alsa_.*usb-Sony_.*(Wireless_Controller|DUALSHOCK)") and (endswith(".split") | not)) | "\(."node.name") \(."priority.session")"'`. [UNTESTED]
- **Test.** `tests/test_everyday_sound.py`.

### 18. A pop when sound starts after a pause

- **What people see.** A pop or click from speakers or headphones when a sound starts after a pause, or a few seconds after it ended. Posters in
  [KDE's forum](https://discuss.kde.org/t/popping-clicking-sound-when-using-balanced-power-saving-profile/28081) (January 2025) traced it to TuneD's profiles for "Balanced" and "Power Saver", and taking the audio part out of the profile fixed it
  for two of them; a [Fedora thread](https://discussion.fedoraproject.org/t/unable-to-automatically-set-snd-hda-intel-power-save-to-0/141784) ends at TuneD too. Universal Blue's forum has a
  [Bazzite thread](https://universal-blue.discourse.group/t/bazzite-audio-crackling/4682) that names the chip's power saving. No report names "Performance"; it is included because the kernel's own delay there is shorter.
- **Why.** The kernel powers an HD-audio chip down when it was not used for a while; its [text on power saving](https://docs.kernel.org/sound/designs/powersave.html) says that "you might hear click noise/pop when changing the
  power state". The base's kernel does it after 1 second (`CONFIG_SND_HDA_POWER_SAVE_DEFAULT=1`), TuneD's `balanced` sets 10 seconds, and the performance profile sets nothing, so there it is 1 second.
- **The fix.** Bazzite's TuneD profiles for the desktop's settings "Balanced" and "Performance" also include `tgos-sound-awake`. Its script writes `on` to the `power/control` of the PC's analog HD-audio chips when the PC runs on AC power (or has no
  battery), and gives them back to the kernel when the profile ends. "Power Saver" and battery use stay as Bazzite has them. The sound part of a graphics card or of a processor's graphics (HDMI, DisplayPort) is left out, because keeping it
  awake can keep the graphics card awake while the monitor sleeps (KI-81). [D-145](decisions.md#d-145).
- **Seen with the base's TuneD 2.29.0 and tuned-ppd:** the chip is `on` after the start, after "Performance" and after "Balanced", and `auto` in "Power Saver", in the battery profile, in "Performance" chosen on battery, and after TuneD ends; both HDMI chips stay `auto`. The base's
  SELinux policy allows TuneD each step. A PC that changes to an image without TGOS's profile keeps working power settings.
- **Cost.** The chip and its controller draw power all the time on AC power. That was not measured.
- **Not covered.** (KI-170) "Power Saver", where the pop can stay; chips that the kernel drives another way (Intel's SOF driver in many laptops, a mainboard whose sound is a USB device inside); USB sound devices, and up to 0.1.9 HDMI and TVs, which the base of 0.1.10 should cover [UNTESTED] (for these the opt-in
  tweak of [item 10](#10-sound-that-pops-after-a-pause)); a pop with another cause, such as an amplifier in the speakers. In "Performance" the script looks at the power supply only when that setting starts, because the base has no battery
  profile for it: unplugged later, the chip stays awake, and plugged in later, it stays with the kernel until the next change of the setting. A sound chip that appears late is seen at the next
  change of the power setting, and each change lets the chip go for a moment, so one pop is possible there.
- **HDMI and DisplayPort from 0.1.10 on.** Its base never puts these outputs to sleep, so that a TV or a receiver does not swallow the first seconds of a sound ([D-232](decisions.md#d-232)). A graphics card may draw more power while the
  monitor sleeps. To have the old way back, make `~/.config/wireplumber/wireplumber.conf.d/61-hdmi-sleeps.conf` with the text of the base's `/usr/share/wireplumber/wireplumber.conf.d/51-disable-suspension.conf` and `5` in place of `0`, and
  log in again (seen with WirePlumber on a made-up output, with the file in the folder for the whole system) [UNTESTED].
- **Way back.** `sudo mkdir -p /etc/tuned/profiles/tgos-sound-awake && echo '[main]' | sudo tee /etc/tuned/profiles/tgos-sound-awake/tuned.conf`, then restart: TuneD takes this empty profile instead of the image's, and the chip stays `auto`
  (tried with the base's TuneD, not on a PC).
- **Check on a running TGOS.** `grep . /sys/bus/hdaudio/devices/hdaudioC*/power/control` shows `on` for the analog chip and `auto` for the others (no line for it: the PC's sound is not such a chip); a sound after 30 seconds of silence starts
  without the pop. [UNTESTED]
- **Test.** `tests/test_everyday_sound.py`; the build stops if a later base changes these profiles or the settings that use them (`image/build/sound-profiles.py`).

## Settings that KDE already has

Mouse acceleration and push-to-talk are two things that people miss from Windows. What can be set is in System Settings. TGOS changes neither by itself and has no `ujust` tweak for them: the switch is one click, and a tweak would have to edit a file that KDE writes too
([D-147](decisions.md#d-147)). The names are from the base's Plasma 6.8.4 (E-291); nobody has clicked through them on a TGOS. [UNTESTED]

- **The mouse feels different from Windows, or speeds up when it is moved fast** (threads: [Universal Blue](https://universal-blue.discourse.group/t/why-is-mouse-acceleration-enabled-by-default/10954),
  [Fedora](https://discussion.fedoraproject.org/t/mouse-pointer-acceleration-defaults-under-plasma-wayland-on-install/179313)). System Settings, Mouse: turn off "Enable pointer acceleration". It counts for one mouse at a time (KWin stores it by the
  mouse's name and ids), so do it again for a new mouse.
- **Push-to-talk during a game.** On Wayland a program hears keys only while it is in front, so a voice program has to ask KDE for a global shortcut. Discord does that now: its [post of 2026-11-12](https://discord.com/blog/discord-linux-a-year-of-upgrades)
  says that push-to-talk works on Linux when Discord is not in front. Two faults were reported with it that autumn:
  - *Talking stops when another key is pressed* ([CachyOS forum](https://discuss.cachyos.org/t/discord-ptt-broken/38786)). KDE fixed it in `kglobalacceld` 6.8.4 ([change](https://invent.kde.org/plasma/kglobalacceld/-/merge_requests/130)), the version that
    the base of 0.1.8 has; the new function is in the base's library (E-291).
  - *The key does nothing in the game anymore.* KDE keeps a key that is a global shortcut to itself, so a letter that is push-to-talk cannot be typed or used in a game while Discord runs
    ([KDE's forum](https://discuss.kde.org/t/allow-letters-to-be-used-as-single-key-global-shortcuts-without-disabling-input-globally/47045)). It was open at KDE in November 2026 (bug 527548, by that thread). Choose a key that the game does not use.
- **Push-to-talk in a voice program that still runs as an X11 program.** This is for such programs only, not for a Discord that runs on Wayland ([its Flatpak does by default](#needs-hardware-or-work-upstream)). KWin passes on Ctrl, Alt, Shift and Meta, and keys pressed
  together with Ctrl, Alt or Meta, but no mouse buttons (`kwin.kcfg`: `XwaylandEavesdrops` is `Combinations`, `XwaylandEavesdropsMouse` is `false`). So a push-to-talk key of Ctrl, Alt or Shift needs no change. For a side button of the mouse: System Settings,
  Legacy X11 App Support, "Listening for mouse buttons": "Allowed" (KDE calls it "Moderate security"; it fixed it for one poster, and not the middle button for another: [CachyOS forum](https://discuss.cachyos.org/t/wayland-global-hotkeys-for-ptt-and-the-middle-mouse-button/13437)).
  "Always allowed" for keystrokes lets every X11 program read what is typed in any other; KDE's own text there warns of stolen passwords, so do not use it.

## Not done

(Items A and B, the Bluetooth headset and the Windows drive, are now items 6 and 7 above. The letters C and D stay as they were, because other pages link to them.)

### C. Source engine games and SELinux

Bazzite's page tells people to build an SELinux policy module from the audit log, and warns that it can weaken security.
A policy module changes a security boundary of TGOS, so it needed a decision record first: **no module is shipped** ([D-090](decisions.md#d-090), E-115, THEORETICAL; a working default, still to be confirmed; open point [KI-120](known-issues.md)).
Everything below was read through a tool that summarizes a page, so the words are the summary's, not the page's.

- **The recipe.** The page names Left 4 Dead 2 and gives `ausearch -c 'hl2_linux' --raw | audit2allow -M my-hl2linux`, then `semodule -X 300 -i my-hl2linux.pp` ([page](https://docs.bazzite.gg/Gaming/Common_gaming_issues/)).
  As summarized, it says to try it only after the problem shows, that it is meant for advanced users and that misuse can break other components. One post says the log shows an `execheap` denial ([thread](https://answeroverflow.com/m/1250417362314723348)); the denial text is not quoted there, and that MP3 decoding is the cause was not shown.
- **What it probably grants (an inference, not seen on a PC).** In Fedora's `rawhide` policy a program in the person's own (unconfined) domain gets `execheap` only when the boolean `selinuxuser_execheap` is on
  ([`unconfined.if`](https://raw.githubusercontent.com/fedora-selinux/selinux-policy/rawhide/policy/modules/system/unconfined.if), excerpt in the [record](../evidence/fixes/everyday-decisions/sources/unconfined.if.excerpt); the base ships `selinux-policy-targeted` 45.28, whose source was not read, and the boolean's default was not found).
  SELinux names domains, not programs, and a game runs in the person's own domain (not checked), so a module built from the game's denial is probably the same permission as the boolean gives, for every program in that domain.
- **The name match may not be a safe selector (general knowledge of `prctl(2)` and `ausearch(8)`, not tried).** `ausearch -c` picks denials by the name that a process has, which the process can change, so another program that calls itself `hl2_linux` could have its denials put into the module. That needs a program that already runs as the person.
- **What the base already has.** The package `ublue-os-selinux-workarounds` (0.1-1.fc45, in the [package list](../evidence/M4/0.1.8/base/logs/compare/rpm-new-desktop.txt)) installs one module, `allow kernel_t self:process execmem;`, a narrow temporary mitigation for a Linux 7.0 composefs problem
  ([spec](../evidence/fixes/everyday-decisions/sources/ublue-os-selinux-workarounds.spec), [module](../evidence/fixes/everyday-decisions/sources/ublue_os_composefs_execmem.te), from the `main` branch of ublue-os/packages, which may differ from the package in the base). It does not cover this denial.
  openSUSE met a similar problem for Proton and Wine, rejected the global boolean `selinuxuser_execmod` as a loss of a protection, and enables it when the RPM of Steam or Lutris is installed; Flatpak apps get nothing
  ([article](https://security.opensuse.org/2025/06/06/selinux-gaming.html)). TGOS's base ships the Steam RPM, so the same rule would mean always on here.
- **Not tried.** Bazzite's recipe on TGOS, and whether a local module survives an update. [UNTESTED]
- **Check on a running TGOS if someone has the symptom.** Run the game once, then save `ausearch -m avc -c hl2_linux` and `ausearch -c 'hl2_linux' --raw | audit2allow` (the second shows the rule, not a module). That output would show what the module contains. [UNTESTED]

### D. Other commands from guides

`prime-run` (NVIDIA laptops) is pasted the same way as `gamemoderun`. (`game-performance` from CachyOS is now [item 15](#15-game-performance-from-cachyos-guides).) A `prime-run`
that sets NVIDIA's offload variables on a PC without an NVIDIA GPU would break OpenGL there, so it must check first. It
needs a hybrid NVIDIA laptop to try on.

**Looked at again on 2026-12-15, and not built.** The search was thin: three web searches for `prime-run` and Bazzite on hybrid NVIDIA laptops, and the two Universal Blue threads below read through a tool that summarizes a page.
Bazzite's issue tracker, Reddit and other forums were not searched. In neither thread was a missing `prime-run` the problem; both are about the NVIDIA card not being used at all
([June 2024](https://universal-blue.discourse.group/t/nvidia-optimus-wont-work-with-steam-games/2347), no fix confirmed; [December 2024 to July 2025](https://universal-blue.discourse.group/t/nvidia-gpu-not-being-used-bazzite-41-nvidia-edition/5907)).
The answers there were the "Run using dedicated graphics card" option of the shortcut, `switcherooctl`, the variables `__NV_PRIME_RENDER_OFFLOAD=1`, `__GLX_VENDOR_LIBRARY_NAME=nvidia` and `__VK_LAYER_NV_optimus=NVIDIA_only` in the launch options or in
`~/.config/environment.d`, and, for the one fix that a second user confirmed, enrolling the NVIDIA driver's signing key for Secure Boot (how TGOS handles that key: [install-and-recovery.md](install-and-recovery.md)).
In the base of 0.1.8 (desktop, read on 2026-12-22, E-291) there is no `prime-run`. `switcherooctl` is there, as Bazzite's own script that hands over to `cardwire` ([above](#already-handled-by-the-base-or-by-fedora)); `cardwired.service` is
enabled and there is no `switcheroo-control.service`. Whether the shortcut option works with `cardwire` was not tried. The NVIDIA base's files were not read; its package list has no package whose name holds `prime`, `switcheroo` or `optimus` either
([list](../evidence/M4/0.1.8/base/logs/compare/rpm-new-nvidia.txt)). Check on a running TGOS: `command -v prime-run switcherooctl`, `systemctl status cardwired`. [UNTESTED]
A `prime-run` would not have helped the people in those threads, and it could break OpenGL on a PC where it is pasted by mistake, so none was written.

### Needs hardware or work upstream

- Waking from sleep on particular NVIDIA, AMD and board combinations; one GPU's lost video output after the display sleeps
  is separate work.
- HDR, and whether variable refresh rate works: they depend on KDE, Mesa and the driver, not on the image. That variable refresh rate (Adaptive sync,
  FreeSync) is **off** on a new monitor is KWin's choice since Plasma 6.3.6 and 6.4.0: it stores `Never` for every monitor it has not seen before (KWin
  MR 7682, for driver faults, blanking and brightness flicker; KDE bug 477016). TGOS keeps that. To turn it on: System Settings, Display & Monitor,
  Adaptive sync: Automatic (full-screen windows only). For a Proton game HDR is a per-game option: a player on Universal Blue's forum got the HDR switch in
  Resident Evil Village with GE-Proton and `PROTON_ENABLE_WAYLAND=1 PROTON_ENABLE_HDR=1 ENABLE_HDR_WSI=1` in Lutris's environment list, on their own setup and without a second confirmation
  ([thread](https://universal-blue.discourse.group/t/help-with-enabling-hdr-in-games/10425)); Bazzite's page of launch options lists no HDR option
  ([page](https://docs.bazzite.gg/Gaming/launch-options-env-variables/)); and a KDE bug of gray HDR colors in Proton games (KWin 6.5.80) was closed "upstream" with no cause or fix version named
  ([bug 510216](https://bugs.kde.org/show_bug.cgi?id=510216)). No default for the image follows from this.
- Discord next to games. Screen sharing with sound on Wayland came to Discord's own packages in January 2025 and was not yet in the Flatpak then
  ([GamingOnLinux](https://www.gamingonlinux.com/2025/01/Discord-screen-sharing-with-audio-on-linux-wayland-is-officially-here/)); what the Flatpak does today was not checked. The Flathub page of Discord says that Wayland is
  on by default since Discord 0.0.94 (2025-05-05), that the Flatpak cannot scan running programs to show the game being played ("no workaround or solution"), and that Rich Presence needs a link made by hand
  (`ln -sf $XDG_RUNTIME_DIR/{app/com.discordapp.Discord,}/discord-ipc-0`, or a user tmpfiles line; [Flathub page](https://github.com/flathub/com.discordapp.Discord), [its wiki](https://github.com/flathub/com.discordapp.Discord/wiki/Rich-Precense-(discord-rpc))).
  Those are the app's and the sandbox's limits, and the link alone does not show a Steam game as the "playing" status, so TGOS adds nothing. Bazzite makes the link for new accounts ([above](#already-handled-by-the-base-or-by-fedora), E-291). [UNTESTED] on TGOS.
- An Xbox controller that loops on Bluetooth: it needs a firmware update from Windows.
- Windows' Fast Startup that locks the network or the drives: the fix is in Windows.
- A crackling or popping sound that item 10 does not cure, mostly in Wine and Proton games. The threads read name different causes and cures, and in none did a second person confirm one:
  a larger PipeWire buffer (`pulse.min.req`, `pulse.min.quantum`) in a Fedora thread whose moderator called it "very likely hardware-specific"
  ([thread](https://discussion.fedoraproject.org/t/wine-proton-with-pipewire-sound-stutters-pipewire/126047)); `PULSE_LATENCY_MSEC` in the same thread; the CPU governor and energy setting at "performance"
  in a post to the PipeWire developers' list, which also says that a larger quantum "almost gets rid of it" ([post](https://lists.freedesktop.org/archives/pipewire-devel/2023-September/000029.html));
  the sound codec's power saving in a Bazzite thread (item 18 since then keeps it awake; one poster, no file contents given, [thread](https://universal-blue.discourse.group/t/bazzite-audio-crackling/4682)); and a package that is Arch's
  ([EndeavourOS](https://forum.endeavouros.com/t/solved-crackling-sound-in-proton-games-pipewire/51173)). An opt-in file with a bigger buffer was considered and not made: no source says which key helps, and every one
  of them adds delay. What a run needs: `pw-top` and `pw-metadata -n settings` while it crackles, the governor and `energy_performance_preference` of the processor, and the same game with one change at a time.
- A system that freezes when memory runs out. What ships, as far as it could be read: the base's service `systemd-oomd` with Fedora's configuration (a Bazzite maintainer in
  [a forum thread](https://universal-blue.discourse.group/t/bug-report-bazzite-does-not-handle-oom-properly/11911)), swap on zram made by `zram-generator` (a maintainer says, in
  [issue 3409](https://github.com/ublue-os/bazzite/issues/3409), that he raised its size from RAM/4 to RAM/2, each up to 4096 MB, and that a swap file will not be considered there; Bazzite's [guide](https://docs.bazzite.gg/Advanced/swapfile/) tells a person how to make one; the base of 0.1.8 has `zram-size = min(ram / 2, 16384)`, so 16 GB at most, E-291), and `dmemcg-booster` (the build script enables it).
  TGOS has seen both units start in a VM run of 2026-12-02 (VIRTUAL, console lines 1094 and 1111 of [boot-009-general.log](../evidence/M7/run-20261202-r2/serial/boot-009-general.log)).
  **The values on the development PC (E-118, PHYSICAL, read only, [record](../evidence/physical/ki77-2026-12-16/README.md)):** `systemd-oomd` watches `system.slice` and every slice of the user's session and acts when a slice's
  full memory stall stays above 80 % for 20 s; it then kills one app's scope below that slice, the one whose memory is being reclaimed fastest (systemd's source, by the research). No unit kills on swap use (Fedora removed that in 2022;
  Fedora 46 puts it back for the user's `app.slice`). zram is 15.4 GiB (`min(ram / 2, 16384)` on 30.8 GiB of RAM), `vm.swappiness` is 10 from the tuned profile, and the journal holds no OOM kill of any kind since 2026-12-10.
  A freeze at full memory was not provoked: that needs all of the RAM and most of the zram, our rule keeps work on that PC under 8 GB, and `systemd-oomd` would choose among the programs in everyday use there.
  The reports do not agree on a cause or a cure: more RAM, `earlyoom`, or a swap file with zswap helped some posters (forum thread 11911), and in thread 8318 (a handheld that restarted) none of the suggested changes was confirmed, while one poster reports four hours without a crash after going back to a Fedora 41 image; Fedora's own bug of an oomd that does not kill in time
  ([bug 2248071](https://bugzilla.redhat.com/show_bug.cgi?id=2248071)) was rejected as a Fedora 40 blocker and closed when Fedora 41 ended, and its upstream issue was open when that bug page was last updated (2024-05-10); a Fedora 44 user with 16 GB reports the same freeze with default zram
  ([thread](https://discussion.fedoraproject.org/t/serious-oom-problems-with-zram-installing-fedora-44-with-zswap/189385)). Adding `earlyoom` would put another program in the image, and no source shows that it works better; a threshold chosen without a PC that runs out of memory could kill games sooner. So **nothing was changed**.
  *Later:* on 2026-12-22 it happened there by itself (E-560, [record](../evidence/physical/memory-shortage-2026-12-22.md)): 87 % of the running game's memory went into the swap, and `systemd-oomd` ended nothing (KI-325).
  Since then it was provoked in virtual PCs. TGOS keeps a running game out of the swap in the version after 0.1.10 ([D-280](decisions.md#d-280)); oomd's limit and the zram size stay, and since version 0.9 oomd watches apps only ([D-476](decisions.md#d-476)). On a whole TGOS it ends nobody, because the base's SELinux policy refuses it ([KI-567](known-issues.md)).
  What a run needs: a PC with 16 or 32 GB, a game and a memory hog, with `cat /proc/pressure/memory`, `oomctl`, `zramctl`, `swapon --show` and `journalctl -u systemd-oomd` saved before, during and after the freeze.
  Then a change to oomd's limit or to the zram size can be chosen from numbers (KI-77).
- The Denuvo lock after more than five Proton changes in a day: the game's choice.

## What would count as proof

A fix here is done at the level **PHYSICAL** only when a person has started TGOS on a PC and seen the symptom go away,
with the check command's output saved under `evidence/`. Until then it stays UNIT, and the document says so.
