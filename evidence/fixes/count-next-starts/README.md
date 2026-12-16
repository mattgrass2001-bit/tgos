# Counting the next starts of the running version (KI-151, D-135, E-273)

UNIT. Written on 2026-12-16 on `dev` after D-115 (E-258, PR 167). No lab VM and no PC has run it yet; the lab case is at the end.

## The gap

Since [D-115](../../../docs/decisions.md#d-115) a Protected Gaming Mode start that cannot check or measure the system's files stops in
the initrd. systemd freezes ("Freezing execution", for example when the deployment's `.ostree.cfs` was exchanged, E-231 7b), or
`tgos-measure-deployment.service` restarts the PC (`FailureAction=reboot-force`, for example when the TPM refuses the extension). GRUB
counts starts only while `boot_counter` is set and `boot_success=0` (greenboot's `08_greenboot.cfg`,
[facts](../boot-counting/README.md)). [D-112](../../../docs/decisions.md#d-112)'s `arm` sets them only at the shutdown that writes an
update into the boot menu. So a version that ran well and then stops was started again at every restart
([KI-151](../../../docs/known-issues.md)). E-231 C saw 7 rounds in 181 s with systemd's crash restart switched on (VIRTUAL).

## What changed

- `image/files/usr/lib/systemd/system/tgos-count-next-starts.service` runs `tgos-failed-updates arm-next` at every shutdown
  (`ExecStop=`). The unit is linked into `multi-user.target.wants` by `image/build/build.sh`.
  - It stops before `ostree-finalize-staged.service` and `bootc-finalize-staged.service`, because it is ordered `After=` them
    (systemd stops in reverse order). At that point ostree's mark of a loaded update, `/run/ostree/staged-deployment`, is still there.
  - Its other dependencies mirror ostree's unit ([source](sources/ostree-finalize-staged.service)). It is ordered against no unit with
    default dependencies: `Before=basic.target` would make a cycle with one.
- `arm-next` writes greenboot's trigger (`greenboot_next_deployment_id=<id>`), `boot_counter` (greenboot's setting plus one, four by
  default), `boot_success=0` and `tgos_counted=running:<id>`. It does so only when all of these hold:
  - ostree booted the PC, and nothing is loaded (otherwise `arm` counts the update, D-112);
  - greenboot's check passed in this start (`record`'s note of this start, as for `arm`);
  - no count runs and greenboot's trigger is not set;
  - bootc says the running deployment is the boot menu's first entry (`rollbackQueued` false; anything else, or no answer, counts as no).
- How `arm-next` names the version: greenboot's id, read from `bootc status --format=json` alone. greenboot takes the bootc path when bootc
  names an image for the running deployment, and then uses the image's digest. Otherwise it uses rpm-ostree's `checksum`. That is the
  deployment's commit, the same value as bootc's `ostree.checksum` ([bootc](sources/bootc-v1.17.1-status.rs.excerpt),
  [rpm-ostree](sources/rpm-ostree-v2025.12-daemon.rs.excerpt)). rpm-ostree's service is not asked: it cannot be started during a shutdown.
- `unfinalized` (at every start, before greenboot's check) handles a trigger that `tgos_counted` names after `running:`:
  - the counted version runs: nothing to do;
  - `boot_counter=-1` (GRUB started entry 1 at the end of the count): left to greenboot, whose fallback step makes the running version the
    default;
  - another version runs while the count goes on: chosen in the boot menu, because GRUB starts another entry by itself only at the end
    of the count. The trigger and the count are cleared, so that greenboot keeps the choice for this start only.
- `record` (after a passing check) sees greenboot's "GRUB kernel fallback detected" line, `boot_counter=-1` and `tgos_counted=running:`
  plus the left version's id. It writes the login note of kind `start_count_ended`, and it does not put the version on D-036's list.
  `src/tgos/dashboard/notice.py` shows "TGOS started the previous version": the version did not finish starting, several times in a row;
  for example a Protected Gaming Mode start that cannot check or measure the files; updates can load it again.

## Tests

- `tests/test_unfinalized_trigger.py`, section "counting the next starts of the running version": stand-ins for bootc, rpm-ostree,
  grub2-editenv and mount, GRUB's fragment (`grub()`), and greenboot 0.16.7's fallback step (`PC.greenboot()`) and its failed check
  (`greenboot_check_fails`, with the trigger rule of `main.rs`). They show:
  - four counted starts, then the previous version, which greenboot makes the default. This holds on the bootc and the rpm-ostree path,
    and where GRUB saves no `boot_success` (the glued line). The control without the count starts the same entry ten times.
  - a passing check ends the count, and the next shutdown counts again;
  - a menu choice stays a choice; the control shows greenboot would otherwise make it the default;
  - every condition of `arm-next`, and that rpm-ostree is not asked at the shutdown;
  - the unit's lines and the build's link;
  - a version whose check fails now goes back after four starts. The control without the count stays.
- `tests/test_failed_updates.py`: `record`'s note and log for the end of the count; not listed; other names and counts that have not ended
  stay GRUB's choice as before.
- `tests/test_login_notice.py`: the notice's words. It must not say that updates skip the version.
- On the code before E-273: 42 of the 54 new test cases fail. The 12 that pass are a control and guards for behaviour that must stay
  ([old-code.txt](old-code.txt)).
- Planted faults: 39 of 39 caught, a copy without a fault passes ([mutants.py](mutants.py), [output](mutants.txt)).
- Whole suite: 6,725 passed, 56 skipped (before the records).

## Not shown

- A real shutdown and start: the unit's order at a shutdown with and without a loaded update, `bootc status` during a shutdown, and
  GRUB's count on a counted protected start. This also covers K-10 and `tgos status` on such a start, which the audit thread asked to see
  (the extra PCR 8 commands come before the kernel load; `_pcr8_grammar` does not count them).
- A freeze ends only when someone presses the power button, until the initramfs restarts instead (`CrashAction=reboot`, the audit
  thread's next change in `99tgos-pin`).
- Still looping, as written in D-135:
  - the first start after an install;
  - a PC whose greenboot check never passes;
  - a fault that the previous version shares;
  - two deployments of one image on the bootc path.

## Lab case for the release thread (E-273 lab, VIRTUAL)

Build `localhost/tgos:dev` from `dev` at or after this change's merge. Use a lab VM with a software TPM, installed from an older build,
then updated to this one, so that it has two TGOS deployments and the new one is the first entry. Default protected entry.

1. Start the new deployment once and let greenboot's check pass. Run `systemctl is-active tgos-count-next-starts.service` (active).
   Restart from the desktop or with `systemctl reboot`. At the next start, read these and record them:
   - `journalctl -b -1 -u tgos-count-next-starts.service` should say "the next starts of ... are counted (boot_counter=4)";
   - `grub2-editenv /boot/grub2/grubenv list` before greenboot's check (or `journalctl -b 0 -u greenboot-healthcheck.service`);
   - the GRUB event log of this counted start: `decrement boot_counter` and `save_env boot_counter` in PCR 8;
   - `sudo tgos status --json`: K-10's result and the verdict (`met_on_virtual_tpm` expected in a VM). The audit thread asked for this
     start.
2. A counted version whose protected starts stop. Restart once more so that a count is armed. Then make the new deployment's protected
   start stop as in E-231 7b: put an older `.ostree.cfs` in its place, which freezes the start. Force the VM off and on four times after
   the freeze (`virsh reset`). Record:
   - the serial console of each start;
   - that the fifth start runs the previous deployment, protected;
   - `bootc status`: the previous deployment is now the default;
   - greenboot's "GRUB kernel fallback detected" line;
   - `/run/tgos/update-notice.json` of kind `start_count_ended`;
   - that `/var/lib/tgos/failed-updates.json` does not list the version;
   - K-10 on that start.

   Restore the `.ostree.cfs` afterwards.
3. A menu choice during a count. With a count armed, choose the boot menu's second entry once, by hand or with `grub2-reboot 1`. Record:
   - `journalctl -u greenboot-healthcheck.service` should say "chosen in the boot menu";
   - after the next restart, the first entry starts again, and `bootc status`'s order is unchanged.
4. Optional, the rpm-ostree path: one layered package (`rpm-ostree install` of a small package, then a restart), then step 1. The trigger
   should name rpm-ostree's checksum of the deployment, and the shutdown's journal should show no rpm-ostree error.

Send the result to the install thread, which marks E-273 and D-135 VIRTUAL. Send K-10's line to the audit thread.
