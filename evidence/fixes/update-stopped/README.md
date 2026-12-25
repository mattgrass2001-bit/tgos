# An update may be stopped at any moment (E-620, D-320; KI-285)

2026-12-23, for 0.9. Everything here is VIRTUAL, UNIT or read in source. No real PC was used.

Two words first. **fs-verity** is a seal that the kernel puts on a single file: from then on the file cannot be changed, and every read is checked. TGOS wants it on every file of the system. **Metadata** is the part of a btrfs disk that holds
the names, places and seals of the files. It has room of its own, and that can run out while there is still space for files.

The system's program `tgos-verity-migrate` goes through all files and seals those that need it; we call that a **walk**. When it has seen every file of a version sealed, it leaves a **mark** at that version. A start in Protected Gaming Mode whose version has the mark is **pinned**: the kernel
accepts only sealed files. Without the mark the PC starts as well, but the report about the start says that it is not pinned (K-11).

A program that is killed while the kernel seals a file can make the whole btrfs read-only, when the metadata has little room ([the kernel's flaw](../../M4/0.1.10/lost-update/README.md), KI-284). In 0.1.9 and 0.1.10 the programs that load an update have each of its files sealed, because TGOS's
setting `ex-integrity.fsverity = maybe` tells ostree so. They die at once at a restart, at `systemctl stop` and at Ctrl+C.

## What was done

Only `tgos-verity-migrate` seals files now, after the update is loaded. It ends only between two files, and a shutdown waits for that. ostree's setting is `no`, and `tgos-ostree-setting.service` writes it at every start and again before each program that loads updates. Why it is done this way, what was
rejected and what is left: [D-320](../../../docs/decisions.md#d-320).

## Whole PCs: updates stopped at the worst moment

VMs on GitHub's machines, with Bazzite 45.20261221 and its kernel 7.3.9-ogc1.1: that day's developer build of TGOS ("before"), and the same with this change over it ("after"). The case is `an-update-is-stopped-while-it-is-loaded` ([lab/edge-cases.py](../../../lab/edge-cases.py),
[lab/stop-an-update.py](../../../lab/stop-an-update.py)). The update brings a file of 1 GB. The kernel's own events say when a program asks for the seal, and the update is stopped in that moment. Where no program asks, it is stopped when all of the file has just been written. Three other programs make
and remove small files all the time.

There are three ways to load an update, and each was stopped in its own way: `uupd.service` (the daily update) and `rpm-ostreed.service` with `systemctl stop`, `bootc upgrade` as Ctrl+C does it. In the runs with three ways a restart was tried during each of them.

| | Room for metadata | Stopped while the update was loading | The kernel was just sealing the update's file | The file system went read-only |
|---|---|---|---|---|
| Before ([output](before-little-room-three-ways.txt), [run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51399848404)) | 61 MB | each of the three ways once, 10 restarts | 13 of 13 | **12 of 13** |
| Before ([output](before-little-room.txt), [run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51375108175)) | 61 MB | `uupd` once, 10 restarts during `uupd` | 11 of 11 | **11 of 11** |
| Before ([output](before-with-room.txt), [run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51362309521)) | 1.3 GB | `uupd` and `bootc` 20 times each, 10 restarts during `uupd` | 50 of 50 | 0 |
| After ([output](after-little-room-three-ways.txt), [run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51399848404)) | 62 MB | each of the three ways 14 times, 10 restarts | 0 of 52 | 0 |
| After ([output](after-little-room.txt), [run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51389700277)) | 63 MB | `uupd` and `bootc` 20 times each, 10 restarts during `uupd` | 0 of 50 | 0 |
| After ([output](after-with-room.txt), [run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51362309521)) | 0.8 GB | `uupd` and `bootc` 20 times each, 10 restarts during `uupd` | 0 of 50 | 0 |
| After, on `dev` of that evening ([output](after-on-dev.txt), [run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51407606492)) | 60 MB | each of the three ways 6 times, 4 restarts | 0 of 22 | 0 |

**Before the change, 23 of 24 stops at the worst moment made the disk read-only, once the metadata had little room.** Nothing that is written after that reaches the disk. A file that the test saved right before the restart was gone after 16 of the 20 restarts. After a stop without a restart the disk stays
read-only until the PC is restarted; the test ends its stops there, which is why there is only one of each way. The version from before started each time, and the update arrived whole in the end.

**After it no program that loads updates asks for the seal, so there is nothing to undo.** The saved file was there after all 34 restarts. The kernel's count over all files says the same: before, `bootc` asked for 2 files of an ordinary small update (`tokio-rt-worker` is the name of its threads), and after, only
`tgos-verity-migrate` asked for any. That program was stopped at the same file of 1 GB: it finished the file within 0.7 to 1.0 s, ended, and did the rest at the next start. At that point the small files were gone already, so this was with room. With little room the program itself was stopped only in the small VM
of [E-508](../../M4/0.1.10/lost-update/README.md).

**Little room was made on purpose.** The disk was full once, so that its metadata gets no more space, and then 200,000 to 520,000 small files took most of what was left. Full once is not enough: the disk with 1.3 GB had been full once too. How often a player's disk is like that was not measured. Room is the metadata's size, minus
what is used, minus what btrfs keeps for emergencies (`Global reserve`), as `btrfs filesystem usage` says it, with 1024 MB to a GB. The outputs with 1.3 and 0.8 GB do not print the reserve; it was 47 MB in all others.

**How long a restart takes.** Counted from the end of the connection to the kernel's last line. Before, with a disk that went read-only, 62 s in 15 of 19 cases, and 2 s in the others; what waited was not recorded. With a disk that stayed writable, 2 to 6 s, before (11 of 11) and after (32 of 34). The two others took 18 and 19 s, both while `rpm-ostree` loaded the update; two more restarts during `rpm-ostree` took 4 and 5 s.

**The slow ones wait for `rpm-ostree`, and did so before the change too** (E-621, KI-360). We measured it again on both versions, with room on the disk and without the check of the saved file ([output](slow-restarts.txt)):

| Restart while the update loads | Before the change | After it |
|---|---|---|
| `rpm-ostree`, in the middle of the seal | 0 of 7 slow, 5 to 7 s | does not occur |
| `rpm-ostree`, up to a second after the file is written (before the change: a second after it is sealed) | **5 of 10 slow**, 21 to 24 s; the others 3 to 4 s | **4 of 17 slow**, 20 to 23 s; the others 4 to 6 s |
| `uupd` and `bootc` | 0 of 4 slow, 3 to 7 s | 0 of 4 slow, 4 to 6 s |

In the six slow ones whose journal was kept, `rpm-ostreed.service` did not end when systemd asked it to. systemd waited for 15 s, the base's limit, and killed it. After that `tgos-count-next-starts.service` took 4 to 6 s to stop, against 1 s or less in the other restarts; why was not looked for. The two points of the last `rpm-ostree` row are close to each other and not the same, so the two shares are no measure of a difference. Which version started was not checked in these 42 restarts; in E-620 it was the one from before each time. In the first measurement, with three of the slow ones, the journal was cut too short to show it.

`systemctl stop uupd` took 0.2 to 0.3 s before and 0.2 to 1.7 s after, in the run with the older form of the change up to 3.4 s. The cause was not looked for.

**The cost:** an update is sealed a few seconds after it is loaded, not at once. From the loaded update to the mark that says so it took 5 to 9 s before and 7 to 9 s after, with updates of a few new files. 23,051 new files took 32 s ([output](after-with-room.txt), first lines). A restart in between gives one start
that is not pinned; it counts for no verdict.

The case that stops the walk itself, restarts, loads an update before the walk has gone on, and looks at the start after that passed as well: 16 of 16 checks ([output](after-the-walk.txt)).

### How to read the outputs

- `FAILED` is what we expect in the three outputs "before". Each check says what should be so, and there it is not.
- Each round names the way, the seconds and then the moment that was hit; a restart has the moment in quotes. `switch`: the kernel was in the middle of the seal. `written`: the file had just been written, and nobody had asked. In the older outputs the moment of a restart is in parentheses, behind the words
  "when the big file had just been written": there `(switch)` counts and not the words.
- The saved file holds the number of its restart. `gone`, `No such file or directory` or the number of an earlier restart ("restart 3 ... kept-2") mean that it was lost.
- "TGOS's own program was stopped in the middle of the big file" says nothing in the outputs "before" and in the one with 0.8 GB. The file had its seal already there, or the program was stopped at another one.
- The first line has the commit of the test, and of the change in the runs "after". The builds of "before" are `dev-gf77c66e`, `dev-g0484e80` and `dev-g825197a`, in the order of the table; the runs "after" lie over `dev-gf77c66e`, `dev-g8ccbf8d`, `dev-g825197a` and `dev-gf77c66e`.

### What differs between the runs

The last run of the table has the change as it is merged. The one with 62 MB has the same program and units, without what `dev` had gotten since that morning. In the one with 63 MB the new unit had another limit (`TimeoutStopSec=5` instead of 2), and the test did not know `rpm-ostree`. In the one with 0.8 GB the setting was still written by lines in `uupd.service` and `uupd-manual.service` instead of the unit, and the program found the version of an image in another way.

Two more runs with little room had a fault in the test. `uupd.service` counts as "inactive" while it waits for the new unit, and the test took that for an update that had ended, so it stopped nothing. Their 40 stops of `bootc upgrade` and 18 restarts did count, and none did harm ([one](https://github.com/mattgrass2001-bit/tgos/actions/runs/51374378807),
[two](https://github.com/mattgrass2001-bit/tgos/actions/runs/51379528348)).

## What a test of this needs

The first form of this case saw no harm on the version with the fault, in 16 stops and 4 restarts ([output](before-first-form.txt), [run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51348193013), `dev-g90ba0e7`), because each came seconds too early. We keep the reasons, because both look right:

- ostree gives a file its full length before it writes the first byte. The length says nothing about how much is written; the position in `/proc/PID/fdinfo/N` does.
- `/proc/PID/syscall` says only "running" while a thread is on the processor, and so it is while the kernel works through a file that is in memory. The kernel's events `fsverity_enable` and `fsverity_tree_done` say it.

A second review found two more. An update whose file was stored a moment before the stop only reads it the next time, and such rounds counted as good ones: the case now removes what a stopped update left, and counts a file only while it is being written. And a stop does harm only while the metadata has no room.

## Seen beside it

| What | Level | How |
|---|---|---|
| After a run of the program every file and every image that a protected start needs is sealed, for 200 random orders of loading, removing and restarting; a file that is still open for writing gets another walk; the setting is written at each start and before each program that loads updates | UNIT | `tests/test_verity_migrate.py`, `tests/test_stop_an_update_lab.py` |
| A new unit that hangs holds these programs up for 22 s, or 32 s when it waits for the disk, and not longer | worked out from its limits, not measured | `TimeoutStartSec=20`, `TimeoutStopSec=2` |
| systemd's own check (`systemd-analyze verify`, version 262) over the base's units with TGOS's two and the links finds no circle of units that wait for each other. It does find one that was built in on purpose | UNIT, a container with the base's files | [output](units.txt) |
| `ExecStop=` of a oneshot that is still starting is not run, so `uupd.service` cannot end its updater gently by that | read in systemd 262, `service_stop()` in `src/core/service.c` | |

## Not shown

- A real PC.
- A restart from 0.1.9 or 0.1.10 while it loads this version. That still runs the old way.
- A SIGKILL of `tgos-verity-migrate` itself, which can still do the harm. systemd sends it only after five minutes.
- An update that a person starts while the setting could not be written, for example on a full disk. It is tried again before each program that loads updates, but not before `bootc upgrade` in a terminal.
- The way back to 0.1.9 or 0.1.10, which write their own setting again.
- Why `rpm-ostreed` does not end at that point. Its source was not read for it.
- A loss of power, which is another case ([1.1, 1.7 and 2.2](../../../docs/release-criteria-0.9.md)).

## Reviews

Three, each by several independent readers who also ran the code.

1. An update that a person starts by hand in the first two minutes of a start still used the old setting, and a start without the `ostree=` link would have skipped the update's version. Both are fixed and have a test.
2. The points above about the test. And a start on a full disk left the old setting until the next start: the setting is now tried again before each program that loads updates.
3. Nothing serious in the change; `rpm-ostree` was missing in the test, and the records said more than the outputs in some places. Both are corrected.

One finding stays as a limit: `ostree fsck --delete` with a new `ostree pull` ([D-320](../../../docs/decisions.md#d-320), "What is left").
