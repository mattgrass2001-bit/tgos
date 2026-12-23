# systemd: two facts for reports, the image mounter and a sentence in tmpfiles.d(5)

**Status: facts for whoever writes the reports, not filed.** systemd's [rules](https://github.com/systemd/systemd/blob/main/docs/CONTRIBUTING.md) ask people to write their issues themselves, and warn or ban those who post a text by an AI. So this page has no text to paste. Read the lines of the source that it names before you write. A person who
cannot explain them should not file it.

The source is systemd's `main` branch on 2026-12-23.

## systemd-mountfsd makes a disk of a program's image before it asks for the password

TGOS's records: [KI-264](../known-issues.md), [D-236](../decisions.md#d-236), [the record](../../evidence/fixes/closed-modules/disks/README.md#systemds-image-mounter-ki-264).

- The socket `io.systemd.MountFileSystem` is open to every program. `vl_method_mount_image()` in `src/mountfsd/mountwork.c` asks polkit for `mount-image` or `mount-image-privately` first, which are allowed without a password (the second for everybody).
- Then `loop_device_make()` is called with `LO_FLAGS_PARTSCAN`. The kernel reads the image's partition table with its own code.
- Only after that does `dissect_loop_device()` compare the image with the policy, and an image that nobody signed leads to the question for `mount-untrusted-image`.
- So the kernel reads a partition table that an ordinary program wrote, before anybody has been asked. Its file systems are not mounted without the password.
- Seen in a VM with systemd 262 and SELinux switched off. With Fedora's policy SELinux refuses the service the file, so nothing is read there.
- A question for the developers: is that wanted? The image could be looked at by `libblkid` through the file first, and the loop device made with the scan once the policy has said yes. `dissect_image()` asks for a device with the scan switched on only when it adds the partitions (`DISSECT_IMAGE_ADD_PARTITION_DEVICES`).

It is a matter of taste more than a flaw: systemd's developers may answer that the kernel has to stand a bad partition table. An ordinary issue is enough.

## tmpfiles.d(5) says that the first line for a path counts, and for `z` the last one does

TGOS's record: [virtual machine devices](../../evidence/fixes/virtual-machine-devices/README.md).

- The manual says: "If multiple files specify the same path, the entry in the file with the lexicographically earliest name will be applied", and "All other conflicting entries will be logged as errors".
- That holds for lines that make something (`f`, `d`, `L`, ...). `item_compatible()` in `src/tmpfiles/tmpfiles.c` compares two lines only when both types are in `takes_ownership()`. `z`, `Z`, `m`, `t`, `a`, `h` and their kind are not in it, so both lines stay, both are done in the order of the files' names, and nothing is logged.
- For whoever wants to tighten what a distribution's file gives, the difference counts: with `z` the file has to come last, with `f` first.
- Seen with systemd 255 in a container, and for `z` with systemd 262 of the base: two files, `10-first.conf` with the lines `z /srv/x 0600 - - -` and `f /srv/y 0600 - - -`, and `20-second.conf` with the same two and `0666`, used with `systemd-tmpfiles --create --root=`: afterwards `/srv/x`, which was there before, has 0666, and `/srv/y` has 0600. Only the second one's line is reported as a duplicate.
- A repair is one sentence in the manual, after "will be logged as errors": lines that only adjust what is there, such as `z`, do not conflict with each other, and are applied one after the other.
