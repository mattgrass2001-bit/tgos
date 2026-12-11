#!/usr/bin/bash
# The lab container has a /dev of its own, so the kernel's nodes for new loop devices and their partitions do not appear in it. This makes them. Only loop devices: whatever
# else the kernel knows (the PC's disks, its TPM) gets no node here, and the container's device rules refuse it as well (lab/host-container.sh).
shopt -s nullglob
for n in $(seq 0 63); do [[ -e /dev/loop$n ]] || mknod -m 0660 "/dev/loop$n" b 7 "$n"; done
while :; do
  for s in /sys/class/block/loop*; do
    d="/dev/${s##*/}"
    [[ -e "$d" ]] || { IFS=: read -r major minor <"$s/dev" && mknod -m 0660 "$d" b "$major" "$minor"; }
  done 2>/dev/null
  for d in /dev/loop[0-9]*p[0-9]*; do [[ -e /sys/class/block/${d##*/} ]] || rm -f "$d"; done
  sleep 0.2
done
