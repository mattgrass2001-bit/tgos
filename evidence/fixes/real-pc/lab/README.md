# The test lab on the project lead's PC, under TGOS itself (2026-12-11, E-066)

Until 0.1.7 the lab ran in WSL on Windows. The PC now runs TGOS, whose `/usr` is read-only and which people use every day, so the lab runs in one container with systemd (Fedora 45,
[Containerfile](../../../../lab/host-container/Containerfile)). Nothing is installed on the PC. Everything that `lab/*.sh` needs works there: virtual machines with KVM, Secure Boot and software
TPMs, image and ISO builds, loop devices, and containers inside the container.

```
sudo lab/host-container.sh build                      # once
sudo lab/host-container.sh start /var/srv/tgos-lab    # a folder for all lab data, 100 GB or more free
sudo lab/host-container.sh run lab/vm-start.sh tgos-dev
sudo lab/host-container.sh stop
```

## What it can reach on the PC

[limits.txt](limits.txt), made by [limits.sh](../../../../lab/host-container/limits.sh): the container cannot open the PC's disks, Windows' partition, the PC's TPM, its memory or its firmware's
NVRAM, not even through device nodes that it makes itself, and neither can a privileged container inside it. `/sys` is read-only. This protects against a mistake in a test script. It does
not protect against hostile software: root in this container has every capability, and the kernel is the PC's own.

The PC stays in Protected Gaming Mode while the lab runs. No lockdown, IOMMU or sysctl setting had to change.

## It builds the same image

0.1.7, built here from its tag, has the image id of the release, `fee3ac3cc4b3…` ([the release's build record](../../../M4/0.1.7/desktop/image-build.txt)). So a third place (after the WSL lab and
GitHub) gives the identical image, this one with another kernel and another file system. From `main` the id differs, because `image/installer/shared-efi.ks` came after the tag.

The [quick start](../../../../README.md#quick-start-lab) of the README ran in the empty lab as it is written there, in under two minutes ([log](quick-start.txt)).

The unit tests of `main` (9fbe38f): 1,748 pass, 5 are skipped. Two of the five cannot run in a container (the file systems under `/proc/sys` are read-only there), one needs `CAP_SYS_RAWIO`,
which Protected Gaming Mode takes from every process of this PC, one needs the unpacked kernel, one never applies. Four other tests need distribution packages:
[test-files.sh](../../../../lab/host-container/test-files.sh) fetches them and checks their SHA-256 and signatures.

## What went wrong on the way

| What happened | Cause | Now |
|---|---|---|
| `podman build` failed | it puts an overlay under `/var/tmp`, which lay on the container's own overlay | `/var/tmp` is a folder of the lab's disk |
| The lab's network was gone for about 40 seconds at a time | podman outside and inside both use 10.88.0.0/16, so the gateway's address existed twice as soon as a container ran inside | the inner one uses 10.91.0.0/16; `limits.sh` tests it for a minute |
| `losetup` failed now and then | a loop device that the PC used when the container started is not allowed in it; freed later, it is the first one that `losetup -f` finds | start the container again, or keep that number busy on the PC |
| The lab started on an empty folder of the system's SSD | its disk was not mounted, and the script went on | `start` refuses a folder with less than 100 GB free |
| Images took far too long on the hard disk (8 to 45 MB/s) | the SSD cache in front of it stops emptying itself while anything is written past it, so under load it stays full; and the kernel takes the loop device for an SSD and keeps its queue short | [slow-disk.sh](../../../../lab/host-container/slow-disk.sh) sets both: 90 to 128 MB/s |
| Writing many small files stayed slow (4 MB/s while `bootc` filled a disk image) | each asks for a flush, and one took 6 ms | the lab's disk skips them: 44 MB/s. A power failure can now cost lab data, all of which can be made again |
| After 3.5 hours every access to the lab gave an I/O error | its disk image was a sparse file on the PC's NTFS hard disk and lay in 230,000 pieces by then. NTFS allows 256 KB for the list of a file's parts; this list had 712 KB, and the kernel's NTFS driver gave up, later even for reading | nothing was lost: the places of the file were read from the disk's file table and given to the device mapper, without the NTFS driver, and the file system in it had no fault (`xfs_repair -n`). [slow-disk.sh](../../../../lab/host-container/slow-disk.sh) now makes files that take all their space from the start, and on NTFS it works on their places on the partition while the disk is unmounted |
