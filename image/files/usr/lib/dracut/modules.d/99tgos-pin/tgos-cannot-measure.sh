#!/bin/bash
# TGOS (KI-535, D-460): the way out of a Protected Gaming Mode start that could not be measured.
#
# Such a start never goes on: the unit that measures fails, and its FailureAction=reboot-force restarts the PC (D-115). Where the
# reason stays, GRUB starts the same entry again, and the PC restarts without end. That is so when the firmware names a TPM 2.0
# (its ACPI table) that Linux finds no device for: a chip that failed or was taken out, or one that the board only lists.
# systemd runs this program when such a unit has failed (ExecStopPost=, which it waits for before it restarts the PC):
# - It chooses this version's General mode entry for the next start, once, as `tgos mode general` does (next_entry in GRUB's
#   environment). General mode asks for no measurement and claims none. The system then stays in it while the chip gives no answer
#   (`tgos mode --after-check`).
# - It says so on the screen, long enough to read. Where the entry cannot be chosen, it asks for that choice in the boot menu.
# It decides nothing about the start that failed. Whatever happens here, that one ends with the restart.
#
# Left alone, so that the PC only restarts as before:
# - a unit that ended well (the initrd stops them before the switch to the system);
# - a system whose init does not open (INIT_MISSING below; KI-152): General mode would run the same broken system;
# - a start that GRUB counts because it is one of an update's first ones (greenboot's boot_counter, with the update's name in
#   tgos_counted), on a PC whose chip recorded the last Protected Gaming Mode start (tgos_start_measured=1, from `tgos mode --after-check`):
#   the version could be the reason, for example a kernel without a driver for this chip. The count ends with the
#   previous version (D-112), and the screen says so for a moment. Without that word the version before had the same trouble, or it is 0.1.10
#   or older, which restarts without end. Not where the boot menu holds one version, because a power cut came before the update was written there:
#   GRUB's second entry is the firmware's settings then. In every other count the version has passed the check here before
#   ("running:"), or its check failed (no name). In all these cases the choice is made at once.
#
# It runs only the initrd's own programs. From /boot it reads a few text files and writes one, GRUB's environment, in place: as many
# bytes as before, so the file never has another size or place on the disk.
set -u
set -f                       # no pathname expansion of words from files
export LC_ALL=C              # lengths in bytes
INIT_MISSING=3               # tgos-measure-deployment's exit status for that case
TPM2_TABLE=/sys/firmware/acpi/tables/TPM2
CHIPS=/sys/class/tpmrm       # where Linux lists a TPM 2.0 that programs can use; systemd looks here too
CMDLINE=/proc/cmdline
FSTAB=/sysroot/etc/fstab
DEVICES=/dev/disk/by-uuid
PARTITIONS=/sys/class/block
NODES=/dev
BOOT=/run/tgos-boot
SCREEN=/dev/tty1
DEVICE_WAIT=30               # seconds for the disk with /boot: systemd's barrier can fail before udev has found it, and a hard disk may have to spin up
SHOWN=30                     # seconds for the message
SHOWN_AGAIN=10               # and for the one of an update's first starts, which come one after the other
SIGNATURE="# GRUB Environment Block"

[ "${SERVICE_RESULT:-success}" != success ] || exit 0
[ "${EXIT_STATUS:-}" != "$INIT_MISSING" ] || exit 0

log() {                                          # the restart throws the initrd's journal away; an error in the kernel's log reaches a serial console
    echo "tgos-cannot-measure: $1"
    { echo "<3>tgos-cannot-measure: $1" > /dev/kmsg; } 2> /dev/null || true
}

