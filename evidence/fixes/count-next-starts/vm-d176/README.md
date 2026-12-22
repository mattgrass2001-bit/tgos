# E-273's counting case again with D-176 and PR 219 (KI-227), and a single version whose check always fails (VIRTUAL)

**Level: VIRTUAL.** A lab VM (`tgos-dev`: QEMU with OVMF, Secure Boot on, a software TPM) on `dev` at `c49ddf4`, built in
the lab (build facts and [its GitHub image run](../../init-restart/vm/build/github-image-run-c49ddf4.json):
[../../init-restart/vm/build/](../../init-restart/vm/build/); the base: [../../init-restart/vm/base/](../../init-restart/vm/base/)).
`c49ddf4` contains D-176 (PR 216, `a3a18c1`) and its follow-up (PR 219, `404a616`). Run on 2026-12-22. Nothing here was seen
on a PC. The steps are [E-273's](../vm-e273/README.md), from the snapshot `c49-ready` (the build first, 0.1.8 second,
migrated, pinned), plus a new step 5. Script: [caseH.sh](caseH.sh), reviewed before the run; its header holds the
expectations as written before the run. Records: [runs/](runs/), log [runs/caseH.log](runs/caseH.log).

## The expectations that D-176 changes, and why

| Step | E-273 (before D-176) | Expected now | Why (D-176) |
|---|---|---|---|
| 1 | the count is armed at the shutdown of S1 | armed in S1 itself, right after greenboot's check; S1's shutdown adds no line | "Count early": `tgos-count-after-check.service` runs `arm-next` after the check |
| 2 | four stopped starts, then 0.1.8 | the same count; since E-372 the starts restart from the initrd (the init check), not at "Failed to execute /sbin/init" | not D-176's: E-372 is in the build |
| 3 | greenboot's rollback after four failed checks, then 0.1.8 | the same | 0.1.8 is not in `tgos_left`, so there is something better to go to |
| 4 | 0.1.8 chosen once becomes the default (a fail) | the same | D-176's limit (d): 0.1.8's own old code settles nothing |
| 5 (new) | (KI-227: at the end of greenboot's count, "UEFI Firmware Settings" at every start) | S0's shutdown clears the count; start 1 fails, greenboot sets 3, `rest` sets -2, one restart; start 2 at -3 says "manual intervention required" and does not restart; each restart by hand starts the same version at -4, -5, -6 | "Come to rest" and "the count of a single version is not started at all" |

4b (both entries with D-176's code) was not run: it needs a second build with D-176 and about 11 minutes for a switch,
and the night's time was given to the other cases.

## Results

| Step | Seen | Pass or fail |
|---|---|---|
| 5 | below | **pass** |
| 1 | S1: "the next starts of sha256:612163aefddb are counted (boot_counter=4)" at 32.9 s of S1's uptime, while S1 ran ([runs/1-S1-count.txt](runs/1-S1-count.txt)); S1's grubenv after the check: `boot_counter=4`, `greenboot_next_deployment_id` and `tgos_counted=running:sha256:612163ae…`. S2 before its check (the lab probe): `boot_counter=3`; after its check, the count armed again at 4 ([runs/1-S2-early.txt](runs/1-S2-early.txt), [runs/1-S2-grubenv.txt](runs/1-S2-grubenv.txt)) | **pass** |
| 3 | five restarts on the console: S1's reboot, then greenboot's "Boot counter is 3", "is 2", "is 1, rebooting to try again", then "Boot counter exhausted and next-deployment-id is set - initiating rollback"; then 0.1.8 (`cba976f5…`) runs ([runs/3-failing-starts.txt](runs/3-failing-starts.txt), [runs/3-restarts-starts.txt](runs/3-restarts-starts.txt)) | **pass** |
| 2 | four starts with E-372's line "the system's init /sysroot/usr/lib/systemd/systemd does not open; … then restarting", each restarting at 8.24–8.28 s, then 0.1.8 runs ([runs/2-restarts-starts.txt](runs/2-restarts-starts.txt), [runs/2-fallback-state.txt](runs/2-fallback-state.txt)) | **pass** |
| 4 | 0.1.8 chosen once (`next_entry=1`); in that start rpm-ostree's order is already 0.1.8 first, and the next start is 0.1.8 again ([runs/4-S2-state.txt](runs/4-S2-state.txt), [runs/4-S3-state.txt](runs/4-S3-state.txt)) | as expected under limit (d); the same "fail" as E-273 |

### Step 5: a single version whose check always fails

[runs/5-single.txt](runs/5-single.txt), [runs/5-grubenv.txt](runs/5-grubenv.txt), [runs/5-starts-early.txt](runs/5-starts-early.txt),
[runs/5-S0-shutdown.txt](runs/5-S0-shutdown.txt):

- 0.1.8 was removed (`ostree admin undeploy 1`; it was not pinned), leaving `138bc3d2…` (`c49ddf4`) alone. A required check
  that always fails was put in `/etc`.
- S0 (that start) had been counted after its check (`boot_counter=4`). Its shutdown: "sha256:612163aefddb is the only
  deployment: its next starts are not counted. At the end of a count GRUB starts the boot menu's second entry, which is
  "UEFI Firmware Settings" here (KI-209, D-176)".
- Start 1, before the check: `boot_success=0` only. Greenboot: the check failed, "First health check failure, setting boot
  counter to 3", a restart. Then `rest`: "sha256:612163aefddb did not pass greenboot's check, and it is the only version:
  GRUB stays with the running one (boot_counter=-2; D-176)".
- Start 2: `boot_counter=-3` before and after the check. Greenboot: "Boot counter exhausted but no rollback trigger set …
  manual intervention required", and no restart. Two restarts on the console since S0's reboot: S0's and start 1's.
- Three restarts by hand (R1, R2, R3): each started `138bc3d2…` from the first entry (`ostree=/ostree/boot.1/default/d60fdcdf…`),
  reached `tgos login:`, said "manual intervention required" again, and did not restart by itself. `boot_counter` was
  -4, -5, -6. The firmware's front page did not appear (no `UiApp` start, no "Boot Maintenance Manager"), and each had one
  restart on its console, the one by hand.

## What this does not show

- Anything on a PC.
- Step 4b, with D-176's code in both entries.
- Step 1's PCR 8 events (`grub_cmd: decrement boot_counter`), which E-273 recorded.
- In step 5, what the desktop of a version at rest offers a person; and a PC at rest whose other version is chosen by hand.
- KI-228 (no PR 225 in this build): cardwired's "tracefs not found" lines are in the protected starts' consoles (for example [runs/1-S1-console.txt](runs/1-S1-console.txt)). Its restarts were not counted.
