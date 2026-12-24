# A deployment is pinned only once every file of it has fs-verity (E-455, D-214, KI-254)

## The fault

`tgos-verity-migrate` gives the files of a PC that updates from a version before [D-115](../../../docs/decisions.md#d-115) fs-verity. It sets ostree's
`ex-integrity.fsverity = maybe`, walks over the repository's objects, and runs `ostree admin post-copy`, which does the composefs images last. The initramfs
(`tgos-pin-config`) required fs-verity as soon as the image of the deployment had it.

With that setting ostree gives fs-verity to every file that it writes, and so to the image of every new deployment. A deployment shares its unchanged files with the versions
before it. If the walk has not reached them yet, the image has fs-verity and they do not, and a start that requires it cannot open them.

It was found in VMs on GitHub's machines (E-453): updates that work were lost now and then, in cases that load an update soon after the first start.

## The change

| File | What |
|---|---|
| `image/files/usr/libexec/tgos/tgos-verity-migrate` | Marks a deployment (sticky bit of its `.ostree.cfs`) that was there before a walk which then saw every object with fs-verity. Looks at every deployment, not only the running one |
| `image/files/usr/lib/dracut/modules.d/99tgos-pin/tgos-pin-config.sh` | Requires fs-verity only with lsattr's `V` and the mark |
| `image/files/usr/lib/systemd/system/tgos-verity-migrate.path` (new) | Starts the service when an update is loaded, so that its first start is pinned |
| `image/build/build.sh` | Links the path unit into `paths.target.wants`; `systemd-analyze verify` reads it |

## UNIT

- `tests/test_verity_migrate.py` has a model of a repository in real files: an updater keeps the setting that it read when it began, as ostree does. 200 random histories load, remove and
  reuse deployments and restart the PC at any moment of the program. After each run, every start that would require fs-verity finds it on every file. With the old rule the
  model shows the fault (`test_an_update_that_comes_before_a_stopped_migration_is_finished_starts`).
- `tests/test_pin_initrd_scripts.py` runs `tgos-pin-config.sh` in sh, bash and dash with every kind of image. It fails on the old script (fault "old rule" below).
- [planted-faults.txt](planted-faults.txt): 16 of 17 planted faults are noticed ([tools/planted_faults.py](tools/planted_faults.py)). The one that is not, opening a linked image, is caught
  before by `images()`, which takes regular files only.

## VIRTUAL

The case `an-update-while-the-files-get-fs-verity` of [lab/edge-cases.py](../../../lab/edge-cases.py), on GitHub's machines. It starts the migration, kills it after two
seconds, restarts, loads an update that works, and restarts again.

**Before the fix** (`tgos-dev` build of `565a0e2`, [output](vm/before-the-fix.txt)): the update's image has fs-verity, and 42,665 of its files have none. No start of the update wrote a
line to the journal. The PC came back in the version before, and the update was listed as failed. `tgos-verity-migrate`, started by hand there, then said that all was done, while 27,716 files
of the repository had no fs-verity: greenboot's way back had changed the order of the boot menu in that start, so ostree's link for the running version led to the
update, whose image had fs-verity. The new program looks at every deployment, so it does not matter which one the link names.
What else such a start can look like, a wait for a device or emergency mode, is in [fixes/zram-wait](../zram-wait/README.md) (E-590).

The PC's own preparation shows how easily it happens: two ordinary starts, each restarted once its check had passed, left the migration half done (96,731 of 172,259 files without
fs-verity).

**With the fix** (the newest developer build with this branch's files over it, commit `d29a0c50`, [output](vm/with-the-fix.txt)), 13 of 13 checks:

- The same stopped migration: 72,217 files without fs-verity. The update's image has it, and no deployment has the mark. The update started, and greenboot's check passed.
- The program then gave the rest fs-verity in 1 min 53 s and marked both deployments. The start after it was pinned: `composefs with fs-verity required on this start`, measured as
  `composefs-verity`.
- A second update was loaded. The path unit's run marked it, 40 seconds after the update was ready, and its **first** start was pinned.
- The program was not started during the shutdown before that start, and SELinux refused nothing about the mark.

**On the published developer build** `6525fdd9`, the first one with the fix, the same 13 checks passed ([output](vm/with-the-fix-published-build.txt)), and again on `d6b0eb74`, the first one with the version 0.1.9 ([output](vm/with-the-fix-0.1.9-build.txt)).

Two cases that had lost a good update before were run again with the fix. An update that is loaded and waits through three sleeps now starts
([before](../../update-recovery-edges/out/vm/sleep-with-a-loaded-update-before.txt), [now](../../update-recovery-edges/out/vm/sleep-with-a-loaded-update.txt)), and so does the first update after a
month without the internet ([output](../../update-recovery-edges/out/vm/a-month-without-the-internet.txt)). An update that never starts, with power losses at random moments of its starts and of the way back, still ends in the version before, five rounds of five
([output](../../update-recovery-edges/out/vm/cuts-with-a-broken-update.txt)).

## Not shown

- A PC (PHYSICAL).
- ext4: the lab's PC has btrfs.
