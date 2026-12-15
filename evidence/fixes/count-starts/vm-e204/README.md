# Counting an update's first starts, in a VM (E-204, VIRTUAL, 2026-12-15)

**PASS (31 checks).** The test used an update whose every start stopped in the emergency shell before greenboot's check. Its starts
were counted:
- the VM was reset at each of four starts;
- the fifth start ran the previous version;
- the update was listed with `"why": "count"`;
- the note for the login was of kind `count_ended`.

A second update whose health check failed got four starts and greenboot's own way back, as before. At both shutdowns
`tgos-failed-updates arm` ran right after greenboot's own `ExecStop=`, well within the unit's 15 s stop timeout. This is PR 113's chain
(E-224, [D-112](../../../../docs/decisions.md#d-112), KI-10) at a real shutdown and real starts, for the first time.

**Level: VIRTUAL**, one run in the development PC's lab; nothing on a PC.

## How it ran

- **The image:** `localhost/tgos:dev` built from `dev` at `bca03ec`, which holds PR 113 (`9054bc3`): `6638d76a…`, digest `sha256:9075451a…`
  ([dev-image-build.txt](dev-image-build.txt), [e204-build.sh](e204-build.sh)). The previous dev build (`ca69862`) is kept as
  `localhost/tgos:dev-ca69862`. The image holds the drop-in `greenboot-set-rollback-trigger.service.d/20-tgos-count-starts.conf`
  (`ExecStop=-/usr/libexec/tgos/tgos-failed-updates arm`), and greenboot is `greenboot-0.16.6-0.fc45`.
- **The test:** [lab/count-starts-test.sh](../../../../lab/count-starts-test.sh) `--from m6-protected-0.1.8 localhost/tgos:dev`
  ([e204.sh](e204.sh), [e204.log](e204.log), [vm.txt](vm.txt)). It was reviewed before its first run: five findings, all changed
  ([review-script.md](review-script.md)). The run used the script before its header comment was updated to name this run (sha256
  `9d477717…` in e204.log); only that comment changed since. It makes three images from the dev image, each with a lab label, served signed one after
  the other at `registry.tgos.lab:5000/tgos:count-test`:
  - `older`, 0.1.8;
  - `hang`, 0.1.9, a day later, with, LAB ONLY, `systemd.unit=emergency.target` in its `/usr/lib/bootc/kargs.d`;
  - `failing`, 0.1.10, two days later, which a lab-only health check in `/etc` fails.

  `tgos-dev` was reverted to `m6-protected-0.1.8`, followed the address, and ran `older`. No package was layered, so updates take
  bootc's path.

## What it showed

| Step | Seen |
|---|---|
| Before | the running `older` has the drop-in; `systemctl show greenboot-set-rollback-trigger.service`: two `ExecStop=`, greenboot's (`ignore_errors=no`) and then `arm` (`ignore_errors=yes`), `TimeoutStopUSec=15s` |
| The hang version loaded | the daily update (bootc's path) loaded 0.1.9; `tgos-update-kargs`: "45.20261207-tgos.0.1.9 already has the kernel parameters of its kargs.d (+systemd.unit=emergency.target)", so bootc itself put the argument on it |
| The shutdown that wrote it into the boot menu | greenboot (0.16.6): "Setting rollback trigger for deployment: sha256:54d55f0b…", `greenboot_next_deployment_id`, `fallback=1`, "Rollback trigger set successfully." at 22:19:45.549. Then `tgos-failed-updates` at 22:19:45.809: "the update sha256:54d55f0b4ecb is written into the boot menu now: greenboot counts its starts (boot_counter=4) …". The unit stopped at 22:19:45.814, about 1 s after "Stopping" (22:19:44.779), no timeout. Then ostree finalized the update. |
| The starts | the console showed "You are in emergency mode" four times; the test reset the VM each time (QMP `system_reset`). The fifth start reached the login prompt. |
| The fifth start | the older 0.1.8 ran; only the hang version's boot entry (`(ostree:1)` after greenboot's step) had `systemd.unit=emergency.target`, and the running start's command line did not. greenboot: "GRUB kernel fallback detected: expected deployment sha256:54d55f0b…, booted sha256:cbdd62d1…", "Deployment manager 'bootc' detected, attempting rollback", "Rollback to previous deployment completed successfully". TGOS: "version 45.20261207-tgos.0.1.9 … did not finish starting on this PC (no start passed greenboot's check before the count of starts ended), and GRUB started 45.20261207-tgos.0.1.8 …". Boot menu `*0.1.8 \| 0.1.9`. List: `0.1.9#54d55f0b4ecb`, `"why": "count"`. Note: `{"kind": "count_ended", "left": "0.1.9", "now": "0.1.8"}`. grubenv afterwards: `boot_success=1 tgos_counted=sha256:54d55f0b…` |
| The failing version | loaded by the daily update; at its shutdown greenboot set its trigger and `arm` started the count (boot_counter=4) right after it (22:23:19.960, then 22:23:20.180), no timeout. Four starts failed the lab's check; the fifth ran 0.1.8. Boot menu `*0.1.8 \| 0.1.10`. List: `0.1.10#55e2f59f7601` by greenboot, not as a count. Note: `went_back`. |
| The end | Protected Gaming Mode, `tgos status` exit 3 (`met_on_virtual_tpm`) |

**Also recorded:**
- **greenboot's fragment.** The VM's `/boot/grub2/grub.cfg` holds the lines of greenboot's `08_greenboot.cfg` (lines 72 to 92). Its
  last line is glued to the end marker: `save_env boot_success### END 08_greenboot.cfg ###`, which is fact 2 of E-177's record. The
  count worked all the same.
- **Fedora's `grub-boot-success.timer` is shipped and enabled globally.** The files are in `/usr/lib/systemd/user/`, from
  `grub2-tools`, and `systemctl --global is-enabled grub-boot-success.timer` says `enabled`. The units' text
  ([grub-boot-success-units.txt](grub-boot-success-units.txt), read from the image after the run) has `ConditionUser=!@system` and
  `OnActiveSec=2min`, then `grub2-set-bootflag boot_success`. So it runs in the user manager of any ordinary user's login of two
  minutes or more: a desktop or game-mode session, and an ssh login such as the lab's `tgos`. A `boot_success=1` makes GRUB skip the
  next start's decrement, so it ends a count. Whether it ran in the lab's ssh sessions was not looked at; the `bootc switch` session
  lasted about 9 minutes. It could not change this count: the emergency starts had no ssh, the failing starts lasted about 21 s, and
  `arm` writes `boot_success=0` at each update's shutdown.
- **The journal of the hung starts is not kept.** `journalctl --list-boots` shows the shutdown's start and the fifth start, but none
  of the four emergency starts.
- **`tgos_counted` stays.** It was still in grubenv after the count ended, without `boot_counter`. `arm` sets it again for the next
  update (its code), and `count_ended` reads it only together with `boot_counter=-1`. grubenv after case 2 was not printed.

An independent review of these records found 11 points: 10 confirmed and handled, 1 refuted ([review.md](review.md)).

## Not shown

- A PC (PHYSICAL), and greenboot 0.16.7.
- A start that hangs in another way (a kernel panic, a root file system that is not mounted, `rd.break`). Only
  `systemd.unit=emergency.target` was used.
- A login of two minutes or more (desktop, game mode or ssh) during a count, so whether `grub-boot-success.timer` ends a count early.
- The rpm-ostree path (a PC with layered packages), soft-reboot or kexec, and an update of kernel parameters only.