chip=""
set +f
for c in "$CHIPS"/*; do
    [ -e "$c" ] && chip=1
done
set -f

cmdline=""
IFS= read -r cmdline 2> /dev/null < "$CMDLINE" || true

# Wait for the block device that $1 (UUID=... or a path) names, in $device. Anything else is not looked for. All calls together wait DEVICE_WAIT.
waited=0
found() {
    case "$1" in
        UUID=|UUID=*[!0-9a-fA-F-]*) return 1 ;;
        UUID=*) device=$DEVICES/${1#UUID=} ;;
        /dev/*) device=$1 ;;
        *) return 1 ;;
    esac
    while ! [ -b "$device" ]; do
        [ "$waited" -lt "$DEVICE_WAIT" ] || return 1
        sleep 1
        waited=$((waited + 1))
    done
}

# The block device of /boot, in $device: the kernel's word boot=, which bootc writes, or else the system's own /etc/fstab, which the
# installer writes. systemd's barrier fails before the root file system is mounted, and nothing names /boot there after an
# installation from the ISO. But GRUB says which partition of a disk it read the kernel from, BOOT_IMAGE=(hd1,gpt2)/..., and the disk is
# taken to be the one with the system (its hd1 means nothing here): one partition is looked at, no other. With several encrypted disks that
# is one on each of them.
boot_device() {
    local w what="" part="" system="" unlocked="" from to rest
    for w in $cmdline; do
        case "$w" in
            boot=*) what=${w#boot=} ;;
            "BOOT_IMAGE=("*",gpt"[0-9]*")"*) part=${w#*,gpt}; part=${part%%")"*} ;;
            root=UUID=*) system=${w#root=} ;;
            rd.luks.uuid=*) w=${w#rd.luks.uuid=}; unlocked="$unlocked UUID=${w#luks-}" ;;       # an encrypted disk, not unlocked yet
        esac
    done
    if [ -z "$what" ] && [ -f "$FSTAB" ]; then
        while read -r from to rest; do
            case "$from" in "#"*) ;; *) [ "$to" = /boot ] && what=$from ;; esac
        done < "$FSTAB"
    fi
    if [ -n "$what" ]; then
        found "$what"
        return
    fi
    [ -n "$part" ] || return 1
    for w in ${unlocked:-$system}; do
        found "$w" && beside "$part" && own_boot && return 0
    done
    return 1
}

# The partition with number $1 on the disk of $device, in $device.
beside() {
    local p q n
    set +f
    for p in "$PARTITIONS"/*/partition; do
        p=${p%/partition}
        [ "$NODES/${p##*/}" -ef "$device" ] || continue
        for q in "$p"/../*/partition; do                 # the disk of $p, and its partitions
            IFS= read -r n 2> /dev/null < "$q" || continue
            [ "$n" = "$1" ] || continue
            q=${q%/partition}
            device=$NODES/${q##*/}
            set -f
            return 0
        done
    done
    set -f
    return 1
}

# Whether $device is this system's own /boot: an entry of its boot menu has this very start's ostree= word. Until that is known, nothing is written
# there. The mount options are not enough: ext4 deletes files that were open at a power cut also with ro,noload, unless the device is read-only.
own_boot() {
    local own=1
    mkdir -p "$BOOT" && blockdev --setro "$device" 2> /dev/null || return 1
    if mount -t ext4 -o ro,noload,nosuid,nodev,noexec "$device" "$BOOT" 2> /dev/null; then
        in_menu
        own=$?
        umount "$BOOT" || return 1
    fi
    blockdev --setrw "$device" 2> /dev/null || return 1
    return "$own"
}

