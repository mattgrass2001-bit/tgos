# The independent review of the first version, and what was done

A reviewer who had not written the change read commit `10c6225` and ran it with the unpacked base. The report is at the end, unchanged. "Now" is the version in this repository.

| Finding | What was done |
|---|---|
| R-1 blocker: on stock Bazzite TuneD applies no profile | **Redesigned.** TGOS has no profile that the desktop chooses any more: Bazzite's own two profiles include TGOS's script, and `/etc/tuned/ppd.conf` is not changed (`image/build/sound-profiles.py`, D-145, alternative 1). The change to an image without TGOS's profile is a case of `on-the-base.sh`, over two starts. A test refuses a new profile name |
| R-2 fault: planted faults that the tests miss | Tests for `stop full_rollback`, the default places, two chips, a chip that cannot be noted, and the step's place in the build; each of the reviewer's faults that matter is in `run.sh` |
| R-3 fault: `unpack-base.py` writes outside FOLDER | It works in `FOLDER.partial` and says so, with the room that it needs |
| R-4 wording: what the threads report; Power Saver | Corrected in item 18 and D-145; "Power Saver" is gap (a) of KI-170 |
| R-5 wording: chips that are not `hdaudioC*` | Named in item 18 and KI-170 (b) |
| R-6 wording: a real DualSense is split | The split devices are cases of `on-the-base.sh`; D-146 and the check command are corrected |
| R-7 wording: when the kernel gives a chip back | Corrected in the README |
| R-8 wording: three sentences | Corrected |
| R-9 wording: "all fail on the old image" | The README says what it is worth; E-290 no longer gives it as proof |
| R-10 wording: gaps in D-145 | `post_loaded_profile` is alternative 4; alternative 2 names the exception; the "unknown" setting cannot happen any more |
| R-11 note: an edited `ppd.conf` | Cannot happen any more: it holds Bazzite's names only |
| R-12 note: the note after the write | The script writes the note first; a test covers it |
| R-13 note: one pop at a change of the setting | In item 18, "Not covered" |
| R-14 note: which chips | The texts say "analog HD-audio chips", not "the mainboard's chip" |
| R-15 note: a half-unpacked folder | FOLDER appears only when it is complete |
| R-16 note: small things | This file exists; one run time for each script; the NVIDIA base is named in the README |

## The second look, at the rework

Another reviewer read the rework (commit `d7c53de`) and ran it with the base's TuneD. R-1 is gone: nothing in `/etc` changes, TuneD applied the saved profile over two starts on the base's own profiles, and by TuneD's own loader the merged
profiles differ from the base's in the added script only. No new blocker. What was found, and what was done:

| Finding | What was done |
|---|---|
| S-1 fault: "Performance" started on battery leaves the chip to the kernel after the PC is plugged in; the texts named only the other direction | Both directions are in item 18, KI-170 (d), E-290 and D-145. The gap stays: the base has one profile for "Performance", so TuneD starts nothing when the cable changes |
| S-2 fault: `unpack-base.py` fails at its last step for a link or a mounted disk | A link is followed first, and a mounted disk is refused before the download |
| S-3 fault: three planted faults that the tests miss | Tests for a chip of another maker, for the two other HDMI drivers, and for a noted chip that is gone before one that is there; the three faults are in `run.sh` |
| S-4 wording: item 17's check command | It uses the rule's own names (tried with the made-up devices) |
| S-5 wording: "the mainboard's sound chip" in two places, a placeholder in this file | Corrected |
| S-6 note: the profile `tgos-sound-awake` chosen by hand would be saved in `/etc` | Its summary, which `tuned-adm list` shows, says not to choose it |
| S-7 note: when `systemd-ac-power` is wrong | KI-170 (h) |
| S-8 note: a `.partial` folder that a killed run left | A message says what to do |

The first review follows, unchanged.

---

# Independent review of 10c6225 (parent a9793fa): two sound defaults and tools/unpack-base.py

Reviewed on 2026-12-22 in a cloud container. No PC, no sound, no controller. "Run" below means: the pinned base's own programs (TuneD 2.29.0, tuned-ppd,
PipeWire 1.6.12, WirePlumber 0.5.18) in an overlay of the unpacked base with the made-up `/sys` and devices of `evidence/fixes/everyday-sound/base/`.
"Read" means: seen in the source, not run.

**Verdict:** the two fixes do what they say on the made-up devices, and I found no way in which they harm a PC that stays on TGOS. One blocker: a PC that follows the
guide's own way back to stock Bazzite is left with a TuneD that tunes nothing (R-1). The rest are gaps in tests and wording.

