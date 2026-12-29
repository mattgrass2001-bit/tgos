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
# - When this version's Protected Gaming Mode starts were recorded before, it only says so the first time: a plain restart may help then.
# It decides nothing about the start that failed. Whatever happens here, that one ends with the restart.
#
# Left alone, so that the PC only restarts as before:
# - a unit that ended well (the initrd stops them before the switch to the system);
# - a system whose init does not open (INIT_MISSING below; KI-152): General mode would run the same broken system;
# - a start of one version while GRUB goes by itself to another one whose Protected Gaming Mode starts the chip has recorded: tgos_start_measured, from
#   `tgos mode --after-check`, names those versions. That is so while GRUB counts (greenboot's boot_counter, with a version's name in
#   tgos_counted), and the count ends in the boot menu's second entry (D-112). This version could be the reason then, for example with a kernel
#   that has no driver for this chip. The screen says so for a moment.
# - a start of a version that somebody picked in the boot menu, below the first line, on a PC whose chip has recorded starts: GRUB starts the first line next.
#   In every other case nothing waits for the count: the version before had the same trouble, or it is 0.1.10 or older, which restarts without end, or the
#   menu holds one version only, because a power cut came before the update was written there (GRUB's second entry is the firmware's settings then).
#
# It runs only the initrd's own programs. From /boot it reads a few text files. It writes GRUB's environment and, after a power cut at the wrong
# moment, one digit in TGOS's part of the menu (general_entry), both in place: as many bytes as before, so no file gets another size or place on the disk.
# Only an environment that is damaged is written as a new one.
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
SHOWN_AGAIN=10               # and where the next start tries the same again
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

if [ -n "$chip" ]; then
    state=refused text="This PC's security chip (TPM) didn't record this start."
elif [ -e "$TPM2_TABLE" ]; then                      # what the firmware says: nothing here knows whether there is a chip
    state=silent text="The BIOS says this PC has a security chip (TPM), but it isn't answering."
else                                                 # nothing speaks of one: the program that records was stopped, or did not run
    state=failed text="TGOS couldn't record this start."
fi

cmdline="" ostree="" root=""
IFS= read -r cmdline 2> /dev/null < "$CMDLINE" || true
for w in $cmdline; do                            # which version this is, in ostree's words: ostree=/ostree/boot.1/default/<checksum of its kernel and initramfs>/0
    case "$w" in
        ostree=*) ostree=${ostree:-$w} ;;
        root=*) root=$w ;;
    esac
done
version=${ostree%/*}
version=${version##*/}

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
# taken to be the one with the system (its hd1 means nothing here): one partition is looked at, no other. The kernel's line can name encrypted
# disks too, and nothing says which of them all has the system: then it is one partition on each.
boot_device() {
    local w what="" part="" system=${root#root=} unlocked="" from to rest
    for w in $cmdline; do
        case "$w" in
            boot=*) what=${w#boot=} ;;
            "BOOT_IMAGE=("*",gpt"[0-9]*")"*) part=${w#*,gpt}; part=${part%%")"*} ;;
            rd.luks.uuid=*) w=${w#rd.luks.uuid=}; unlocked="$unlocked UUID=${w#luks-}" ;;       # an encrypted disk, not unlocked yet
        esac
    done
    if [ -z "$what" ] && [ -f "$FSTAB" ]; then
        while read -r from to rest; do
            case "$from" in "#"*) ;; *) [ "$to" = /boot ] && what=$from ;; esac
        done < "$FSTAB"
    fi
    [ -n "$what" ] && found "$what" && return 0          # not found: LABEL=, for one, or a disk that is gone
    [ -n "$part" ] || return 1
    for w in $unlocked $system; do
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

