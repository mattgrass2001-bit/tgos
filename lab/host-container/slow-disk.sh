#!/usr/bin/env bash
# The lab's data in one file on a slow hard disk, with a file on the SSD in front of it that takes the writes (dm-writecache). For a PC whose SSD is too small for the lab.
#
#   sudo lab/host-container/slow-disk.sh create IMAGE CACHE [GB] [CACHE-GB]   make both files (default 600 and 32): IMAGE on the hard disk, sparse; CACHE on the SSD
#   sudo lab/host-container/slow-disk.sh up IMAGE CACHE DIR                   put them together and mount them at DIR (again after every restart of the PC)
#   sudo lab/host-container/slow-disk.sh down DIR                             write everything back, unmount, take them apart
#
# The two files belong together: what is in CACHE is missing in IMAGE until "down". Never mount IMAGE alone. The disk that holds IMAGE may be NTFS (mount -t ntfs3 -o sparse).
#
# Three settings make the difference on a hard disk (measured 2026-12-11 while images were built: with the first two 90 to 128 MB/s instead of 8 to 45; with the third 44 MB/s
# instead of 4 while bootc wrote many small files):
#   pause_writeback 0    by default the cache stops emptying itself while anything is written past it. Under load it fills up once and then stays full.
#   mq-deadline, no wbt  the kernel takes a loop device for an SSD and lets only a few writes wait in its queue, so nothing can be sorted or joined.
#   write through        programs that ask for a flush after every small file no longer wait for it (6 ms each). The cache still writes its own state down every second.
#                        THE PRICE: a power failure can cost the last writes and in the worst case the lab's file system. Keep nothing there that cannot be made again.
set -euo pipefail
NAME=${LAB_DISK_NAME:-tgos-lab}
die() { echo "error: $*" >&2; exit 1; }
[[ $EUID -eq 0 ]] || die "run this with sudo"
attach() {  # IMAGE CACHE: sets IMG and CAC to their loop devices and makes /dev/mapper/$NAME
  [[ -f "$1" && -f "$2" ]] || die "no file $1 or $2"
  ! dmsetup info "$NAME" >/dev/null 2>&1 || die "/dev/mapper/$NAME exists already"
  [[ -z "$(losetup -nO NAME -j "$1")$(losetup -nO NAME -j "$2")" ]] || die "a loop device uses $1 or $2 already"
  IMG=$(losetup --direct-io=on --sector-size 4096 --find --show "$1"); CAC=$(losetup --direct-io=on --find --show "$2")
  local q=/sys/block/${IMG#/dev/}/queue
  echo mq-deadline >"$q/scheduler"; echo 0 >"$q/wbt_lat_usec" 2>/dev/null || true; echo 512 >"$q/nr_requests"
  modprobe dm-writecache
  dmsetup create "$NAME" --table "0 $(blockdev --getsz "$IMG") writecache s $IMG $CAC 4096 6 high_watermark 60 low_watermark 50 pause_writeback 0" \
    || { losetup -d "$IMG" "$CAC"; die "the kernel does not accept the two files"; }
  echo "write through" >"/sys/block/$(basename "$(readlink -f "/dev/mapper/$NAME")")/queue/write_cache"
}
detach() {  # writes everything back first; on an error everything stays as it is
  local devs; devs=$(dmsetup deps -o devname "$NAME" | grep -oE 'loop[0-9]+')
  dmsetup message "$NAME" 0 flush || die "the cache could not be written back"
  dmsetup remove --retry "$NAME"; for d in $devs; do losetup -d "/dev/$d"; done
}
case "${1:-}" in
  create)
    [[ $# -ge 3 ]] || die "create IMAGE CACHE [GB] [CACHE-GB]"; [[ ! -e "$2" && ! -e "$3" ]] || die "$2 or $3 exists already"
    truncate -s "${4:-600}G" "$2"; fallocate -l "${5:-32}G" "$3"
    attach "$2" "$3"; mkfs.xfs -q -K "/dev/mapper/$NAME"; detach; echo "made: $2 and $3" ;;
  up)
    [[ $# -eq 4 && -d "$4" ]] || die "up IMAGE CACHE DIR (DIR must exist)"; ! mountpoint -q "$4" || die "something is mounted at $4 already"
    attach "$2" "$3"; mount -o noatime "/dev/mapper/$NAME" "$4"; df -h "$4" | tail -1 ;;
  down)
    [[ $# -eq 2 ]] && [[ "$(findmnt -nro SOURCE "$2")" == "/dev/mapper/$NAME" ]] || die "down DIR: /dev/mapper/$NAME is not mounted there"
    umount "$2"; detach; echo "unmounted; the cache is empty" ;;
  *) sed -n '2,12p' "$0"; exit 2 ;;
esac