| Id | Severity | One line |
|---|---|---|
| R-1 | blocker | After the guide's way back to stock Bazzite (§7.1), TuneD applies no profile at any start, and the desktop's power setting does nothing |
| R-2 | fault | The unit tests miss a script that ignores `stop full_rollback`, wrong default paths, and a note that keeps only the last chip |
| R-3 | fault | `tools/unpack-base.py` says that nothing outside FOLDER is written; it writes the downloads beside FOLDER |
| R-4 | wording | "People report it for exactly these profiles" is not what the source says; Power Saver still pops and is not listed as a gap |
| R-5 | wording | Mainboards and laptops whose own sound is not an `hdaudioC*` chip are not covered, and no document says so |
| R-6 | wording | A real DualSense gets split devices: `priority.driver` is not lowered there, and the check command also prints 1100 and 2100 |
| R-7 | wording | "The kernel gives every chip back when that parameter is written" is too general |
| R-8 | wording | "does not pop after every pause", "people hear it after every pause", "Fedora's setting" |
| R-9 | wording | "all 38 fail on the old image": 28 of them only because the files are missing |
| R-10 | wording | D-145: consequences and one rejected alternative are missing, and alternative 1 is too general |
| R-11 | note | An edited `ppd.conf` that names TGOS's profiles stops tuned-ppd on an image without them |
| R-12 | note | The script turns the chip on before it writes the note; without the note's folder the chip is never given back |
| R-13 | note | Each change of the power setting passes through `auto`, so the chip may power down and up once |
| R-14 | note | "The mainboard's chip", "one chip": the script also takes sound cards in a slot and modems |
| R-15 | note | A failed unpack leaves a half-filled folder that `on-the-base.sh` accepts |
| R-16 | note | `review.md` is listed but missing; two different run times for `run.sh`; the NVIDIA base is not mentioned |

## Findings

### R-1 (blocker): the way back to stock Bazzite leaves TuneD without a profile

**Where:** `docs/install-and-recovery.md` §7.1 (not changed by the commit), `docs/decisions.md` D-145 (consequences), the new profile names.

**What is wrong.** TuneD saves the name of the running profile in `/etc/tuned/active_profile` at each start. That file is empty in the image, so it counts as changed by the
PC and goes along when the PC changes to another image. On an image without `tgos-balanced`, TuneD finds no profile, does not start tuning, and stays that way. tuned-ppd then
"sets" `balanced-bazzite`, but in this TuneD a switch only loads the profile if tuning was not running (`daemon/controller.py`, `_switch_profile`, `was_running`). The new name is
never saved, so the next start fails in the same way. The desktop shows its power setting as normal. "Balanced" and "Performance" are both affected, so this hits nearly
everybody who follows §7.1. It also hits a PC that is switched to an older TGOS, and every PC on the day a later TGOS drops or renames these profiles.
§7.1 says that TGOS's programs and services "are all gone" and lists what stays; this is not in the list.

**How shown (run).** A start with TGOS's files, then the three profile folders moved away and the base's own `ppd.conf` put back, `/etc/tuned`'s state files kept, then two starts:

```
start 2, without them: desktop s "balanced" TuneD: Current active profile: balanced-bazzite
   TuneD applies a profile: b false   saved: tgos-balanced (manual)
   power_save=1 ...
   power-saver chosen: ... Current active profile: powersave-bazzite
   TuneD applies a profile: b false   saved: tgos-balanced (manual)
   power_save=1 ...
ERROR tuned.daemon.daemon: Cannot set initial profile. No tunings will be enabled: Requested profile 'tgos-balanced' doesn't exist.
start 3, without them: ... TuneD applies a profile: b false   saved: tgos-balanced (manual)
```

("TuneD applies a profile" is TuneD's D-Bus call `is_running`. `power_save` stays 1 where the base's profiles set 10.) The opposite direction, from Bazzite's names to TGOS's, works.

**Not shown:** the merge of `/etc` itself (`bootc switch` was not run). It follows from ostree's rule for changed files in `/etc`. A plain rollback is not affected, because the previous
version has its own `/etc`.

**Fix.** At least: a step in §7.1 and a consequence in D-145. Tried, and it lasts over the next start: `sudo tuned-adm profile balanced-bazzite` once on stock Bazzite
(`is_running` true, saved `balanced-bazzite`). Emptying `active_profile` and `profile_mode` in `/etc/tuned` before a start worked too. Also write down that the names
`tgos-balanced` and `tgos-performance` can never be dropped without a step that changes the saved name, and add the case to `on-the-base.sh` and to the lab's "leave" test.

