# E-263: the fs-verity migration leaves the start alone

[D-115](../../../docs/decisions.md#d-115) pins the deployment only once its files have fs-verity. `tgos-verity-migrate`
switches it on for PCs that update from a version without it. Until E-263 it ran in the start (`multi-user.target`) and
left everything to `ostree admin post-copy`, which holds ostree's sysroot lock while it reads every object.

## What the lab saw

E-231 step 8b on `c4ebea4` (VIRTUAL, one run; records on the lab branch `wip/lab-pinning-e231-2026-12-16`, to be merged)
reported this in its records review. At the first start after the update, while post-copy held the lock:

- `bootc` calls waited for the lock. greenboot's check ran `tgos-failed-updates unfinalized` and hit its 30-second limit.
- `tuned` and a `bootc` status call were stopped with SIGABRT.
- The start ended "degraded" after about 133 s, against 27 to 29 s for the starts before and after it.

A degraded first start is the start that greenboot judges, so this blocked 0.1.9.

## The change

| File | Change |
|---|---|
| `image/files/usr/lib/systemd/system/tgos-verity-migrate.timer` (new) | Starts the service 2 minutes after boot (`OnBootSec=2min`). It is linked from `timers.target.wants`, and only runs on ostree systems. It is a timer, because ordering the service after `boot-complete.target` while `multi-user.target` wants it would be a cycle: greenboot's check runs after `multi-user.target`. |
| `image/files/usr/lib/systemd/system/tgos-verity-migrate.service` | No longer linked from `multi-user.target.wants`. `After=` now also names `boot-complete.target`, `greenboot-healthcheck.service`, `tuned.service` and `tuned-ppd.service`. Adds `MemoryHigh=512M`: the page cache the first run fills (most of the 2.4 GB peak in step 8b) is taken back from this unit first. |
| `image/files/usr/libexec/tgos/tgos-verity-migrate` | New step 2, run before post-copy. The program enters a mount namespace of its own, makes `/` private and remounts `/sysroot` writable there, as ostree's own commands do. It then switches fs-verity on for each `objects/<2 hex>/*.file` itself, holding no lock. The request is ostree's (`_ostree_fsverity_enable` in ostree 2026.4: version 1, SHA-256, 4096-byte blocks, no salt), because the composefs image's digests were computed with those values. It opens each object with `O_NOFOLLOW` through directory descriptors. It skips an object that is gone (a prune), is not a regular file, is open for writing (`ETXTBSY`), or that the kernel refuses alone. Any other answer ends the walk. Post-copy then does whatever is left, with the lock, and gives each `.ostree.cfs` fs-verity last. If the namespace or the remount fails, post-copy does all of it, as before. |
| `image/build/build.sh` | Links the timer instead of the service. `systemd-analyze verify` also reads `tgos-*.timer`. |

Why the walk needs no lock: ostree writes an object under a temporary name and renames it into place whole, so no object
is open for writing under its final name. Switching fs-verity on changes no content, and post-copy does the same to the
same files. A prune that runs meanwhile removes objects; the walk skips those (`ENOENT`).

## Checks (UNIT, in a cloud container on `dev` at `72d79ba`)

- **New tests fail on the old code:** 8 failed and 30 passed with dev's image files and the new
  `tests/test_verity_migrate.py` ([old-code-new-tests.txt](old-code-new-tests.txt)).
- **Planted faults:** 21 of 21 caught ([planted-faults.txt](planted-faults.txt), [tools/planted_faults.py](tools/planted_faults.py)).
  Examples: a walk that follows links, a different hash or block size, the remount outside the namespace, no private
  propagation, a stop that is ignored, the timer not linked, the service still in the start, no memory limit.
- **`systemd-analyze verify`** (systemd 255 in the container) on the service and the timer: no complaint except the
  missing `ExecStart` program, which exists only in the image.
- **A real kernel: not shown.** [tools/kernel_check.py](tools/kernel_check.py) builds an object layout on a scratch
  filesystem with fs-verity, runs the program's own walk on it, and compares the kernel's digest of each object with one
  computed for version 1, SHA-256, 4096-byte blocks and no salt. The container's kernel has no `CONFIG_FS_VERITY`, so the
  walk got `EOPNOTSUPP` on the first object and stopped, leaving the rest to post-copy, as designed
  ([kernel-check.txt](kernel-check.txt)). The lab is asked to run the tool in a TGOS VM **[UNTESTED]**.
- **Whole suite:** [suite.txt](suite.txt).

## Not shown

- That greenboot's check, `tuned` and `bootc` no longer time out at the first start after the update, and how long
  post-copy still holds the lock. The lab repeats step 8b's timing on this change's build **[UNTESTED]**.
- How long the walk takes on a real PC's repository. In the VM, post-copy did 245,935 objects in 7.6 minutes (E-231 B).
