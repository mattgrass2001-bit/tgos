# KI-82 with tearing: tools that ask the kernel why it refuses KWin's pictures

2026-12-22. **The gentle plan ran on the development PC on this day (E-446, PHYSICAL): one turn by hand and the plan twice. The results are in
[pc-run-2026-12-22/](pc-run-2026-12-22/README.md); beside the prediction they are in section 1.** It ran with the tools of commit `480e0558`. What was changed after that commit has not run on a
PC and is marked [UNTESTED] below. The heavy plan has never run. What was tried without the PC is in section 8. The record of the first test of KI-82 is [one folder up](../README.md).

There are two plans. **The gentle plan (section 3) is the one to run.** The heavy plan (section 5) is the first plan. It is kept, and it must not be run on a PC
that is in use.

## 1. The question

In the second failure on the development PC KWin wrote "Atomic commit failed: Invalid argument" 11 times, the first time more than eight seconds before the kernel's
first "Failed to pin framebuffer" ([record](../../../physical/ki-82-second-case-2026-12-21.md), [KI-82](../../../../docs/known-issues.md)). When these tools were written
nothing seen on a card explained that message. In the test of 2026-12-22 ([section 5 there](../README.md#5-the-run-on-the-development-pc-e-444-physical)) it did not come: KWin's failed commits all
said "Cannot allocate memory" ([messages](../pc-run-2026-12-22/kernel-messages.txt)). That test's window was small and was shown at the monitor's refresh. By what
whoever asked for these tools was told, and what no record here says, the game ran in a borderless fullscreen window with VSync off. KWin can show such a
window with tearing.

What was supposed before the run, from reading the sources:

- KWin 6.8.4 tears only for the active window, and only when that window is fullscreen and asks for it (`src/compositor.cpp`, line 903). It then hands each picture to
  the kernel with `DRM_MODE_PAGE_FLIP_ASYNC`.
- Linux 7.3.6 refuses such a picture with `-EINVAL` when the update is not a "fast" one or when the new picture lies in another kind of memory than the one on the
  screen (`amdgpu_dm_atomic_check()` in `drivers/gpu/drm/amd/display/amdgpu_dm/amdgpu_dm.c`, line 6647, with `amdgpu_dm_crtc_mem_type_changed()`). It writes a line
  about it only when `drm.debug` has the atomic category.
- A picture that a favoured game pushed off the card lies in the PC's memory. The step that brings it back (`prepare_fb`) comes after that check.
- KWin tests a commit with the picture that is on the screen, which is pinned on the card. So its test passes, and the real commit with the next picture is refused.
  That frame is dropped. KWin's next test then has the refused picture in it, is refused too, and KWin sends that frame without tearing. Such a flip pins its picture
  back to the card.

**What is expected, written down before the first run:** in a `tearing:A` turn single "Invalid argument" lines, one for each picture that was pushed out and then used for a
tearing flip, and after each of them a picture without tearing. **Not a picture that stands still.** An earlier version of this page claimed that every picture is refused for
as long as the card stays full. That claim is withdrawn: the reading of KWin's source above contradicts it ([KI-247](../../../../docs/known-issues.md)). Without tearing
nothing is refused this way, because each flip pins its picture back. With `dmem.low` of `session.slice` set to the whole card (setting B,
[D-206](../../../../docs/decisions.md#d-206)) KWin's pictures are not pushed out at all, so nothing is refused either.

**What would refute the explanation:**

- a refused tearing flip whose new picture lay ON the card at that moment (`analyze.py` prints this count for each turn);
- a picture that lay off the card and was used for a tearing flip, and no refusal;
- an "Invalid argument" in a `tearing:B` turn while the card was full.

A `tearing:A` turn without any refusal in which the balloon only came to its last level refutes nothing. KWin's pictures may never have left the card then. The report
calls such a turn "NOT REACHED" and does not count it.

**What was seen (E-446, PHYSICAL, 2026-12-22).** The prediction above is left as it was written before the run. Beside it:

| Expected | Seen |
|---|---|
| In a `tearing:A` turn, single "Invalid argument" lines for pictures that were pushed out and then used for a tearing flip | **One line, in one of six `tearing:A` turns.** The driver refused one commit and two tests within 41 ms, and in all three the picture lay in the PC's memory. The other five turns are "NOT REACHED" |
| After each of them a picture without tearing | Two pictures with vsync, then tearing again, 93 ms after the refusal |
| No picture that stands still | None. The refused commit fell into a gap of 58 ms between two shown pictures; the gap directly before it, which ended 11 ms before the refusal, was 112.5 ms (50 ms asked, cause not known) |
| Without tearing nothing is refused, because each flip pins its picture back | 0 refused in two `vsync:A` turns, in which KWin's commit thread brought 4 and 14 pictures back |
| With setting B KWin's pictures are not pushed out | No buffer of any size moved off the card, in 7 of 7 turns with a trace. With setting A picture-sized buffers left it in 8 of 8 |
| With setting B nothing is refused | 0 in 7 of 7. That alone proves little, because five of six unprotected tearing turns had no refusal either |

**None of the three things that would refute the explanation was seen.** For the first two this rests on the raw traces, which were read on the PC and are not published ([readings](pc-run-2026-12-22/raw-trace-readings.md), one reading):

- Of 14172 tearing checks with the picture on the card none was refused.
- Of 3 tearing checks with the picture off the card all 3 were refused. They are one event with two pictures. In run 2, turn 1, a pin brought a picture back although no check had been refused, which looked like the second refutation. But the balloon
  had pushed that picture out 29 ms after the check ([section 4 of the record](pc-run-2026-12-22/README.md#4-the-open-observation-cleared-up-in-the-raw-trace)).
- No "Invalid argument" came in a `tearing:B` turn (the journal, 6 of 6 turns).

4 tearing checks could not be tied to a buffer. They passed, 8 s before the first picture left the card. So the explanation fits all that was seen, and the refusal was seen once. Which condition in the driver refused was not traced.

**One correction to what was supposed:** the picture that KWin tests is not always the one on the screen. By the same reading 6198 of 7251 tearing tests named the framebuffer and the fence of KWin's last commit, also when that commit had been refused. The other tests did not.

The test needs a fullscreen window that asks for tearing, a full card, and a look into the kernel at each of KWin's commits.

## 2. What is here

| File | What it does | Root |
|---|---|---|
| [`bench/tgosbench/wlframes.py`](../../../../bench/tgosbench/wlframes.py) `--fullscreen --tearing` | The test's window covers the screen and asks for tearing. It writes the flags of each shown picture and the window's state. | no |
| [`bench/tgosbench/vramballoon.py`](../../../../bench/tgosbench/vramballoon.py) | The balloon of the gentle plan: it holds memory of the card and never draws (section 4). | no |
| [`bench/vramgentle.py`](../../../../bench/vramgentle.py) | The gentle test: the window, the balloon, turns `tearing` or `vsync` with setting A or B. It stops growing at the first sign and ends its run at an alarm. | no |
| [`bench/vramfull.py`](../../../../bench/vramfull.py) `run --tearing`, `--only A` | The heavy test: the window and a Vulkan load that fills the card beyond its size. | no |
| [trace.sh](trace.sh) | Records KWin's atomic commits in the kernel, in a tracing instance of its own. | yes |
| [gemwatch.py](gemwatch.py) | Writes where the compositor's buffers lie, four times a second, from the kernel's list. It only reads. | yes |
| [debugburst.sh](debugburst.sh) | Switches the kernel's atomic debug lines on for at most 5 seconds and keeps them. | yes |
| [analyze.py](analyze.py) | Reads a trace of `trace.sh` and counts: tests and commits per thread and result, refused checks and where their pictures lay, pins, evictions, moves of pictures. For the gentle plan: the same per turn, and each refused check beside `gemwatch.py`'s samples. | no |
| [run-on-pc.sh](run-on-pc.sh) | A whole plan, one step after the other, with a summary and a copy that may be published. | `sudo -n` |

The tests of `run-on-pc.sh` stand in for `vramgentle.py` with a program that writes the same files.

## 3. The gentle plan (PHYSICAL, E-446: run on the development PC with commit `480e0558`)

**Not tried on the PC, and still [UNTESTED] there:** the commands that put things back by hand, the debug burst (no debug turn had a first sign), an end by a signal or a kill, and these changes made after the run: the
check for other runs, the publish step's check for names, how the script checks `THROUGH_MIB`, where the pause of `debugburst.sh` writes its output, and the driver's clock
readings at the first sign and at the hold and the other corrections of 2026-12-23 (both below).

**The driver's clock readings (changed on 2026-12-22 after the run; UNIT; on the PC [UNTESTED]).** Two unit tests failed by chance on a busy GitHub runner. One of the
two faults was in the driver. In each pass of its loop it read the clock first, then looked at the pictures, the balloon's log and the journal and took a sample, and then
used that first reading as the time of what it did afterwards. So the hold after the signal was shorter than `--hold` by the time the look and the sample had taken: 0.17 s
instead of 0.3 s in the failed test, which fits a driver that stood still for 0.13 s (nobody watched the runner). The time of the first sign was that of the pass's begin, a
little before the driver had read the line. The level written down for the first sign came from the log as it was read before the journal. Now the driver reads the
balloon's log once more when it has seen the first sign and takes the time after that. The hold counts from a reading taken after the signal was sent, or after the balloon
was seen at its level, and its end is asked of the clock anew. Unless an alarm, a request to stop or the balloon's own end cuts it short, a hold now lasts at least `--hold`.
Four new test cases and the changed test of the growth by time make the driver stand still at these places; the five fail on the driver of the run. One more counts the
passes of a hold when every look is slow: no pass more than the time asks for. The times in `samples.csv` are still those of the pass's begin (the first eviction's time
was too, until the change below).

How much this was on the PC, from the published files of the 15 turns that have a `samples.csv` (the turn by hand has none): 784 of the 825 gaps between two lines are
0.300 to 0.310 s, which is three pauses of 0.1 s and the work of three passes. So a pass's work took a few thousandths of a second. Of the other gaps, 33 are shorter, and
the 8 longer ones (at most 0.346 s) each begin with the sample at the balloon's end and include ending the balloon. In the one turn with a signal, the three passes
around the sign took 0.309 s together, the balloon wrote the signal down at 70330.806 and was ended at 70334.813: the hold after the signal lasted at least 4.007 s for the
4 s asked. The level 16022 MiB would be the same with today's driver: the balloon's next line came at 70330.806, later than that pass. The begin of a counted span can move
by those few thousandths of a second, which can move a count of pictures by one. `first_sign.monotonic` is and was the time when the driver saw the sign, not when KWin
wrote its line: in E-446 the driver's 70330.738 is 0.385 s after KWin's line at 70330.353.

The other fault was in a test, which took for granted that the balloon's log already shows a level when KWin's line about it is read. It does not: the balloon takes the
blocks of one tick and then writes its line. By the code, `first_sign.asked_mib` can therefore be one line of the balloon's log older than the blocks that caused the sign;
that was seen in a unit test and not on the PC. It can also be newer, because the driver reads KWin's line later than KWin wrote it. In E-446 it was newer: 16022 MiB written
down, and 15974 MiB in the balloon's last line before KWin's line.

**More places of the same kind (changed on 2026-12-23; UNIT; on the PC [UNTESTED]).** After that, the unit tests of the gentle test were run under random stalls
([`tools/stall.py`](../../../../tools/stall.py), described in [build-and-test.md](../../../../docs/build-and-test.md#unit-tests)), and each test that failed was made to fail every
time with one standstill at one place before anything was changed. Most of the faults were the tests' own: they compared the driver's numbers with rates and levels that
the stand-in programs keep only on a quiet machine, or slept where they had to wait for another process. They now compare with what the stand-ins wrote themselves, with the
driver's own clock and with the order of the driver's steps. Seven faults were the tools':

1. The first eviction's time was that of the pass's begin, and its level came from the balloon's log as the look had read it. Both are taken anew at the moment it is
   written down, as for the first sign.
2. A turn read the monotonic clock and UTC one after the other and dated everything by their difference. A driver that stood still between the two readings shifted every
   time in UTC of that turn, and with it which of KWin's lines count as written during the squeeze. The pair is read three times now, and the pair that took the least time
   counts. On the PC, from the published files: in all 16 turns the difference between the two clocks is the same to 0.001 s, so no turn had this.
3. A look reads the balloon's log first and the journal second. A look that found no line of the balloon yet, and then stood still, judged the journal's lines as lines from
   before the balloon: a real sign was counted in `signs_without_balloon` and not acted on, and the balloon grew on until the next sign or an alarm. The look reads the log
   once more before it judges such lines. On the PC, from the published files: the balloon's first line came 0.078 to 0.087 s after its start in the 15 turns, and the five
   lines that were counted without the balloon (KWin's "Atomic commit failed: EBUSY") were written 1.9 to 2.0 s before the balloon's start. No sign was lost there.
4. Ctrl+C ends the test's children too. A look that had asked "did somebody end the test?" just before the signal, and found a child gone just after it, raised an alarm
   where the turn should have said that somebody ended the test. The look asks again before it believes that a child ended by itself. Everything was put back either way.
5. A wait of both tools (`vramfull.comes_true`) did not ask once more when its time was over, so what came true while the program stood still past the limit was lost.
6. When the hold is over, the driver looks once more while the balloon is still on the card. A sign that only this look saw was counted (`seen_live`) and never written
   down: `first_sign` was null, which reads as "no sign". The same happened to a sign in a pass that left the loop at once, because its look also read an alarm or
   somebody ended the test. It is written down now. Nobody is signalled and the command of `--at-first-sign` is not started, because the balloon is ended at that
   moment, and `squeeze_and_hold` does not begin with such a sign. `vramgentle.py cap`, which names the level for a later run from the highest level of a first sign,
   sees such a sign now, so the level it prints can be higher than before (never above what the card and `--reserve-mib` allow). On the PC, from the published
   files: in the 16 turns every line that was seen (`seen_live`) is one of those counted in `signs_without_balloon`, or the turn has a `first_sign`. None was lost this way.
7. The driver reads the names of all processes of the PC, before the test and every second while the balloon is on the card: is KWin still the same process, did Wine
   start. It read them as text. The kernel keeps 15 bytes of a program's name and cuts in the middle of a letter too, so a name need not be UTF-8. One such process
   anywhere on the PC ended the driver with an error: before anything was started if the process was there already, and in the middle of a turn if it came then (the
   part that puts everything back after an error runs then, and a unit test holds that). It showed when one such process ended every run of the stall tool, which
   reads the same kind of file. Such a name is now read with a replacement sign and equals none of the names that the driver looks for. On the PC, from the published
   files: no run ended with this error.

Each has a unit test that fails without it. Not changed, and now said in the driver's description of `signs_without_balloon`: a line of the journal is judged by when the
driver reads it and not by when it was written. A line from just before the balloon that is read only after the balloon's first line counts as the balloon's first sign and
stops it. That is the cautious side, and a unit test holds it. Also not changed: a second signal that reaches the driver in its very last moments, when everything is put
back and Python is ending, ends it with that signal's exit code (-15 for SIGTERM) and not with 130. The printed text and the files are complete then, so an exit code other
than 130 does not by itself say that something was not put back; the driver's last lines say what was. Two more things the review of these changes found and that
stay as they are. An eviction that only the sample at the balloon's end sees is too late to begin `squeeze_and_hold`, which is then null although the balloon was
held: such a turn is not counted (it was so before too). And since correction 4, a program's end or silence that a look notices at the moment somebody ends the
test is not called an alarm, also if it had another cause; `balloon.exit_code` still says how the balloon ended, and everything is put back the same way.

**What the review of the tests left open (2026-12-23).** How soon the balloon is told to stop after KWin's line is real time, and no test can hold a bound on real time
on a machine that takes time away. The first test of the file therefore asks for the order of the driver's steps, and a second one measures five turns and takes the
fastest (under 0.2 s from the time in the journal's line to the signal, the bound that the first test had before). One standstill cannot fail it; a run in which
three of the five turns lose their signal, or all five are slow, can. Under injected standstills it passed 20 of 20 runs. Three gaps are older than these changes and are not closed: the test of the command at the first sign does not notice a driver that ends
the command after the result is written; no test has an "Invalid argument" line that comes after the balloon's end, so only the begin of the squeeze's window is
tested; and no test has a sign's line that arrives while the balloon is started and has written no line with numbers yet (only a line before the balloon's start is
tested). For each of the three, the review planted a fault in the driver, and all tests of the file passed with it. None of this was seen on the development PC.

### First, one turn by hand

As the desktop's user, from the repository's root, with the desktop idle, no game running, the screen on and unlocked. `DIR` is a folder that does not exist yet:

    python3 bench/vramgentle.py run --out DIR --plan tearing:B

**From a remote shell, do not start the driver with `systemd-run --wait python3 bench/vramgentle.py run ...`.** At `480e0558` the driver looks for processes that have `vramgentle.py` and `run` side by side in their arguments. The waiting
`systemd-run` has them, so the driver refuses to start ("vramfull.py or another vramgentle.py is running"). That happened on the PC; nothing was loaded. This form worked:

    systemd-run --user --unit=NAME --same-dir --collect --wait bash -c 'exec python3 bench/vramgentle.py run --out DIR --plan tearing:B'

Since then the driver no longer counts a `systemd-run` process (UNIT; **[UNTESTED]** on the PC).

Setting B protects the desktop, so nothing of it should leave the card. Read `DIR/00-tearing-B/result.json` before anything else is run:

| What | What it should be |
|---|---|
| `alarm`, `void`, `stopped` | null. An alarm: run nothing more. `void`: KWin did not tear, and the sentence says why |
| `counts` | `commands_refused`, `commit_invalid`, `commit_nomem`, `pin_failed` are 0 |
| `saturated_at_mib` | a number: the balloon met the protected memory and stopped. That alone says that the card was full |
| `card.most_used_mib` | near `card.total_mib`. On the PC 29 to 39 MiB of 16304 stayed free in setting B, and 22 to 25 in setting A. (This row used to say "at most 32 less", which 4 of 8 turns with setting B did not meet.) |
| `pictures.squeeze_and_hold.without_vsync` | more than 0: the window tore while the card was full |
| `window_activated`, `same_pids`, `slice_gone` | true |
| `pictures.after.begin_monotonic` minus `times.balloon.end_monotonic` | a small part of a second (0.013 s in the first turn on the PC). The card's use was back in the first sample after the balloon's end, about 0.3 s later |

**Why a full card is not used to the last MiB** (read in the source, THEORETICAL). amdgpu keeps 8 MiB back from programs (`AMDGPU_VM_RESERVED_VRAM`), and it counts a new buffer before it compares (`amdgpu_vram_mgr_new()`, `ttm_resource_init()`).
So a block of 16 MiB, the balloon's step, is refused when fewer than 24 MiB are free. That fits the 22 to 25 MiB of setting A. It is not the reason for the 29 to 39 MiB of setting B; that reason is not known.

Then wait a minute, look whether every program still runs, and look for a core dump that was still being written at the turn's end:

    journalctl -b --since=-10min MESSAGE_ID=fc2e22bc6ee647b6b90729ab34a250b1

### Then the whole plan

    PLAN=gentle bash evidence/fixes/vram-full/tearing/run-on-pc.sh OUT

From a remote shell, so that it does not depend on that shell:

    systemd-run --user --unit=tgos-ki82 --same-dir bash evidence/fixes/vram-full/tearing/run-on-pc.sh OUT

`OUT` is a folder that does not exist yet. The test's window covers the whole screen and has to be the active window, so nobody can work on the PC meanwhile.

**While it runs:**

- **Leave the desktop idle and close no program.** A program that ends or gives back more than 64 MiB of the card's memory raises the alarm for `app.slice`, and the run
  ends. A program there that frees more than 16 MiB while it goes on running raises one too. Such a false alarm does no harm, and the run can be repeated. One ended run 2 on the PC in turn 6 of 9; it was most likely false. Start no program: on a full card
  a program that asks for more memory can push out another program of `app.slice` ([KI-249](../../../../docs/known-issues.md)).
- **End it with Ctrl+C, or with SIGTERM to the script** (`systemctl --user stop tgos-ki82` if it was started as that unit). Both are the orderly end; wait until the
  script says "done".
- **Never end it with SIGKILL, and never kill a whole systemd unit** (`systemctl --user kill`, or a kill of the terminal's scope). The two helpers that put things back
  after a kill live in the same cgroup and would die with it.
- **Do not press Ctrl+Z.** The script, the driver, the window and the balloon ignore it (the tests stop them that way); SIGSTOP cannot be ignored.

**If the driver and its helpers were all killed**, put things back by hand, as the desktop's user. The balloon and the window end by themselves when the driver is gone; the last
command ends a balloon that did not:

    low=/sys/fs/cgroup/user.slice/user-$(id -u).slice/user@$(id -u).service/session.slice/dmem.low
    cat "$low"                                                  # "drm/0000:03:00.0/vram 0" is the value before the test: then nothing is to be done
    echo "$(cut -d' ' -f1 "$low" | head -n 1) 0" > "$low"
    systemctl --user stop tgosvramtest.slice

If a balloon was stopped with SIGSTOP, `systemctl --user kill --signal=SIGKILL tgos-ki82-balloon.scope` ends that one program. If the script was killed too, its tracing instance
stays: `sudo bash evidence/fixes/vram-full/tearing/trace.sh stop DIR2`. These commands are **[UNTESTED]** on the PC.

### What it does

With the defaults there are nine turns. On the PC a turn took 15 to 20 seconds and the whole plan 5 minutes and 9 seconds.

The steps:

1. Checks. Each one that fails ends the script with its own exit code and a sentence: `vramfull.py check` passes (10), `sudo -n true` works, also without a terminal
   (11), the account's graphical session is the active one and not locked and a connected screen is on (12), no other run is going on (13), a kernel trace of one
   second of the idle desktop can be made and written (14), and `gemwatch.py` can read the compositor's buffers in that second (15).
2. Readings before: `vramfull.py check` (with `dmem.low` of `session.slice` and the card's memory in use), the PIDs of `kwin_wayland` and `Xwayland`, the value of
   `drm.debug`, the kernel's whole list of buffers (`amdgpu_gem_info`), and from it every program that has buffers, numbered and without its name.
3. "main": `trace.sh start`, `gemwatch.py` in the background, then `vramgentle.py run --out OUT/main` with its own plan: `tearing:A`, `tearing:B`, `tearing:A`,
   `tearing:B`, `vsync:A`, `vsync:B`. Then `gemwatch.py` is stopped and the trace is written.
   Before each run of `vramgentle.py`, and once more after the readings of step 6, the script looks at the journal since its own begin. A core dump, a refused command or any
   other line that `vramgentle.py` calls an alarm ends the experiment (21), also when it fell between two runs.
4. Every `OUT/main/*/result.json` is read. If one has an alarm, or cannot be read, nothing more is run but steps 6 and 7 (exit code 21). The same holds if
   `vramgentle.py` did not run to its end (22). The same reading follows each later run.
   "through" (unless `THROUGH_MIB=0`): two more turns, `tearing:A` and `tearing:B`, with `--after-sign-mib THROUGH_MIB`, again with a trace and `gemwatch.py`
   (`OUT/through`). In the turns of "main" the balloon holds at the first sign. Here it grows up to `THROUGH_MIB` MiB further first, but never beyond its last level. KWin's
   pictures are the last to leave the card, so little may be left to grow: the report says how many MiB it was. That refusals repeat while a game keeps asking for
   memory is shown only if this run's counts show it.
5. "debug": `vramgentle.py cap OUT/main` gives the level at which the `tearing:A` turns saw their first sign, plus 64 MiB. With it one more `tearing:A` turn runs,
   again with a trace and `gemwatch.py`. The balloon stops at that level at the latest. At the turn's first sign `vramgentle.py` starts `debugburst.sh` once, for
   `BURST` seconds. The lines begin about half a second after the sign, and a single refusal is over by then. **No refusal among these lines does not mean that nothing was
   refused**; the trace has every check of the turn. If `cap` prints nothing, no `tearing:A` turn saw a sign: the log and the summary say so, and this step is left out.
6. Readings after. For each numbered program of step 2 a line says whether the same process still runs (`pid-unchanged yes` or `no`), and one sentence says whether
   all of them do. Then the count of KWin's messages over the whole time, `analyze.py` for each trace, and `SUMMARY.txt`.
7. `publish/`.

Variables: `PLAN=gentle`, `GENTLE_ARGS` (empty; more arguments for `vramgentle.py run` in every run; the script's own come last), `THROUGH_MIB=96` (at most 192 with the driver's own `--hold 4`; the script asks the driver before anything starts. Until the run the script also checked the driver's upper limit, 256, by itself. That named a number that is not reachable with `--hold 4`, so the script now leaves the answer to the driver: **[UNTESTED]** on the PC. 0 leaves "through"
out), `BURST=3` (at most 5, the limit
of `debugburst.sh`), `TRACE_KIB=16384`, `BO_SIZE=33423360` (the bytes of one of KWin's pictures, for the analysis), `TRACE_BO_SIZE=0` (what `trace.sh` gets as its
`BO_SIZE`; 0 records every move of every buffer), `GEMWATCH_SECONDS=900`.
`vramgentle.py --reserve-mib` is 0 by default: the balloon may ask for all that `session.slice` holds, because KWin's idle picture is the last to leave the card. Wrong
`GENTLE_ARGS` are refused with exit code 2 before anything starts.

Nothing of the script runs beside anything else, except that the trace and `gemwatch.py` run beside each run of `vramgentle.py`. The script stops as soon as the PIDs
of `Xwayland` or `kwin_wayland` are no longer the ones it saw at the start (it looks twice a second and asks `vramgentle.py` to end; exit code 20), at an alarm (21),
and when a trace could not be written (14). A signal ends it in order (130).

**At every end** (the normal one, a stop, an error, a signal) the script ends `vramgentle.py` in that program's own way and waits for it, ends `gemwatch.py` (by its
stop file; after 5 seconds through `sudo`, first with SIGTERM and then with SIGKILL), writes the trace and removes the tracing instance, and runs
`systemctl --user stop tgosvramtest.slice` if that slice, in which the balloon runs, is still active. It says so in the log and in the summary when it had to.
`vramgentle.py` puts back `dmem.low` and ends the balloon and the window; `debugburst.sh` puts back `drm.debug`. Steps 6 and 7 run after every such end.

If the script itself is killed with `SIGKILL`, none of that runs: `vramgentle.py` goes on to the end of its plan and puts its things back, `gemwatch.py` ends by
itself after `GEMWATCH_SECONDS`, `debugburst.sh` still puts its value back, and the tracing instance stays until
`sudo bash evidence/fixes/vram-full/tearing/trace.sh stop DIR`. Stopping the systemd unit sends SIGTERM, which is the orderly end. The script leaves one empty file,
`tgos-ki82-run.lock`, in the user's runtime folder; it is gone at the logout.

What it leaves, all below `OUT`:

| Path | What |
|---|---|
| `SUMMARY.txt` | how it ended, whether the debug turn ran, whether the balloon's slice had to be stopped, the readings, the numbered programs with `pid-unchanged`, the reports of `vramgentle.py`, and the tables of `analyze.py` |
| `log.txt` | each step with its time (UTC), and what the root tools said |
| `main/`, `through/`, `debug/` | the folders of `vramgentle.py`: `setup.json`, and for each turn `NN-MODE-ARM/` with `result.json`, `samples.csv`, `shown.csv` (the pictures), `balloon.csv`, `programs.txt`, `journal-errors.txt` and, in `debug/`, `at-first-sign.log`. Each folder also gets `report.txt` |
| `main.log`, `through.log`, `debug.log` | what `vramgentle.py` printed |
| `gemwatch/idle.csv`, `main.csv`, `through.csv`, `debug.csv` | where KWin's buffers lay: time (CLOCK_MONOTONIC), handle, bytes, placement, pin count, flags. No name of any program |
| `analysis/NAME.json`, `NAME.txt` | what `analyze.py` found in each trace, for `main`, `through` and `debug` also per turn. Other programs are "task 1", "task 2" and so on. The numbers hold within one run of the script, and they are not the numbers of "program N" in the summary. "DP-5" is KWin's commit thread, which is named after the monitor's connector; "kwin_wa" is KWin's main thread (the kernel's tracer cuts names to 7 letters); "python3" is the test itself |
| `raw/before.txt`, `after.txt` | the readings, with the names of the programs that hold buffers |
| `raw/gem-info-before.txt`, `gem-info-after.txt` | the kernel's whole list of buffers, with every program's name |
| `raw/programs-before.txt`, `programs-after.txt` | the numbered programs with their names, PIDs and start times |
| `raw/task-names.txt` | the names behind "task N" |
| `raw/idle/`, `raw/main/`, `raw/through/`, `raw/debug/` | `trace.txt.xz` and `trace-setup.txt`; in `raw/debug/` also the kernel's debug lines (`atomic-debug.txt.xz`) and `atomic-debug-info.txt` |
| `raw/left-over/` | only if a tracing instance was still there at the end: its trace |
| `publish/` | a copy of everything outside `raw/`, with the setups of the traces and `atomic-debug-info.txt`. Home folders, the account's name and the PC's name are replaced ([`setup_info.scrub`](../../../../bench/tgosbench/setup_info.py)); a file that still has one of them is left out and named. At `480e0558` this held 25 files back because it took a part of the test's own fixed names for a name of the PC or the account, a false alarm; that no longer counts (changed after the run, **[UNTESTED]** on the PC). The analyses number the tasks of other programs. Read it before it is published. |

**`raw/` is not for publication before somebody has looked at it: it names programs that ran on the PC.**

### What the test could do better

Seen in the run on the PC. **These are proposals. None of them is built,** and a changed balloon or driver needs a review and an explicit go-ahead before it runs on the development PC.

**Why the later turns did not reach a refusal** (the numbers are PHYSICAL, the conclusion is an inference). The balloon stops at a cap: what is free plus what `session.slice` holds when the turn starts. It compares the cap with the memory that it ASKED for. But
the kernel throws blocks of the balloon away while it squeezes, and those still count as asked. In all seven later `A` turns it had asked for its cap (15891 or 15876 MiB) and held 128 or 192 MiB less at the end. The first turn of run 1
had a higher cap (16077 MiB), because `app.slice` held 169 MiB before it and about 355 MiB before the later turns (three shared buffers had changed their group, see [the record](pc-run-2026-12-22/README.md#3-what-the-files-show)). Before run 2 it held 372 MiB.
What `session.slice` holds does not change the cap, because the cap counts it as free. The refusal came at about 15974 MiB asked for, above the later caps.
The cap may not be the only reason: by the reading of the raw trace on the PC ([readings](pc-run-2026-12-22/raw-trace-readings.md)) the last push came from another program that brought a buffer of 64,880,640 bytes back onto the card, 6.8 ms before the refused commit.
The test does not control when that happens. By size and time that buffer had itself been pushed off the card 0.7 to 1.0 s earlier, while the balloon squeezed ([gemwatch](pc-run-2026-12-22/gentle/gemwatch/main.csv.xz), handle `0x5a`).
So "through" (to go on after the first sign) and the debug burst (which starts at the first sign) never had a first sign, and their questions are open: do refusals repeat under pressure that goes on, and which condition of the driver refuses?

- **Balloon:** compare the cap with what is held, with a limit for the number of replaced blocks and for the time.
- **Window:** show some pictures late, so that KWin uses its third buffer. It lies idle otherwise, and it was off the card in all of these turns.
- **Debug lines:** a burst that begins before the first sign, or a probe that works on this kernel. `amdgpu_dm_crtc_mem_type_changed` could not be traced.
- **Alarm for one program:** raise it only while the card is full, and compare with the program's highest value too. As it is it gave an alarm that was most likely false, and it would miss a loss after a growth.
- **`analyze.py`, the counterexample:** list each `prepare_fb` that brought a picture back from the PC's memory, with the check of the same call. As it is it does not look for the second refutation of section 1.
  For the four traces of E-446 a separate script did it ([raw-trace-readings.py](pc-run-2026-12-22/raw-trace-readings.py)); `analyze.py` still does not.
- **`analyze.py`, the count:** "refused checks, tests and commits together (-22)" also counts calls that never reached the driver's check, and "seconds to the next refused check" rests on it. On the PC it said 7, 3, 1 and 6 where the driver refused 3, 0, 0 and 0.
  The line `amdgpu_dm_atomic_check_finish` has the driver's own number.
- **Report:** leave a turn with an alarm out of the controls, and say for "NOT REACHED" that no tearing flip to a picture off the card was seen refused. KWin's pictures did leave the card in those turns.
- **Names:** the column "KWin's memory" is what KWin's group is charged for. A shared buffer can change the group, so it is not KWin's own memory. `drm.debug` has to be read as root; both summaries say "could not be read".

## 4. The balloon

The balloon (`bench/tgosbench/vramballoon.py`) is not a game. It is a program that asks the kernel for buffers on the card and then only holds them: it never
draws, never maps a buffer and never hands work of its own to the card. The kernel does: it wipes each block on the card with a job of the copy engine when the block is made and
when it is freed (`amdgpu_object.c`, `VRAM_CLEARED` and `WIPE_ON_RELEASE`). It stands in for "a protected program has filled the card" and for nothing more. That setting B keeps
the desktop's memory on the card under a real load was measured before with the Vulkan load, without tearing
([E-444](../README.md#5-the-run-on-the-development-pc-e-444-physical), PHYSICAL). The balloon marks its buffers as discardable
(`AMDGPU_GEM_CREATE_DISCARDABLE`). The kernel gives such a buffer the lowest priority (`amdgpu_object.c`), so among the buffers with the same protection it is looked at
before the ordinary ones, whose priority is 1. Buffers that are not protected against the one who asks are looked at in a first round, before any protected one, whatever their priority. A second kind of buffer has the lowest priority as well: Mesa's vertex-attribute
rings (11010048 bytes each on this PC). Those of idle programs can be thrown away; Mesa makes them again at the program's next drawing. `SUMMARY.txt` counts how many had
no place before and after. When a block of the balloon is pushed out it is not copied anywhere: `amdgpu_evict_flags()` in `amdgpu_ttm.c` gives it no place, and its memory is free once it is wiped. The
balloon submits no work, so it holds no locks across a submission. The kernel does hold the lock of a buffer that it pushes out for the balloon, for the time of that move. The balloon fills fast up to 256 MiB below what is free, then grows slowly,
and stops growing at the first sign. This was read in the source of Linux 7.3.6. On the PC (E-446) the balloon filled the card in 16 of 16 turns, stopped by itself in 8 of 8 turns with setting B, and
its memory was given back each time.

Why other programs should keep their memory. A new buffer of a cgroup that is below its `dmem.low` may push out unprotected buffers only, and when there are none it
simply goes to the PC's memory (`ttm_bo_alloc_at_place()` in `ttm_bo.c`). The balloon asks for "card or PC memory", looks after every block whether its own cgroup's
`dmem.current` grew, and if not, gives the block back and stops. So it cannot push out memory that is protected against it. What is protected depends on where the
balloon runs. On Bazzite the focused program's cgroup gets `dmem.low` of the whole card and the other programs in `app.slice` get 0; between two cgroups in
`app.slice` only their own `dmem.low` counts (`dmem_cgroup_state_evict_valuable()` in `kernel/cgroup/dmem.c`, `page_counter_calculate_protection()` in
`mm/page_counter.c`), so a balloon inside `app.slice` would push the other programs there off the card. It therefore runs in a slice of its own,
`tgosvramtest.slice`, beside `app.slice`. Seen from there `app.slice` has its `dmem.low` of the whole card and hands it down to the programs in it, and
`session.slice` with KWin has 0 in setting A: the relation that a focused game has to the desktop. All of the balloon's blocks have to be charged to its own scope,
so it creates nothing before its cgroup has a `dmem.current`. **What this does not prevent, in both settings:** on a full card a program in
`app.slice` that asks for more memory may push out another program of `app.slice`, because those two are not protected against each other. So the desktop has to be idle.
`vramgentle.py` watches `dmem.current` of `app.slice` and raises an alarm if it falls by more than 64 MiB, or if one program's part falls by more than 16 MiB while that
program still runs. The script reads the kernel's list of buffers before and after, so that the summary can say whether every program that had
buffers still runs as the same process. On the PC all 9 did, after both runs. That says nothing about how they drew meanwhile.

## 5. The heavy plan: kept, not to be run on a PC in use (UNIT with stand-ins; on the PC **[UNTESTED]**)

    PLAN=heavy HEAVY_I_KNOW=yes bash evidence/fixes/vram-full/tearing/run-on-pc.sh OUT

Without `HEAVY_I_KNOW=yes` the script refuses `PLAN=heavy` and says why. The heavy plan fills the card to its size plus 512 MiB with the Vulkan load of
[`vramfull.py`](../../../../bench/vramfull.py), which hands work to the card without a pause. This plan itself has not run. Its load ran on the development PC on
2026-12-22 in the first test of KI-82: in the turns without protection KWin lost its graphics context 10 times, and another program's graphics process ended 6
times and was started again by that program ([messages](../pc-run-2026-12-22/kernel-messages.txt), tables 1 and 2). `vramfull.py` says about itself that the
picture may freeze for some seconds and that Xwayland may end, with every X11 program.

Its steps after the checks and the readings: `vramfull.py run --tearing`, `R` turns of each setting, with a trace (`OUT/tearing`); `vramfull.py run` without
`--tearing`, `R2` turns of each setting (`OUT/vsync`); one more turn of setting A with `--tearing`, in which `debugburst.sh` runs once, half of `S` seconds after
the filling began (`OUT/debug`). Variables: `R=3 S=20 M=512` (turns of each setting, seconds of filling, MiB more than the card holds), `R2=2`, `BURST=1.5`,
`TRACE_KIB=16384`, `BO_SIZE=33423360`. With the defaults there are 11 turns of about 35 seconds. The stops, the exit codes 10 to 14, 20 and 130, the readings, the
summary and `publish/` are those of section 3; `gemwatch.py` does not run in this plan.

## 6. The window and the tests (the window under KWin: PHYSICAL, E-446; `vramfull.py run --tearing`: UNIT, on a card **[UNTESTED]**)

`wlframes.py --fullscreen` asks for a fullscreen window before its first commit (`xdg_toplevel.set_fullscreen`). Its pictures stay 320x240 pixels of ordinary memory, and
the compositor scales them to the size it gave (`wp_viewport.set_destination`), so the program still takes no memory of the card. `--tearing` sets the hint "async"
(`wp_tearing_control_v1`). If the compositor does not offer that, the program ends with exit code 3. The request numbers are in the file's first comment, as the
protocol files give them.

Each row of its CSV is now the time, then the flags that the compositor gave for the picture. The flag `0x1` is VSYNC. KWin 6.8.4 sets it for a picture shown at
a refresh and not for one shown with tearing (`src/wayland/presentationtime.cpp`). A line `# t=... fullscreen=. activated=. width=. height=.` follows each change of
the window's state. A file from before has the time only, and `vramfull.py` reads both.

`vramfull.py run --tearing` waits up to 5 seconds before it fills the card, until the window is fullscreen and active and one picture came without the VSYNC flag.
If that does not happen the turn is void: it is stopped with the reason ("no tearing: ..."), the card is not filled, and no further turn starts. Every turn's result
has four more numbers: `tearing_pictures` (pictures without the VSYNC flag while the card was filled), `window_activated`, `commit_invalid` and `commit_nomem` (KWin's
two messages, counted apart). The report has rows for them when a run recorded them, so the report of the run of 2026-12-22 does not change. A run without
`--tearing` starts the window as before. `vramgentle.py` uses the same window and the same check for tearing.

A compositor that never sets the VSYNC flag makes every picture look torn. Headless Weston does so (section 8). So `tearing_pictures` means something under KWin only.
On the PC KWin gave the flags 7 to pictures with vsync and 6 to pictures with tearing, and it tore for this window in 12 of 12 tearing turns.

## 7. The kernel tools

### trace.sh (PHYSICAL, E-446)

On the PC it recorded with `function_graph`, return values and arguments, without a lost event; 9 of the 10 functions could be traced, `amdgpu_dm_crtc_mem_type_changed` could not.
The fallbacks below, and a filter with `BO_SIZE`, ran with stand-ins only.

`trace.sh start [KiB per CPU]` makes the instance `instances/tgos-ki82` under `/sys/kernel/tracing` and records there:

- the tracepoints `amdgpu_dm/amdgpu_dm_plane_atomic_check` and `amdgpu_dm/amdgpu_dm_crtc_atomic_check`: the framebuffer of each check, and whether it was a tearing flip. They
  print the same state pointer as the check's result, which ties each refusal to its picture. If a kernel does not have them, the output says "IS MISSING";
- the tracepoints `amdgpu_dm/amdgpu_dm_atomic_check_finish` (the result of the driver's check) and `amdgpu/amdgpu_bo_move` (each move of a buffer between the card's
  memory and the PC's). With `BO_SIZE=0`, the gentle plan's setting, every move is recorded, of every size and of every program. With any other value only buffers
  of `BO_SIZE` bytes are recorded; the name of the size field is read from the event's `format` file, and if the kernel refuses the filter, every move is recorded
  and the output says so. `trace-setup.txt` has a line "moves of buffers: ..." that says which of the two was the case, from the instance's own filter;
- with the tracer `function_graph`, the calls of `drm_mode_atomic_ioctl`, `amdgpu_dm_atomic_check`, `drm_atomic_helper_prepare_planes`,
  `amdgpu_dm_plane_helper_prepare_fb`, `amdgpu_dm_crtc_mem_type_changed`, `amdgpu_bo_pin`, `ttm_bo_validate`, `ttm_bo_evict_alloc`, `ttm_bo_evict` and `amdgpu_vram_mgr_new`, with durations and, if the
  kernel has the option `funcgraph-retval`, return values. If the instance has the option `funcgraph-args`, it is switched on and the calls show their arguments
  (`amdgpu_bo_pin(bo=0x..., domain=0x4)`); the output and `trace-setup.txt` say whether it is. Each call's record is 48 bytes longer then, and `FUNC_ARGS=no`
  leaves them out. Each name is looked up in `available_filter_functions` first; a missing one is named and left out. If `function_graph` cannot be chosen in an
  instance, or cannot show the time, the CPU and the task there (the options `funcgraph-abstime`, `-cpu` and `-proc`), the tracer `function` records the same calls
  without ends, durations and results, and the output says "FALLBACK". If the kernel does not take the list of functions or the list of threads, nothing starts:
  without them every function of the kernel would be recorded.

The clock is `mono`. The default buffer is 16384 KiB for each CPU, and at most a quarter of the free memory for all CPUs together.

**One thing is not done as first planned.** The calls were to be limited to what `drm_mode_atomic_ioctl` calls, with `set_graph_function`. In Linux 7.3.6 that file
exists once for the whole kernel and not per instance (`kernel/trace/ftrace.c` makes it for the top folder only), and this tool must not write a global setting.
Instead the function tracer is limited with the instance's own `set_ftrace_pid` to the threads of `kwin_wayland` whose names have no colon. Those are KWin's own
threads, which call the atomic ioctl. Mesa's threads in KWin (`kwin_wayla:cs0` and the like) are left out; they would fill the buffer with `ttm_bo_validate`. The price:
calls of the listed functions that KWin's own threads make outside the atomic ioctl are recorded too (`analyze.py` counts them apart), and a thread that KWin starts
after `start` is not recorded. The tracepoints are not limited to KWin's threads: a move of a buffer is recorded whoever caused it.

`trace.sh stop OUTDIR` stops, writes `trace.txt.xz` (gzip without `xz`) and `trace-setup.txt` (kernel, tracer, options, filters, threads, and per CPU the entries,
overruns and dropped events), and removes the instance. `trace.sh status` says whether the instance exists. A `start` that fails halfway removes what it made. Nothing
outside the instance is written. Called through `sudo`, this tool, `debugburst.sh` and `gemwatch.py` give the files they wrote to the account that called them.

**The buffer may be too small for a whole run.** A commit leaves some fifteen records. With tearing KWin may commit many hundreds of times a second. When a CPU's
buffer is full the oldest records go. `trace-setup.txt` and `SUMMARY.txt` give the overruns, and `analyze.py` counts the "LOST EVENTS" marks. `TRACE_KIB` sets
another size. The gentle test's window shows 20 pictures a second by default, which leaves far fewer records than an unpaced one.

### gemwatch.py (PHYSICAL, E-446)

`gemwatch.py --pid PID --out FILE --stop-file PATH [--interval 0.25] [--seconds 300] [--min-bytes 1048576] [--debugfs /sys/kernel/debug]` reads
`/sys/kernel/debug/dri/<card>/amdgpu_gem_info` every interval and writes, for each buffer of that process of at least `--min-bytes`, one line
`t_monotonic,handle,bytes,placement,pin_count,flags`. The time is CLOCK_MONOTONIC, the clock of the trace. The handle is `SECTION:0xHANDLE`, because a process can
have several open files of the card and each numbers its buffers from 1. The placement is the kernel's word: `VRAM`, `VRAM VISIBLE`, `GTT` (the PC's memory), `CPU`,
`NONE`, or `UNKNOWN` when the buffer was in use at that moment. The flags are the kernel's words joined by `+`, after `exported` or `imported` for a buffer that is
shared. The smaller buffers are summed per placement in a line with the handle `smaller`, and each sample ends with a line with the handle `sample`. It ends when
the stop file exists, after `--seconds`, or at a signal, and its last line is `# end: ...`. The file has sizes and places of one program's buffers and no name.

It opens no other file of debugfs, and that one for reading only. The folder has files that act when they are read (`amdgpu_gpu_recover`, `amdgpu_evict_vram`,
`amdgpu_evict_gtt`, `amdgpu_test_ib`, `amdgpu_benchmark`, `ttm/tt_shrink`, `ttm/page_pool_shrink`); one function opens files of debugfs, and it refuses every
other name. `dri/` has the card's folder and links to it under the numbers of its device files, so each list is read once, by its real path. While the kernel
prints the list it holds the card's list of open files and, for each file, the lock of its table of buffers (`amdgpu_debugfs_gem_info_show()` in `amdgpu_gem.c`);
it only tries the buffers' own locks (`amdgpu_bo_print_info()` in `amdgpu_object.c`). The interval cannot be set below 0.05 seconds. On the PC one
reading took 1.3 to 2.6 ms, and none failed (each sample's last line has the time, `read_ms`).

`gemwatch.py dump` prints every card's list once; the script uses it for its readings. `gemwatch.py programs LIST NAMES [--compare NAMES_BEFORE]` needs no root: it
numbers the processes that a saved list names, writes their names, PIDs and start times into `NAMES`, and prints the numbers without them. With `--compare` it says
for each program of the earlier file whether a process with the same PID and the same start time still runs.

### debugburst.sh (UNIT with a stand-in file; on a kernel **[UNTESTED]**: in E-446 it was never started, because the debug turn had no first sign)

`debugburst.sh OUTDIR [seconds]` writes `0x10` (the atomic category) to `/sys/module/drm/parameters/debug` for 1.5 seconds, or for the time given, at most 5, and then
writes the old value back. The kernel then logs several lines for every atomic commit of every program. The lines are read by `dmesg --follow-new`, started 0.3 s before and stopped
0.3 s after, and kept in `atomic-debug.txt.xz`; `atomic-debug-info.txt` has the number of lines. The old value goes back at the end, at Ctrl+C, at a closed terminal
and at a kill. A second program in a session of its own writes it back 3 seconds after the time even when the first one was killed with `SIGKILL`, and the reader
ends by itself. In the gentle plan `vramgentle.py` starts it at the debug turn's first sign and does not wait for it; the script waits until its files are whole
before it reads them.

`dmesg` cannot say that lines were lost. If the kernel's own log buffer overflows in that time, lines are missing without a mark. journald reads the same lines, so the
journal of those seconds is a second copy to compare with.

### analyze.py (UNIT with made-up traces; read the four traces of E-446, PHYSICAL)

`python3 analyze.py trace.txt.xz [--json FILE] [--bo-size N] [--gemwatch FILE] [--turns DIR] [--task-names FILE] [--own-threads FILE]` prints a summary as JSON and as a table:

- `drm_mode_atomic_ioctl`: calls (KWin's silent tests and its real commits together) per thread and result, and for each whether the driver's check was reached and whether `drm_atomic_helper_prepare_planes` was;
- `amdgpu_dm_atomic_check`: calls per thread and result;
- `amdgpu_dm_plane_helper_prepare_fb`: calls, results, the duration's minimum, median, 99th hundredth and maximum, and how many `ttm_bo_evict` calls lay below one call;
- `amdgpu_bo_move` of picture-sized buffers: per pair of memory types (0 system, 1 GTT, 2 the card, as in `include/drm/ttm/ttm_placement.h`) and per thread, and the
  time from each move off the card to the next check that was refused with -22;
- `amdgpu_dm_atomic_check_finish`: events per result;
- lines it did not understand, lost events, and calls whose begin or end is missing.

It keeps the open calls per task, because the lines of several CPUs and tasks are mixed and a task can change its CPU inside a call. Without `funcgraph-retval` a call
has no result: the check's result then comes from the event inside the call, and a commit that reached `drm_atomic_helper_prepare_planes` had passed the check. With the
tracer `function` it can only count calls. A call that shows its arguments (`funcgraph-args`) is read like one without; a return value is looked for behind the
brackets only.

With `--turns DIR`, the folder of a run of `vramgentle.py`, the trace is also cut into the turns, by the begin and end that each `result.json` gives on
CLOCK_MONOTONIC. For each turn: how many checks ended with -22 and with -12, the refused ones by thread, the tests and commits by result, how many picture-sized buffers were moved off the card and back
and by which task, how many buffers of other sizes were moved off it, and the time from the first move of a picture-sized buffer off the card to the first refused
check. With `--gemwatch FILE` each check that ended with -22 is set beside the sample before it and the sample after it: which picture-sized buffers were pinned,
which had been pinned earlier in the turn, and where each lay. Per turn it says "N of M refused checks had at least one picture-sized buffer off the card in the
sample before; K had none", and the same for the checks that passed. Two narrower counts follow: checks with a buffer off the card that was pinned earlier in the
turn, and checks with one that was on the card at the turn's first sample. They are there because the first count can be true for every check: if picture-sized
buffers lie off the card before the turn begins, the table says so in a note.

**Tests and commits.** A check that ended with -22 is not always a refused picture. For each "Invalid argument" line of KWin two or more are expected: the real commit, on the
commit thread, and KWin's silent tests after it, on the main thread. On the PC it was one commit and two tests for one line. (The tool's own text says "about two".) So the number of -22 is not the number of refused pictures.

**Where the refused picture lay.** For each refused check of a tearing flip the table says whether its picture lay off the card, ON the card, or is not known. The trace names
the framebuffer of the check. Which buffer that is follows from a commit of the same framebuffer in the same turn whose pin brought the buffer back to the card, or that pinned
the same address as such a pin (this needs `funcgraph-args`). The place then follows from the times of the buffer's moves, not from samples. A count of ON THE CARD above 0 would
refute the explanation, if the lines behind it hold when somebody looks at them.

**What this cannot tell.** A buffer that no pin ever brought back has no name in the trace, so its refusals are "not known". That includes a picture that never left the card. Where
the same framebuffer was pinned later without any move, the table says so, because such a picture may have lain on the card. "0 on the card" is therefore evidence only together
with a small "not known". `gemwatch.py` looks four times a second: a picture can leave the card, be refused and come back between two samples. "Had none" in its lines is no
counterexample, and "at least one" does not say that it was the refused one.

With `--task-names FILE` every task that is not KWin's, Xwayland's, the kernel's or Python's is written as "task N", with the same number in every trace that is read with the
same file. The names are in that file only.

The forms of the lines were taken from `kernel/trace/trace_functions_graph.c` and `trace_output.c` of Linux 7.3.6, and the test
traces are made by a generator that copies those functions. In the real traces of E-446 no line was left that it did not understand. That number is still the first thing to look at in a summary.

## 8. What was tried, and what was not

**UNIT** (2026-12-22, in a container, Python 3.13, bash 5.2):

- [`bench/tests/test_wlframes_tearing.py`](../../../../bench/tests/test_wlframes_tearing.py), 8 tests: the window's program against a stand-in compositor that reads every
  request by a table made from the protocol files (Wayland 1.22, wayland-protocols 1.45) and shows pictures by KWin's rule. One test compares the table and the
  numbers with the files where they are installed.
- [`bench/tests/test_vramfull.py`](../../../../bench/tests/test_vramfull.py), 10 tests more than before (62, and 63 with the one for the wait of 2026-12-23): a tearing turn, the three kinds of void turn, a compositor
  without tearing, `--only`, files with and without flags, the report's new rows, and that the report of the run of 2026-12-22 is the stored one, byte for byte.
- [`bench/tests/test_ki82_trace_analyze.py`](../../../../bench/tests/test_ki82_trace_analyze.py), 64 tests: `analyze.py` against made-up traces in the three forms;
  `trace.sh` against a stand-in folder for tracefs (a test compares every file outside the instance before and after); `debugburst.sh` against a stand-in file and a
  stand-in `dmesg`, with the three signals and `SIGKILL`; `run-on-pc.sh` with `PLAN=heavy HEAVY_I_KNOW=yes` against stand-ins for `sudo`, `loginctl`, `pgrep`,
  `journalctl` and `vramfull.py`.
- [`bench/tests/test_ki82_gentle_run.py`](../../../../bench/tests/test_ki82_gentle_run.py), 61 tests: `gemwatch.py` against a stand-in debugfs with the
  card's folder, the links to it and the files that must not be opened (one test looks at every `open()` of the program); `trace.sh` with `BO_SIZE=0` and with
  `funcgraph-args`; `analyze.py` with traces that show arguments, with turns and with samples; `run-on-pc.sh` with the default plan against the stand-ins above,
  a `systemctl`, and a program that stands in for `vramgentle.py`: the whole plan in its order, an alarm, a result that cannot be read, a run that did not come to
  its end, no sign in `main`, the three signals, KWin gone, a slice left behind, a `gemwatch.py` that does not end at its stop file, a program that is gone
  afterwards, and the refusal of `PLAN=heavy`. After an independent review: each refused check tied to its framebuffer, its buffer and its place; the names of other
  programs in no published file; harm in the journal between two runs and after the last; options that the driver would refuse; Ctrl+Z. After the run on the PC: a name inside the test's own fixed names, and the driver's limit for `THROUGH_MIB`.
- [`test_vramgentle.py`](../../../../bench/tests/test_vramgentle.py) (142 tests, two of them for a `systemd-run` that waits, twelve in which the driver stands still or is slow, and one for pictures that stop before the balloon), [`test_vramgentle_with_balloon.py`](../../../../bench/tests/test_vramgentle_with_balloon.py) (6, in one of them the balloon stands still),
  [`test_vramballoon.py`](../../../../bench/tests/test_vramballoon.py) (69) and [`test_wlframes_pace.py`](../../../../bench/tests/test_wlframes_pace.py) (8): the driver and the
  balloon against a made-up PC.
- **Each new test fails when what it tests is broken.** For the first plan's tools, faults were planted one at a time, each a change of one place in one of the six
  tools, and the tests named above were run. In the first round 90 of 92 were noticed. One was not: KWin's "Invalid argument" text was shortened by a word, and the
  test's line still matched. One could not be planted as written: the exit code 3 is looked at in two places, and only one was tested. Two tests were made stricter,
  and faults were added for those and for what the tools got afterwards. In the last round over all of them 99 of 100 were noticed. The one left could not be
  planted: its line in `run-on-pc.sh`, which replaces the names in `publish/`, had been rewritten since. It was written anew, with three more for the same step,
  and those four were noticed. That makes 103 faults, each noticed by the tests as they were then. The faults were planted by a script that is not in the
  repository. By tool: `wlframes.py` 18, `vramfull.py` 20, `trace.sh` 20, `debugburst.sh` 10, `run-on-pc.sh` 20, `analyze.py` 15. **Those 103 were not planted
  again after the gentle plan was added.**
- For the gentle plan 29 more faults were planted in the same way, and each was noticed by `test_ki82_gentle_run.py`. By tool: `run-on-pc.sh` 14 (the heavy
  plan not refused, an alarm that stops nothing, a result that cannot be read taken for no alarm, the debug turn after a run that did not come to its end, no stop
  file for `gemwatch.py`, `gemwatch.py` not stopped after a run, no end through `sudo`, its own process not killed, the slice not stopped, no check of the
  compositor's buffers before the first run, `BURST` above the limit, the script's own options not last, a signal not handed on to `vramgentle.py`,
  `vramgentle.py` not asked to end when KWin is gone), `gemwatch.py` 9 (the list opened for writing, read once for each link, any file opened, every file of
  the card's folder taken for a list, no lower limit of the interval, no end at SIGTERM, no time limit, names beside the numbers, a reused PID taken for the same
  process), `trace.sh` 2 (a filter in spite of `BO_SIZE=0`, `funcgraph-args` not switched on), `analyze.py` 4 (an argument named `ret` read as a result, the
  sample after a check taken for the one before, buffers that were off the card before the turn not told apart, a turn's window not applied).
- After the review 32 more faults were planted in copies of the repository, one for each new behaviour, and each was noticed. Those before them were not planted again.
- The 58 faults of the first test's own script ([`mutate.py`](../mutate.py)) were planted and noticed with the changed `vramfull.py` and `wlframes.py` before the
  gentle plan was added: 58 of 58.
- `shellcheck` 0.9.0 finds nothing in the three scripts.

A fault that these tests found in the tool while it was written: `run-on-pc.sh` started `vramfull.py` through a shell function, so its signal ended the shell and
`vramfull.py` ran on. And one in `analyze.py`: "ret=0x..." was read as 0. And one that reading the kernel's source found in the readings of `run-on-pc.sh`: it read
`dri/*/amdgpu_gem_info`, which is the same list three times, once in the card's folder and once under each of the two links to it.

**In a container, against headless Weston 13.0.0** (800x600, software renderer): `wlframes.py --fullscreen` ran for 2 seconds and showed 74 pictures; Weston gave the
window the state fullscreen and the size 800x600, and its own list of what is on the screen (`weston-debug scene-graph`) had the window with a 320x240 buffer at
800x600 in its fullscreen layer.
Without the option the window was 320x240 in the normal layer. Weston never activated the window (the headless backend has no keyboard), offered tearing control, and
gave every picture the flags 0. So the refusal with exit code 3 and the telling apart of torn pictures were seen with the stand-in only.

**On the PC (E-446, PHYSICAL):** the list of what needed the PC is answered as follows.

- The balloon fills the card, pushes KWin's pictures out in setting A and not in setting B, and stops in time. Whose the buffers of other sizes were that left the card in setting A is not known.
- `run-on-pc.sh` with the real `vramgentle.py`: the whole plan once, and once ended by an alarm in the right order (exit code 21).
- `trace.sh` and `gemwatch.py` work as root on the PC's kernel. Whether reading the list four times a second can be felt was not asked.
- KWin gives the window the focus and tears for it. Whether HDR was on was not noted.
- A full card gave "Invalid argument" once.

**Still not tried on the PC:** `debugburst.sh` on the real `drm.debug`, and whether `dmesg` keeps up; the end by a signal or a kill; the commands that put things back by hand; `vramfull.py run --tearing` and the heavy plan; every change after `480e0558`.

## 9. What the tools take for granted about the PC

These were assumptions until the first run. On the development PC they held in E-446, except for one function that cannot be traced and for what was not noted (HDR) or not used (the debug lines). On another PC they are assumptions again.
Where one is wrong the tool says so, or its output shows it, as noted.

- **KWin tears for the test's window.** That needs: the monitor and the driver allow tearing, KWin's setting for tearing in fullscreen windows is on (its default), the
  new fullscreen window gets the focus, and HDR does not prevent it. If not: the turn is void and says which condition failed.
- **KWin's flags.** A torn picture has no VSYNC flag and every other one has it (read in KWin 6.8.4). If KWin gave no picture the flag, a turn would not be void when
  it should be; the count of pictures without the flag in a `vsync` turn would then not be 0, which shows it.
- **KWin's messages are in English**, as they were in both failures: the counts look for the C library's English words.
- **KWin's threads.** The process is named `kwin_wayland`; its own threads have no colon in their names and Mesa's have one; the thread that commits exists when
  `trace.sh start` runs. If no thread is found, nothing starts. If the commit thread is missing from the trace, the summary shows commits of the main thread only.
- **One `kwin_wayland`.** `gemwatch.py` watches the first PID of that name under the account.
- **The picture's size.** One of KWin's pictures is 33423360 bytes, which is 3840 x 2176 x 4. With another mode the analysis finds no picture-sized buffer: the
  per-turn tables then have 0 moves and no placements, and the first sample's line says "none". `BO_SIZE` sets the size.
- **Picture-sized buffers that lie off the card before the test.** If KWin has such buffers, "at least one off the card" is true for every check, and only the two
  narrower counts of `analyze.py` say something (section 7).
- **The kernel.** tracefs is at `/sys/kernel/tracing` and root may make an instance; the tracepoints and functions of section 7 exist (missing ones are named);
  `set_ftrace_pid` and the `funcgraph-*` options are per instance, as in the source of 7.3.6; `/sys/module/drm/parameters/debug` gives back the value that was
  written to it and can be read by the user.
- **The trace's form** is that of Linux 7.3.6's source. If not: lines not understood.
- **Programs:** `sudo -n` works for any command (`bash`, `env`, `python3`, `kill`) without a password and without a terminal, for the whole time. The script tries
  it once with `setsid`; if `sudo` only remembers a password for the terminal, it refuses with exit code 11. `dmesg` with `--follow-new`, `timeout`, `setsid` with
  `-w`, `xz`, `flock`, `pgrep`, `loginctl`, `journalctl`, `systemctl --user` and GNU `date` exist. `debugburst.sh` was tried by hand with the real `dmesg` of
  util-linux 2.39.3 and a stand-in file: it kept the lines that were written to the kernel's log in its time.
- **The session.** `loginctl` lists a session of the account with `Type=wayland` or `x11`, `Class=user`, `Active=yes`, and `LockedHint=no` while the screen is
  unlocked (Plasma sets that hint). A connected screen that is on has `dpms` `On` in `/sys/class/drm/card*-*/`.
- **debugfs.** Root can read `/sys/kernel/debug/dri/<card>/amdgpu_gem_info` under `lockdown=integrity`, and its lines are those of Linux 7.3.6:
  `pid N command NAME:` and, after two tabs, `0xHANDLE: BYTES byte PLACEMENT ...`. If the compositor's buffers cannot be read in the idle second, the gentle plan
  does not start (15).
- **The balloon's slice** is named `tgosvramtest.slice`, and `systemctl --user is-active` says "active" for it while it exists.
