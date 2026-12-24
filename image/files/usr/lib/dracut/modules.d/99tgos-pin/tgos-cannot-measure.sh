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
# - a chip that is there while GRUB counts the starts (greenboot's boot_counter): the version could be the reason, and the count
#   ends with the previous version (D-135). When the count is over, or there is none, the choice is made.
#
# It runs only the initrd's own programs. From /boot it reads two text files and writes one, GRUB's environment, in place: as many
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
BOOT=/run/tgos-boot
SCREEN=/dev/tty1
DEVICE_WAIT=10               # seconds for the disk with /boot: systemd's barrier can fail before udev has found it
SHOWN=30                     # seconds for the message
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

# The block device of /boot, in $device: the kernel's word boot=, which bootc writes, or else the system's own /etc/fstab, which the
# installer writes. Only a UUID or a device's path; anything else is not looked for.
boot_device() {
    local w what="" from to rest waited=0
    for w in $cmdline; do
        case "$w" in boot=*) what=${w#boot=} ;; esac
    done
    if [ -z "$what" ] && [ -f "$FSTAB" ]; then
        while read -r from to rest; do
            case "$from" in "#"*) ;; *) [ "$to" = /boot ] && what=$from ;; esac
        done < "$FSTAB"
    fi
    case "$what" in
        UUID=|UUID=*[!0-9a-fA-F-]*) return 1 ;;
        UUID=*) device=$DEVICES/${what#UUID=} ;;
        /dev/*) device=$what ;;
        *) return 1 ;;
    esac
    while ! [ -b "$device" ]; do
        [ "$waited" -lt "$DEVICE_WAIT" ] || return 1
        sleep 1
        waited=$((waited + 1))
    done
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

# Choose $entry for the next start. GRUB's environment is a text of a fixed size (1024 bytes): a first line, name=value lines, then
# "#" to the end. 0: chosen. 1: could not be done. 2: left alone, because GRUB counts and the chip is there.
choose() {
    local env="$BOOT/grub2/grubenv" old new="" line size pad
    [ -f "$env" ] && ! [ -L "$env" ] || return 1
    { old=$(< "$env"); } 2> /dev/null || return 1
    size=${#old}
    [ "$size" -ge 1024 ] && [ "${old%%$'\n'*}" = "$SIGNATURE" ] || return 1
    while IFS= read -r line; do
        case "$line" in
            boot_counter=[0-9]*) [ -z "$chip" ] || return 2 ;;
        esac
        case "$line" in
            ""|"#"*|next_entry=*) ;;
            *) new="$new$line"$'\n' ;;
        esac
    done <<< "$old"
    general_entry || return 1
    new="$SIGNATURE"$'\n'"${new}next_entry=$entry"$'\n'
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
if [ "$chosen" = 2 ]; then
    log "this start could not be measured, although the security chip (TPM) is there; restarting, and GRUB counts the start"
    exit 0
fi

if [ -e "$TPM2_TABLE" ] && [ -z "$chip" ]; then
    text="This PC's security chip (TPM) isn't answering."
else
    text="This PC's security chip (TPM) didn't record this start."
fi
if [ "$chosen" = 0 ]; then
    text="$text"$'\n'"Protected Gaming Mode needs it, so TGOS starts in General mode instead."$'\n'"The PC restarts in $SHOWN seconds."
else
    text="$text"$'\n'"Protected Gaming Mode can't start without it."$'\n'"The PC restarts in $SHOWN seconds. Then choose General mode in the boot menu."
fi
log "${text//$'\n'/ }"
{ printf '\n%s\n' "$text" > "$SCREEN"; } 2> /dev/null || true
said=""
for (( i = 0; i < SHOWN; i++ )); do              # the start picture covers the text screen, and may come up only now
    [ -n "$said" ] || { timeout -s KILL 5 plymouth --ping && timeout -s KILL 5 plymouth display-message --text="$text" && said=1; } 2> /dev/null
    sleep 1
done
exit 0
