#!/usr/bin/bash
# What an ext4 says about itself while it is mounted, frozen, unmounted, and mounted at another place: marks.sh FOLDER. As root, on a throwaway machine: it mounts a file on a loop device.
set -eu; mkdir -p /run/lx/home /run/lx/games
cd "$1"; truncate -s 64M a.raw; mkfs.ext4 -q -F a.raw
show() { echo "$2: last mounted on $(dumpe2fs -h $1 2>/dev/null | sed -n 's/^Last mounted on: *//p'), $(dumpe2fs -h $1 2>/dev/null | grep -q '^Filesystem features.*needs_recovery' && echo 'needs recovery' || echo 'no mark'), $(dumpe2fs -h $1 2>/dev/null | sed -n 's/^Filesystem state: *//p')"; }
copy() { cp a.raw b.raw; show b.raw "$1"; }
mount -o loop a.raw /run/lx/home; echo x >/run/lx/home/f; sync -f /run/lx/home; copy "mounted, a file written, as it lies on the disk now (a sleeping system and a power cut look the same)"
fsfreeze -f /run/lx/home; copy "the same, frozen by the kernel while it is mounted"; fsfreeze -u /run/lx/home
umount /run/lx/home; show a.raw "unmounted"
mount -o loop a.raw /run/lx/games; ls /run/lx/games >/dev/null; sync -f /run/lx/games; copy "mounted at another place, no file opened yet, then the power goes"; umount /run/lx/games
mkfs.ext4 -q -F -O ^has_journal a.raw; mount -o loop a.raw /run/lx/home; echo x >/run/lx/home/f; sync -f /run/lx/home; copy "without a journal: mounted, a file written"; umount /run/lx/home; show a.raw "without a journal: unmounted"
rmdir /run/lx/home /run/lx/games /run/lx; rm a.raw b.raw