### R-2 (fault): faults that the unit tests do not notice

**Where:** `tests/test_everyday_sound.py`, `evidence/fixes/everyday-sound/run.sh`.

I planted 17 faults. 9 were caught. These passed all 38 tests:

| Planted fault | Effect |
|---|---|
| `case ${1:-} in` changed to `case ${*:-} in` | TuneD calls the script with `stop full_rollback` at every profile switch and when it is stopped (`plugin_script.py` `_instance_unapply_static`; `daemon.py`, `ROLLBACK_FULL`). The chip would stay `on` in Power Saver. The tests only use `stop` |
| default `/sys` changed to `/syss` | the script does nothing on a PC. The tests always set `TGOS_SYSFS` |
| default note in a folder that nobody makes | the chip is never given back. The tests always set `TGOS_SOUND_STATE` |
| `>>"$changed"` changed to `>"$changed"` | with two chips only the last is given back. The tests have one chip that is `auto` and qualifies |
| the note written although the write of `on` failed | small |
| `power-profiles.py`: default root not `/` | the build stops, so it is safe |
| `build.sh`: the step moved behind `rollback-check.py` and the other image checks | the changed `/etc/tuned` would no longer be judged by them |
| `build.sh`: `set -e` lost | not this test's job |

`on-the-base.sh` would show the first three (it uses the real defaults and the real call), but it needs root and the 11 GB base, and it only prints: nothing compares its output.

**Fix.** Call the script with `stop full_rollback`; check the two default paths in the script's text; add a second qualifying chip; check the step's place before `rollback-check.py`.

### R-3 (fault): `tools/unpack-base.py` writes outside FOLDER

**Where:** `tools/unpack-base.py` line 9 ("nothing outside FOLDER is written") and `tempfile.TemporaryDirectory(dir=folder.resolve().parent)` in `main`.

The downloaded parts, 4.5 GB in all, go into a new folder beside FOLDER. Shown with made-up parts: while it ran, `tmposq71mc2/0`, `tmposq71mc2/1`, ... stood beside FOLDER. If the
program is killed they stay there. "It needs about 11 GB" is also too low when the downloads are ahead of the unpacking: up to about 15 GB (11 + 4.5; computed, not measured).

**Fix.** Correct the text, or put the temporary folder inside FOLDER and remove it before the search for whiteouts.

### R-4 (wording): what the sources report, and Power Saver

**Where:** `docs/decisions.md` line 4401, `docs/linux-annoyances.md` item 18, KI-170.

