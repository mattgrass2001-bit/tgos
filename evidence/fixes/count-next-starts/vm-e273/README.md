# E-273 lab case on dev's head cb3eb86 (VIRTUAL, 2026-12-22)

The steps of [the lab case for the release thread](../README.md#lab-case-for-the-release-thread-e-273-lab-virtual), steps 1 to 4, run on `dev`'s head
**cb3eb86** (E-273/D-135 with #174; also E-262 and E-264 with #178 and E-265 with #180), built in the lab as `localhost/tgos:pin-cb3eb86`
([build/](build/); `dev`'s image run on GitHub for cb3eb86 passed: [github-image-run-cb3eb86.json](build/github-image-run-cb3eb86.json)).
**VIRTUAL**, the lab VM `tgos-dev` with a software TPM, Secure Boot on, one run of each step. Step 5 (the rpm-ostree path, optional) was
not run. The build carries 0.1.8's version label (`45.20261207-tgos.0.1.8`, build id `dev-20261221`; [build/image-build.txt](build/image-build.txt)),
like the previous deployment: the two are told apart by their digests, `sha256:8d5ac94c33f6...` (this build) and `sha256:9a5aacfd78cf...`
(0.1.8).

**The VM** ([base/](base/), [cb3-base.sh](cb3-base.sh)): `tgos-dev` from its snapshot of 0.1.8 (`m6-protected-0.1.8`), switched with
`bootc switch` to the build served signed by the lab registry, so that it has two deployments, cb3eb86 first and 0.1.8 second, the
protected entry the default. Its migration ran to its end (the timer at 122.6 s; the walk to 228.2 s; post-copy 5 s) and the next
protected start was pinned (`tgos-deployment:composefs-verity:cfs-sha256:5b952df2...`, `verity=require`). A lab probe was put into the new
deployment's `/etc` ([lab-early-a.sh](lab-early-a.sh), [lab-early-b.sh](lab-early-b.sh), their units): it records each start's grubenv
and other facts before greenboot's check (`a.txt`) and right after it (`b.txt`). After a clean shutdown (at which E-273 armed a count)
the VM was kept as a snapshot `cb3-ready`; every step starts from it, which also takes back what a step changed. The base's first run
stopped because the ssh call for `bootc switch` had a 300 s limit ([base/cb3-base-try1.log](base/cb3-base-try1.log)); the second ran with
1800 s. Scripts: [cb3-e273.sh](cb3-e273.sh), [cb3-lib.sh](cb3-lib.sh), [cb3-state.sh](cb3-state.sh) (each start's facts),
[enable-verity.py](enable-verity.py); reviewed before the run ([review](review-scripts.md)); the run's log [cb3-e273.log](cb3-e273.log).

| Step | Result | Pass or fail |
|---|---|---|
| 1. A counted start | the arming, grubenv, PCR 8, K-10 pass, `met_on_virtual_tpm`; but this start measured `unpinned:rawio-holder` | **pass**, with a finding for E-264 (below) |
| 2. Protected starts that stop | four restarts by themselves (E-262), then 0.1.8 | **pass**; notice and K-10 not there in 0.1.8 |
| 3. A check that fails | four failed checks, greenboot's rollback, then 0.1.8 | **pass** for greenboot; 0.1.8 lists the version as failed |
| 4. A menu choice during a count, second entry 0.1.8 | 0.1.8's greenboot made 0.1.8 the default | **fail** (order changed) |
| 4b. The same, both entries with E-273's code | "chosen in the boot menu"; the first entry starts again; its next starts counted again | **pass** |

## Step 1: a counted start

From the snapshot, S1 (counted by the snapshot's armed count) passed greenboot's check; `tgos-count-next-starts.service` was `active`
([1-S1-state.txt](1-S1-state.txt)). Then `systemctl reboot` and S2 ([1-S2-state.txt](1-S2-state.txt), [1-S2-early.txt](1-S2-early.txt)):

- S1's shutdown (`journalctl -b -1`): "the next starts of sha256:8d5ac94c33f6 are counted (boot_counter=4): a start that passes greenboot's
  check ends the count; ..." (43.1 s of S1's uptime).
- grubenv **before greenboot's check** (the lab probe, 6.0 s): `boot_success=0`, `boot_counter=3`, `greenboot_next_deployment_id` and
  `tgos_counted=running:sha256:8d5ac94c...`; greenboot's journal then: "Set grubenv: boot_success=1", "Clear grubenv: boot_counter",
  "Clear grubenv: greenboot_next_deployment_id"; after it `boot_success=1`.
- The GRUB event log of this start: two PCR 8 events, `grub_cmd: decrement boot_counter` (event 70) and `grub_cmd: save_env boot_counter`
  (event 71) ([1-S2-pcr8.txt](1-S2-pcr8.txt), [1-S2-pcr8-events.txt](1-S2-pcr8-events.txt)).
- `tgos status`: **`met_on_virtual_tpm`**, and K-10 verbatim:

  > K-10 pass The kernel (PCR 4 Authenticode b063c38eeef0b281...) and its initrd (PCR 9, directly after the kernel file #99, nothing after
  > them) are those of tgos 7.3.6-ogc4.1.fc45.x86_64 (image build 45.20261207-tgos.0.1.8), as published in boot-files.json (5 entries,
  > SHA-256 ede3fe28e018c886...) + 1 installed deployment list(s) (5 entries in all).

  The build uses 0.1.8's kernel and initrd and version label, so K-10 matched 0.1.8's own published list; a release whose kernel or
  initrd differs was not tried. PM-2 passes. K-11 fails, and **not for E-231's reason**: this start measured
  **`tgos-deployment:unpinned:rawio-holder`**. Its journal: "tgos-measure-deployment: CAP_SYS_RAWIO held by pid 1, thread 1 (systemd)" at
  3.17 s, then "measuring 'tgos-deployment:unpinned:rawio-holder' into PCR 11" ([1-S2.txt](1-S2.txt)); the lab probe at 6.0 s found PID 1's
  sets without CAP_SYS_RAWIO (`000001fffffdffff`, [1-S2-early.txt](1-S2-early.txt)). Every other protected start of this run and of the
  base (S1 here, and the first starts of steps 2 to 4 and 4b) measured `composefs-verity:...`. Why PID 1 still held the capability at
  the measurement in this one start is not shown: `tgos-rawio-lock`'s journal of that start was not recorded, and the VM was taken back
  to its snapshot afterwards. A finding for E-264 (#178), not for E-273.

## Step 2: a counted version whose protected starts stop

S1 from the snapshot; then 0.1.8's `.ostree.cfs` copied over the new deployment's (the original kept beside it as
`.ostree.cfs.lab-orig`), and fs-verity switched on for the copy with ostree's parameters, so that `tgos-pin-config` requires fs-verity
([2-swap.txt](2-swap.txt)). Then `systemctl reboot`; no reset was made. The console ([2-restarts-console.txt](2-restarts-console.txt),
[2-restarts-starts.txt](2-restarts-starts.txt)):

- S1's shutdown restarted at 48.1 s of its uptime.
- **Four starts each stopped and restarted by themselves**: `tgos-pin-config` finished, then "Failed to execute /sbin/init" / "systemd[1]:
  Failed to execute /sbin/init, giving up: Input/output error", then "reboot: Restarting system" at 14.03 s, 14.03 s, 14.00 s and
  13.96 s of uptime (a restart by itself, no freeze; no reset was made, as the lab's log shows). The console gives no time for the failure
  itself and shows no kernel panic, so the delay from the failure to the restart (E-262's about 10 s) was not measured. Each start's own records are lost; the console does not show the PCR 11 word, so whether the
  initrd measured `unpinned:init` is not shown.
- **The fifth start ran the previous deployment (0.1.8), protected** ([2-fallback-state.txt](2-fallback-state.txt),
  [2-fallback-greenboot.txt](2-fallback-greenboot.txt)): greenboot: "GRUB kernel fallback detected: expected deployment
  sha256:8d5ac94c..., booted sha256:9a5aacfd...", "Making GRUB fallback permanent by rolling back to the currently booted deployment",
  "Rollback to previous deployment completed successfully"; `bootc status` and `rpm-ostree status`: 0.1.8 is now the default.
- `/run/tgos/update-notice.json`: **not there**, and `/var/lib/tgos/failed-updates.json` not there (so it does not list the version).
  0.1.8 has no E-273 code (`tgos-failed-updates` without `arm-next`), so the notice of kind `start_count_ended` cannot come from it.
- **K-10 on that start: not there**: 0.1.8's `tgos status` has no K-10 (its local verdict lists K-6 and PM-1, `met_on_virtual_tpm`;
  [2-fallback.txt](2-fallback.txt)).

## Step 3: a counted version whose check fails

S1 from the snapshot; a required greenboot check that fails (`/etc/greenboot/check/required.d/99-lab-fail.sh`, `exit 1`, mode 0755;
[3-check.txt](3-check.txt)); `systemctl reboot`. From the fallback start's journal of the starts before it
([3-failing-starts.txt](3-failing-starts.txt), [3-fallback-state.txt](3-fallback-state.txt)):

- Four starts failed the check: "required script ... 99-lab-fail.sh failed!", then "Boot counter is 3, rebooting to try again", "... is 2
  ...", "... is 1 ...", and in the fourth **"Boot counter exhausted and next-deployment-id is set - initiating rollback"**, "Rollback
  successful". They restarted at 13.8 s, 14.1 s, 12.6 s and 17.8 s of uptime (the console's "reboot: Restarting system" lines).
- The fifth start ran 0.1.8: **"FALLBACK BOOT DETECTED! Default bootc deployment has been rolled back."**
- `/run/tgos/update-notice.json`: not there; **`/var/lib/tgos/failed-updates.json` lists the version** (`registry.tgos.lab:5000/tgos:devcb3eb86`,
  "came_back_to": 0.1.8, greenboot's FALLBACK line). Both are 0.1.8's code: the README's "kind `start_count_ended`, and no entry" needs
  E-273's code in the version that runs after the fall back.
- The lab probe did not record the failing starts: greenboot restarts at once after a failed check, before the probe's second part runs.
- The failing check was in the new deployment's `/etc`; 0.1.8's own `/etc` has no such check. Removed by the snapshot for the next step.

## Step 4: a menu choice during a count, with 0.1.8 as the second entry

S1 from the snapshot (its shutdown armed a count: "the next starts of sha256:8d5ac94c33f6 are counted (boot_counter=4)"); then
`next_entry=1` in grubenv and a restart ([4-S1-state.txt](4-S1-state.txt), [4-menu.txt](4-menu.txt)):

- S2 ran the second entry, **0.1.8** ([4-S2-state.txt](4-S2-state.txt)). Its greenboot (0.1.8's): "GRUB kernel fallback detected: expected
  deployment sha256:8d5ac94c..., booted sha256:9a5aacfd...", "Making GRUB fallback permanent by rolling back to the currently booted
  deployment": greenboot's own rollback made **0.1.8 the default**. No "chosen in the boot menu" (0.1.8 has no E-273 code); 0.1.8's
  green script logged "greenboot kept the version that GRUB started instead of the loaded one (a version GRUB could not start, or a
  choice in the boot menu): not noted", so it did not list the version as failed.
- S3 ran 0.1.8 again ([4-S3-state.txt](4-S3-state.txt)); `bootc status`'s order changed. **This fails the step's expectation** ("the
  first entry starts again, and the order is unchanged"): with an older version without E-273 as the second entry, choosing it in the
  boot menu during a count makes it the default.

## Step 4b: the same with E-273's code in both entries

To show the step's design, the VM from the snapshot was switched to the e921e7f build (E-231 step 11's; it has E-273, #174), so that
e921e7f is the first entry and cb3eb86 the second ([4b-switch.txt](4b-switch.txt), [4b-menu.txt](4b-menu.txt)):

- 4b-S1 (e921e7f, first entry) passed its check; its shutdown armed a count for e921e7f.
- 4b-S2 (`next_entry=1` in grubenv, the second entry: cb3eb86) ([4b-S2-state.txt](4b-S2-state.txt)): "sha256:8d5ac94c33f6 runs while the next starts of
  sha256:86589dc726c0 are counted (D-135): **chosen in the boot menu**. The trigger and the count (greenboot_next_deployment_id, fallback,
  boot_counter, tgos_counted) are cleared, so that greenboot keeps the choice for this start only ..."; the order unchanged (e921e7f
  first; `rollbackQueued` was reported `True` in this start).
- **The shutdown of that start counted the first entry's next starts again**: "the next starts of sha256:86589dc726c0 (the boot menu's
  first entry; sha256:8d5ac94c33f6, which runs, was chosen in the boot menu, or `ujust tgos-updates back` made the other one the next
  start) are counted (boot_counter=4)" ([4b-S3-state.txt](4b-S3-state.txt)).
- 4b-S3: **the first entry (e921e7f) started again**; `bootc status`'s order unchanged.
- The line "chosen in the boot menu" is `tgos-failed-updates`'s (in greenboot's check's journal); the first entry and its count ran
  e921e7f's code (E-273 as of #174), the choice and the second count cb3eb86's.

## Not shown

Step 5 (rpm-ostree); why step 1's counted start measured `unpinned:rawio-holder`; K-10 with a release whose kernel or initrd differs
from 0.1.8's; the failure-to-restart delay in step 2; a menu choice made in GRUB's menu by hand (grubenv's `next_entry` was used); steps 2
and 3 with E-273's code in the version that runs after the fall back (the notice `start_count_ended` and no
entry in `failed-updates.json`); the PCR 11 word of the starts that stopped in step 2; a PC; the NVIDIA image.

An independent review of these records found 7 points (6 confirmed, 1 refuted), all acted on ([review](review-records.md)).
