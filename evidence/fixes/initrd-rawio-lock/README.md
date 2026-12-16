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

