# The earlier everyday fixes, read by the base's own programs (E-291, D-147)

**Level: UNIT**, and runs of the base's own programs in a cloud container. No PC, no login, no KWin and no real device was used. Base of the image: Bazzite 45.20261207, desktop (`lab/bases.sh`).

The files of items 1 to 6, 10, 11, 14 and 15 of [linux-annoyances.md](../../../docs/linux-annoyances.md) were written from documentation and tested by TGOS's own tests. Whether the programs of the base find them and understand them had not been seen.
This record shows that (for item 14 only that the file is found). It does not show that a symptom goes away: that needs a PC and stays **[UNTESTED]**.

## What is here

- `on-the-base.sh`, with its output in `on-the-base-output.txt`: takes the folder that `tools/unpack-base.py` made, puts an overlay on it, and runs `in-the-base.sh` without and with TGOS's files (`image/files`) and then `wireplumber.sh`.
  About 30 seconds, as root, for a throwaway container only. It prints what it sees and judges nothing; the table is the reading of it.
- It uses the made-up sound devices of [everyday-sound](../everyday-sound/README.md).

- `gamemoderun-settings.txt` (2026-12-24, E-961): `gamemoderun` of 0.1.10 and of 0.9 with settings in front of the program, run by the bash of the base 45.20261221.
- `review.md`: the independent review and what was done about each finding.

## What the runs show

| Item | Read by | Without TGOS's files | With them |
|---|---|---|---|
| 1, the pop-up of accented letters | `kreadconfig6`, with the search path that the base's `env.sh` sets for a Plasma session | no file sets it; the program's own default is `true` | `false`; after `kwriteconfig6 ... true` by the person: `true` |
| 2 and 15, `gamemoderun` and `game-performance` | the base's bash, as an ordinary user | not there | both start a program and keep its exit status |
| 3, shader caches | systemd's generator for a person's session | neither variable | `MESA_SHADER_CACHE_MAX_SIZE=10G`, `__GL_SHADER_DISK_CACHE_SIZE=10737418240` |
| 4, Wi-Fi power saving | `NetworkManager --print-config` | not set | `wifi.powersave=2` |
| 5, the PC's name | the same | not set | `hostname-mode=none` |
| 6, the Bluetooth headset (opt-in) | WirePlumber 0.5.18, `wpctl settings` | `true` | `false` with the tweak on |
| 10, sound that pops after a pause (opt-in) | WirePlumber on a made-up device that played two seconds of silence | `suspended` 7 s after the end | `idle` after 10 s with the tweak on |
| 11, the cursor (opt-in) | systemd's generator | not set | `KWIN_FORCE_SW_CURSOR=1` with the tweak on. KWin did not run |
| 14, the core dump limit | `systemd-analyze cat-config` | no limit set in any file | `[Coredump]`, `ProcessSizeMax=2G`, `ExternalSizeMax=2G`. The file is found; this command would list a misspelled key too |
| 6, 10, 11, the helper `tgos-tweak` | the base's Python 3.15.2 | - | turns each on and off, and leaves no file after "off" |

## What was read in the base on the way

The part "read, not run" and the part "already handled" of the output:

- The base sets `vm.max_map_count` (2147483642), `kernel.split_lock_mitigate` (0) and the 15 s shutdown wait in files of its own.
- `prime-run` and `powerprofilesctl` are not there. `switcherooctl` is Bazzite's script that hands over to `cardwire`.
- New accounts get the link that lets games reach the Flatpak of Discord. zram is half of the memory, 16 GB at most. KDE's file search indexes Documents, Music, Pictures and Videos and leaves out the rest of the home folder; Bazzite's `baloofilerc` repeats KDE's default.
- `kglobalacceld` 6.8.4 has the function `releaseHeldKey` of KDE's fix for push-to-talk that stops when another key is pressed ([change](https://invent.kde.org/plasma/kglobalacceld/-/merge_requests/130), in the tag v6.8.4).
- KDE's names and warnings for "Enable pointer acceleration" and for the keys and mouse buttons that X11 programs may hear (D-147), and the defaults of the latter in `kwin.kcfg`.
  That KWin keeps the acceleration for each device was read in KWin 6.8.4's source (`src/backends/libinput/connection.cpp`: the group is made of the vendor, the product and the name), not in the base.

## Limits

- The files were copied with the modes that `image/build/build.sh` gives them, not by a build of the image.
- `systemd-analyze cat-config` and `--print-config` show what the files say, not what a running service does.
- The sound device is a null sink with a made-up name. WirePlumber's Bluetooth part was switched off: only the value of the setting was read.
- `tar` in the container writes links that lead out of the folder as plain files that hold their target. In the folders read here these are two: `etc/xdg/akonadi/akonadiserverrc` and `etc/NetworkManager/dispatcher.d/04-iscsi`. Neither has a part here.
  The entry that enables `cardwired.service` is another.
- Only the desktop base was read, not the NVIDIA one.