"People report it for exactly these profiles" stands next to a decision about "Balanced" and "Performance". The KDE thread is about the balanced and the **power saving** profile, and one
poster writes that the audio part is "not in the default performance profile". The Fedora thread also names the balanced and power save profiles; its poster's pops stopped with the
performance profile (after setting the module's parameter to 0). (Both threads were read through a summarising tool.) So:

- the fix for "Performance" rests on the kernel's default of 1 second, not on a report. Say so;
- "Power Saver" on mains power keeps TuneD's 10 seconds and can still pop, although the cited report names it. The documents say that Power Saver stays Bazzite's, but neither
  "Not covered" nor KI-170 says that the pop stays there.

### R-5 (wording): boards whose own sound is not an `hdaudioC*` chip

**Where:** item 18 ("Not covered" and the check command), KI-170, `docs/status.md` line 300, `image/README.md` line 67.

The documents promise "the mainboard's sound chip stays awake". The script handles only `hdaudioC*`. Not covered, and not written down:

- chips behind Intel's SOF driver (many laptops), which appear as `ehdaudio*`. The test leaves them out on purpose ("none of another kind of controller"); no document says it;
- mainboards whose own sound is connected as a USB device (from general knowledge, not shown here). The person then sees only HDMI chips, or nothing, in the check command.

**Fix.** Name both under "Not covered" and in KI-170, and say what the check command shows then.

### R-6 (wording): a real DualSense gets split devices

**Where:** D-146 ("sets `priority.session` and `priority.driver` of these devices to 100"), item 17's check command, `evidence/fixes/everyday-sound/README.md` ("How real the runs are").

The base's ALSA profile for the DualSense and the Edge (`usr/share/alsa/ucm2/USB-Audio/Sony/DualSense-PS5-HiFi.conf`) uses `SplitPCM`, and WirePlumber then makes a hidden hardware device and
loopback devices (`createSplitPCMHWNode`, `createSplitPCMLoopback`). The harness only makes plain devices, and the record does not say so. I ran the split form (the harness needs three
changes: the split properties, the `/Internal` classes, and a `store_managed_object` that keeps the object):

- **the rule works there too:** without it the DualSense becomes the default speaker and microphone, with it the mainboard keeps both, and alone the DualSense is used;
- the hidden `alsa_output.hw_...` and `alsa_input.hw_...` keep `priority.driver` 1100 and 2100, because their names do not match the rule. No effect on the default device was seen;
- `pw-dump | grep -A40 usb-Sony | grep priority.session` printed 100 three times and also 1100 and 2100, so "shows 100" would confuse a reader.

**Fix.** Say it in D-146 and the record, add the split case to the harness, and use a check that names the devices, for example with `jq`.

### R-7 (wording): when the kernel gives a chip back

**Where:** `evidence/fixes/everyday-sound/README.md`, the row "The order in TuneD's log".

Read in `k_intel.c`, `param_set_xint`: nothing happens when the value does not change, and boards on the `power_save_denylist` are skipped. In `k_codec.c`, `snd_hda_codec_set_power_save`: a value
of 0 does the opposite (`pm_runtime_forbid`, so `on`). **Fix:** "when that parameter is changed to another value above 0".

### R-8 (wording): sentences that say more than was shown

- `docs/status.md` line 300: "so that it does not pop after every pause", and the commit's title. That a pop is gone was not shown (E-290 says so itself). Better: "to avoid the pop that ...".
- `script.sh` line 5: "people hear it after every pause". Better: "some people report it".
- `script.sh` line 4: "after 1 second by Fedora's setting". The value was read in the config of the base's kernel (`7.3.6-ogc4.1.fc45`), which is not Fedora's. D-145 says it correctly.

### R-9 (wording): "all 38 fail on the old image and build"

**Where:** `DEVELOPMENT.md` E-290. True, but on an image without the files 28 of the 38 end in `FileNotFoundError` and would do so with any content. The planted faults are the real proof. Say so, or drop the sentence.

### R-10 (wording): gaps in D-145

- **`post_loaded_profile`.** The cited Fedora thread names TuneD's own way to add a profile on top of any other, `/etc/tuned/post_loaded_profile`. It would need no new names, no change of `ppd.conf`, and would
  avoid R-1. It would also apply in Power Saver and on battery, which is a reason to reject it; the record should say so.
- **Alternative 1 is too general.** "The HDMI chip of a graphics card would then stay awake too": the kernel leaves out the cards that it handles through vga_switcheroo (`auto_runtime_pm`: a delay of 0
  becomes 3 seconds, `snd_hda_codec_set_power_save`). The next sentence's "some desktop graphics cards" is right.
- **Bazzite's names by hand.** `tuned-adm profile balanced-bazzite` on mains power now makes the desktop show "unknown" (run). With the base's `ppd.conf` the name maps to "balanced" (read). Not in the consequences.

### R-11 (note): an edited `ppd.conf` and an image without the profiles

If a person edits `/etc/tuned/ppd.conf` after this change, the file with TGOS's names goes along to any other image. tuned-ppd then does not start at all (run):
`TunedException: Unknown TuneD profiles in the configuration file: tgos-performance, tgos-balanced`. Rare; one line in §7.1 is enough.

### R-12 (note): the order of the write and the note

`script.sh` line 22. With the note's folder missing, `start` leaves the chip `on` without a note, and `stop` does not give it back (shown with the script alone). It does not happen with TuneD, which keeps its own
files in `/run/tuned`, and tmpfiles.d makes the folder. Writing the note first would remove the case.

### R-13 (note): a change of the power setting passes through `auto`

Read, not shown: between "Balanced" and "Performance" TuneD stops the old profile (`auto`) and starts the new one (`on`). A chip that was idle for longer than its delay may power down at once and up again, so one pop
at the change is possible. Worth a word under "Not covered".

### R-14 (note): which chips the script takes

It takes every `hdaudioC*` chip whose driver is `snd_hda_codec_*` and not HDMI: also a sound card in a slot (`ca0132`, `ca0110`) and a modem (`si3054`; tried, it goes `on`). Harmless as far as I can see, but D-145 says
"This change touches one chip".

### R-15 (note): a half-unpacked folder

After a failure the files that were unpacked so far stay in FOLDER. The tool refuses to run into it again, which is right, but `on-the-base.sh` only looks for `usr/lib/os-release` and accepted such a folder in my test.
**Fix:** say in the error message that the folder is not complete, or write a mark at the end and look for it.

### R-16 (note): small things in the record

- `evidence/README.md` and `evidence/fixes/everyday-sound/README.md` list `review.md`, which is not in the commit.
- `run.sh` says "About half a minute", the README "About 15 seconds". It took 13 s here.
- No document says that only the desktop base was tried. I compared the NVIDIA base: the 123 files that I found under `etc/tuned`, `usr/lib/tuned`, `share/wireplumber` and `modprobe.d`, and `bazzite-hardware-setup`, in the five parts
  of the pinned NVIDIA image that I read, are the same as the desktop base's, with `ppd.conf` and all `*-bazzite` profiles among them. So the build step should pass there too (not run).

## Checked and found right

- **The merged profiles.** With TuneD's own loader, `tgos-balanced` against `balanced-bazzite` and `tgos-performance` against `throughput-performance-bazzite`: the same units, options, priorities and order. The only differences are the
  summary and the script list, which is the base's script followed by TGOS's. The base's `[script]` is not lost: TuneD's merger joins the lists. An empty `tgos-sound-awake` in `/etc/tuned/profiles` leaves the base's script alone (read in the merger).
- **The order.** The audio unit comes before the script, both with the same priority, and the sort keeps the order; stopping goes backwards.
- **The kernel.** `on` calls `pm_runtime_forbid`, which holds a use count, so the chip does not power down while idle. System sleep still powers it down and wakes it again (`pm_runtime_force_suspend` and `_resume`); `on` stays set. Read only.
- **The driver names.** All 7 HDMI drivers of the base's kernel (`atihdmi`, `hdmi`, `intelhdmi`, `nvhdmi`, `nvhdmi_mcp`, `simplehdmi`, `tegrahdmi`) are left out; Realtek, Conexant, Cirrus, VIA, IDT, Analog, C-Media, Senary and the generic
  driver are taken. `quirk_gpu_hda` links only function 1 of a graphics device, so a processor's analog sound on another function is not tied to its graphics.
- **TuneD in other situations (run).** Killed and started again: the note survives and the chip is given back later. 12 fast switches; a program that holds "performance" and ends; the profile for battery (chosen by hand); a chip that appears late
  (missed until another setting is chosen, as KI-170 says; the same setting again does not help); an owner's `power_save=0` (the chip stays `on`, before and after). All right.
- **SELinux.** The five rows are right. I also asked for what they leave out (`getattr`, reading the `sysfs` folders, bash as `shell_exec_t`, `map`): allowed. The policy labels `/usr/lib/tuned/.*/.*\.sh` as `bin_t`.
- **WirePlumber.** A stored choice ranks at 20001 minus its place and the current one at 30000 plus, both far above any device. By `alsa.lua`'s formula no ALSA device with a number up to 31 comes below 200, and Bluetooth is 1010, so 100 is the lowest.
  WirePlumber's own dummy output has 500, but it is removed one second after a real one appears. The rule and the opt-in tweak `sound-idle` work together (run).
- **The build.** `power-profiles.py` stops on a changed mapping, a missing profile, and a second run. `rollback-check.py` on the overlay gives the same output before and after the step and names no TuneD file (its remaining findings are Bazzite's
  tips, which `update-source.py` replaces; I did not run that). `udev-check.py`, `dbus-check.py` and `polkit-check.py` pass.
- **The records.** `on-the-base.sh` (41 s) and `run.sh` gave the recorded output again, apart from times. 38 tests pass; 40 planted faults; 256 parts and 4.5 GB; the versions; the priorities 1100, 1009, 696, 2100 and 2009; `60-a52-encoder.conf` is the
  only such link file among ALSA's, TuneD's, PipeWire's, WirePlumber's, D-Bus's and SELinux's. The links in the changed documents work. The search of CLAUDE.md for personal data finds only the commit's author lines.
- **`tools/unpack-base.py`.** The manifest and every part are checked against the digest before anything is unpacked. A wrong digest, a damaged part, a part that is no tar and a whiteout all end with an error. A link that leads out of the folder followed by a
  file "through" it: the base's own `tar` 1.35 refuses ("Invalid cross-device link") and this container's `tar` writes a plain file; both end with an error. An older `tar` was not tried. The registry's token still worked after 12 minutes.

## Could not check

- Anything on a PC: a pop, the power that the chip draws, a real controller and its names, real suspend and resume, the desktop's own display of the setting.
- The change between mains and battery through UPower (read in tuned-ppd's `controller.py`, not run).
- `bootc switch` and the merge of `/etc` (R-1), a real image build, and the NVIDIA image.
- The web pages word by word: they came through a summarising tool. It confirmed the quotes for item 17 and that two posters of the KDE thread fixed it by changing the audio part. The Bazzite question's date is not on the page.
