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

The case `an-update-while-the-files-get-fs-verity` of [lab/edge-cases.py](../../../lab/edge-cases.py), on GitHub's machines. Both runs, on the old code and with the fix,
are under way; their output comes here before this change is merged.

## Not shown

- A PC (PHYSICAL).
- The build that the project publishes: the VM ran the newest developer build with this branch's files over it (`lab/github/this-checkout.sh`).
- ext4: the lab's PC has btrfs.
