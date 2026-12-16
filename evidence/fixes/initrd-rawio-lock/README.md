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
| `.../tgos-measure-deployment.sh` | The deployment is measured as pinned only when no process can still change an IOMMU group's type. That means PID 1's `CapBnd`, the usermode helpers' `bset`, and every running process (except kernel threads, `PF_KTHREAD`, and zombies) lack bit 17. Otherwise the script measures `tgos-deployment:unpinned:rawio` or `tgos-deployment:unpinned:rawio-holder`. An unreadable value counts as the capability. |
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

- **New tests fail on the old code:** 15 failed and 53 passed with dev's module and the new
  `tests/test_pin_initrd_scripts.py` ([old-code-new-tests.txt](old-code-new-tests.txt)).
- **What the tests run:** both scripts run with bash on a fake `/proc` and with a fake `systemctl` that drops the bit when
  it finds the drop-in, as systemd does.
- **Planted faults:** 22 of 22 caught ([planted-faults.txt](planted-faults.txt), [tools/planted_faults.py](tools/planted_faults.py)).
- **Whole suite:** 6842 passed, 67 skipped ([suite.txt](suite.txt)).
- **`systemd-analyze verify`** (systemd 255) on the new unit: no complaint except the missing program, which exists only
  in the initrd.

## Not shown

These need the lab **[UNTESTED]**:

- The drop in a real initrd.
- `plymouthd` starting without the capability.
- A protected start whose real-root unit is masked in `/etc`, with PID 1 still without the capability and K-11's word
  still pinned.
- A General start keeping the capability.
- The time the re-execution adds to the start.

K-11 is shown and not counted ([D-121](../../../docs/decisions.md#d-121)), so the remote verdict does not change yet.
