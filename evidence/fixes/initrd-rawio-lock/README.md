# E-264: the IOMMU domain type lock in TGOS's initramfs (D-129)

## The gap

On a Protected Gaming Mode start, `tgos-protected-hardening.service` removes `CAP_SYS_RAWIO` from PID 1's capability
bounding set right after the switch to the real root. Without that capability, nobody can give an IOMMU group an
identity (passthrough) domain at runtime, and a device without a driver cannot read memory past the IOMMU
([threat model R2](../../../docs/threat-model.md), [INV-13](../../../docs/security-invariants.md#inv-13)).

Root can mask that unit in the real root's `/etc` for the next start. Nothing measures `/etc`, so a remote verifier sees
only the attester's own report (PM-2), and a lying agent reports `ok`.

## The change

[D-129](../../../docs/decisions.md#d-129).

| File | Change |
|---|---|
| `image/files/usr/lib/dracut/modules.d/99tgos-pin/tgos-rawio-lock.sh` (new) | Runs on protected starts in the initrd. It writes `CapabilityBoundingSet=~CAP_SYS_RAWIO` to `/run/systemd/system.conf.d/40-tgos-initrd-rawio.conf` and runs `systemctl daemon-reexec`. It waits up to 30 s for PID 1 to answer again, then checks PID 1's `CapBnd`. If PID 1 had no capability to begin with, it does nothing. A failure fails the unit and nothing else. |
| `.../tgos-rawio-lock.service` (new) | `ConditionKernelCommandLine=tgos.mode=protected`, `DefaultDependencies=no`. Ordered before `sysinit.target`, `systemd-udevd`, udev's trigger, `dracut-cmdline`, `dracut-pre-udev`, `plymouth-start` and the switch to the real root. It is ordered after nothing but journald's socket, because it may not wait for a device: devices come from udev, which waits for it. |
| `.../tgos-measure-deployment.sh` | The deployment is measured as pinned only when bit 17 is clear in all five capability sets of every running thread (PID 1 included) and in the usermode helpers' `bset`. Kernel threads (`PF_KTHREAD`) and ended threads (Z, X) are skipped, and a set that cannot be read counts as the capability. The scan runs twice. Otherwise the script measures `tgos-deployment:unpinned:rawio` or `tgos-deployment:unpinned:rawio-holder` and logs which thread held it. |
| `.../tgos-measure-deployment.service` | `After=` also names `tgos-rawio-lock.service`. |
| `.../module-setup.sh` | Installs the script and the unit, links the unit from `sysinit.target.wants`, and adds `sleep` and `systemctl` (both also in `check()`) and the `bash` module. |

The drop needs no measurement of its own, for two reasons:

- PID 1 keeps its bounding set through the switch to the real root (execve), and a capability that left a bounding set
  comes back only with a new boot.
- Every process after the measurement descends from one that was checked.

So K-11's pass, which already needs K-10 to identify TGOS's initramfs, shows the lock. The mechanism is the one the real
root's unit has used since 0.1.x. systemd v262 drops the bounding set in `initialize_runtime` at every start of PID 1,
re-executions included (`src/core/main.c`).

## Checks (UNIT, in a cloud container on `dev` at `e361225`)

- **New tests fail on the old code:** 29 failed and 46 passed with dev's module and the new
  `tests/test_pin_initrd_scripts.py` ([old-code-new-tests.txt](old-code-new-tests.txt)). One new test,
  `test_k11_reads_the_lock_words_as_unpinned`, passes on the old code as well: K-11's pattern for unpinned words was general
  already, and the test only documents that.
- **What the tests run:** both scripts run with bash on a fake `/proc` and with a fake `systemctl` that drops the bit when
  it finds the drop-in, as systemd does.
- **Planted faults:** 28 of 28 caught after the review ([planted-faults.txt](planted-faults.txt), [tools/planted_faults.py](tools/planted_faults.py)).
- **Whole suite:** 6849 passed, 67 skipped ([suite.txt](suite.txt)).
- **`systemd-analyze verify`** (systemd 255) on the new unit: no complaint except the missing program, which exists only
  in the initrd. That says nothing about ordering cycles with the initrd's other units, which were not loaded; that there
  is none was read, not tried (review RL-8).

## Not shown

These need the lab **[UNTESTED]**:

- The drop in a real initrd.
- `plymouthd` starting without the capability.
- A protected start whose real-root unit is masked in `/etc`, with PID 1 still without the capability and K-11's word
  still pinned.
- A General start keeping the capability.
- The time the re-execution adds to the start.

K-11 is shown and not counted ([D-121](../../../docs/decisions.md#d-121)), so the remote verdict does not change yet.

## Review

A reviewer that did not write the change (Sonnet) read it with systemd v262's `main.c`. Its report is
[review/REPORT.md](review/REPORT.md), and its tests are [review/test_review.py](review/test_review.py). It confirmed these
points:

- systemd drops the bounding set at every start of PID 1, re-executions in the initrd included.
- The parsing of `stat`, `CapBnd` and `bset` is right.
- Processes started later, file capabilities, setuid programs, user namespaces and a later switch of root do not bring
  the capability back.
- The ordering has no cycle (by reading).

`capability_bounding_set_drop()` in systemd v262's `src/basic/capability-util.c` also clears PID 1's own inheritable,
permitted and effective sets (read for this record).

| Point | What was done |
|---|---|
| RL-1, medium: a group whose leader had ended was skipped, and threads were never read | Fixed: every thread in `/proc/PID/task` is read. Only ended threads (Z, X) are skipped. |
| RL-2, low-medium: a running process whose capability sets could not be read counted as clean; the scan listed the processes once | Fixed: that now counts as a holder. The scan runs twice. |
| RL-3, low-medium: only the bounding set was read | Fixed: all five sets. A permitted or effective capability is usable now, and an inheritable one comes back through a file capability at the next `execve`. |
| RL-4, low: an empty file named `CAP_SYS_RAWIO` at the repository's root | Removed. A test had run the bash script with `dash`, which read `>>` as a redirection. The tests now run each script with the shell its `#!` line names. |
| RL-5, low: a failed start did not say which process held the capability | Fixed: the unit's log names the thread. |
| RL-6, low: the test helper read the host's `/proc` if the script's `PROC=` line changed | Fixed: the helper asserts the line. |
| RL-7, low: honest holders in a real initrd | Unanswerable without the lab. The lab case records every thread's sets right after the start. |
| RL-8, low: wording | D-129 now says what K-11's pass shows: from the measurement to the end of this boot, no process gets the capability. It also says that the `pins_deployment` rule is one for the lab run (D-121 point 4 names it) and that by-id names of SATA disks may be missing in the initrd **[UNTESTED]**. This record now says that ordering cycles were checked only by reading. |


## The release thread's review of PR 178: SATA health

The release thread (which owns `image/`) found that the lock took a 0.1.8 feature from protected starts. D-056's
`tgos-disk-health.service` reads the health of SATA disks (SMART, which needs raw ATA commands and so `CAP_SYS_RAWIO`) in
the real root, just before `tgos-protected-hardening` drops the capability. With the drop in the initrd it found no
capability, logged at info level and wrote no result: the SATA warning was gone on protected starts, and KI-34 would have
turned false without anyone noticing.

The fix keeps the feature:

| File | Change |
|---|---|
| `99tgos-pin/tgos-initrd-smart.sh`, `.service` (new) | On protected starts, ordered before `tgos-rawio-lock`: for each whole disk behind the ATA layer (not USB, not NVMe, not SAS, as `ata_disks()` picks them), `smartctl --json=c -H -A -l error` with D-056's limits (8 s a disk, 12 s in all), its answer and exit status (or `timeout`) into `/run/tgos-initrd-smart`, which `/run` carries into the real root (`RuntimeDirectoryPreserve=yes`). A `smartctl` that does not end is killed and not waited for (`KillMode=process`); left waiting in the kernel, it still holds the capability when the deployment is measured, and the start is measured as unpinned (fails closed). The unit has D-056's sandbox, setting for setting. |
| `99tgos-pin/module-setup.sh` | `smartctl` in `check()` and the initramfs, smartctl's drive database where the base has it, the script and the unit, wanted by `sysinit.target`. |
| `usr/libexec/tgos/tgos-disk-health` | Without the capability, `check` reads the initramfs's answers (regular files only, no links, at most 1 MiB each) and judges them with the same rules into the same result file (`"source": "initramfs"`). A disk that the initramfs did not read is `unknown`; a damaged record (an odd exit status, no report, a report that is not JSON) is `unknown`, never `ok`. With the capability (an initramfs without the lock) it reads the disks itself, as before. |

Why the disks are there before udev: `ahci`, `libata` and `sd_mod` are built into the 0.1.8 kernel 7.3.6
(`tests/fixtures/kernel/initcalls-7.3.6-*.tsv`), and the kernel waits for its asynchronous probing
(`async_synchronize_full()` in `kernel_init()`) before it runs the initrd's init, so devtmpfs has `/dev/sdX`. A disk behind
a controller that only udev loads as a module is not read. The reads delay udev and the boot splash, by at most about
12.5 s when disks do not answer. None of this has run in a VM or on a PC **[UNTESTED]**; the lab's case (b) adds an AHCI
disk to the VM, the unit's time, `/dev/sd*` in its log and the reading in `tgos status`.

An independent reviewer (Sonnet) read the change with systemd v262's and Linux 7.3.6's source
([review-smart/REPORT.md](review-smart/REPORT.md)). Nothing high; the ordering, the directory across the switch and the
kernel's probing before init were confirmed in the source.

| Finding | Done |
|---|---|
| RS-1, low: a deeply nested report raised `RecursionError` | Caught in both readers; any report that does not read as a JSON object is `unknown`, also in the real root's own reading (before, an exit status 0 with an unreadable report was `ok`) |
| RS-2, low: `\d` took non-ASCII digits | `[0-9]`; a report whose own `smartctl.exit_status` differs from the record is `unknown` |
| RS-3, low/medium: the wall clock timed the reads | `/proc/uptime`, which a clock change does not move |
| RS-4, low: `smartctl` is required by the module | Kept: dracut refuses a module named with `--add` whose `check()` fails, and the image build stops (seen in PR 130's first CI build); the build's list of programs now names `smartctl` |
| RS-5, low: port I/O before the lock | `SystemCallFilter=~@raw-io` in the initramfs's unit and in D-056's unit |
| RS-6, RS-7, low | Timing tests now use 1 s and 3.4 s limits with more than 1 s to spare; every damaged record must be `unknown` |
| RS-8, low | KI-34 says UNIT; planted faults for `O_NONBLOCK`, `RecursionError`, Unicode digits, the report's exit status and the system-call filter |

Checks: the new tests failed 27 times on PR 178's head before the fix (`9f99adc`;
[old-code-release-review.txt](old-code-release-review.txt), together with the init-link check and the migration's log
below); 34 of 34 planted faults caught ([planted-faults-smart.txt](planted-faults-smart.txt),
[tools/planted_faults_smart.py](tools/planted_faults_smart.py)), among them USB disks read, a write command, no limit
for one disk or for all, a stuck `smartctl` waited for, a timeout written as an exit status, the reading after the lock or
on General starts, every capability, `/sys` writable, the answers removed at the switch, an exit status without a report
taken as `ok`, links followed, and the build without the init-link check.

Also from that review, in the same PR:
- Point 2: the initrd's check of the system's init (KI-152) opens `/sysroot/sbin/init`, which leads to the right file only
  while the image's links are relative. `tgos.policy.deployment.init_link_problems()` resolves both names inside the image
  and stops the build (`build.sh` section 8b) on an absolute link, a `..` above the root, a loop, or a name that does not
  lead to the regular file `/usr/lib/systemd/systemd`.
- Point 3, not in this PR: a missing object behind a library of systemd lets the exec succeed, then PID 1 dies and the
  kernel panics and waits (no `panic=`). Restarting there needs a panic timeout, which would also change how a panic in
  the session behaves; a follow-up.
- The lab (E-231 step 9): `tgos-verity-migrate` now prints line by line, so each phase has its own time in the journal.
