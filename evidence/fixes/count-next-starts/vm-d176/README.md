# E-273's counting case again with D-176 and PR 219 (KI-227), and a single version whose check always fails (VIRTUAL)

**Level: VIRTUAL.** A lab VM (`tgos-dev`: QEMU with OVMF, Secure Boot on, a software TPM) on `dev` at `c49ddf4`, built in
the lab (build facts and [its GitHub image run](../../init-restart/vm/build/github-image-run-c49ddf4.json):
[../../init-restart/vm/build/](../../init-restart/vm/build/); the base: [../../init-restart/vm/base/](../../init-restart/vm/base/)).
`c49ddf4` contains D-176 (PR 216, `a3a18c1`) and its follow-up (PR 219, `404a616`). Run on 2026-12-22. Nothing here was seen
on a PC. The steps are [E-273's](../vm-e273/README.md), from the snapshot `c49-ready` (the build first, 0.1.8 second,
migrated, pinned), plus a new step 5. Script: [caseH.sh](caseH.sh), reviewed before the run
([review-scripts.md](review-scripts.md)). Its header holds the expectations as written before the run: the lab's copy that ran
has the same SHA-256 (`57ef97ff944153ea…`) and was last changed at 07:16:29 UTC, and the run began at 08:47:22 UTC. Records: [runs/](runs/), log [runs/caseH.log](runs/caseH.log).

## The expectations that D-176 changes, and why

