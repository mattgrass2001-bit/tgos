# Independent review of E-273 (KI-151, D-135)

A reviewer who did not write the change (a Sonnet agent, 2026-12-16) read the branch at `ee7384f1` against the saved sources of greenboot
0.16.4 to 0.16.7 ([boot-counting sources](../boot-counting/sources/)), ostree v2026.4 and bootc v1.17.1 ([sources](sources/)).

## What the reviewer ran

- The three test files: 422 passed.
- The new tests on a `git archive` of `origin/dev`: 42 failed, 380 passed, as the record said.
- `python3 image/build/rollback-check.py --root image/files`: exit 0.
- `systemd-analyze verify` on the new unit, with the saved ostree and bootc finalize units beside it (systemd 255): no ordering cycle.

## Verdict

Ready for `dev` at UNIT level, not for a release. No high-severity defect. The docs mark the change UNIT and **[UNTESTED]**.

What the reviewer confirmed in the sources:

- A normal start with the trigger set to the running id: `detect_grub_fallback` finds the ids equal and returns false.
- `get_fallback` is false, because `arm-next` does not set `fallback`.
- A passing check unsets `boot_counter` and the trigger (`health_check`, `set_boot_status(true)`).
- At the end of the count GRUB sets `default=1` and `boot_counter=-1`. greenboot sees the id mismatch and takes `BootState::GrubFallback`.
  `handle_rollback(Forced)` runs and the trigger is cleared.
- A later shutdown with a loaded update: greenboot's own unit overwrites the trigger; `arm` skips while a count is set.
- Ordering: `After=` the finalize units makes this unit stop before them. Stop order follows `After=`, not start order.
- `rollbackQueued` is `rollback.index() < booted.index()`, which covers a menu choice and the state after `ujust tgos-updates back`. With
  a single deployment the result is "default"; the count then ends in `default=1`, which does not exist, so there is no new loop.
- The worst case of the stop is about 70 s (`bootc` 30 s, 10 s for each other command), under `TimeoutStopSec=90`.

## Findings and what was done

| # | Severity | Finding | Done |
|---|---|---|---|
| R-1 | Medium | With arm-next's trigger set, greenboot's own way back after four failed checks (at counter 0) ends the count. The next start logs "FALLBACK BOOT DETECTED!", and `record` put the version on D-036's list, although it passed the check on this PC before. The docs did not say so, and no test covered it. | Fixed. `unfinalized` keeps arm-next's name while nothing counts (greenboot removes `boot_counter` and its trigger, not `tgos_counted`). `record` reads it after greenboot's way back: arm-next's name of the version left gives kind `start_count_ended`, not listed, as for a count that ends without a check. No name, `arm`'s name, another version's name or an unreadable environment list the version as before. The notice now says "did not finish starting, or did not pass its checks at the start". D-135 gives the reason (the version passed the check here before; the cost is at most one more count when the update brings it again). New tests in `tests/test_failed_updates.py` and `tests/test_unfinalized_trigger.py`; 7 of them fail on `ee7384f1`; 9 more planted faults. A lab step (a failing required check) is in the lab case. |
| R-2 | Medium | Every ordinary start is now a counted start. K-10's PASS on a counted protected start is untested, and `docs/status.md` did not list it as needed before a release. | `docs/status.md`, D-135 and this record now say that K-10's PASS and `met` on a counted protected start must be shown before a release carries the change. The lab case's step 1 runs it. |
| R-3 | Low | "Windows started from the firmware's own menu does not [count]" had no [UNTESTED] tag. | D-135 now says it is [UNTESTED], cites `ujust boot-windows` (UEFI BootNext, itself untested on TGOS), and says that a start of another system from GRUB's menu counts. |
| R-4 | Low | The unit's comment named start order as the basis of its stop order; the basis is `After=`. `build.sh` had no guard against a drop-in that empties `ExecStop=`. | The comment quotes systemd.unit(5) on `After=` at a shutdown. `image/build/build.sh` now stops when a drop-in changes `tgos-count-next-starts.service`, when `ostree-finalize-staged.service` has default dependencies, or when `bootc-finalize-staged.service` (if present) has them. A test reads the guard; one more planted fault. A real shutdown is still not shown. |
| R-5 | Low | An update loaded before a counted start's check passed: `arm` skips, greenboot's trigger names the update, `tgos_counted` still names the running version. If the update's starts fail, `record` tells `not_started` and does not list it. | Written into D-135's consequences (THEORETICAL). Before E-273 such an update's starts were not counted at all. |
| R-6 | Low | If the previous version's own check fails after the fallback, `boot_counter=-1` stays and `default=1` points at the version whose starts stopped until a check passes. | Written into D-135's consequences: as before E-273, and as D-112's case (E-224, F5). |
| R-7 | Low | TGOS's GRUB block runs `set default="${next_entry}"` for a one-shot General choice; its order against `08_greenboot.cfg` was not examined. | Read: the block is in `custom.cfg`, which `41_custom.cfg` reads after `08_greenboot.cfg`, so a pending `tgos mode general` wins over `default=1`. That start runs the counted version's General entry (`tgos-general-0`, the default deployment's), the same deployment, so greenboot's check ends the count without a way back. Written into D-135; not run. |

The reviewer did not rerun the whole suite or the planted faults; both were run again after these fixes (README).
