# E-263: the fs-verity migration leaves the start alone

[D-115](../../../docs/decisions.md#d-115) pins the deployment only once its files have fs-verity. `tgos-verity-migrate`
switches it on for PCs that update from a version without it. Until E-263 it ran in the start (`multi-user.target`) and
left everything to `ostree admin post-copy`, which holds ostree's sysroot lock while it reads every object.

## What the lab saw

E-231 step 8b on `c4ebea4` (VIRTUAL, one run; [records](../../pinning/E-231/step8b/))
reported this in its records review. At the first start after the update, while post-copy held the lock:

- `bootc` calls waited for the lock. greenboot's check ran `tgos-failed-updates unfinalized` and hit its 30-second limit.
- `tuned` and a `bootc` status call were stopped with SIGABRT.
- The start ended "degraded" after about 133 s, against 27 to 29 s for the starts before and after it.

A degraded first start is the start that greenboot judges, so this blocked 0.1.9.

## The change

| File | Change |
|---|---|
| `image/files/usr/lib/systemd/system/tgos-verity-migrate.timer` (new) | Starts the service 2 minutes after boot (`OnBootSec=2min`). It is linked from `timers.target.wants`, and only runs on ostree systems. It is a timer, because ordering the service after `boot-complete.target` while `multi-user.target` wants it would be a cycle: greenboot's check runs after `multi-user.target`. |
| `image/files/usr/lib/systemd/system/tgos-verity-migrate.service` | No longer linked from `multi-user.target.wants`. `After=` now also names `boot-complete.target`, `greenboot-healthcheck.service`, `tuned.service` and `tuned-ppd.service`. Adds `MemoryHigh=512M`: above it the kernel reclaims this unit's own memory, page cache included (most of the 2.4 GB peak in step 8b was page cache). |
| `image/files/usr/libexec/tgos/tgos-verity-migrate` | New step 2, run before post-copy. The program enters a mount namespace of its own, makes `/` private and remounts `/sysroot` writable there, as ostree's own commands do. It then switches fs-verity on for each `objects/<2 hex>/*.file` itself, holding no lock. The request is ostree's (`_ostree_fsverity_enable` in ostree 2026.4: version 1, SHA-256, 4096-byte blocks, no salt), because the composefs image's digests were computed with those values. It opens each object with `O_NOFOLLOW` through directory descriptors. It skips an object that is gone (a prune), is not a regular file, is open for writing (`ETXTBSY`), or that the kernel refuses alone. Any other answer ends the walk. Post-copy then does whatever is left, with the lock, and gives each `.ostree.cfs` fs-verity last. If the namespace or the remount fails, post-copy does all of it, as before. Nothing runs at a start whose greenboot check failed (review RE263-3). |
| `image/build/build.sh` | Links the timer instead of the service. `systemd-analyze verify` also reads `tgos-*.timer`. |

Why the walk needs no lock: switching fs-verity on changes no content, and post-copy does the same to the same files. The
kernel refuses it for a file that is open for writing (`ETXTBSY`); ostree can link a new object into place before it closes
it (review RE263-2), and the walk skips such an object, which post-copy takes later. A prune that runs meanwhile removes
objects; the walk skips those (`ENOENT`).

## Checks (UNIT, in a cloud container on `dev` at `72d79ba`)

- **New tests fail on the old code:** 8 failed and 30 passed with dev's image files and the new
  `tests/test_verity_migrate.py` ([old-code-new-tests.txt](old-code-new-tests.txt)).
- **Planted faults:** 29 of 29 caught after the review ([planted-faults.txt](planted-faults.txt), [tools/planted_faults.py](tools/planted_faults.py)).
  Examples: a walk that follows links, a different hash or block size, the remount outside the namespace, no private
  propagation, a stop that is ignored, the timer not linked, the service still in the start, no memory limit, a writable
  open, a failed greenboot check ignored.
- **`systemd-analyze verify`** (systemd 255 in the container) on the service and the timer: no complaint except the
  missing `ExecStart` program, which exists only in the image.
- **A real kernel: not shown.** [tools/kernel_check.py](tools/kernel_check.py) builds an object layout on a scratch
  filesystem with fs-verity, runs the program's own walk on it, and compares the kernel's digest of each object with one
  computed for version 1, SHA-256, 4096-byte blocks and no salt. The container's kernel has no `CONFIG_FS_VERITY`, so the
  walk got `EOPNOTSUPP` on the first object and stopped, leaving the rest to post-copy, as designed
  ([kernel-check.txt](kernel-check.txt)). In a TGOS VM (E-231 step 11, VIRTUAL, on a 64 MiB ext4 scratch filesystem with
  fs-verity) it said "all checks hold" and exited 0 ([B2-kernel-check.txt](../../pinning/E-231/step11/B2-kernel-check.txt)).
- **Whole suite:** [suite.txt](suite.txt).

## Review

A reviewer that did not write the change (Sonnet) read it with ostree's and systemd's source: [review/REPORT.md](review/REPORT.md),
its tests [review/test_review.py](review/test_review.py). It found the request right (ostree's values, the struct's layout), the
walk safe against links and prunes, the remount private to the process, and no ordering cycle. Its points:

| Point | What was done |
|---|---|
| RE263-3, medium: the migration still ran at a start whose greenboot check failed | Changed, not as proposed. `Requires=boot-complete.target` would not help: greenboot 0.16.7's check is only ordered `Before=boot-complete.target`, and that target does not depend on the check's result ([its unit](../boot-counting/sources/v0.16.7-greenboot-healthcheck.service)). `Requires=` on a greenboot unit would, by `systemd.unit(5)`'s rules, start greenboot's failed check again (not tried), and that check restarts the PC or rolls back. The program asks systemd for the check's state instead and does nothing when it is `failed`. greenboot rolls back or restarts inside its check ([its source](../boot-counting/sources/v0.16.7-main.rs), `health_check`), so the case left is a failed check that leaves the PC running for the owner. The reviewer's test for its own fix keeps failing on purpose. |
| RE263-4, low: an error while listing the objects ended the program before post-copy | Fixed: the walk ends, and post-copy runs. |
| RE263-5, low: an object was opened before it was looked at | Fixed: `stat` without following links first, as ostree does, then `O_NOCTTY` on the open. |
| RE263-6, low: no test of the open mode; `EINVAL` and `EMSGSIZE` skipped | Test added (a writable open is a planted fault now). `EINVAL` and `EMSGSIZE` are about the request, which is the same for every object, so they end the walk now. |
| RE263-1, -2, -7, low: wording | D-115 and this record no longer say the lock is now held briefly (expected, not shown), say that an object can be open for writing under its final name, and say only what `MemoryHigh=` does. |

The tests after these fixes, run on the program before them (`ea8e36f`): 6 failed ([review-tests-on-ea8e36f.txt](review-tests-on-ea8e36f.txt)).

## Not shown

- On a PC. In lab VMs (E-231 step 11, VIRTUAL, on `e921e7f`, one run each of an update and an ISO install;
  [records](../../pinning/E-231/step11/README.md)) the first start was left alone: logins at 13 to 14 s, greenboot's check
  and `tuned` done by 9 to 13 s, the system `running` before the timer fired at 120 s, no `bootc` call timed out. The walk
  took 97.6 s (update) and 69.1 s (install), post-copy held the lock about 4 to 5 s, and a power-profile switch made then
  waited for it (4.9 s). During the install's walk one switch took 18.6 s while `mount` processes waited in a remount's
  `sync_filesystem` for the walk's write-back (Dirty up to 445 MB); that they are `bootc`'s is likely, not shown. The VM's
  disk uses the `none` I/O scheduler, under which `IOSchedulingClass=idle` has no effect.
- How long the walk takes on a real PC's repository. In the VM, post-copy did 245,935 objects in 7.6 minutes (E-231 B).
