# Fedora's two-minute "boot success" timer and greenboot's count of starts (KI-117, D-113, E-227)

**Level: UNIT** for the change: tests, planted faults, and systemd 255 reading the drop-in with Fedora's unit. The harm is
**THEORETICAL**: it was read in the sources and the units' text, and no login during a count has been run. Which GRUB lines write the
flags is **VIRTUAL**: it comes from the lab's event logs.

## What was found

1. **Fedora's timer.** `grub2-tools` ships `grub-boot-success.timer`, a user unit with `ConditionUser=!@system` and `OnActiveSec=2min`. It
   is enabled globally in TGOS's image: E-204 saw `systemctl --global is-enabled` say `enabled`
   ([units' text](../count-starts/vm-e204/grub-boot-success-units.txt), VIRTUAL). Its service runs
   `/usr/sbin/grub2-set-bootflag boot_success` two minutes into the user manager of any ordinary user's login: a desktop, game mode or
   ssh. `grub2-set-bootflag` is setuid root. It writes `boot_success=1` into `/boot/grub2/grubenv` through a temporary file next to it,
   and touches nothing else ([source](sources/fedora-45-grub-set-bootflag.c)). Where `/boot` is mounted read-only it cannot write.
   `bootc install` writes `ro` for `/boot` into `/etc/fstab` (bootc `main`, `crates/lib/src/install.rs`: "Ensure that we mount /boot
   readonly"). The lab VMs had a writable `/boot`: greenboot's line "/boot is already rw; no remount needed" is in the journals of E-204
   and of the 0.1.5 to 0.1.8 fallback runs (VIRTUAL). The real PC's mount was not read. *Later (E-207):* those lines come from the
   shutdown after an update was loaded and from starts after greenboot's rollback; in E-207's starts the VM's `/boot` was read-only
   (`/etc/fstab`: `ro`).
2. **The only reader in TGOS's boot menu is greenboot's count.** greenboot's `08_greenboot.cfg` counts down `boot_counter` only while
   `boot_success=0` ([sources](../boot-counting/sources/), v0.16.4 to v0.16.7). bootupd's static start of `grub.cfg` does not name the
   variable ([source](../boot-counting/sources/bootupd-main-grub-static-pre.cfg)). In the 85 event logs of TGOS's lab VMs (0.1.0 to
   0.1.8) the only GRUB commands that name `boot_success`, `boot_indeterminate`, `menu_hide_ok`, `menu_auto_hide`, `menu_show_once`
   or `boot_counter` are greenboot's two lines, `set boot_success=0` and the glued `save_env boot_success### END 08_greenboot.cfg`
   (VIRTUAL). Fedora's own menu-hiding lines appear only in the Fedora Cloud VMs of M6, before TGOS. GRUB measures a condition with
   its variables already expanded (`[ -n  -a 1 = 0 ]`), so the logs show the writers, not the readers. That the count is the only
   reader is therefore read in the sources (THEORETICAL). The fragments that bootupd adds after its static start, `user.cfg` and
   `custom.cfg` were not read; the lab VMs have neither of the last two.
3. **greenboot writes the flag itself.** A passing check writes `boot_success=1` and removes `boot_counter`. A failed check writes
   `boot_success=0` (greenboot's `grub.rs`, `set_boot_status_at`).
4. **So the timer can only stop a count.** TGOS's `tgos-failed-updates arm` (E-224, [D-112](../../../docs/decisions.md#d-112)) writes
   `boot_counter=4` and `boot_success=0` at the shutdown that loads an update. GRUB then counts the new version's starts, also those
   that never reach greenboot's check. A login of two minutes or more before greenboot's verdict writes `boot_success=1`, and GRUB does
   not count the next start. On a PC where GRUB writes `boot_success=0` at every start, that costs the count one start. On a PC with the
   glued `save_env` line ([fact 2](../boot-counting/README.md)), GRUB never writes 0, so one such login ends the count until a check
   fails. The lab VMs have that line (E-204). The model test below shows both.
5. **When it can happen.** greenboot's check starts after `network-online.target`, and TGOS's check is small: `02_watchdog.sh` only,
   because the base turns `01_repository_dns_check.sh` off (lab journals). So in a normal start greenboot decides well before a
   login is two minutes old. This was not measured on a PC (THEORETICAL). The timer comes first only when greenboot's check is stuck:
   its unit is a `oneshot` without a start timeout. It also comes first when the new version stops working after the login's two
   minutes but before the check's verdict.
6. **0.1.8 is not affected.** It has no TGOS count. greenboot's own count after a failed check writes `boot_success=0` at each failure,
   right before its restart (THEORETICAL).

## The change (`dev`, unreleased)

- `image/files/usr/lib/systemd/user/grub-boot-success.service.d/20-tgos-greenboot.conf` adds
  `[Unit] ConditionPathExists=!/usr/libexec/greenboot/greenboot`. Where greenboot's program is installed, systemd skips Fedora's
  service, and only greenboot's check writes `boot_success`. Without greenboot, the service runs as Fedora wrote it. On a PC with a
  read-only `/boot` the service now ends as skipped instead of failed at a login while `boot_success` is 0; where it is already 1 it
  also succeeded without writing before (E-207 run 1).
- `image/build/build.sh` (after the check for `20-tgos-count-starts.conf`) stops the build in these cases:
  - greenboot's program is not executable at that path;
  - greenboot's check (`greenboot-healthcheck.service`) is not `enabled` (`systemctl --root=/ is-enabled`). Then no start would pass,
    and every count would end at the fifth start;
  - a file under `/usr/lib/systemd`, `/usr/local/lib/systemd` or `/etc/systemd`, other than Fedora's unit, names `grub2-set-bootflag`
    on a line that is not a comment;
  - another drop-in for Fedora's unit is in `/usr/lib` or in `/etc/systemd/user`.

  Fedora's system unit `grub-boot-indeterminate.service` runs `grub2-editenv`, not `grub2-set-bootflag`
  ([source](sources/fedora-45-grub-boot-indeterminate.service)), so it does not trip the check. On the real base (Bazzite
  45.20261207) both image builds of PR 123 passed with the check, at 5d6f944: greenboot's program and its enabled check are there, and
  no other file names `grub2-set-bootflag` (GitHub's image checks; the build's own log was not kept).
- Not looked at: helper scripts that a unit runs, and drop-ins that a person adds later in `/etc`, `/run` or a home directory. Such a
  drop-in can reset the condition. The drop-in is a default, not a lock.

## Tests and planted faults

- `tests/test_boot_success_timer.py` has 36 tests:
  - Fedora's units as E-204 read them.
  - The drop-in's text, and that its path is greenboot's program in every saved greenboot (v0.16.4, v0.16.6, v0.16.7).
  - The flags in the lab's event logs (point 2).
  - The model of `08_greenboot.cfg` that E-224's tests use: no login, a login in the first start only, a login in every start; GRUB
    writing 0 at each start or the glued line.
  - systemd itself (`systemd-analyze --user condition`, with `SYSTEMD_UNIT_PATH`) loading Fedora's unit with the drop-in. With
    greenboot's program the condition fails; without it, or without the drop-in, it succeeds. This test is skipped where
    `systemd-analyze` is missing, as in CI.
  - build.sh's own lines run by bash in an image tree under a temporary folder, in 18 cases. `systemctl --root=... is-enabled` is the
    real one where it is installed; CI's container has none, and there a stand-in reads the same links. Where both are there, a test
    compares them (enabled, disabled, masked).
- On the code before the change (`dev` at e4595a8), 25 of the 36 fail ([output](old-code.txt)). The 11 that pass check facts in the
  sources and the model, which do not depend on the change.
- 20 planted faults ([harness](mutants.py), [output](mutants.txt)): every one caught.
- The cloud container has systemd 255; the image's systemd is newer. A real user manager running the drop-in was not used.

## Review

An independent review (Sonnet) of the first commit ([report](review.md)) said "not ready": 4 medium and 5 low findings, all answered.

| Finding | Answer |
|---|---|
| F1 (medium): the event logs cannot show the readers | Agreed. The test and the records now say "writers" (VIRTUAL) and give the reader as read in the sources (THEORETICAL); the parts of `grub.cfg` that were not read are named. |
| F2 (medium): no records | Added: this README, E-227, D-113, KI-117, and a line each in docs/status.md, image/README.md and E-224's record. |
| F3 (medium): the wording does not say that nothing was seen | The drop-in, build.sh and the records give the level. The VM case below is **[UNTESTED]**. |
| F4 (medium): Fedora's `grub-boot-indeterminate.service` might run `grub2-set-bootflag` | Read in Fedora 45's grub2: it runs `grub2-editenv - incr boot_indeterminate` ([saved](sources/fedora-45-grub-boot-indeterminate.service)). The fake image tree has it, and the real base is checked by the PR's image builds. |
| F5 (low): the regex misses indented and continued lines and some folders | Now any line that is not a comment, under `/usr/lib/systemd`, `/usr/local/lib/systemd` and `/etc/systemd`, binary files skipped. New cases: indented, continued, first word, `/usr/local`. Helper scripts are named as not looked at. |
| F6 (low): later drop-ins in `/run`, `/usr/local` or a home directory | Named in D-113 and above: a default, not a lock. |
| F7 (low): greenboot installed but its check masked or disabled | `arm` counts only after a check that passed in the same start (D-112), so a PC whose check is off never gets a count. The rest is an owner-made state: the check passes, then the owner turns it off, then the update loads within that one start. It is named in D-113 (THEORETICAL). The build now also stops if the base does not enable greenboot's check. |
| F8 (low): a silent skip; a brittle event-log test | The skip gives its reason. The event-log test is meant to fail when a new kind of flag line shows up in a TGOS log: that is when this record must be read again. |
| F9 (low): faults not planted | Planted now: the indented and first-word lines (the old regex), `/usr/local`, the check of greenboot's unit. The file mode is harmless, as the review says. |

## Not shown

- *Later, 2026-12-16:* the lab case below ran (E-207, VIRTUAL, [record](vm-e207/README.md)): A and B as expected; the VM's `/boot` is
  read-only in those starts; there, without the drop-in, the timer fails ("Read-only file system") when the flag is 0 and ends without
  writing when it is already 1.
- A login of two minutes or more during a count, in a VM or on a PC. **[UNTESTED]**. A lab case (VIRTUAL), on a dev image with this
  change, on a VM with a writable `/boot`:
  - **A:** as root, `grub2-editenv - set boot_success=0`. Log in as the lab user over ssh and stay three minutes. Then:
    - `journalctl --user -u grub-boot-success.service` should say that it was skipped because of `ConditionPathExists=!...`;
    - `grub2-editenv list` should still say `boot_success=0`.
  - **B (control):** the same on an image without the drop-in should show `boot_success=1`.
- The real PC: whether its `/boot` is writable, and whether its `grub.cfg` has other readers.
- Helper scripts that a unit runs; drop-ins that a person adds later.
