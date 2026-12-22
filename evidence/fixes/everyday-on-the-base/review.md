# The independent review, and what was done

A reviewer who had not written the change read commit `1fddf3f`, compared its statements with the unpacked base, ran the script again (the same output, byte for byte) and ran the base's file indexer. The report is below, unchanged but for the level
of its headings. It names no blocker.

| Finding | What was done |
|---|---|
| T-1: the statement about KDE's file search was wrong | Corrected on the page and in the README: KDE's own default is the narrow one, and Bazzite's file repeats it |
| T-2: the push-to-talk advice misses a Discord that runs on Wayland | Rewritten from Discord's own post of November 2026, two forum threads and KDE's change, which the base has; the advice for X11 programs now names them first; D-147 says the same |
| T-3: three stale sentences | Corrected in `docs/status.md`, `image/README.md` and D-050 |
| T-4: `cat-config` does not judge a file | Said in all four places; the script's output now keeps the section line |
| T-5: `switcherooctl` without [UNTESTED] and without the known limit | Both added |
| T-6: Shift counts only alone | Corrected |
| T-7: KWin has a default for mice alone | D-147, alternative 1, says so; the decision stays, on taste |
| T-8: two summaries out of date | Corrected |

## The report

Checked against /tmp/base/root, the scripts' output, and own runs in a separate throwaway overlay (removed). The script was run once: 30.6 s, exit 0, output byte for byte the same as on-the-base-output.txt.

### T-1 (should fix): the Baloo statement is wrong
- docs/linux-annoyances.md:96 "Bazzite goes further: its `baloofilerc` excludes the whole home folder"; evidence/fixes/everyday-on-the-base/README.md:35 "KDE's file search leaves out the home folder".
- KDE's own default in the base (`usr/share/config.kcfg/baloosettings.kcfg`) is already `exclude folders` = `QDir::homePath()` and `folders` = Documents, Music, Movies, Pictures. Bazzite's file repeats the first and does not set `folders`, so it changes nothing.
- Seen by running the base's `baloo_file` and `balooctl6` as an ordinary user, with and without the folder of Bazzite's file in XDG_CONFIG_DIRS: the same result. includeFolders is Documents, Pictures, Videos, Music; `~/Documents/a.txt` "Basic Indexing: Done, Content Indexing: Done"; `~/b.txt` "Disabled".
- Fix: "In the base, KDE indexes only Documents, Music, Pictures and Videos, not the rest of the home folder; Bazzite's `baloofilerc` repeats KDE's default (E-291)". The same in the README.

### T-2 (should fix): the push-to-talk advice does not say that it probably misses the usual Discord
- docs/linux-annoyances.md:541-546, D-147 in docs/decisions.md. The advice (a modifier key, the mouse-button switch) works only for X11 programs. The last sentence says so, but the same page (lines 599-600) says that the Flathub Discord uses Wayland by default since 0.0.94. A player with the Flatpak follows the advice and nothing changes. D-147 calls the modifier key "the way that needs no change" without that limit.
- Fix: put the limit first, link the Discord note, and say that for the Flathub Discord no way is known here. One half sentence in D-147.
- Not checked: how today's Discord runs, or whether it has another way on Wayland.

### T-3 (should fix): stale sentences that this commit contradicts
- docs/status.md:273 "UNIT only: no WirePlumber or KWin has read the files."
- image/README.md:70 the same sentence, with [UNTESTED].
- docs/decisions.md:1784 (D-050) "Whether WirePlumber and KWin read them is [UNTESTED]."
- Fix: the wording that KI-75 got.

### T-4 (should fix): "found and understood" is not shown for item 14
- docs/status.md:301 "each was found and understood as intended"; docs/linux-annoyances.md:33 "a file is found and understood".
- `systemd-analyze cat-config` joins files and does not parse them. Tried: a drop-in with `[Coredmp]` and `ProcesSizeMax=2G` is listed just like a right one. in-the-base.sh also drops the section line (`grep -E "^# /|^[A-Z]"`), so a wrong section would not show in the output. The shipped file does have `[Coredump]` and the right names.
- The same command gives the sysctl and timeout lines, which are only said to be set by the files; that is right.
- NetworkManager is fine: `--print-config` prints a WARNING line for an unknown key, and the script's grep would let it through (tried).
- Fix: say "found" for item 14 and that systemd-coredump did not run; let the grep keep `[Coredump]`.

### T-5 (small): `switcherooctl` stands under "Already handled" without [UNTESTED] and without the known limit
- docs/linux-annoyances.md:117. It was read, not run. docs/protected-gaming-mode.md:166 says that in Protected Gaming Mode lockdown denies cardwire's eBPF programs a helper, and that GPU blocking there is [UNTESTED].
- Fix: add [UNTESTED] and the link.

### T-6 (small): "combinations with them" includes Shift, KDE's does not
- docs/linux-annoyances.md:541. KDE's text for the default: keys pressed while Control, Alt or Meta is also pressed. Shift counts only alone.
- Fix: "and keys pressed together with Ctrl, Alt or Meta".

### T-7 (small): D-147, rejected alternative 1, leaves out KWin's own default groups
- docs/decisions.md, D-147. `Connection::applyDeviceConfig` (connection.cpp:720-731) reads `[Libinput][Defaults][Pointer]`, with a separate `Touchpad` group. So an image could set a default for mice and keep touchpads apart. "It also reaches people with a touchpad" holds only if no Touchpad group is set.
- The decision stands on taste. Fix: name the group and drop the touchpad argument.

### T-8 (small): two summaries on the page are out of date
- docs/linux-annoyances.md:9 says that the base's own programs ran only for items 17 and 18.
- docs/linux-annoyances.md:28 "For items 1 to 13 only the base's documentation was read, not its files" is now true only for the research of 2026-12-15.
- Fix: add E-291 to the first, a date to the second.

### Checked and right
- Memory-map limit (two files, 70-gaming.conf last; no other file or TuneD profile in the base sets it), split-lock 0, 15 s shutdown wait, zram line, Discord link file in /etc/skel and the enabled user unit that reads it, no `prime-run`/`powerprofilesctl`/`gamemoderun`/`game-performance`, the `switcherooctl` script, `cardwired.service` enabled, the pop-up's default with its file and group, the KWin defaults, the names of the two settings pages, WirePlumber's 5 s (`suspend-node.lua:41`).
- The README table matches the output. Apart from item 14 (T-4), each value differs between the runs without and with TGOS's files, so an ignored file would show.
- Wi-Fi: TuneD's "Power Saver" script calls `enable_wifi_powersave`, but that returns at once without /proc/net/wireless, and the base's kernel has CONFIG_CFG80211_WEXT off. By reading it does nothing, so no finding.
- D-147's index row has 4 columns as D-146's, E-291 has 5; the evidence/README.md line is in the form of its neighbours; link check "0 broken links" for the 8 changed documents; the personal-data grep has no hit in the added lines.

### Not checked
- The forum threads and Flathub's page (no web access was used), the NVIDIA base, `cardwire launch` itself, KDE's settings pages on a screen, the unit tests.