# Whether $device is this system's own /boot: an entry of its boot menu has this very start's ostree= and root= words (ostree= alone is the same on every PC
# with this version). Until that is known, nothing is written there. The mount options are not enough: ext4 deletes files that were open at a power cut
# also with ro,noload, unless the device is read-only.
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
    local line conf
    [ -n "$ostree" ] || return 1
    set +f
    for conf in "$BOOT"/loader/entries/*.conf; do
        [ -f "$conf" ] || continue
        while IFS= read -r line; do
            [ "${line%% *}" = options ] || continue
            line=" ${line#* } "                  # ostree= can be the first word: an installation from the ISO writes it there
            case "$line" in *" $ostree "*) case "$line" in *" $root "*) set -f; return 0 ;; esac ;; esac
        done < "$conf"
    done
    set -f
    return 1
}

# The id of the General mode entry for the deployment that this start runs, in $entry: the one in TGOS's block of custom.cfg whose
# kernel line has this start's own ostree= word (src/tgos/bootentries.py writes them).
# Each time ostree writes the boot menu, it gives its folder in that word the other of two names, boot.0 or boot.1, and TGOS writes its entries anew right after
# that. When the power goes in between, they name the folder that is gone and lead nowhere. Then this version's entry gets the name that this start has.
general_entry() {
    local other=$ostree
    case "$ostree" in
        ostree=/ostree/boot.0/*) other=ostree=/ostree/boot.1/${ostree#ostree=/ostree/boot.0/} ;;
        ostree=/ostree/boot.1/*) other=ostree=/ostree/boot.0/${ostree#ostree=/ostree/boot.1/} ;;
    esac
    entry_with "$ostree" && return 0
    entry_with "$other" || return 1
    { printf '%s' "$above${kernel/"$other"/"$ostree"}" 1<> "$BOOT/grub2/custom.cfg"; } 2> /dev/null         # what was there, but for one digit
    entry_with "$ostree"
}

# The entry whose kernel line has the word $1: its id in $entry, that line in $kernel, and the file's text before it in $above.
entry_with() {
    local file="$BOOT/grub2/custom.cfg" line id="" text
    [ -n "$1" ] && [ -f "$file" ] && ! [ -L "$file" ] || return 1
    IFS= read -r -d '' text 2> /dev/null < "$file" && return 1         # a zero byte is in it: no text
    above=""
    while IFS= read -r line; do
        case "$line" in
            "menuentry "*" --id tgos-general-"*" {") id=${line##* --id }; id=${id%% *} ;;
            $'\tlinux '*)
                case "$line " in
                    *" $1 "*)
                        case "${id#tgos-general-}" in ""|*[!0-9]*) ;; *) entry=$id kernel=$line; return 0 ;; esac ;;
                esac ;;
            "}") id="" ;;
        esac
        above=$above$line$'\n'
    done < "$file"
    return 1
}

# What GRUB does by itself after this start, in $next. $1: the versions (checksums as in $version, with commas) whose Protected Gaming Mode starts the chip has recorded; without one it is empty.
#   first  it starts the menu's first version, and this one is another: somebody picked it
#   other  its count, $2, has ended, and it starts the second one, which is recorded
#   count  it does so at the end of its count, and nothing is known of this one
# Otherwise empty. ostree writes a file for each version, with a number, and the menu begins with the highest. GRUB starts the first one, or the second when its count has ended.
goes_on_with() {
    local f line n of first=0 first_of="" second=0 second_of=""
    [ -n "$1" ] && [ -n "$version" ] || return
    set +f
    for f in "$BOOT"/loader/entries/*.conf; do
        [ -f "$f" ] || continue
        n="" of=""
        while IFS= read -r line; do
            case "$line" in
                "version "*) n=${line#version } ;;
                "options "*" ostree="*|"options ostree="*) of=${line#*" ostree="}; of=${of%% *}; of=${of%/*}; of=${of##*/} ;;
            esac
        done < "$f"
        case "$n" in ""|*[!0-9]*) continue ;; esac
        if [ "$n" -gt "$first" ]; then
            second=$first second_of=$first_of first=$n first_of=$of
        elif [ "$n" -gt "$second" ]; then
            second=$n second_of=$of
        fi
    done
    set -f
    if [ "$2" != -1 ] && [ -n "$first_of" ] && [ "$first_of" != "$version" ]; then
        next=first
    elif [ -n "$2" ] && ! recorded "$1" "$version" && recorded "$1" "$second_of"; then
        case "$2" in 0|-1) next=other ;; *) next=count ;; esac
    fi
}

# Whether the version $2 is one of $1.
recorded() {
    [ -n "$2" ] || return 1
    case ",$1," in *",$2,"*) return 0 ;; esac
    return 1
}

