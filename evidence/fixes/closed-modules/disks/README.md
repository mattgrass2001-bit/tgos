# Disks that a program makes up, and rare file systems (E-484, E-485; D-235, D-236; KI-263, KI-264)

2026-12-22, for the version after 0.1.10.

A program without root had a way to show the kernel a disk with contents of its own choice. It is closed. A second one, which only SELinux kept shut, has a second lock now.

## The driver of virtual CD drives (KI-263)

Bazzite carries the driver `vhba` (package `kmod-vhba` 20260313) and has a line that loads it at every start (`/etc/modules-load.d/vhba.conf`). Its udev rule reads:

```
KERNEL=="vhba_ctl", SUBSYSTEM=="misc", TAG+="uaccess"
```

So every program of the person at the screen may open `/dev/vhba_ctl`. The driver is made for the virtual CD drives of CDEmu. It hands the kernel's SCSI commands to that program and takes the program's answers, and nothing in it limits the answers
to a CD drive (`vhba.c`, read). The program decides what kind of drive it is, what is on it, and whether that changes between two reads.

What then reads such a disk with root's rights: `udev` looks for a file system, `mdadm` and `lvm` start a RAID or volumes that they find on it, and `udisks2` mounts a removable drive for the person at the screen without a password
(`org.freedesktop.udisks2.filesystem-mount`, `allow_active` is `yes`). For a file as a disk (`loop-setup`) the same policy asks for the administrator's password. So `vhba` is a way around that question.

This is not a flaw that makes a program root by itself. It brings every flaw in the reading of a crafted disk within reach of every program. CDEmu is not in the image.

**What was done.** `tgos-closed-virtual-drives.conf` closes `vhba`. Bazzite's line stays: `systemd` passes over a module that a `blacklist` line names, and the PC owner's empty file `/etc/modprobe.d/tgos-closed-virtual-drives.conf` is then enough
to have the virtual drives back after a restart.

## systemd's image mounter (KI-264)

The base starts `systemd-mountfsd` when a program asks for it, and its socket `/run/systemd/io.systemd.MountFileSystem` is open to everybody (mode 0666). The service mounts a disk image for a program without root. An image that nobody signed needs
the administrator's password. Read in the source of systemd 262 (`src/mountfsd/mountwork.c`, `vl_method_mount_image`), the order is this:

1. It asks polkit for `mount-image`, which the person at the screen has without a password, or for `mount-image-privately`, which everybody has.
2. It makes a loop device of the program's file, with a scan for partitions: the kernel reads the partition table.
3. It looks at the image, and only then asks for the password.

So a program could have the kernel read a partition table that it wrote. A file system in the image is not mounted without the password.