in_menu() {
    local w ostree="" line conf
    for w in $cmdline; do
        case "$w" in ostree=*) ostree=$w; break ;; esac
    done
    [ -n "$ostree" ] || return 1
    set +f
    for conf in "$BOOT"/loader/entries/*.conf; do
        [ -f "$conf" ] || continue
        while IFS= read -r line; do
            case "$line " in "options "*" $ostree "*) set -f; return 0 ;; esac
        done < "$conf"
    done
    set -f
    return 1
}

# The id of the General mode entry for the deployment that this start runs, in $entry: the one in TGOS's block of custom.cfg whose
# kernel line has this start's own ostree= word (src/tgos/bootentries.py writes them).
general_entry() {
    local w ostree="" line id=""
    for w in $cmdline; do
        case "$w" in ostree=*) ostree=$w; break ;; esac
    done
    [ -n "$ostree" ] && [ -f "$BOOT/grub2/custom.cfg" ] || return 1
    while IFS= read -r line; do
        case "$line" in
            "menuentry "*" --id tgos-general-"*" {") id=${line##* --id }; id=${id%% *} ;;
            $'\tlinux '*)
                case "$line " in
                    *" $ostree "*)
                        case "${id#tgos-general-}" in ""|*[!0-9]*) ;; *) entry=$id; return 0 ;; esac ;;
                esac ;;
            "}") id="" ;;
        esac
    done < "$BOOT/grub2/custom.cfg"
    return 1
}

# Whether the boot menu holds more than one version (ostree writes a file for each).
another_version() {
    local f n=0
    set +f
    for f in "$BOOT"/loader/entries/*.conf; do
        [ -e "$f" ] && n=$((n + 1))
    done
    set -f
    [ "$n" -gt 1 ]
}

# Choose $entry for the next start. GRUB's environment is a text of a fixed size (1024 bytes): a first line, name=value lines, then
# "#" to the end. 0: chosen. 1: could not be done. 2: left alone, because GRUB counts an update's first starts. 4: the menu has no
# entry for it. tgos_start_measured=0 beside it tells the system (`tgos mode status`, the notice at the login) why it runs in General mode.
choose() {
    local env="$BOOT/grub2/grubenv" old new="" line size pad counts="" new_here="" measured=""
    [ -f "$env" ] && ! [ -L "$env" ] || return 1
    { old=$(< "$env"); } 2> /dev/null || return 1
    size=${#old}
    [ "$size" -ge 1024 ] && [ "${old%%$'\n'*}" = "$SIGNATURE" ] || return 1
    while IFS= read -r line; do
        case "$line" in
            boot_counter=[0-9]*) counts=1 ;;
            tgos_counted=|tgos_counted=running:*) ;;
            tgos_counted=*) new_here=1 ;;
            tgos_start_measured=1) measured=1 ;;
        esac
        case "$line" in
            ""|"#"*|next_entry=*|tgos_start_measured=*) ;;
            *) new="$new$line"$'\n' ;;
        esac
    done <<< "$old"
    [ -n "$counts" ] && [ -n "$new_here" ] && [ -n "$measured" ] && another_version && return 2
    general_entry || return 4
    new="$SIGNATURE"$'\n'"${new}tgos_start_measured=0"$'\n'"next_entry=$entry"$'\n'
    [ "${#new}" -le "$size" ] || return 1
    printf -v pad '%*s' $((size - ${#new})) ""
    new=$new${pad// /#}
    { printf '%s' "$new" 1<> "$env"; } 2> /dev/null || return 1
    [ "$(< "$env")" = "$new" ]
}

device="" entry="" chosen=1
if boot_device && mkdir -p "$BOOT" && mount -o nosuid,nodev,noexec "$device" "$BOOT"; then
    choose
    chosen=$?
    umount "$BOOT" || chosen=1                   # writes it to the disk
fi

if [ -n "$chip" ]; then
    text="This PC's security chip (TPM) didn't record this start."
elif [ -e "$TPM2_TABLE" ]; then                      # what the firmware says: nothing here knows whether there is a chip
    text="The BIOS says this PC has a security chip (TPM), but it isn't answering."
else                                                 # nothing speaks of one: the program that records was stopped, or did not run
    text="TGOS couldn't record this start."
fi
if [ "$chosen" = 2 ]; then
    SHOWN=$SHOWN_AGAIN
    text="$text"$'\n'"TGOS tries the update again. If that doesn't help, the version before it comes back by itself."$'\n'"The PC restarts in $SHOWN seconds."
elif [ "$chosen" = 0 ]; then
    text="$text"$'\n'"Protected Gaming Mode needs it, so TGOS starts in General mode instead."$'\n'"The PC restarts in $SHOWN seconds."
else
    other="General mode"
    [ "$chosen" != 4 ] || other="another entry"  # as at the very first start after a switch from another system
    text="$text"$'\n'"Protected Gaming Mode can't start without it."$'\n'"The PC restarts in $SHOWN seconds. Then choose $other in the boot menu."
fi
log "${text//$'\n'/ }"
{ printf '\n%s\n' "$text" > "$SCREEN"; } 2> /dev/null || true
said=""
for (( i = 0; i < SHOWN; i++ )); do              # the start picture covers the text screen, and may come up only now
    if [ -z "$said" ]; then
        { timeout -s KILL 5 plymouth --ping && timeout -s KILL 5 plymouth display-message --text="$text"; } 2> /dev/null
        case $? in
            0) said=1 ;;
            137) i=$((i + 5)) ;;                 # it hangs: the time that this took counts too
        esac
    fi
    sleep 1
done
exit 0
