# KI-186 in a lab VM: an update on a PC with an added package is taken back by greenboot (VIRTUAL)

**Level: VIRTUAL.** A lab VM (`tgos-dev`: QEMU with OVMF, Secure Boot on, a software TPM). Run on 2026-12-22. Nothing here
was seen on a PC.

The fix under test is PR 195 (`0abbaae`, D-162). On a PC with a layered package, greenboot's own handler cannot read
`rpm-ostree status`, so it names no deployment to go back to. `tgos-failed-updates arm` then sets greenboot's trigger
itself at the shutdown that loads the update. The `arm` that matters runs in the **older** version, at its shutdown.
So the older version must contain PR 195.

## The three runs

| Run | Older version | Update | Result |
|---|---|---|---|
| 1 ([run-1-paused/](run-1-paused/)) | `cb3eb86` + `hello` | `c0e5c10` | Stopped after the update's first start answered (03:39:04) by the owner's pause (the stop time was not recorded); not used |
| 2 ([run-2-older-without-pr195/](run-2-older-without-pr195/)) | `cb3eb86` + `hello` | `c0e5c10` | The older version has no PR 195. The fault itself shows: no rollback, "manual intervention required" |
| 3 ([run-3/](run-3/)) | `c0e5c10` + `hello` (from the snapshot `c0e-ready`) | `f5dfe0e` | The fix: greenboot's own rollback after four starts |

Both builds were made in the lab from `dev` (`c0e5c10`: [../../status-torn-reads/vm/build/](../../status-torn-reads/vm/build/);
`f5dfe0e`: [build-f5dfe0e/](build-f5dfe0e/), [its GitHub image run passed](build-f5dfe0e/github-image-run-f5dfe0e.json)).
Both contain PR 195; `cb3eb86` does not. Every build of `dev` carries the version label `45.20261207-tgos.0.1.8`.

The script is [caseC.sh](caseC.sh) (run 3's form: `FROM=c0e-ready SHA=f5dfe0e… RUNL=run3`). Its steps:

1. `rpm-ostree install hello`, then a restart.
2. The update is served signed by the lab registry as `registry.tgos.lab:5000/tgos:devf5dfe0e`, and loaded with
   `rpm-ostree rebase ostree-image-signed:docker://…` (bootc refuses a system with layered packages).
3. A required greenboot check is put in `/etc`. It fails only when the deployment's checksum is the staged one.
4. A 2-minute wait, then `systemctl poweroff`.
5. Starts until the older deployment runs again. A lab probe in `/etc` records grubenv before greenboot's check at every
   start (`lab-early-a`).

## Run 3: the fix (`c0e5c10` → `f5dfe0e`)

- The staged deployment is `1c3d03a9e4f9…`. bootc and rpm-ostree name the same checksum
  ([run-3/C2-staged.txt](run-3/C2-staged.txt)).
- The shutdown's journal ([run-3/C2-shutdown-journal.txt](run-3/C2-shutdown-journal.txt)):
  - greenboot: "System detected as rpm-ostree (status.booted.image is null or absent)", "Error parsing rpm-ostree
    status", "No staged deployment found; nothing to do."
  - `tgos-failed-updates`: "an update is loaded, but greenboot's trigger names none (greenboot could not ask rpm-ostree?):
    set here for 1c3d03a9e4f95dd9e4c, as bootc names it (KI-186, D-162)"
  - then "the update 1c3d03a9e4f95dd9e4c is written into the boot menu now: greenboot counts its starts (boot_counter=4)".
  - Both lines: [run-3/C2-arm.txt](run-3/C2-arm.txt).
- The update's first start, before greenboot's check ([run-3/C3-journals.txt](run-3/C3-journals.txt)):
  `greenboot_next_deployment_id=1c3d03a9…` (the staged checksum), `fallback=1`, `boot_counter=3`. The task expected 4, the number `arm` wrote. The probe reads grubenv after GRUB's
  menu script has run; that GRUB takes one off at each start is inferred from `tgos-failed-updates` (the comment on
  `08_greenboot.cfg`) and from the counts 3, 2, 1, 0 over the four starts. GRUB's own output was not recorded.
- Greenboot disarmed GRUB's fallback ("Kernel booted successfully, disarming GRUB fallback before healthchecks"). Then the
  lab check failed, and greenboot said "Boot counter is 3, rebooting to try again".
- Starts 2 and 3 of the update: `boot_counter` 2 and 1, "rebooting to try again".
- Start 4, at `boot_counter=0`: "Boot counter exhausted and next-deployment-id is set - initiating rollback", "Deployment
  manager 'rpm-ostree' detected, attempting rollback", "Rollback successful".
- The next start is the older deployment `6f8beb8f…`. Greenboot: "FALLBACK BOOT DETECTED! Default rpm-ostree deployment has
  been rolled back". Its check passed. `tgos-failed-updates` lists the update (`tgos:devf5dfe0e`, `sha256:234923bb…`) as
  failed. rpm-ostree's order is now the older version first and the update second ([run-3/C3-fallback-state.txt](run-3/C3-fallback-state.txt)).
- "GRUB kernel fallback detected": 0 times in the first start. It took 1 min 42 s from the update's first start (05:39:04) to the
  older version's (05:40:46).

The shutdown that ended step 1 (`hello` installed) also loaded a new deployment on a PC with a layered package, and
`arm` set the trigger for it in the same way (start `0c2be107` in [run-3/C3-journals.txt](run-3/C3-journals.txt)).

## Run 2: the fault, with an older version that has no PR 195

The same steps with `cb3eb86` + `hello` as the older version ([run-2-older-without-pr195/C3-per-start.txt](run-2-older-without-pr195/C3-per-start.txt)):

- At the shutdown, greenboot again named no deployment. The old `tgos-failed-updates` said: "an update is loaded, but
  greenboot's trigger names none: its starts are not counted".
- The update's first start had no `boot_counter`, no `greenboot_next_deployment_id` and no `fallback`. Greenboot said
  "First health check failure, setting boot counter to 3" and restarted.
- Starts 2 and 3: "Boot counter is 2 / 1, rebooting to try again".
- Start 4, at `boot_counter=0`: "Boot counter exhausted but no rollback trigger set (neither greenboot_next_deployment_id nor
  greenboot_rollback_trigger) - manual intervention required". getty started, and the VM stayed in the failed update.

The script stopped run 2 at its 30-minute wait for the older version, before it kept the journals. I kept them by hand
with the same commands while the VM still ran (the `C3-*` files; `C3-per-start.txt` is a summary of each start). Since
then `caseC.sh` keeps its records when no rollback comes.

That is KI-186 as it was reported, seen in a VM. It is the "before" case for run 3.

## What this does not show

- Nothing about a PC. Every start here is a VM's.
- `ostree admin --print-current-dir`, which the lab check uses, names the staged deployment while the older version is
  still running. So the check also fails if it is run by hand in the older version after the update is loaded
  ([run-3/C2-check.txt](run-3/C2-check.txt): "in this deployment: rc=1"). Greenboot did not run it then. After the
  rollback, the older version is first again and the check passed.
- One layered package (`hello`) only, and a check that fails at once. A start that stops before greenboot's check is
  E-273's case (`evidence/fixes/count-next-starts/vm-e273/`).
- The version label is the same for both builds, so the failed update is named by its address and digest.
