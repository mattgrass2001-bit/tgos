# The gentle test with tearing on the development PC (E-446, PHYSICAL)

2026-12-22, 19:20 to 19:39 UTC, on the owner's PC: Radeon RX 9070 XT (16 GB, 16304 MiB), one monitor with 3840x2160 at 240 Hz, kernel `7.3.6-ogc4.1.fc45`,
KWin 6.8.4, Mesa 26.3.1, TGOS 0.1.8, an idle desktop, no game. The tools were those of commit `480e0558af16da2d5a3f288d2a924f8f34c36747`. What they do and what was
expected is in the [README one folder up](../README.md).

**In short:** with the desktop unprotected, amdgpu refused three tearing requests of KWin within 41 ms, in one of six tearing turns. In all three checks the new picture lay in the PC's memory. KWin wrote one "Atomic commit failed: Invalid argument" for the one refused commit. This fits [KI-247](../../../../../docs/known-issues.md). **It was seen
once.** An observation of the second run looked like a case against the explanation; a reading of the raw trace, made on the PC ([readings](raw-trace-readings.md); the trace is not published), cleared it up (section 4). With the desktop protected, no buffer left the card in any of the seven turns that have a trace.

Times below are seconds of CLOCK_MONOTONIC, as in the files, unless they say UTC. Setting A is `dmem.low` 0 for `session.slice` (the desktop unprotected, as on 0.1.8),
setting B is the whole card ([D-206](../../../../../docs/decisions.md#d-206)).

## 1. What was run

| UTC | What | How it ended |
|---|---|---|
| 19:18:05 | the first start of the single turn | refused by the driver's own check (exit code 1), nothing was loaded. See below |
| 19:20:02 to 19:20:22 | [smoke/](smoke/): one turn `tearing:B`, by hand, without a trace | exit code 0 |
| 19:22:20 to 19:27:29 | [gentle/](gentle/), run 1: the whole plan, nine turns, with the defaults | exit code 0, "all steps ran" ([log](gentle/log.txt)) |
| 19:36:08 to 19:39:10 | [gentle-2/](gentle-2/), run 2: the same command | exit code 21: an alarm in turn 6 of 9. "through" and "debug" did not run ([log](gentle-2/log.txt)) |

**The first start.** It was started with `systemd-run --user ... --wait python3 bench/vramgentle.py run ...`. The waiting `systemd-run` process has the words `vramgentle.py` and `run` side by side
in its own arguments, and the driver took it for another run of the test. Started with `bash -c 'exec python3 bench/vramgentle.py run ...'` it ran. The check was
changed after the run; the changed check has not run on the PC (**[UNTESTED]**).

**There was no third run.** To reach the refusal more often the tool has to change, and a changed tool needs a review before it runs on the owner's PC.

## 2. The turns

From each turn's `result.json`; the last two columns are from `analysis/*.json`. "Full" is the time from the first eviction (or, in setting B, from the balloon's hold) to the balloon's end.

| Turn | Setting | First sign | Balloon saturated at, MiB | Asked for / held at most, MiB | Most of the card in use, MiB (free) | Pictures while full: without / with vsync | Longest gap while full, s | Counted by the report? | Checks that the driver refused | Picture-sized buffers moved off the card / back |
|---|---|---|---|---|---|---|---|---|---|---|
| smoke | tearing:B | none | 15396 | 15396 / 15396 | 16265 (39) | 81 / 0 | 0.054 | yes | no trace | no trace |
| run 1, main 1 | tearing:A | **commit failed**, at 16022 asked | no | 16077 / 15878 | 16279 (25) | 178 / 2 | 0.125 | yes | **3** | 5 / 4 |
| main 2 | tearing:B | none | 15469 | 15469 / 15469 | 16274 (30) | 81 / 0 | 0.054 | yes | 0 | 0 / 0 |
| main 3 | tearing:A | none | no | 15891 / 15805 | 16282 (22) | 154 / 0 | 0.117 | NOT REACHED | 0 | 3 / 2 |
| main 4 | tearing:B | none | 15456 | 15456 / 15456 | 16267 (37) | 81 / 0 | 0.054 | yes | 0 | 0 / 0 |
| main 5 | vsync:A | none | no | 15891 / 15807 | 16281 (23) | 0 / 144 | 0.179 | yes | 0 | 7 / 6 |
| main 6 | vsync:B | none | 15471 | 15471 / 15471 | 16274 (30) | 0 / 81 | 0.054 | yes | 0 | 0 / 0 |
| through 1 | tearing:A | none | no | 15891 / 15791 | 16281 (23) | 146 / 0 | 0.071 | NOT REACHED | 0 | 3 / 2 |
| through 2 | tearing:B | none | 15457 | 15457 / 15457 | 16266 (38) | 81 / 0 | 0.054 | yes | 0 | 0 / 0 |
| debug 1 | tearing:A | none | no | 15891 / 15809 | 16282 (22) | 143 / 0 | 0.183 | NOT REACHED | 0 | 3 / 2 |
| run 2, main 1 | tearing:A | none | no | 15876 / 15796 | 16280 (24) | 185 / 0 | 0.080 | NOT REACHED | 0 | 6 / 3 |
| main 2 | tearing:B | none | 15466 | 15466 / 15466 | 16275 (29) | 81 / 0 | 0.054 | yes | 0 | 0 / 0 |
| main 3 | tearing:A | none | no | 15876 / 15785 | 16281 (23) | 148 / 0 | 0.071 | NOT REACHED | 0 | 3 / 2 |
| main 4 | tearing:B | none | 15449 | 15449 / 15449 | 16266 (38) | 81 / 0 | 0.054 | yes | 0 | 0 / 0 |
| main 5 | vsync:A | none | no | 15876 / 15802 | 16282 (22) | 0 / 142 | 0.080 | yes | 0 | 17 / 16 |
| main 6 | vsync:B | none, **alarm** | 15435 | 15451 / 15451 | 16275 (29) | 0 / 20 (held for 1.0 s only) | 0.054 | yes, but it should not be | 0 | 0 / 0 |

"NOT REACHED" is not "no refusal": the balloon came to its last level, and no tearing flip to a picture off the card was seen refused. The report's own words, that KWin's pictures
"may never have left" the card, are not right here: in all five of these turns pictures of KWin left it. The ones that were being shown may have stayed.

## 3. What the files show

**The refusal** (once, run 1, turn 1; [analysis/main.json](gentle/analysis/main.json), `turns[0]`):

- The driver's check refused a real commit of KWin's commit thread (`DP-5`) at 70330.352584 and two tests of its main thread at 70330.377787 and 70330.393717, all with -22 (`EINVAL`). All three were tearing flips.
- In all three the new picture lay in the PC's memory (`picture_lay_in`: "gtt"), in none on the card, in none unknown. They were two pictures: framebuffer 187 in the first two checks and 188 in the third.
  The samples of [gemwatch/main.csv.xz](gentle/gemwatch/main.csv.xz) agree: KWin's third picture buffer (handle `0x95`) lay there from 70328.973851 to 70330.224140 and was back on the card at 70330.474036.
- KWin wrote one line, at 70330.352665, 0.08 ms after the refused commit ([kwin-lines.txt](kwin-lines.txt)). The two refused tests left no line.
- About 6.8 ms before the refused commit a picture-sized buffer was moved off the card (`refused_checks.seconds_since_the_last_move_off_the_card.min`). By the reading of the raw trace on the PC ([readings](raw-trace-readings.md)) it was the refused
  commit's own picture (framebuffer 187), and **another program pushed it out: task 1, in `app.slice`.** It moved 238 buffers (72.7 MiB) off the card in 35 ms and then one of 64,880,640 bytes onto it. `app.slice` had the whole card as its `dmem.low` in the readings before and after the run, `session.slice` had 0; the program's own value is in no file.
  By size and time that buffer is one that KWin has open too, and it had been pushed off the card 0.7 to 1.0 s earlier, while the balloon squeezed (`gemwatch`, handle `0x5a`).
  The balloon did not make this last push, but it had filled the card. The other refused picture (framebuffer 188) had been moved off 1.7 s before its refused test, by KWin's thread 4501 (`kwin_wayla:cs0` in [trace-setup.txt](gentle/main/trace-setup.txt)).
- **KWin's order after the refusal**, by the same reading: a test of framebuffer 187 with tearing (refused) and at once one without (passed); the same pair for 188; then a commit of 188 and one of 187 without the async flag. Their pins brought both buffers back, with later
  pictures in them. The next test with tearing passed, and the next commit was tearing again.
- KWin then showed two pictures with vsync (70330.400248 and 70330.408581), and was tearing again with the next (70330.446081), 93 ms after the refusal
  ([shown.csv](gentle/main/00-tearing-A/shown.csv): the flags 7, 7, 6).
- **The picture did not stand still.** The refused commit fell into a gap of 58 ms between two shown pictures (70330.341915 to 70330.400248), with 50 ms asked for. The gap directly before it, which ended 11 ms before the refusal, was 112.5 ms
  (from 70330.229416); its cause is not known. The turn's longest gap, 0.125 s, came before any refusal, and
  two turns without a refusal had longer ones (0.179 and 0.183 s).
- **No lost picture is shown.** By the reading KWin drops the refused frame (THEORETICAL). The window's own list shows no missing picture, only late ones: 4 pictures in the 216.7 ms after 70330.229416, and the window draws at most one
  every 50 ms. The window's own count of dropped pictures is in none of the files, because each list ends before the line that has it.
- The kernel's source has a rule that fits (THEORETICAL): `amdgpu_dm_atomic_check()` refuses a tearing flip whose new picture lies in another kind of memory than the old one (`amdgpu_dm.c`, lines 6121 and 6647 to 6655). The same place refuses a
  tearing flip that needs a full update. Which of the two it was, was not observed.

**The protection of the desktop:**

- **With setting B no buffer of any size moved from the card to the PC's memory: 0 in 7 of 7 turns with a trace. With setting A picture-sized buffers left the card in 8 of 8 turns, 3 to 17 moves each**
  (`picture_moves` and `moves_of_other_sizes` in the four `analysis/*.json`). This is the strongest result of the test. Its limit: a buffer that is thrown away and not moved makes no such event.
- `session.slice` kept its part of the card in setting B (its least value is its value at the start in 8 of 8 turns) and fell to between 76 and 89 MiB in 8 of 8 turns with setting A (`memory.session`).
- With setting B and tearing on, KWin wrote no "Invalid argument" in 6 of 6 turns, and the window tore the whole time: 81 of 81 pictures without vsync, longest gap 0.054 s.
  By itself this proves little: without the protection five of six tearing turns had no refusal either.
- The price: the balloon got about 400 MiB less. It stopped by itself at 15396 to 15471 MiB; in setting A it held up to 15785 to 15878 MiB.

**Without tearing, unprotected** (two turns): the driver refused nothing. KWin's commit thread brought 4 and 14 pictures back from the PC's memory while it prepared them for the screen
(`amdgpu_dm_plane_helper_prepare_fb`), and as many pictures left the card inside those calls. All 16,643 calls of that function in the four traces ended with 0. The longest took 22.6 ms in run 1 (185 evictions below it) and 43.7 ms in run 2.

**No lasting harm was seen.** `kwin_wayland` and `Xwayland` kept their process ids in all 16 turns. All 9 programs that held buffers of the card's driver still ran as the same process after each run
([SUMMARY-full.txt](gentle/SUMMARY-full.txt), [of run 2](gentle-2/SUMMARY-full.txt)). No failed pin, refused submission, graphics reset or core dump was counted. `dmem.low` of `session.slice` was 0 again after each run.

**Seen by the way:**

- **The alarm that ended run 2 was most likely false.** `app.slice` fell by 29,360,128 bytes on a full card at 71267.097 ([samples](gentle-2/main/05-vsync-B/samples.csv)). It had fallen by exactly
  the same number at 71164.953, with 15807 MiB free ([samples](gentle-2/main/00-tearing-A/samples.csv)), and the trace has no move off the card in the turn with the alarm. "False" is an inference.
- **A shared buffer can change the group that it counts for.** In run 1, turn 1, three buffers of 64,880,640 bytes that KWin also has open counted for `session.slice` before and for `app.slice` after they came back onto the card
  (matched by sizes and times: [samples](gentle/main/00-tearing-A/samples.csv) at 70329.109, 70329.719 and 70330.329, and `gemwatch`). The kernel charges the group of the task that brings a buffer onto the card (THEORETICAL:
  `kernel/cgroup/dmem.c`, `ttm_resource_try_charge()`).
- In each of the 11 tearing turns with a trace, A and B alike, one or two atomic calls of KWin ended with -22 before they reached the driver's check, 14 in all, about two seconds before the balloon started. The four turns without tearing had none. KWin logs nothing for them.
  The kernel's rule that a tearing flip may change no other property fits (THEORETICAL). They have nothing to do with a full card.
- KWin wrote "Atomic commit failed: EBUSY" five times, each within 0.3 s of a turn's begin, in both settings. That is not about memory either.
- The kernel wrote "VM memory stats for proc (0) task (0) is non-zero when fini" at the balloon's end in 8 of 8 turns with setting A and in 0 of 8 with setting B ([kernel-lines.txt](kernel-lines.txt)). A fault in its statistics for thrown-away
  buffers fits (THEORETICAL). The card's memory itself was given back.

## 4. The open observation, cleared up in the raw trace

**What was open.** In run 2, turn 1 (`tearing:A`) KWin's commit thread brought one picture-sized buffer back from the PC's memory while it prepared it for the screen. But the driver had refused no check in that turn, and every picture after the first
was shown **without** vsync ([analysis](gentle-2/analysis/main.json): `turns[0].picture_moves` and `check_finish`; [shown.csv](gentle-2/main/00-tearing-A/shown.csv): 1 of 405 pictures with the flag 7, the first).
If the buffer had been off the card already at the check, the explanation of KI-247 would have been wrong or incomplete: the [test's README](../README.md#1-the-question) names this case as a refutation. The published files could not decide it.

**What the raw trace shows** (PHYSICAL, read on the PC on the same day, after the runs: [readings](raw-trace-readings.md), section 2; the trace is not published):

| Time | What |
|---|---|
| 71159.246494 | the driver's check of the tearing commit (framebuffer 186) ends with 0. The picture lies on the card |
| 71159.275447 | the balloon moves the picture's buffer off the card, 29 ms after the check |
| 71159.275494 | the pin begins, and brings the buffer back |
| 71159.290177 | the commit ends with 0, after 43.7 ms |

So the picture was pushed out between the check and the pin. No tearing flip to a picture off the card had passed the check, and the explanation is untouched. That the commit thread waited for the buffer's lock in those 29 ms fits the source, and was not seen.

**The published files agree where they can be compared:** the longest `amdgpu_dm_plane_helper_prepare_fb` of the run (43.7 ms), the one call with 130 evictions below it, the time of the turn's last move off the card (computed: 71159.2754), and the balloon's line at 71159.276.
The turn's longest gap (79.6 ms, from 71159.220312 to 71159.299960) lies around this commit. That the commit caused it is likely and not shown.

**All checks, by where the picture lay** (the same reading, section 1; all four traces, 19687 checks):

| Flip | The picture's buffer lay | Checks | Refused |
|---|---|---|---|
| tearing | on the card | 14172 | 0 |
| tearing | off the card | 3 | 3 |
| tearing | not tied to one buffer | 4 | 0 |
| without the async flag | off the card | 22 | 0 |
| without the async flag | on the card | 5486 | 0 |

The 3 refused checks are the one event of section 3, with two pictures. The 4 that could not be tied came 8 s before the first picture left the card. Of the 22, 20 were commits, 18 of them in the two turns without tearing, and 2 were the tests after the refusals.

**What KWin's tests cover** (section 4 there): 6198 of 7251 tearing tests named the framebuffer and the fence of KWin's last commit. This fits KWin's source, which tests before it draws the new picture (THEORETICAL). So a refusal can first show at the commit, as it did here.

**How far this carries.** One session wrote the script and read the traces; nobody else has read them. A second reader compared the result with the published files and the sources and found no contradiction. To read the file with:

- The kernel writes `amdgpu_bo_move` just before the buffer changes its place, not after it (read in the source). For the 3 refused checks this does not matter: the move of their picture off the card
  lies more than 6.7 ms before each. For the 14172 tearing checks with the picture on the card the times are not published. A buffer on its way back is counted as on the card slightly too early, so a tearing check that passed in such a moment would be missed.
- The 6198 of 7251 tests rest on fences known only by their hashed address, and an address can be used again for a later fence.
- "No commit followed the first of these" in section 3 there means that the picture of the first refused test was not committed after it. Framebuffer 187 was committed 24 ms later, with a later picture.
- "The last commit" in section 4 there includes commits that were refused, and those that ended with EBUSY.
- The quoted trace lines lack the column with the processor's number, which the script needs. So the script finds nothing in the quoted lines as they stand.

## 5. What this does not show

- That the refusal can be repeated at will. It came once; run 2 did not have it.
- That every tearing flip to a picture off the card is refused. Three of three checks were, and they are one event (section 4).
- Which condition in the driver refused. `amdgpu_dm_crtc_mem_type_changed` cannot be traced on this kernel ([log](gentle/log.txt)), and the kernel's debug lines were never on.
- That the "Invalid argument" lines of the [second case](../../../../physical/ki-82-second-case-2026-12-21.md) came from this. E-446 makes it more likely, no more.
- A picture that stands still, refusals that repeat under lasting pressure ("through" never had a first sign), a failed pin, a refused submission, or the end of Xwayland. The balloon hands no work to the card, so their absence says nothing about
  [KI-248](../../../../../docs/known-issues.md).
- A real game. The load only holds memory, and the window shows 20 pictures per second.
- The installed service `tgos-desktop-vram.service`. The driver wrote the value by hand; the PC runs 0.1.8.
- What a protected desktop does when it needs new memory on a full card, and a long time under pressure: each hold in setting B was about 4 s, one was 1 s.
- Another card, another size of memory, another monitor, or the [patched kernel](../../../../../docs/upstream/amdgpu-async-flip-full-card.md), which stays **[UNTESTED]** on hardware.
- That no program was disturbed, and whether a person would have noticed the refusal. The files have process ids, sums and counts, not how a program drew.

## 6. Known only from the reports of the session on the PC

These are that session's own readings. No file here holds them, except where it says so. What it read in the raw traces after the runs is in [raw-trace-readings.md](raw-trace-readings.md).

- Before the first turn the session was active and not locked, the monitor was on, no game, Wine or Proton ran, and 917,114,880 bytes of the card were in use. The lab's test suite, with one VM, ran beside the smoke turn; it does not use the card.
- After the smoke turn: the card was back at 870 MiB in the first sample, 0.3 s after the balloon's end. 60 s later every process id was the same, with no core dump and no line of the kernel.
- After both runs: `dmem.low` of `session.slice` 0 and of `app.slice` the whole card, `drm.debug` 0, no tracing instance, no unit of the test left. (`drm.debug` "could not be read" in both summaries, because the script reads it without root.)
- `session.slice` held 403 MiB of the card one minute after run 1 and 672 MiB four minutes after it, and 401 MiB one and four minutes after run 2.
- The program that raised the alarm had a window that was being redrawn during the test.
- The 14 calls with -22 of section 3: the session read the 8 of run 1 in the raw trace, 0.036 to 0.043 s after a turn's begin, 3 to 7 microseconds each. The readings file has them as "within 0.05 s".

## 7. The files

`gentle-2/` has the same kinds as `gentle/`, without `through` and `debug`.

| File | What |
|---|---|
| `smoke/result.json`, `report.txt` | the single turn. Its samples and its list of pictures are not here, and it had no trace |
| `gentle/SUMMARY-full.txt` | the script's whole summary: how it ended, the readings before and after, the numbered programs, all reports and analyses |
| `gentle/SUMMARY.txt` | only the scrub's own line: what it replaced and which files it held back |
| `gentle/log.txt`, `main.log`, `through.log`, `debug.log` | each step with its time (UTC), and what the driver printed |
| `gentle/main/`, `through/`, `debug/` | `setup.json`, `report.txt`, `trace-setup.txt` (how the trace was set up, with KWin's threads), and a folder for each turn |
| in a turn's folder: `result.json` | the turn's numbers; each field is explained at the head of [`bench/vramgentle.py`](../../../../../bench/vramgentle.py) |
| `samples.csv` | the card's use and each group's part, about every 0.3 s. After the balloon's end it repeats the balloon's last line |
| `shown.csv` | each shown picture: time and flags (7 with vsync, 6 without) |
| `balloon.csv` | the balloon's own log |
| `programs.txt`, `journal-errors.txt` | empty in all turns, which is right: they take what the window, the balloon and the journal's reader print when something goes wrong |
| `gentle/gemwatch/*.csv`, `*.csv.xz` | where KWin's buffers lay, four times a second (`xz -dc` reads the compressed ones) |
| `gentle/analysis/*.txt`, `*.json` | what `analyze.py` found in each trace. "DP-5" is KWin's commit thread, named after the monitor's connector; "kwin_wa" is KWin's main thread, cut to 7 letters by the kernel; "python3" is the test itself; "task N" is a program of the owner |
| `gentle/idle/trace-setup.txt` | the setup of the one-second trial trace |
| [kernel-lines.txt](kernel-lines.txt), [kwin-lines.txt](kwin-lines.txt) | the kernel's lines about the graphics driver and KWin's "Atomic commit failed" during both runs, with the command that made them |
| [raw-trace-readings.md](raw-trace-readings.md) | what was read in the four raw traces on the PC after the runs: each check by where its picture lay, the open observation, the refusal, KWin's tests, with the trace lines of the open observation |
| [raw-trace-readings.py](raw-trace-readings.py) | the script behind it. It needs the raw traces, which are not here |

**Read the analyses with care** ([more](../README.md#what-the-test-could-do-better)): their total "refused checks, tests and commits together (-22)" (7 for run 1's main) also counts the calls that never reached the driver. The driver
refused 3. The column "KWin's memory" is what KWin's group is charged for, not KWin's own buffers.

**What stayed on the PC:** the raw traces, the kernel's whole lists of buffers, the names behind "task N" and "program N". They name programs that ran on the owner's PC.

**What the scrub held back.** The script did not copy 25 files (15 of run 1, 10 of run 2: the summaries, the logs, the `balloon.csv` and the `trace-setup.txt` files), because it took a part of the test's own fixed names for a name of the PC or the account. That was a false alarm.
The session on the PC read the files and added them as they were, in a later commit. The check was changed after the run (**[UNTESTED]** on the PC).