| Step | E-273 (before D-176) | Expected now | Why (D-176) |
|---|---|---|---|
| 1 | the count is armed at the shutdown of S1 | armed in S1 itself, right after greenboot's check; S1's shutdown adds no line | "Count early": `tgos-count-after-check.service` runs `arm-next` after the check |
| 2 | four stopped starts, then 0.1.8 | the same count; since E-372 the starts restart from the initrd (the init check), not at "Failed to execute /sbin/init" | not D-176's: E-372 is in the build |
| 3 | greenboot's rollback after four failed checks, then 0.1.8 | the same | `rest` leaves it to greenboot while greenboot's trigger is set (count-early set `greenboot_next_deployment_id` in S1), and greenboot goes back at the end of the count; 0.1.8 is not in `tgos_left`, so "Come to rest" does not apply |
| 4 | 0.1.8 chosen once becomes the default (a fail) | the same | D-176's limit (d): 0.1.8's own old code settles nothing |
| 5 (new) | (KI-227: at the end of greenboot's count, "UEFI Firmware Settings" at every start) | S0's shutdown clears the count; start 1 fails, greenboot sets 3, `rest` sets -2, one restart; start 2 at -3 says "manual intervention required" and does not restart; each restart by hand starts the same version at -4, -5, -6 | "Come to rest" and "the count of a single version is not started at all" |

4b (both entries with D-176's code) was not run: it needs a second build with D-176 and about 11 minutes for a switch,
and the night's time was given to the other cases.

## Results

| Step | Seen | Pass or fail |
|---|---|---|
| 5 | below | **pass** |
| 1 | S1 was itself counted (by the snapshot's count: `boot_counter=3` before its check, [runs/1-S1-early.txt](runs/1-S1-early.txt)). Greenboot's check passed at 29.7 s and its unit ended at 32.3 s, after clearing the count ([runs/1-S1-state.txt](runs/1-S1-state.txt)); then "the next starts of sha256:612163aefddb are counted (boot_counter=4)" at 32.9 s, while S1 ran ([runs/1-S1-count.txt](runs/1-S1-count.txt)), and S1's grubenv: `boot_counter=4`, `greenboot_next_deployment_id`, `tgos_counted=running:sha256:612163ae…` ([runs/1-S1-grubenv.txt](runs/1-S1-grubenv.txt)). S1's shutdown added no line (the part for the start before in [runs/1-S2-state.txt](runs/1-S2-state.txt) is empty). S2 before its check: `boot_counter=3`; right after it (11.2 s) the count was cleared ([runs/1-S2-early.txt](runs/1-S2-early.txt)); `arm-next` armed it again at 11.66 s ([runs/1-S2-state.txt](runs/1-S2-state.txt), [runs/1-S2-grubenv.txt](runs/1-S2-grubenv.txt)). Nothing was counted for 2.2 s in S1 and 0.8 s in S2: D-176's "for a moment" | **pass** |
| 3 | five restarts on the console: S1's reboot, then greenboot's "Boot counter is 3", "is 2", "is 1, rebooting to try again", then "Boot counter exhausted and next-deployment-id is set - initiating rollback"; then 0.1.8 (`cba976f5…`, [runs/3-fallback-state.txt](runs/3-fallback-state.txt)) runs ([runs/3-failing-starts.txt](runs/3-failing-starts.txt), [runs/3-restarts-starts.txt](runs/3-restarts-starts.txt)) | **pass** |
| 2 | four starts with E-372's line "the system's init /sysroot/usr/lib/systemd/systemd does not open; … then restarting", each restarting at 8.24–8.28 s, then 0.1.8 runs ([runs/2-restarts-starts.txt](runs/2-restarts-starts.txt), [runs/2-fallback-state.txt](runs/2-fallback-state.txt)) | **pass** |
| 4 | S2 ran the second entry, 0.1.8 (`next_entry=1`; GRUB highlighted `ostree:1`). 0.1.8's greenboot saw the trigger that S1's count-early had set (`sha256:612163…`), took the start for GRUB's fallback ("GRUB kernel fallback detected …", "Making GRUB fallback permanent by rolling back to the currently booted deployment") and made 0.1.8 the default during that start ("Next boot: current deployment" at 15.2 s). S3 ran 0.1.8 again ([runs/4-S2-state.txt](runs/4-S2-state.txt), [runs/4-S3-state.txt](runs/4-S3-state.txt)) | as expected under limit (d); the same "fail" as E-273 |

### Step 5: a single version whose check always fails

[runs/5-single.txt](runs/5-single.txt), [runs/5-grubenv.txt](runs/5-grubenv.txt), [runs/5-starts-early.txt](runs/5-starts-early.txt),
[runs/5-S0-shutdown.txt](runs/5-S0-shutdown.txt):

- 0.1.8 was removed (`ostree admin undeploy 1`; it was not pinned; "deployment count change: -1"). A required check that
  always fails was put in `/etc`. That one version was left is seen in [runs/5-R1-state.txt](runs/5-R1-state.txt) (one
  deployment) and in GRUB's menu in [runs/5-console.txt](runs/5-console.txt), which lists the version, "UEFI Firmware
  Settings" and General; the status after the undeploy is not in `5-single.txt`.
- S0 (that start) had been counted after its check (`boot_counter=4`). Its shutdown: "sha256:612163aefddb is the only
  deployment: its next starts are not counted. At the end of a count GRUB starts the boot menu's second entry, which is
  "UEFI Firmware Settings" here (KI-209, D-176)".
- Start 1, before the check: `boot_success=0` only. Greenboot: the check failed, "First health check failure, setting boot
  counter to 3" (14.0 s), "restarting the system" (14.5 s). Then `rest` (15.0 s): "sha256:612163aefddb did not pass
  greenboot's check, and it is the only version: GRUB stays with the running one (boot_counter=-2; D-176)"; `arm-next`
  (15.8 s): "greenboot's check has not passed in this start … not counted"; the kernel's restart at 19.0 s. Start 1's
  grubenv after `rest` was not read (no `b.txt`): the -2 rests on `rest`'s line and on start 2's -3. Two restarts on the
  console from S0's reboot to start 2: S0's and start 1's.
- Start 2: `boot_counter=-3` before and after the check: path A (`rest` wrote in start 1). Greenboot (10.9 s): "Boot
  counter exhausted but no rollback trigger set … manual intervention required", with no "restarting the system" after it.
  Start 2 was watched for about 8 s after that line and was then restarted by hand (at 18.9 s,
  [runs/5-R1-console.txt](runs/5-R1-console.txt)).
- Three restarts by hand (R1, R2, R3; [runs/5-R1-state.txt](runs/5-R1-state.txt), [runs/5-R2-state.txt](runs/5-R2-state.txt),
  [runs/5-R3-state.txt](runs/5-R3-state.txt), their `-early.txt` and `-console.txt`): each console has one firmware start
  (`BdsDxe: loading Boot0003 "Fedora" … shimx64.efi`) and GRUB's highlighted `*TGOS (Bazzite-based) (ostree:0)`; each start
  answered ssh with a new boot id on `138bc3d2…`, reached `tgos login:`, said "manual intervention required" again, and
  greenboot's unit ended with "Failed with result 'exit-code'" and no "restarting the system". `boot_counter` was -4, -5,
  -6. Watched for about 24, 29 and at least 22 s after greenboot's line, none restarted by itself; the boot list has no
  start between the restarts by hand.

## What this does not show

- Anything on a PC.
- Step 4b, with D-176's code in both entries.
- Step 1's PCR 8 events (`grub_cmd: decrement boot_counter`), which E-273 recorded.
- In step 5, what the desktop of a version at rest offers a person; and a PC at rest whose other version is chosen by hand.
- KI-228 (no PR 225 in this build): each protected start of `c49ddf4` shows "[FAILED] Failed to start cardwired.service -
  Cardwire Daemon." on its console (for example [runs/1-S1-console.txt](runs/1-S1-console.txt)), 0.1.8's starts do not.
  cardwired's journal ("tracefs not found") was not recorded, so the tie to KI-228 rests on the build lacking PR 225.
- Power losses and resets: every restart here was clean (`systemctl reboot`, or greenboot's own), although power losses are
  D-176's main subject.
- Step 5's path B (`rest` not written in start 1, as after a power loss right after the failed check); path A was seen.
- Any count with `tgos_left`: no record holds it, so "Remember what was left" and `rest`'s `tgos_left` branch did not run.
- A control: KI-227 was not reproduced on this VM with a build without PR 219, so the check for the firmware's front page
  (`UiApp`, "Boot Maintenance Manager") was not shown to catch it.
- More than one run of each step.
