# Counting an update's first starts (E-224, D-112, KI-10)

Level: **UNIT**. Seen only with stand-ins for GRUB's environment, greenboot and rpm-ostree. No PC, no VM. Everything below about
systemd, GRUB and greenboot at a real shutdown and start is read in their sources (THEORETICAL) and is **[UNTESTED]** until the lab
case named at the end has run.

*Since 2026-12-15 also VIRTUAL, one run in a lab VM (E-204, [record](vm-e204/README.md)): see "Seen in a VM" at the end.*

## The gap

greenboot 0.16.4 to 0.16.7 sets its counter of starts (`boot_counter` in GRUB's environment) only after a failed health check. A new
version whose first start never reaches the check (a kernel panic, a root file system that is not mounted, an emergency shell, a hang)
is therefore never counted: it starts again at every restart, however often the PC is restarted ([KI-10](../../../docs/known-issues.md),
[E-177's record](../boot-counting/README.md), "A way to close the gap").

## What changed

- `image/files/usr/lib/systemd/system/greenboot-set-rollback-trigger.service.d/20-tgos-count-starts.conf`: a second `ExecStop=` for
  greenboot's trigger unit, `-/usr/libexec/tgos/tgos-failed-updates arm`. systemd runs it after greenboot's own `ExecStop=` (which writes
  the trigger) at the shutdown that writes a loaded update into the boot menu. The unit stops before `ostree-finalize-staged.service`.
- `tgos-failed-updates arm`: when an update is loaded (`/run/ostree/staged-deployment`), greenboot's trigger names it, its finalization
  is not locked (D-086), greenboot is not counting failed starts of the running version itself (`boot_counter` empty), and greenboot's
  check passed in this very start (`record`'s note of this start in `/run/tgos/update-notice.json`, E-222), it writes
  `boot_counter=<greenboot's setting + 1>` (4 by default), `boot_success=0` and `tgos_counted=<the trigger's id>` into
  `/boot/grub2/grubenv`, the way greenboot writes it (a moment of `remount,rw` of `/boot` in the unit's own mount namespace).
- `tgos-failed-updates unfinalized` (E-178): when the update was not written into the boot menu after all, it now clears the count
  together with the trigger, but only a count named by `tgos_counted` (ours). greenboot's own count stays greenboot's. A stale
  `tgos_counted` without a count is removed.
- `tgos-failed-updates record`: at the healthy start after GRUB started the previous version because the count ended
  (`boot_counter=-1`, and `tgos_counted` names the version left), it lists the left version with `"why": "count"`, so that updates skip
  it, and tells the person (kinds `count_ended`, `count_ended_unlisted`). `after` and `status` say "did not finish starting".
- `src/tgos/dashboard/notice.py`: the notice for the two new kinds ("TGOS went back to the previous version").
- `image/build/build.sh`: the build fails if greenboot's trigger unit loses `PrivateMounts=yes`, its `ExecStop=` or its `After=` line,
  or if any other drop-in for that unit exists in `/usr/lib` or `/etc` (an empty `ExecStop=` there would drop `arm` silently).

## How a start is counted

GRUB's part of greenboot (`08_greenboot.cfg`) counts down while `boot_counter` is set and `boot_success=0`, and at 0 or -1 starts
entry 1 (the previous version) and sets `boot_counter=-1`. greenboot's check, when it passes, sets `boot_success=1` and removes
`boot_counter`. So, with the default setting of 3:

| Start | A version that hangs before the check | A version whose check fails | A version that is fine |
|---|---|---|---|
| shutdown before | `arm`: counter 4 | `arm`: counter 4 | `arm`: counter 4 |
| 1 | GRUB 4 -> 3, the update hangs | 4 -> 3, check fails, greenboot: "Boot counter is 3, rebooting" | 4 -> 3, check passes, count removed |
| 2 | 3 -> 2, hangs | 3 -> 2, fails | |
| 3 | 2 -> 1, hangs | 2 -> 1, fails | |
| 4 | 1 -> 0, hangs | 1 -> 0, fails: greenboot's count is used up, it goes back and restarts | |
| 5 | count ended: GRUB starts the previous version, sets -1; greenboot sees "GRUB kernel fallback detected", makes it the default, its check passes, `record` lists the update | the previous version | |

Before E-224, column 1 hung at every start, and column 2 also had four starts of the update (greenboot set 3 after the first failed
check). The tests model both with and without the glued `save_env` line of fact 2 of E-177's record.

## Costs and limits (also in D-112)

- **False "did not finish":** a version that works but whose first four starts all end before greenboot's check passes (switched off at
  the login screen four times, power cuts) is left and skipped like a failed one until the next version. Each pass through GRUB counts,
  also the "UEFI Firmware Settings" entry and TGOS's key entry. Windows does not: TGOS starts it through the firmware.
- **Same id:** an update that changes only kernel parameters has the running version's id. It is counted, but when the count ends
  greenboot sees its own deployment, the old entry's check passes and clears the count, and the next start is the hanging entry again,
  without a count. Not worse than before; pinned by a test.
- **No passing check in this start:** on a PC where greenboot's check never finishes (a masked health-check unit, a check that waits
  forever) nothing is counted, as before. Without this guard the count would have kept such a PC on an old version for good, without a
  word (review F3).
- **A PC without greenboot's GRUB fragment** never counts; there `arm` changes nothing. The development PC has the fragment, with
  the glued line of E-177's fact 2 (E-205, PHYSICAL, [lines](../first-start-report/baseline-0.1.7/grub-cfg-greenboot-lines.txt)).

## Review and answers

An independent reviewer (Opus, did not write the change) read the diff against greenboot 0.16.4/6/7, bootc and ostree and planted ten
faults of its own: [review.md](review.md). Verdict "not ready", 1 high, 2 medium, 7 low. All answered:

| Finding | Answer |
|---|---|
| F1 high: D-112, E-224 row, KI-10, status and `mutants.txt` missing | All written in this change; the chain is marked **[UNTESTED]** |
| F2 medium: a failed check got three starts instead of four | The count is greenboot's setting plus one: four starts, as before (table above); test `test_a_version_whose_check_fails_gets_four_starts_as_before` with and without `arm` |
| F3 medium: a check that never finishes would keep the PC on the old version for good | `arm` counts only after a start in which greenboot's check passed (`record`'s note with this start's boot id); five tests with no, another, a damaged or an old-format note |
| F4 low: same-id update | Named in the docstring, D-112 and KI-10; `test_an_update_of_kernel_parameters_only_is_counted_but_greenboot_sees_no_other_version` pins it |
| F5 low: a stale `boot_counter=-1` | An end counts only when `tgos_counted` names the left version (digest, or rpm-ostree's checksum); tests for another version and an empty name |
| F6 low: cost of a false "did not finish" not in the code | In the drop-in, `arm`'s docstring and D-112 |
| F7 low: `attempts()` is not greenboot's reading | Docstring says what it reads (the last line, 1 to 99, else 3); tests for 12, 99 and a duplicated key |
| F8 low: wording the sources do not show | Namespace wording corrected ("a mount namespace of its own"), "greenboot's shell version" dropped, `count_ended`'s docstring names both ways greenboot clears the counter |
| F9 low: the build checks the unit file only | The build also refuses any other drop-in for the unit in `/usr/lib` or `/etc` |
| F10 low: R2, R7, R9 missed | Tests for a setting of 12 and 99, a duplicated key, and `boot_success=0` written whether it was 1, 0 or not set |

## Tests and planted faults

- 72 new tests in `tests/test_unfinalized_trigger.py`, `tests/test_failed_updates.py` and `tests/test_login_notice.py`. 54 fail on the
  old code, 18 pass on it on purpose: [old-code.txt](old-code.txt).
- [mutants.py](mutants.py) plants each of its faults in a fresh copy of the repository and runs the three test files: [mutants.txt](mutants.txt).
  A fault that does not compile (or, in `build.sh`, fails `bash -n`) counts as void, not as caught. The second run missed two faults
  ("arm without a loaded update", "any count taken for its end"); two tests were made stricter, and the third run is the one recorded.
- [sources/](sources/) holds the lines of ostree's `ostree-sysroot-private.h` that name `/run/ostree/staged-deployment` and its lock;
  greenboot's sources are E-177's ([../boot-counting/sources/](../boot-counting/sources/)).

## Seen in a VM (E-204, VIRTUAL, one run) and still not shown

The list that was here, "Not shown: needs a VM", with what [E-204](vm-e204/README.md) saw on 2026-12-15 (`dev` at `bca03ec`, greenboot
0.16.6, bootc's path, one run):

- That systemd runs `arm` after greenboot's `ExecStop=` at a real shutdown, within the unit's stop timeout: **seen** on 0.16.6, at both
  shutdowns ("Rollback trigger set successfully.", then `arm`'s line about 0.25 s later; the unit stopped about 1 s after it began, with
  `TimeoutStopUSec=15s`). greenboot 0.16.7: not shown.
- The whole chain: **seen** for a first start that stops in the emergency shell (`systemd.unit=emergency.target`, lab only). Four
  starts, reset from outside; the previous version at the fifth; greenboot's "GRUB kernel fallback detected" and its way back; the list
  entry with `"why": "count"`; the note `count_ended`. Other kinds of hang (a kernel panic, a root file system that is not mounted,
  `rd.break`): not shown.
- A version whose health check fails: **seen**, four starts with `arm`, then greenboot's own way back (`went_back`, listed by greenboot).
- Whether Bazzite ships Fedora's `grub-boot-success.timer`: **yes**, enabled globally (`systemctl --global is-enabled`). Its units
  ([vm-e204/grub-boot-success-units.txt](vm-e204/grub-boot-success-units.txt); THEORETICAL for their effect, from their text) run
  `grub2-set-bootflag boot_success` two minutes into any ordinary user's login (`ConditionUser=!@system`): a desktop or game-mode
  session, or ssh. A `boot_success=1` makes GRUB skip the next start's decrement, so it would end a count. Whether a login during a
  count ends it was not run.
  **On `dev` since E-227** ([D-113](../../../docs/decisions.md#d-113), KI-117, UNIT, [record](../boot-success-timer/README.md)): a drop-in
  skips Fedora's service where greenboot is installed, so that only greenboot's check ends a count. Seen in a lab VM (E-207, VIRTUAL,
  [record](../boot-success-timer/vm-e207/README.md)); a login during a count and a PC **[UNTESTED]**.
- soft-reboot or kexec into the update: not shown.
- Whether the real PC's `grub.cfg` contains greenboot's fragment: **yes**, on the development PC (E-205, PHYSICAL,
  [lines](../first-start-report/baseline-0.1.7/grub-cfg-greenboot-lines.txt)): lines 72 to 92, the last one glued to the end marker (E-177's fact 2), as in
  the VM, where the count worked with it. A count on the PC itself was not run.
