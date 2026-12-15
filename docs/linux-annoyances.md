# Everyday Linux gaming annoyances, ranked

**As of 2026-12-15.** This page lists the complaints that Linux desktop and gaming users repeat most, says which ones the
base (Bazzite) already handles, and ranks the rest by how many people they hit and how easily TGOS can fix them in its
image. It is about everyday use, not about platform trust. The anti-cheat side is in
[anti-cheat-trust-gap.md](anti-cheat-trust-gap.md).

Nothing here was run on a real PC or in a VM. Every change listed as done is **UNIT**: a test reads the file that goes into
the image ([status.md](status.md#verification-levels)). Whether the fix works on a PC is **[UNTESTED]** and each item
says how to check it.

## How the list was made, and what it cannot show

The research was done on 2026-12-15 from public pages: Bazzite's own documentation of known problems, Universal Blue's
forum, KDE's forum and bug tracker, Fedora's forum, NVIDIA's developer forum, Arch and Manjaro forums, GamingOnLinux and
Mesa's documentation. Bazzite's page of
[common issues and resolutions](https://docs.bazzite.gg/General/issues_and_resolutions/index.html) and
[common gaming issues](https://docs.bazzite.gg/Gaming/Common_gaming_issues/) were the best single sources, because
every entry there is a problem that users hit often enough for the maintainers to write it down.

- No complaints were counted. The rank is a judgement from how often a problem shows up in those places, how badly it
  spoils a game session, and how small the fix is.
- Only the base's documentation was read, not its files. Where this page says "the base does not do it", it means that
  its documentation lists the fix as something the user must do. Each item gives a command that checks it on a running TGOS.
- Problems that need a particular GPU, board or headset cannot be settled in a cloud container. They are listed below,
  under "Not done".

## Ranking

Impact is how many users meet it and how much it spoils a session. Effort is the work for TGOS in its image.

| Rank | Annoyance | Impact | Effort | State |
|---|---|---|---|---|
| 1 | Holding a letter key in a game opens a pop-up of accented characters (Plasma 6.7 and later); movement stops | High: every KDE user who holds W, A, S or D | One config file | On `dev`, UNIT: [1](#1-the-hold-a-key-pop-up-interrupts-games) |
| 2 | A game closes at once after it was started, because its launch options begin with `gamemoderun` | High: the line is copied from guides and videos | One small script | On `dev`, UNIT: [2](#2-games-that-close-at-once-because-of-gamemoderun) |
| 3 | Shader stutter comes back because the shader caches are full (1 GB by default in Mesa and in NVIDIA's driver) | Medium to high | One config file | On `dev`, UNIT: [3](#3-shader-stutter-from-full-shader-caches) |
| 4 | Lag spikes on Wi-Fi from the adapter's power saving | Medium: only Wi-Fi users | One config file | On `dev`, UNIT: [4](#4-wi-fi-lag-spikes) |
| 5 | The PC's name changes while the session runs: with no static hostname NetworkManager renames it after DHCP, once or twice per start | Medium: broken sessions are possible, and no stable name on the network | One config file | On `dev`, UNIT: [5](#5-the-pcs-name-changes-during-a-session) |
| 6 | A Bluetooth headset drops to the low-quality "headset" sound when a game opens a microphone | Medium | Small, but a trade-off | Not done: [A](#a-bluetooth-headset-drops-to-low-quality-sound) |
| 7 | A game library on a Windows (NTFS) drive: games do not start, or lose their save data | Medium: dual-boot users | A check and a message | Not done: [B](#b-game-library-on-an-ntfs-drive) |
| 8 | Source engine games: missing voice lines and custom maps, because SELinux blocks MP3 decoding | Low to medium | An SELinux policy: touches a security boundary | Not done, needs a decision: [C](#c-source-engine-games-and-selinux) |
| 9 | Commands from guides that the image does not have (`prime-run` and others) | Low | Needs an NVIDIA laptop to check | Not done: [D](#d-other-commands-from-guides) |

## Already handled by the base or by Fedora

These came up in the research and need nothing from TGOS. "Seen" means TGOS has evidence of its own.

- **Too few memory maps** (games such as The Finals, Hogwarts Legacy, DayZ and Counter-Strike 2 crashed with the old limit
  of 65530). Fedora and Ubuntu raised `vm.max_map_count` to 1048576 in 2024
  ([GamingOnLinux](https://www.gamingonlinux.com/2024/04/arch-linux-changes-vmmax-map-count-to-match-fedora-ubuntu-for-better-gaming)).
  The base is Fedora 45. Check on a running TGOS: `sysctl vm.max_map_count`. [UNTESTED]
- **NVIDIA does not wake from sleep** after the card's memory was not saved. The NVIDIA image loads the driver with
  `NVreg_PreserveVideoMemoryAllocations=1` (seen in the boot of the NVIDIA variant, VIRTUAL, without an NVIDIA card:
  [record](../evidence/M5/nvidia-variant-boot-0.1.1.txt)). Other sleep problems of NVIDIA cards (the "flip event timeout"
  and a frozen desktop shell) have no known fix in the image.
- **No network or a lost Windows clock next to Windows:** the installer of 0.1.8 sets the clock chip right (KI-03), and
  `tools/check-windows-pc.py` checks a Windows PC before the install. Windows' Fast Startup can only be turned off in Windows.
- **NVIDIA runtime in Flatpak apps out of date after an update,** a Gigabyte board that does not wake, HDMI-CEC, a hybrid
  laptop that runs games on the weak GPU, and the abandoned `iwd` back end: Bazzite has a service or a switch for each
  (its [issues page](https://docs.bazzite.gg/General/issues_and_resolutions/index.html)).
- **`/dev/ntsync` for Proton:** Bazzite ships it (research note R7-11).

## The five fixes

Each fix is a file in `image/files/`, which the build installs as it is (`image/build/build.sh`, step 3). Each has its own
test file, and each of its tests fails on the old image, which has no such file. The pull requests go to `dev` one at
a time; the table above says which are in.

### 1. The hold-a-key pop-up interrupts games

- **What people see.** Plasma 6.7 added "Alternate characters: Show popup when holding a key". Holding S in a game opens a
  pop-up of ś š ş ß §, and the character stops. A Fedora user reported it for games on KDE 6.7.2
  ([Fedora Discussion](https://discussion.fedoraproject.org/t/keyboard-presses-are-broken-in-games-due-to-os-wanting-me-to-choose-between-literals/197704)).
  KDE's forum has more threads
  ([one](https://discuss.kde.org/t/how-do-i-disable-the-hold-key-for-accents-feature-on-plasma-6-7/47848)).
  Bazzite lists the manual fix under "Desktop environment" on its issues page. A KDE bug report about the same component
  (plasma-keyboard 6.7.6) says the switch also stops a stuck-key fault
  ([bug 529307](http://www.mail-archive.com/kde-bugs-dist@kde.org/msg1235675.html)).
- **The fix.** `image/files/etc/xdg/plasmakeyboardrc` sets `diacriticsPopupEnabled=false` in `[General]`. That is the
  key that the settings page writes when the box is cleared, in `~/.config/plasmakeyboardrc` (read from the same two
  sources above). `/etc/xdg` is the system-wide default of KDE's configuration, and the person's own file wins over it.
  The file does not lock the key. That the settings page writes an explicit `true` when someone turns the pop-up back
  on, and so overrides the system default, is how KDE's configuration classes behave in general; it was not checked
  for this component. [UNTESTED]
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
- **Risk.** If a person layers the real `gamemode` package with `rpm-ostree`, this file may collide with the package's own
  `/usr/bin/gamemoderun`; Bazzite does not support layering it. [UNTESTED]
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
- **Cost.** A cache can now grow to 10 GB before shaders are dropped. Deleting `~/.cache/mesa_shader_cache` and NVIDIA's
  cache folder gives the space back.
- **Not known.** Whether Steam overrides these values for the games it starts was not checked. The default matters most for
  games started by other launchers and for NVIDIA's cache.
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
  On the owner's PC `hostnamectl` shows no static hostname, and the journal has NetworkManager setting the name "from
  DHCPv4" and systemd-hostnamed taking it as the transient name, once or twice per start
  ([note](../evidence/physical/hostname-renaming-2026-12-15.md): PHYSICAL, relayed; the raw output stays out of this public
  repository because it holds the PC's names).
- **When it helps.** Only if the PC has no static name. `hostnamectl` shows "Static hostname:" empty or unset in that case,
  as on the owner's PC. If it shows a name, NetworkManager already leaves the PC alone ("If a valid static hostname is
  set, NetworkManager will skip the update", NetworkManager.conf(5)), and the cause of a changing name is somewhere else.
- **The fix.** `image/files/usr/lib/NetworkManager/conf.d/90-tgos-hostname.conf` sets `hostname-mode=none` in `[main]`:
  "NetworkManager will not manage the transient hostname and will never set it"
  ([NetworkManager.conf(5)](https://networkmanager.dev/docs/api/latest/NetworkManager.conf.html)). The PC then keeps the
  name that os-release gives (`DEFAULT_HOSTNAME`, "tgos", written by `image/build/branding.py`). A name that the person set
  with `hostnamectl set-hostname` is static, and NetworkManager never replaced it, so it stays.
- **Cost.** Nobody gets a name from the router any more, and two PCs with this image on one network have the same name until
  one gets another with `hostnamectl set-hostname`. Someone who wants the old behaviour writes a file of the same name in
  `/etc/NetworkManager/conf.d` with `hostname-mode=default`.
- **Not done.** Writing a static name at install (the installer could ask for one) is a bigger change and needs a VM.
- **Check on a running TGOS.** `NetworkManager --print-config` shows `hostname-mode=none` in `[main]`; `hostnamectl` shows
  the same transient name for a whole session, and a renewed lease does not change it. [UNTESTED]
- **Test.** `tests/test_hostname_default.py` reads the file and models NetworkManager's rules for shadowing and order, so a
  file of `/etc` with the same name, or a later file, that undoes the setting fails it.

## Not done

### A. Bluetooth headset drops to low-quality sound

WirePlumber switches a headset from high-quality playback to the call profile as soon as a game opens a microphone
stream. The setting `bluetooth.autoswitch-to-headset-profile` turns that off
([Manjaro forum](https://forum.manjaro.org/t/bluetooth-headset-falls-into-headset-speech-optimised-low-quality-profile-when-running-games/179578),
[KDE bug 491511](https://bugs.kde.org/show_bug.cgi?id=491511)). It is not a default here, because people who use the
headset's own microphone in a voice chat would lose the switch. An opt-in `ujust` recipe is the fitting form.

### B. Game library on an NTFS drive

Bazzite says plainly that games on Windows' NTFS drives are unsupported and can fail or lose data
([FAQ](https://docs.bazzite.gg/General/FAQ/)). TGOS is meant to run next to Windows, so its users meet this more than
others. A fix would be a read-only check (`ujust`) that reads Steam's `libraryfolders.vdf`, names a library on NTFS, FAT
or exFAT, and says what to do. Medium effort, and it needs a real Steam library to try on.

### C. Source engine games and SELinux

Bazzite's page tells people to build an SELinux policy module from the audit log, and warns that it can weaken security.
A policy module changes a security boundary of TGOS, so it needs a decision record and a review first
([decisions.md](decisions.md)). Not started.

### D. Other commands from guides

`prime-run` (NVIDIA laptops) and `game-performance` (CachyOS) are pasted the same way as `gamemoderun`. A `prime-run`
that sets NVIDIA's offload variables on a PC without an NVIDIA GPU would break OpenGL there, so it must check first. It
needs a hybrid NVIDIA laptop to try on.

### Needs hardware or work upstream

- Waking from sleep on particular NVIDIA, AMD and board combinations; one GPU's lost video output after the display sleeps
  is owned by a separate thread.
- HDR and variable refresh rate: they depend on KDE, Mesa and the driver, not on the image.
- An Xbox controller that loops on Bluetooth: it needs a firmware update from Windows.
- Windows' Fast Startup that locks the network or the drives: the fix is in Windows.
- A crackling or popping sound: the cause is a device and a setting, not one default. The WirePlumber idle timeout is
  the usual suspect and would be a candidate for an opt-in recipe, with a headset to try it on.
- The Denuvo lock after more than five Proton changes in a day: the game's choice.

## What would count as proof

A fix here is done at the level **PHYSICAL** only when a person has started TGOS on a PC and seen the symptom go away,
with the check command's output saved under `evidence/`. Until then it stays UNIT, and the document says so.
