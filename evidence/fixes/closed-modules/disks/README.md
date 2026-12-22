# Disks that a program makes up, and rare file systems (E-484, D-235, KI-263)

2026-12-22, for the version after 0.1.9.

## A disk from a program without root

Bazzite carries the driver `vhba` (package `kmod-vhba` 20260313) and has a line that loads it at every start (`/etc/modules-load.d/vhba.conf`). Its udev rule reads:

```
KERNEL=="vhba_ctl", SUBSYSTEM=="misc", TAG+="uaccess"
```

So every program of the person at the screen may open `/dev/vhba_ctl`. The driver is made for the virtual CD drives of CDEmu. It hands the kernel's SCSI commands to that program and takes the program's answers, and nothing in it limits the answers
to a CD drive (`vhba.c`, read). The program decides what kind of drive it is, what is on it, and whether that changes between two reads.

What then reads such a disk with root's rights: `udev` looks for a file system, `mdadm` and `lvm` start a RAID or volumes that they find on it, and `udisks2` mounts a removable drive for the person at the screen without a password
(`org.freedesktop.udisks2.filesystem-mount`, `allow_active` is `yes`). For a file as a disk (`loop-setup`) the same policy asks for the administrator's password. So `vhba` is a way around that question.

This is not a flaw that makes a program root by itself. It brings every flaw in the reading of a crafted disk within reach of every program. CDEmu is not in the image.

**What was done.** `tgos-closed-virtual-drives.conf` closes `vhba`. Bazzite's line stays: `systemd` passes over a module that a `blacklist` line names, and the owner's empty file `/etc/modprobe.d/tgos-closed-virtual-drives.conf` is then enough
to have the virtual drives back after a restart. `image/build/udev-check.py` had read the rule and passed it, because it only looked for makers of input devices. It now looks for `/dev/vhba_ctl` and `/dev/loop-control` too, and
`modules-check.py` stops a build in which `vhba` would be loaded at the start. Both were run on the real files of the base: with the change they pass, without the new file `modules-check.py` names the line (UNIT).

## Rare file systems

Whoever plugs in a stick and opens it has the kernel load the file system that the stick asks for. Any program can make the kernel load it before that, by asking to mount it; the kernel then refuses the mount but keeps the module. In E-480's VM 44
kinds of file system were asked for like this.

The kernel project's records of flaws for the modules that were closed:

| Module | Records 2026 / 2025 | What it is |
|---|---|---|
| `ntfs` | 104 / 0 | the kernel's second driver for Windows disks |
| `ocfs2`, `ocfs2_dlmfs` | 90 / 8 | a disk that several servers share |
| `nilfs2` | 15 / 7 | a log of changes as a file system |
| `gfs2`, `dlm` | 11 / 6 and 6 / 1 | a disk that several servers share, and their lock manager |
| `hfs` | 4 / 5 | Macs before 1998 |
| `minix`, `ufs`, `affs`, `romfs`, `befs` | 3, 3, 2, 1, 0 / 0 | Minix, BSD and Solaris, Amiga, small images, BeOS |

Together 239 records in 2026 and 27 in 2025. With them and `vhba` 155 modules are closed.

**Windows disks still open.** The type `ntfs` means `/usr/sbin/mount.ntfs` in the image, which is ntfs-3g, and `udisks2` tries `ntfs` and then `ntfs3` (`ntfs_drivers=ntfs,ntfs3` in the program). The kernel's module `ntfs` is used by neither.

**What stays open, and why**

- ext4, btrfs, xfs, f2fs, FAT, exFAT, `ntfs3`, ISO 9660, UDF: game drives, sticks, SD cards, CDs and DVDs. They had more records than most of the closed ones (btrfs 162, ext4 96, f2fs 103, xfs 95, `ntfs3` 86).
- `hfsplus` (22 records): disks that a Mac wrote.
- `jfs` (16 records): somebody may have an old data disk in `/etc/fstab`, and a disk that does not open there keeps the PC from starting.
- `squashfs`, `erofs`: images of programs and systems, also Waydroid's.
- `cifs`, `nfs`, `ceph`, `9p`, `coda`, `ecryptfs`, `ubifs`, `jffs2`, `zonefs`: only root mounts them, or a stick cannot carry them.

## What a stick or a card does without a click

Read in the base, not changed, not tried:

- An SD card with ext4, btrfs, f2fs, FAT, exFAT or NTFS is checked and mounted as soon as it is in, also with the screen locked (`99-steamos-automount.rules`). A disk with the name `steamgames` too.
- A stick with a part of a Linux RAID is started by `mdadm --incremental`, one with LVM volumes by `lvm vgchange`.

Both are for people who move games and data between PCs. Somebody with a crafted card and a minute at the PC reaches the file systems that stay open.

## In a VM

@@VM484@@

## Not shown

No PC has run this. CDEmu itself was not tried; the VM case uses a small program of its own ([virtual-drive.py](../../../../lab/virtual-drive.py)) that answers as a disk.
