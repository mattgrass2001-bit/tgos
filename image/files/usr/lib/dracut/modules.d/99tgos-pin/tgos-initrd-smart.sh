#!/bin/bash
# TGOS (D-056, D-129): read the health of SATA disks in the initrd, before tgos-rawio-lock takes CAP_SYS_RAWIO from PID 1's
# bounding set for the whole start. A SATA disk's health (SMART) is read with raw ATA commands, which the kernel allows only
# with that capability; after the lock no process has it. tgos-disk-health in the real root judges what this collects
# (`tgos-disk-health check` without the capability) and warns on the desktop.
#
# The disks are there before udev: ahci, libata and sd_mod are built into the kernel (tests/fixtures/kernel/initcalls-*),
# and the kernel ends its asynchronous probing (async_synchronize_full) before it runs the initrd's init, so devtmpfs has
# the nodes. A disk behind a controller that only udev loads is not read; the real root names it "not read at the start".
#
# For each whole disk behind the kernel's ATA layer (not USB, not NVMe, not SAS), as tgos-disk-health's ata_disks() picks
# them: `smartctl --json=c -n standby -H -A -l error /dev/sdX` (read commands only), its answer into $OUT/<disk>.json and its exit
# status into $OUT/<disk>.status, or "timeout". At most 8 s a disk and 12 s in all. A smartctl that waits for a disk in the
# kernel cannot be killed until its command ends, so it is killed and not waited for: it still holds the capability when
# tgos-measure-deployment looks, which then measures the start as unpinned (fails closed, as D-056's holder did for PM-2).
# `-n standby`: a disk that the firmware left asleep (staggered spin-up, power-up in standby) is not woken, which can take
# longer than a disk's limit; smartctl answers exit status 2 at once, and the real root calls the disk unknown for this start
# (release thread's review of PR 178). udev wakes it later anyway; only this start's reading is lost.
set -u
set -f
SYS=/sys
UPTIME=/proc/uptime
OUT=${RUNTIME_DIRECTORY:-/run/tgos-initrd-smart}
PER_DISK_US=8000000
TOTAL_US=12000000

now_us() {                                       # microseconds since boot: a clock that a clock change does not move (review RS-3)
    local up rest
    read -r up rest < "$UPTIME" || up=0
    up=${up//[!0-9]/}                            # /proc/uptime gives hundredths: "123.45"
    echo $(( 10#${up:-0} * 10000 ))
}

ata_disks() {
    local blk name path
    set +f
    for blk in "$SYS"/class/block/sd*; do
        name=${blk##*/}
        [[ $name =~ ^sd[a-z]+$ ]] || continue
        path=$(readlink -f "$blk/device" 2> /dev/null) || continue
        [[ /$path/ =~ /ata[0-9]+/ ]] || continue
        [[ /$path/ == */usb* ]] && continue
        echo "$name"
    done
    set -f
}

mkdir -p "$OUT" || exit 1
disks=$(ata_disks)
printf '%s\n' $disks > "$OUT/started"
deadline=$(( $(now_us) + TOTAL_US ))
for name in $disks; do
    left=$(( deadline - $(now_us) ))
    if (( left <= 500000 )); then
        echo "tgos-initrd-smart: /dev/$name not read: the time for all disks had run out"
        continue
    fi
    (( left > PER_DISK_US )) && left=$PER_DISK_US
    end=$(( $(now_us) + left ))
    smartctl --json=c -n standby -H -A -l error "/dev/$name" > "$OUT/$name.json" 2> /dev/null < /dev/null &
    pid=$!
    while kill -0 "$pid" 2> /dev/null && (( $(now_us) < end )); do
        sleep 0.1
    done
    if kill -0 "$pid" 2> /dev/null; then
        kill -KILL "$pid" 2> /dev/null
        sleep 0.5
        echo timeout > "$OUT/$name.status"
        echo "tgos-initrd-smart: /dev/$name did not answer in time; smartctl was killed and not waited for"
        continue
    fi
    wait "$pid"
    echo "$?" > "$OUT/$name.status"
    echo "tgos-initrd-smart: /dev/$name read (smartctl exit status $(< "$OUT/$name.status"))"
done
: > "$OUT/done"
exit 0
