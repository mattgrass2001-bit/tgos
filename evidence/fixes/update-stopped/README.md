# An update may be stopped at any moment (E-620, D-320; KI-285)

2026-12-23, for 0.9. Everything here is VIRTUAL, UNIT or read in source. No real PC was used.

A program that is killed while the kernel switches fs-verity on for a file can make the whole btrfs read-only ([the kernel's flaw](../../M4/0.1.10/lost-update/README.md), KI-284). In 0.1.9 and 0.1.10 the programs that load an update
do that for each of its files, because TGOS's setting `ex-integrity.fsverity = maybe` tells ostree so. They die at once at a restart, at `systemctl stop` and at Ctrl+C.

## What was done

Only `tgos-verity-migrate` switches fs-verity on now, after the update is loaded. It ends only between two files, and a shutdown waits for that. ostree's setting is `no`, and `tgos-ostree-setting.service` writes it at every start, before anything can load an update. Why it is done
this way, and what was rejected: [D-320](../../../docs/decisions.md#d-320).

## Whole PCs: updates stopped at the worst moment

VMs on GitHub's machines, with that day's developer build ("before", without the change) and with this change over it ("after"). The case is `an-update-is-stopped-while-it-is-loaded` ([lab/edge-cases.py](../../../lab/edge-cases.py), [lab/stop-an-update.py](../../../lab/stop-an-update.py)). The update brings a file of 1 GB. The kernel's own
events say when a program asks for fs-verity on it, and the update is stopped in that moment. Where no program asks, it is stopped when all of the file has just been written. Loaded by `uupd.service` and by `bootc upgrade` in turn; the first is ended with `systemctl stop`, the second as Ctrl+C does it. Three
other programs make and remove small files all the time.

| | Room for metadata | Stopped while the update was loading | The kernel was just switching fs-verity on for the update's file | The file system went read-only | What was saved right before a restart |
|---|---|---|---|---|---|
| Before ([output](before-little-room.txt), [run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51375108175)) | 61 MB | 1 stop, 10 restarts | 11 of 11 | **11 of 11** | **gone** in 10 of 10 |
| Before ([output](before-with-room.txt), [run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51362309521)) | 1.3 GB | 40 stops, 10 restarts | 50 of 50 | 0 | there in 10 of 10 |
| After ([output](after-little-room.txt), [run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51389700277)) | F5ROOM | F5STOPS | F5SWITCH | F5RO | F5KEPT |
| After ([output](after-with-room.txt), [run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51362309521)) | 0.9 GB | 40 stops, 10 restarts | 0 of 50 | 0 | there in 10 of 10 |

**Before the change each stop at the worst moment made the disk read-only, once the metadata had little room.** Nothing that is written after that reaches the disk. After the first stop, without a restart, that was so until the PC was restarted; the test ends its stops there, which is why there is only one. A restart then
took 62 s instead of 2 to 6 in 9 of 10 cases. The version from before started each time, and the update arrived whole in the end. "Little room" was made on purpose: the disk was full once, so that its metadata gets no more room, and then small files took most of what was left. How often a player's disk is like that was not
measured.

**After it no updater asks for fs-verity, so there is nothing to undo.** The events of all files say the same: before, `bootc` asked for 2 files of an ordinary small update, and after, only `tgos-verity-migrate` asked for any. That program was stopped at the same file of 1 GB: it finished it within 1.2 s, ended, and did the rest
at the next start.

The runs "after" are of the change as it is, but for these: in the one with 0.9 GB the setting was still written by a line in `uupd.service` instead of the unit. Its stop of TGOS's program came at another big file, one that had fs-verity already, so that check says nothing there, nor in the two runs before (`FAILED` in the outputs). Two more runs with little room had a fault in
the test: it took an update that still waited for the new unit for one that had ended. Their 40 stops of `bootc upgrade` and 18 restarts that did count were without harm too ([one](https://github.com/mattgrass2001-bit/tgos/actions/runs/51374378807), [two](https://github.com/mattgrass2001-bit/tgos/actions/runs/51379528348)).

**The cost:** an update has fs-verity a few seconds after it is loaded, not at once. From the loaded update to its mark it took 5 to 9 s before and 4 to 7 s after, with updates of a few new files. 23,051 new files took 32 s ([output](after-with-room.txt), first lines). A restart in between gives one start that is not pinned.

The case that stops the walk itself, loads an update during it and looks at the start after that passed as well: 16 of 16 checks ([output](after-the-walk.txt)).

## Two things that a test of this needs

The first form of this case passed on the version with the fault, because it stopped every update seconds too early. We keep the reasons, because both look right:

- ostree gives a file its full length before it writes the first byte. The length says nothing about how much is written; the position in `/proc/PID/fdinfo/N` does.
- `/proc/PID/syscall` says only "running" while a thread is on the processor, and so it is while the kernel works through a file that is in memory. The kernel's events `fsverity_enable` and `fsverity_tree_done` say it.

A second review found two more. An update whose file was stored a moment before the stop only reads it the next time, and such rounds counted as good ones: the case now removes what a stopped update left, and counts a file only while it is being written. And a stop does harm only while the metadata has no room.

## Seen beside it

| What | Level | How |
|---|---|---|
| After a run of the program every file and every image that a protected start needs has fs-verity, for 200 random orders of loading, removing and restarting; a file that is still open for writing gets another walk; the setting is written at each start and before each updater; the start does not wait longer than 25 s for it | UNIT | `tests/test_verity_migrate.py`, `tests/test_stop_an_update_lab.py` |
| systemd's own check (`systemd-analyze verify`, v262 of the base) over all units of the image with these links finds no circle of units that wait for each other. It does find one that was built in on purpose | a container with the base's files | by hand |
| `ExecStop=` of a oneshot that is still starting is not run, so `uupd.service` cannot end its updater gently by that | read in systemd 262, `service_stop()` in `src/core/service.c` | |

## Not shown

A real PC; a restart from 0.1.9 or 0.1.10 while it loads this version, which still runs the old way; a SIGKILL of `tgos-verity-migrate` itself, which can still do the harm (systemd sends it only after five minutes); a loss of power, which is another case ([the edge cases](../../../docs/release-criteria-1.0.md)).

## Reviews

Two, each by several independent readers who also ran the code. The first found that an update which a person starts by hand in the first two minutes of a start still used the old setting, and that a start without the `ostree=` link would have skipped the update's version. The second found the
points above about the test, and that a start on a full disk left the old setting until the next one. All are fixed and have a test. One finding stays as a limit: `ostree fsck --delete` with a new `ostree pull` ([D-320](../../../docs/decisions.md#d-320), "What is left").