# Choose the next start, in $next, and write it to GRUB's environment.
#   first, other, count
#                 goes_on_with. Only the count that was seen is noted (tgos_count_seen: this version, and how far the count was). When the next such start of this
#                 version finds the same number, GRUB does something else on this PC, and nothing would ever end this: then it is one of the others
#   again         this version's Protected Gaming Mode starts were recorded before, so the next one tries once more
#   general       $entry
#   none          this version has no General entry in the menu, so a person has to choose. Everything in the environment stays, and the next menu stands for a minute
#                 (menu_show_once_timeout, which GRUB takes away then): bootupd's own menu, without TGOS's part, stands for one second
# Empty: it could not be written. tgos_start_measured tells the next start and the system (`tgos mode status`, the notice at the login) what happened here: "again:" before the versions, or $state.
# This start's one goes back into GRUB's count, except where the version may be the reason (other, count).
choose() {
    local env="$BOOT/grub2/grubenv" old line size anew="" rest="" counter=none counted="" going="" measured="" known="" seen="" once=1 left="" chosen="" all="" what menu
    [ -f "$env" ] && ! [ -L "$env" ] || return
    { old=$(< "$env"); } 2> /dev/null || return
    size=${#old}
    if [ "${old%%$'\n'*}" != "$SIGNATURE" ]; then      # damaged: GRUB reads nothing from it either
        old="" size=1024 anew=1
    elif [ "$size" -lt 1024 ]; then
        size=1024 anew=1
    fi
    while IFS= read -r line; do
        case "$line" in ""|"#"*|menu_show_once_timeout=*) ;; *) all=$all$line$'\n' ;; esac
        case "$line" in
            ""|"#"*|next_entry=*) ;;
            tgos_start_measured=*) measured=${line#*=} ;;
            tgos_count_seen=*) seen=${line#*=} ;;
            tgos_left=*) left=$line$'\n' ;;
            boot_counter=*) counter=${line#*=} ;;
            *)
                case "$line" in tgos_counted=*) counted=${line#*=} ;; esac       # without a name the count is greenboot's own, after a check that failed
                rest=$rest$line$'\n' ;;
        esac
    done <<< "$old"
    case "$counter" in
        0|-1) going=$counter ;;
        [1-9]|[1-9][0-9]|100) [ -z "$counted" ] || going=$counter ;;        # greenboot's setting plus one (tgos-failed-updates takes 1 to 99)
    esac
    known=${measured#again:}
    case "$known" in *[!0-9a-f,]*) known="" ;; esac      # an earlier start's $state
    goes_on_with "$known" "$going"
    [ -z "$next" ] || [ "$seen" != "$version:$going" ] || next="" once=""
    case "$next:$counter" in
        count:*|other:*) ;;
        *:[0-9]|*:[1-9][0-9]|*:100) counter=$((counter + 1)) ;;
    esac
    if [ -n "$next" ]; then
        [ "$counter" = none ] || rest="${rest}boot_counter=$counter"$'\n'
        put "$rest${left}tgos_start_measured=$measured"$'\n'"tgos_count_seen=$version:$going"$'\n'
        return
    fi
    if [ -n "$once" ] && [ "$measured" = "$known" ] && recorded "$known" "$version" && [ "$going" != 0 ]; then
        what=again measured=again:$known
    elif general_entry; then
        what=general measured=$state
        chosen=next_entry=$entry$'\n'
        if [ "$counter" = -1 ]; then                 # the count has ended: in a menu made by grub2-mkconfig that goes before a chosen entry
            { menu=$(< "$BOOT/grub2/grub.cfg"); } 2> /dev/null || menu=""
            case "$menu" in *" /etc/grub.d/00_header "*)
                counter=1
                [ -z "$counted" ] || left=tgos_left=ended:$counted$'\n' ;;        # tgos-failed-updates reads that from the -1 otherwise
            esac
        fi
    else
        next=none
        put "${all}menu_show_once_timeout=60"$'\n' || true
        return
    fi
    [ "$counter" = none ] || rest="${rest}boot_counter=$counter"$'\n'
    put "$rest${left}tgos_start_measured=$measured"$'\n'"$chosen" && next=$what
}

# Write GRUB's environment for `choose`, a text of a fixed size ($size): a first line, the lines $1, then "#" to the end. $anew: the file is not one of that size.
put() {
    local new="$SIGNATURE"$'\n'"$1" pad
    [ "${#new}" -le "$size" ] || return 1
    printf -v pad '%*s' $((size - ${#new})) ""
    new=$new${pad// /#}
    if [ -n "$anew" ]; then
        printf '%s' "$new" > "$env"
    else
        printf '%s' "$new" 1<> "$env"
    fi 2> /dev/null || return 1
    [ "$(< "$env")" = "$new" ]
}

device="" entry="" next=""
if boot_device && mkdir -p "$BOOT" && mount -o nosuid,nodev,noexec "$device" "$BOOT"; then
    choose
    umount "$BOOT" || next=""                    # writes it to the disk
fi

case "$next" in first|other|count|again) SHOWN=$SHOWN_AGAIN ;; esac
end="The PC restarts in $SHOWN seconds."
case "$next" in
    first) comes="TGOS goes back to the version that it normally starts." ;;
    count) comes="TGOS tries this version again. If that doesn't help, it goes back by itself." ;;
    other) comes="TGOS goes back to the version that worked before." ;;
    again) comes="TGOS tries one more time." ;;
    general) comes="Protected Gaming Mode needs it, so TGOS starts in General mode instead." ;;
    none) comes="Protected Gaming Mode can't start without it." end="$end Then choose another entry in the boot menu." ;;      # as at the very first start after a switch from another system
    *) comes="Protected Gaming Mode can't start without it." end="$end Then choose General mode in the boot menu." ;;
esac
text="$text"$'\n'"$comes"$'\n'"$end"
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