**On TGOS SELinux stops this at step 2**, in 0.1.8 too: Fedora's policy lets the service neither open a file in the user's folders nor `/dev/loop-control`, and the program gets "Permission denied" ([both VMs](#in-a-vm)). With SELinux switched off in the
same VM the kernel read the partition table, and only then came the question for the password. The first version of this record had only read the source, and said that the way was open.

The service can do nothing for programs without root as long as the policy is like this. A later policy that repairs it would open the way without a word, and an owner may have switched SELinux off. So the socket is closed as well; that costs nothing. In the base only `systemd-nspawn`, `systemd-dissect` and other tools of systemd use the service, and only when somebody runs
them without root; Podman, Distrobox, Flatpak and Waydroid do not (their files do not name it).

**What was done.** A drop-in, `systemd-mountfsd.socket.d/50-tgos-root-only.conf`, gives the socket the mode 0600. Root's tools do not need the service. An empty file of the same name in `/etc` takes it back. The neighbours of this service that also handle disks
(`systemd-storage-block`, `systemd-storage-fs`, `systemd-importd`, `systemd-portabled`, `systemd-sysinstall`) ask for the administrator's password first, as their polkit files say.

## The build's checks

- `udev-check.py` had read the rule for `/dev/vhba_ctl` and passed it, because it only knew makers of input devices. It now knows `/dev/vhba_ctl`, `/dev/loop-control`, `/dev/ublk-control`, `/dev/zloop-control`, `/dev/nvme-fabrics` and `/dev/vduse/control`, and
  the loop devices themselves: who may write to one puts a file of their own behind it (`drivers/block/loop.c` asks for no right).
- `modules-check.py` stops a build in which `vhba` would be loaded at the start, or in which a unit or a udev rule runs `modprobe` with a closed module's name.
- `build.sh` stops if the image mounter listens at another place.

On the files of the base the first two pass with this change, and without the new file `modules-check.py` names Bazzite's line ([output](checks-on-the-base.txt), UNIT).

## Rare file systems

Whoever plugs in a stick and opens it has the kernel load the file system that the stick asks for. Any program can make the kernel load it before that, by asking to mount it; the kernel then refuses the mount but keeps the module. In E-480's VM 44
kinds of file system were asked for like this.

The kernel project's records of flaws for the modules that were closed, counted by source folder ([all folders](flaws-by-folder.txt), [program](flaws-by-folder.py)):

| Module | Records 2026 / 2025 | What it is |
|---|---|---|
| `ntfs` | 104 / 0 | the kernel's second driver for Windows disks |
| `ocfs2`, `ocfs2_dlmfs` and the parts that only they use | 90 / 8 | a disk that several servers share |
| `nilfs2` | 15 / 7 | a log of changes as a file system |
| `gfs2`, `dlm` | 11 / 6 and 6 / 1 | a disk that several servers share, and their lock manager |
| `hfs` | 4 / 5 | Macs before 1998 |
| `minix`, `ufs`, `affs`, `romfs`, `befs` | 3, 3, 2, 1, 0 / 0 | Minix, BSD and Solaris, Amiga, small images, BeOS |

Together 239 different records in 2026 and 27 in 2025. With them and `vhba` 155 modules are closed.

**Windows disks still open.** The type `ntfs` means `/usr/sbin/mount.ntfs` in the image, which is ntfs-3g, and `udisks2` tries `ntfs` and then `ntfs3` (`ntfs_drivers=ntfs,ntfs3` in the program). The kernel's module `ntfs` is used by neither.
It can still get loaded: `ujust regenerate-grub`, which Bazzite's guide names for PCs with Windows, runs os-prober as root, and that loads `ntfs`, `minix`, `hfs` and `ufs` by name. They then stay until the next restart. os-prober itself opens a Windows disk with ntfs-3g.

**What stays open, and why**

- ext4, btrfs, xfs, f2fs, FAT, exFAT, `ntfs3`, ISO 9660, UDF: game drives, sticks, SD cards, CDs and DVDs. They had more records in the two years than most of the closed ones (btrfs 162, f2fs 103, ext4 96, xfs 95, `ntfs3` 86).
- `hfsplus` (22 records): disks that a Mac wrote.
- `jfs` (16 records): somebody may have an old data disk in `/etc/fstab`. A disk in there that does not open keeps the PC from starting, unless its line has `nofail`. The same is true for the closed file systems; the [guide](../../../../docs/when-something-goes-wrong.md) says what to do
  before the update. Nobody with such a line is known.
- `squashfs`, `erofs`: images of programs and systems, also Waydroid's.
- `fuse`: a program shows a file system of its own through it by design (AppImages, network folders). It never reads a disk's format in the kernel.
- `cifs`, `nfs`, `ceph`, `9p`, `coda`, `ecryptfs`, `ubifs`, `jffs2`, `zonefs`: only root mounts them, or a stick cannot carry them.

## What a stick or a card does without a click

Read in the base, not changed, not tried:

- An SD card with ext4, btrfs, f2fs, FAT, exFAT or NTFS is checked and mounted as soon as it is in, also with the screen locked (`99-steamos-automount.rules`). So is a disk `sd*` with the name `steamgames` (`99-framework-steam-automount.rules`); where `vhba` is open, that holds for a disk that a program made up as well.
- A stick with a part of a Linux RAID is started by `mdadm --incremental`, one with LVM volumes by `lvm vgchange`.

(Changed since: the card and the disk `steamgames` wait until the PC is unlocked, [E-550](../../card-when-unlocked/README.md).)

Both are for people who move games and data between PCs. Somebody with a crafted card and a minute at the PC reaches the file systems that stay open.

## Review

An independent reviewer read the first version, which had closed only `vhba` and the file systems. It found nothing that an ordinary player loses. Its eight points, all taken in above: the way through `systemd-mountfsd`; disks in `/etc/fstab`; makers of
disks that `udev-check.py` did not know; os-prober; numbers without their source; weak checks in the VM case; modules loaded by name in units and rules; and smaller corrections.

## In a VM

On 2026-12-22, on GitHub's machines with KVM, each with the case's own output:

| Case | Image | Result |
|---|---|---|
| `disks-that-a-person-or-a-program-brings` | this change on Bazzite 45.20261221 | 28 of 28 checks ([output](vm/disks.txt)) |
| the same | 0.1.8 | 23 of 28; the five that fail are the ones that this change is for ([output](vm/disks-0.1.8.txt)) |
| the case that asks for every closed module | the image with all 155 | passed ([output](vm/modules-155.txt)) |

- `vhba` is not loaded at the start, and drives with ext4, btrfs, xfs, f2fs, FAT, exFAT, NTFS, HFS+, JFS and UDF open. On 0.1.8 `vhba` is loaded.
- With the PC owner's empty file `vhba` is loaded at the start again. A program without root then showed a disk of its own, and `udisks2` mounted it without a password (read-only, `nosuid`, `nodev`).
- `nilfs2` and `minix`, as two of the twelve, are refused until root loads them by name. On 0.1.8 both mount.
- A program that asks the image mounter is not let in ("Failed to connect"). On 0.1.8 it is let in, and SELinux refuses the service its file and `/dev/loop-control`.
- No request is known that brings 10 of the 155 modules, `vhba` among them; the other 145 came when asked for with the lines taken away, and none with the lines in place.

## Not shown

No PC has run this. What a crafted disk could do was not tried, only that a program can show one. CDEmu itself was not tried; the VM case uses a small program of its own ([virtual-drive.py](../../../../lab/virtual-drive.py)) that answers as a disk.
