# The starting point of the 0.1.8 release run, made again (2026-12-15, VIRTUAL)

The release run of 0.1.8 starts from the snapshot `m6-protected-0.1.7` of the VM `tgos-dev`. The snapshot of 2026-12-11 was lost
with the lab's old data: on 2026-12-15 the larger of the two image files on the PC's hard disk had length 0, and the list of its
pieces was gone from the disk's file table, so the lab's disk could not be put together again. The probable cause is a disk check by Windows, which the lab's READ-ME on the PC (outside the repository) warned of after the driver
fault of 2026-12-11 ([the lab's record](../../../fixes/real-pc/lab/README.md) describes that fault); this was not seen happen. The
file's length and its missing pieces were read from the disk's file table with the lab's own reader, read-only; that output is not
kept here, because it names the PC's disk. Since 2026-12-15 the lab's data lies on the
PC's SSD, in the same folder that the container mounts (no `slow-disk.sh`).

The snapshot was made again in the empty lab, as [build-and-test.md](../../../../docs/build-and-test.md#in-an-empty-lab) says,
from the code of the tag `v0.1.7` (b6a30b4) and with that commit's lab scripts:

| Step | Record |
|---|---|
| `bash lab/image-build.sh`: `localhost/tgos:dev`, 0.1.7 on Bazzite 45.20261125 (base pulled by its digest) | [rebuild.log](rebuild.log), [image-build.txt](records-of-the-v0.1.7-scripts/M4/image-build.txt) |
| `bash lab/image-iso.sh --qcow2`: the LAB disk image | [rebuild.log](rebuild.log), [artifacts.txt](records-of-the-v0.1.7-scripts/M4/artifacts.txt) |
| `bash lab/image-validate.sh create`: `tgos-dev`, with the lab's MOK shortcut | [tgos-dev-create.txt](records-of-the-v0.1.7-scripts/M5/tgos-dev-create.txt) |
| one start: Protected Gaming Mode, Secure Boot on, kernel 7.3.5-ogc3.1, no failed unit, `tgos status` MET_ON_VIRTUAL_TPM (exit 3) | [rebuild.log](rebuild.log), the part after `check-017.sh` |
| `bash lab/vm-snapshot.sh tgos-dev create m6-protected-0.1.7` | [snapshot.txt](snapshot.txt) |

The first try of the qcow2 failed: `/dev/loop3p3: Can't open blockdev` ([rebuild.log](rebuild.log)). The container's device rules
are fixed when it is made (`lab/host-container.sh start`), and since then the PC's SSD had fewer partitions, so the kernel gave
loop partitions the numbers 259:4 to 259:6, which the rules leave out. Three partitions of a small read-only image on the PC hold
these numbers now; then the lab's loop partitions got 259:7 and up, and the second try passed.

**What this does not show.** The VM runs a lab build of the 0.1.7 code (build id `dev-20261215`, image id `fc214f51e497...`), not
the image that GitHub published as 0.1.7 (`release/tested-images.json`). The old snapshot came from the 0.1.7 release run, after
an update from 0.1.6; this one is a fresh installation. The records in `records-of-the-v0.1.7-scripts/` are the files that the
v0.1.7 scripts write in place (`evidence/M4/*.txt`, `evidence/M5/tgos-dev-create.txt`); they were moved here so that the
checkout could go to the commit of the release run unchanged.

The lab's own checks on the same day: [lab-limits.txt](../lab-limits.txt) (`lab/host-container/limits.sh`: the PC's TPM, disks,
memory and NVRAM refused; KVM, loop devices, nested containers and the network work) and
[lab-test-files.txt](../lab-test-files.txt) (`lab/host-container/test-files.sh`).
