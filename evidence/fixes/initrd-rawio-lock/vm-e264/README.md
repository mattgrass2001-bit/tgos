# The audit's cases (b) to (e) for E-262, E-264 and KI-152 on dev's head cb3eb86 (VIRTUAL, 2026-12-22)

`dev`'s head **cb3eb86** (with #178: E-262's restart instead of a freeze, E-264's IOMMU domain type lock `tgos-rawio-lock`, KI-152's
init-open check, `tgos-initrd-smart`; and #180, E-265), built in the lab as `localhost/tgos:pin-cb3eb86` ([build/](build/); `dev`'s
image run on GitHub passed: [github-image-run-cb3eb86.json](build/github-image-run-cb3eb86.json)). **VIRTUAL**: the lab VM `tgos-dev`
(software TPM, Secure Boot on), switched from 0.1.8 to this build, migrated and pinned, kept as the snapshot `cb3-ready`; every case starts
from it ([base/](base/), [cb3-base.sh](cb3-base.sh)). A lab probe in the new deployment's `/etc` records each start's capability sets of
every process, kernel.panic and the panic note before greenboot's check, and the same after it ([lab-early-a.sh](lab-early-a.sh),
[lab-early-b.sh](lab-early-b.sh)). Scripts: [cb3-audit.sh](cb3-audit.sh), [cb3-boot.sh](cb3-boot.sh) (each start's facts),
[cb3-e2.sh](cb3-e2.sh) (case (e)'s second and third try), [cb3-lib.sh](cb3-lib.sh); reviewed before the run
([review-scripts.md](review-scripts.md)). Records: [runs/](runs/); first tries in [runs/try1/](runs/try1/). One run of each case, except (e): three tries.

| Case | Result | Pass or fail |
|---|---|---|
| (b) protected start with a SATA disk on AHCI | the lock (CapBnd `...ffffffff` -> `...fffdffff`, re-exec 0.43 s); plymouthd without RAWIO; `composefs-verity:`; `/dev/sda` read in the initrd; the disk-health file says `source: initramfs` | **pass** (plymouth's splash on screen not captured; `tgos status --json` has no disk part, its text output not checked) |
| (c) `tgos-protected-hardening` masked | PID 1 without RAWIO; PM-2 fail; the word still `composefs-verity:` | **pass** |
| (d) General start | PID 1 with RAWIO; `tgos-rawio-lock` and `tgos-initrd-smart` skipped by their condition | **pass** |
| (e) the object behind `/usr/lib/systemd/systemd` moved aside, protected start | "Failed to execute /sbin/init", then **a shell prompt `sh-5.3#` on the serial console**, no restart; the word, the shell's input and the put-back from General not shown | **partly** (see below) |
| E-273 case, step 1 (same build) | one protected start measured **`unpinned:rawio-holder`** ("CAP_SYS_RAWIO held by pid 1, thread 1 (systemd)") | **finding** |

## (b) a protected start with a scratch disk on an AHCI controller

`-device ich9-ahci -device ide-hd` with a 1 GiB scratch qcow2 ([runs/b-boot.txt](runs/b-boot.txt), [runs/b-early.txt](runs/b-early.txt),
[runs/b.txt](runs/b.txt)):

- **tgos-rawio-lock**: started at 1.699 s; "Reexecution requested from client PID 312 ('systemctl')" 1.710 s, "Reexecuting." 1.710 s;
  "tgos-rawio-lock: CAP_SYS_RAWIO left PID 1's bounding set (CapBnd 000001ffffffffff -> 000001fffffdffff)" and finished at 2.138 s: the
  re-exec took **0.43 s**.
- **Every process's sets early in the real root** (the probe at 6.4 s, before greenboot's check): PID 1 `CapPrm/CapEff/CapBnd
  000001fffffdffff`; every user-space process without CAP_SYS_RAWIO; the kernel's own threads (`kthreadd`, `kworker/*`, `scsi_eh_*`) keep
  the full set (`000001ffffffffff`), as kernel threads do; `/proc/sys/kernel/usermodehelper/bset` without it. No record was made inside
  the initrd itself (an `rd.break`-style hook would change the command line); the journal's lock line and the K-11 word stand for it.
- **plymouth**: `plymouth-start.service` started at 2.33 s, after the lock; `plymouthd` (PID 564) ran at 6.4 s with
  `CapBnd 000001fffffdffff`; `plymouth-quit` at 27.35 s. One screenshot is kept
  ([runs/b-screen-6s.png](runs/b-screen-6s.png), taken after the lab's wait for a kernel line that the console never prints, so long
  after the start: the login screen); the 3 s and 9 s ones (the same screen) were dropped. The splash itself on screen is not shown;
  plymouth is shown by the journal and plymouthd's sets only.
- **The word**: `tgos-deployment:composefs-verity:cfs-sha256:5b952df2...` at 3.34 s; K-11 fails, not counted (as in E-231).
- **tgos-initrd-smart**: started 1.598 s, "tgos-initrd-smart: /dev/sda read (smartctl exit status 0)" and finished at 1.699 s (**0.10 s**),
  before the lock; `/run/tgos-initrd-smart`: `started`, `sda.json` (2,793 bytes), `sda.status`, `done`; the disk health result
  `/run/tgos-disk-health/disk-health.json`: `"source": "initramfs"`, disk `sda`, verdict `ok`, exit status 0, temperature 31 °C, 1 power-on
  hour, "Read once at the start of Protected Gaming Mode, in the initramfs, before CAP_SYS_RAWIO was taken from every process". `tgos status
  --json` itself has no disk part; its text output was not checked.
- Side effects of the lock seen in the journal: `sys-kernel-debug.mount`, `sys-kernel-tracing.mount` and `sys-kernel-config.mount` were
  skipped ("unmet condition check ConditionCapability=CAP_SYS_RAWIO"): no debugfs, tracefs or configfs in Protected Gaming Mode.
- 11 SELinux denials in this start; only the count was recorded, not their kinds (those of E-265 case 3, a start of the same build with
  the same count, are TuneD's and bootc's `chcon` `mac_admin` and `wayland-session` on `home_root_t`).

## (c) tgos-protected-hardening masked, then a protected start

`systemctl mask` (a link to `/dev/null` in `/etc`), restart ([runs/c-masked-boot.txt](runs/c-masked-boot.txt), [runs/c-mask.txt](runs/c-mask.txt)):
PID 1's `CapBnd 000001fffffdffff` (no RAWIO: the lock is in the initrd and does not depend on that unit); **PM-2 fail** ("Protected Gaming
Mode enforcement not proven in force ...: /run/tgos/protected-hardening.json is missing: tgos-protected-hardening.service did not run on
this boot (masked ...)"); the verdict `not_met`; the word **still `composefs-verity:...`** (pinned). Unmasked afterwards (`static`).

## (d) a General start

`next_entry=tgos-general-0` ([runs/d-general-boot.txt](runs/d-general-boot.txt)): `tgos.mode=general`; PID 1's `CapBnd 000001ffffffffff`
(**CAP_SYS_RAWIO kept**); the usermode helpers' set full; "tgos-rawio-lock.service ... skipped, unmet condition check
ConditionKernelCommandLine=tgos.mode=protected" and the same for `tgos-initrd-smart.service` (1.609 s).

## (e) the system's init not there, then a protected start

From a General start, the ostree object behind `/usr/lib/systemd/systemd` (`objects/00/f2b218a9...file`) was moved aside, then a restart
into the default (protected) entry. Three tries ([runs/try1/](runs/try1/), [runs/e-console.txt](runs/e-console.txt),
[runs/e2-protected-console.txt](runs/e2-protected-console.txt)):

- In the first and third try the initrd went on to the switch, then "**Failed to execute /sbin/init**", and the serial console showed a
  shell prompt **`sh-5.3#`** (systemd's fallback to a shell). The start did not restart (no E-262 restart: nothing crashed); the first
  try waited 15 minutes at that prompt. The count was not read (by design it should not advance; not shown).
- The PCR 11 word of that start (expected `tgos-deployment:unpinned:init`) is **not shown**: the console does not print it, and the
  commands sent to the shell over the serial line got no answer in the third try (only a new prompt for an empty line;
  [runs/e2-shell.txt](runs/e2-shell.txt)), so neither the word nor the put-back "from General" was done. The second try's wait read the
  General start's own shutdown as the result (fixed in the third).
- The object came back with the snapshot; the next protected starts of the other cases were pinned (`composefs-verity:`).

**A finding**: with the system's init missing, a protected start ends at a shell prompt on the VM's serial console instead of restarting.
That the shell takes input, and as root, was **not shown** (typed commands got no answer); if it does, someone at the console would have
a shell with the protected command line. Whether K-11 shows it (the `unpinned:init` word) is not shown. A PC's console was not tried.

## A finding from the E-273 case on the same build: `unpinned:rawio-holder`

In the E-273 case's step 1 (`evidence/fixes/count-next-starts/vm-e273/` on the branch
`wip/lab-count-next-starts-2026-12-16`), one counted protected start measured **`tgos-deployment:unpinned:rawio-holder`**:
"tgos-measure-deployment: CAP_SYS_RAWIO held by pid 1, thread 1 (systemd)" at 3.17 s; the lab probe at 6.0 s found PID 1 without the
capability. Every other protected start of this build whose word was recorded (the base, the E-273 case's 1-S1, 2-S1, 3-S1, 4-S1,
4b-S1 to S3, and here (b) and (c)) measured `composefs-verity:`. In this start the lock had not taken effect by 3.17 s (in case (b) it was
done at 2.14 s); whether it ran late or not at all is not shown: its `tgos-rawio-lock` journal was not recorded. A race between the
lock's re-exec and the measurement, or a torn read of `/proc/<pid>/status`, is a hypothesis (dev's E-370, #201, treats the latter).

## Not shown

The word of case (e); that (e)'s shell takes input as root; the count in (e); the put-back from General in case (e); plymouth's splash on
screen; `tgos status`'s text output on the disk; the kinds of (b)'s SELinux denials; a record inside the initrd itself; why one start
measured `rawio-holder`; a PC; a real SATA disk; the NVIDIA image.

An independent review of these records found 13 points over this folder and its sibling, all acted on ([review](review-records.md)).
