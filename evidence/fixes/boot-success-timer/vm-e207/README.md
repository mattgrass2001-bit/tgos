# E-207: Fedora's boot-success timer with and without TGOS's drop-in, in a lab VM (KI-117, D-113, E-227, VIRTUAL)

The lab case that E-227's record names ([record](../README.md), "Not shown"). Level: **VIRTUAL**: three runs in the lab VM `tgos-dev`,
reverted to its snapshot `m6-protected-0.1.8` before each run. The cases that count are run 2's A and B and run 3's B-ro, one run each.
**A: 6 of 6 checks, B: 6 of 6, B-ro: 5 of 5.**

## The images and the VM

- **With the drop-in:** `localhost/tgos:pr123-587ee61`, built by `lab/image-build.sh` from PR 123's head 587ee61 before it was merged
  ([e207-build.sh](e207-build.sh), [e207-build.log](e207-build.log)). PR 123 was then merged into `dev` as 9eb0c77, with the same
  drop-in and the same lines in `image/build/build.sh` (`git diff 587ee61 9eb0c77` of both files is empty). The drop-in in the image:
  `[Unit]` / `ConditionPathExists=!/usr/libexec/greenboot/greenboot`.
- **Without it (the control):** `localhost/tgos:dev-bca03ec`, the dev build of bca03ec (E-204's).
- Both have greenboot 0.16.6 (`/usr/libexec/greenboot/greenboot`), grub2-tools 2.12-83 and Fedora's timer unchanged:
  `ConditionUser=!@system`, `OnActiveSec=2min`, enabled for all users (`systemctl --global is-enabled`: `enabled`).
- The VM followed each image from the lab registry (`registry.tgos.lab:5000/tgos:e207-a` and `:e207-b`, signed with the lab's update
  key, the same way as `lab/count-starts-test.sh`), with `bootc switch` and a restart. The script checks the booted digest after every
  restart. The lab user `tgos` has no linger.
- **`/boot` in this VM is read-only:** its `/etc/fstab` line is `UUID=... /boot auto ro 0 0` (as `bootc install` writes it), and
  `findmnt` says `ro,relatime`. greenboot remounts it read-write for its own writes. The development PC is the same: its greenboot lines
  say "Initial /boot mount state: ro", "Remounting /boot as rw for operation" (E-205,
  [greenboot.txt](../../first-start-report/baseline-0.1.7/raw/greenboot.txt)).

## How a case runs ([e207.sh](e207.sh), reviewed before its first run: [review-script.md](review-script.md))

As root over ssh: `mount -o remount,rw /boot`, `grub2-editenv - set boot_success=0`, and for B-ro `mount -o remount,ro /boot` again.
Then 40 s without a login, so that the lab user's manager stops. Then one ssh login of the lab user that stays 200 s. Its first lines
show the timer waiting with no earlier trigger and `boot_success=0`. After 200 s it shows the timer's last trigger, the service's state,
`journalctl --user -u grub-boot-success.service --since <the login>` and `grub2-editenv list`. Afterwards `boot_success` is set back to
greenboot's value (1) and `/boot` is read-only again.

## What was seen

| Case | Image | `/boot` during the login | The timer | The service (its journal in this login) | `boot_success` before, after |
|---|---|---|---|---|---|
| **A** ([run 2](e207-run2-stopped.log)) | drop-in | rw | fired 03:31:57 | **"grub-boot-success.service - Mark boot as successful skipped, unmet condition check ConditionPathExists=!/usr/libexec/greenboot/greenboot"**; `ConditionResult=no` | **0, 0** |
| **B** ([run 2](e207-run2-stopped.log)) | control | rw | fired 03:38:40 | "Starting ...", **"Finished grub-boot-success.service - Mark boot as successful."**, `Result=success` | **0, 1** |
| **B-ro** ([run 3](e207-run3-bro.log), [e207-bro.sh](e207-bro.sh)) | control | ro | fired 13:36:30 | **`grub2-set-bootflag[3365]: Creating tmpfile failed: Read-only file system`**, "Failed to start grub-boot-success.service", exit status 1 | **0, 0** |

So, in a VM:
- The drop-in does what D-113 says: the service is skipped where greenboot is installed, and the flag stays as it was.
- Without the drop-in, the timer writes `boot_success=1` two minutes into an ssh login, when `/boot` is writable. That is KI-117's harm,
  seen for the first time.
- With `/boot` read-only, as `bootc install` mounts it in this VM and on the development PC, the timer cannot write at all: it fails
  each time (a failed user unit). So on such a PC KI-117 can happen only while `/boot` is read-write, for example while greenboot's own
  remount lasts.

## The runs that did not count

- **Run 1** ([e207-run1.log](e207-run1.log), [e207-run1.sh](e207-run1.sh)): RESULT FAIL, 13 of 17, because the script did not know that
  `/boot` is read-only. `grub2-editenv` could not write 0 ("Read-only file system"). The rest was seen all the same: the drop-in's skip
  line, and the control's "Finished". In the control `boot_success` was 1 before and after, so that check showed nothing.
- **Run 2** stopped in case B-ro at 03:43 UTC, when the owner needed the PC (the trap stopped the VM; RESULT "stopped early"). Cases A
  and B of run 2 had ended. Run 3 ran case B-ro alone at 13:33 UTC, with the same functions.

## Not shown

- A PC (PHYSICAL), and a desktop or game-mode login instead of ssh.
- A login during an actual count of starts (`boot_counter` set by `arm` or by greenboot), and whether a read-write `/boot` lasts long
  enough on a PC for the timer to meet it (greenboot remounts it read-write only for its own writes).
- The read-only case with the drop-in (there the service is skipped before it could fail).
