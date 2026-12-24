#!/bin/bash
# What raises btrfs's counts of errors (E-790): a file system in a file, on a loop device. As root, in a folder of its own that it deletes. It touches no other disk.
set -u
D=$(mktemp -d); chmod 755 "$D"; cd "$D" || exit 1
stats() { tr '\n' ' ' </sys/fs/btrfs/"$U"/devinfo/1/error_stats; echo; }
truncate -s 512M img; mkfs.btrfs -q img; mkdir m
L=$(losetup -f --show img); mount "$L" m; U=$(findmnt -no UUID m)
head -c 20M /dev/urandom >m/other; yes tgos-lab-text | head -c 20M >m/text; sync
echo "a new file system:                     $(stats)"
umount m
n=$(grep -abo -m1 tgos-lab-text img | head -1 | cut -d: -f1)
printf DAMAGE | dd of=img bs=1 seek=$((n + 8192)) conv=notrunc status=none
mount "$L" m
echo "six bytes damaged, mounted again:      $(stats)"
cat m/other >/dev/null; echo "another file read, exit $?:             $(stats)"
cat m/text >/dev/null; echo "the damaged file read, exit $?:         $(stats)"
cat m/text >/dev/null; echo "read once more, exit $?:                $(stats)"
umount m; mount "$L" m
echo "unmounted and mounted again:           $(stats)"
echo "read by an account without rights:     $(setpriv --reuid=65534 --clear-groups cat /sys/fs/btrfs/"$U"/devinfo/1/error_stats | tr '\n' ' ')"
echo "btrfs device stats by that account:    $(setpriv --reuid=65534 --clear-groups btrfs device stats m 2>&1 | head -1)"
btrfs scrub start -B m >/dev/null 2>&1; echo "after a scrub:                         $(stats)"
rm m/text; sync
echo "the damaged file deleted:              $(stats)"
btrfs device stats --reset m >/dev/null; echo "after btrfs device stats --reset:      $(stats)"

echo "-- a file without checksums (attribute C)"
mkdir m/cache m/names; chattr +C m/cache; yes tgos-lab-cache | head -c 20M >m/cache/text; for i in $(seq 3000); do echo "tgos lab $i" >m/names/tgos-lab-name-$i; done; sync
umount m
n=$(grep -abo -m1 tgos-lab-cache img | head -1 | cut -d: -f1)
printf DAMAGE | dd of=img bs=1 seek=$((n + 8192)) conv=notrunc status=none
mount "$L" m
echo "six bytes damaged, $(grep -c DAMAGE m/cache/text) line read with them: $(stats)"

echo "-- btrfs's own lists (both copies of one block)"
umount m
B=$(btrfs inspect-internal dump-tree -t 5 img | grep "^leaf" | sed -n 6p | cut -d" " -f2)
for P in $(btrfs-map-logical -l "$B" img | sed -n 's/.*physical \([0-9]*\) .*/\1/p'); do printf DAMAGE | dd of=img bs=1 seek=$((P + 9000)) conv=notrunc status=none; done
mount "$L" m
ls -lR m >/dev/null 2>&1; echo "all names listed, exit $?:              $(stats)"
btrfs scrub start -B m >scrub 2>&1; echo "a scrub, exit $?,$(sed -n 's/Error summary: */ /p' scrub):               $(stats)"
umount m; losetup -d "$L"; cd /; rm -r "$D"
