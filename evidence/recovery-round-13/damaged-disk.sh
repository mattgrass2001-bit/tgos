#!/bin/bash
# A btrfs disk in the layout of a TGOS installation, damaged and then read with tgos-files (KI-606, E-992). As root, in the repository: damaged-disk.sh FOLDER
# The machine was a cloud container without udev, so lsblk had to have a stand-in that lists the loop devices.
program=$PWD/image/installer/product/usr/bin/tgos-files
mkdir -p "$1/tools" && cd "$1" || exit 1
cat >tools/lsblk <<'END'
#!/bin/bash
case "$*" in
"-rnpo NAME,FSTYPE") for d in $LOOPS; do echo "$d $(blkid -c /dev/null -p -o value -s TYPE $d)"; done ;;
*MODEL,SIZE,TYPE*) echo 'Lab\x20Disk 400M disk' ;;
*) exec /usr/bin/lsblk "$@" ;;
esac
END
chmod 755 tools/lsblk
tools=$PWD/tools
show() { printf '$ %s\n' "$*"; "$@" 2>&1; local r=$?; [[ $r == 0 ]] || echo "exit $r"; }
rm -rf new && mkdir -p new/tree/home/player/Pictures new/tree/root new/m && cd new
head -c 3000000 /dev/urandom >tree/home/player/Pictures/holiday.jpg; echo "dear diary" >tree/home/player/diary.txt; chown -R 1000:1000 tree/home/player
truncate -s 400M sound.img
echo "== a disk like TGOS's: btrfs with the subvolumes root and home, metadata twice =="
mkfs.btrfs -q -m dup -L fedora_lab sound.img; mount -o loop sound.img m && btrfs -q subvolume create m/root && btrfs -q subvolume create m/home && cp -a tree/home/player m/home/ && umount m
cp sound.img damaged.img
root=$(btrfs inspect-internal dump-tree -r sound.img 2>/dev/null | grep "extent tree" | grep -oE "[0-9]+ level" | cut -d" " -f1)
echo "== both copies of the list of what is in use (the extent tree, at $root) are zeroed =="
copies=$(btrfs-map-logical -l "$root" sound.img | awk '{for (i = 1; i <= NF; i++) if ($i == "physical") print $(i+1)}')
for at in $copies; do show dd if=/dev/zero of=damaged.img bs=16384 count=1 seek="$at" oflag=seek_bytes conv=notrunc status=none; done
show sha256sum damaged.img sound.img | tee before
dev=$(losetup --show -f damaged.img); two=$(losetup --show -f sound.img)
echo "== how the installer's rescue mode mounts it =="
show mount -t btrfs -o ro "$dev" m
show mount -t btrfs -o ro,rescue=nologreplay "$dev" m
echo "== tgos-files, with the damaged disk and the sound one =="
LOOPS="$dev $two" PATH="$tools:$PATH" bash "$program"; echo "exit $?"
echo "== the files on the damaged disk =="
(cd /run/tgos-files/1/home/player && sha256sum Pictures/holiday.jpg diary.txt); (cd tree/home/player && sha256sum Pictures/holiday.jpg diary.txt) | sed 's/$/   (as they were saved)/'
umount /run/tgos-files/1 /run/tgos-files/2; losetup -d "$dev" "$two"
echo "== nothing was written to either disk =="
sha256sum damaged.img sound.img
echo "== a disk of which 80 MB are gone, with every list in them =="
cp sound.img gone.img; dd if=/dev/zero of=gone.img bs=1M count=80 seek=1 conv=notrunc status=none; dd if=sound.img of=gone.img bs=4096 count=1 skip=16 seek=16 conv=notrunc status=none
dev=$(losetup --show -f gone.img); LOOPS="$dev" PATH="$tools:$PATH" bash "$program"; echo "exit $?"; losetup -d "$dev"
