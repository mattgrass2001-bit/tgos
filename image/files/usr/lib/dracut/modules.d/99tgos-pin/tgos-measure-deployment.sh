#!/bin/bash
# TGOS (D-115): measure the deployment that ostree-prepare-root mounted into PCR 11, between systemd's
# enter-initrd and leave-initrd barriers. One word is measured, and the verifier's check (K-11) reads it:
#   tgos-deployment:composefs-verity:cfs-sha256:<hex>  composefs is mounted with fs-verity required (overlayfs verity=require)
#   tgos-deployment:composefs:cfs-sha256:<hex>         composefs is mounted, the files behind it are not checked
#   tgos-deployment:unpinned:<reason>                  anything else
# The reason init says that the system's init does not open (review RC-2 of E-262, below). The reasons rawio and
# rawio-holder say that the IOMMU domain type lock is missing (D-129): the deployment is measured as
# pinned only where no thread still running holds CAP_SYS_RAWIO in any of its capability sets, PID 1 included, and the
# kernel's usermode helpers do not get it (tgos-rawio-lock.service dropped it). Every later process descends from one that
# was checked, so none gets the capability for the rest of this boot, whatever the real root's /etc says.
# <hex> is the SHA-256 of the deployment's .ostree.cfs, read from its content. sha256sum (coreutils) replaces the fsverity
# program: with it, dracut refused the module in PR 130's first CI build without naming the missing program. Verity mode
# does not check that file itself, so this measurement is what pins it. Two things fail the unit (FailureAction=reboot-force,
# as systemd's own barrier): a failed measurement, and a system whose init does not open, once the start's word is
# measured (KI-152, E-372: the start would end at systemd's fallback shell, and a restart is counted).
#
# --graceful (measure nothing, succeed) only when the firmware has no TPM 2.0, that is no ACPI TPM2 table: then TPM-1
# fails and the verdict is not_met anyway. Where the firmware has one, a measurement that fails stops the start, or PCR 11
# could still be zero when root gets control, and root could extend the whole sequence itself (review RV40-1; E-231 C
# case 5b, VIRTUAL: with --graceful and no TPM both units went on). The TPM drivers are built into the kernel
# (CONFIG_TCG_TPM, _TIS, _CRB =y), so a TPM that the firmware has is there in the initrd, unless kernel parameters hide it,
# which K-6 judges on protected boots.
set -u
set -f                       # no pathname expansion of command-line words
PCREXTEND=/usr/lib/systemd/systemd-pcrextend
TPM2_TABLE=/sys/firmware/acpi/tables/TPM2
GRACEFUL=--graceful
[ -e "$TPM2_TABLE" ] && GRACEFUL=

# The system's init must open. After the switch systemd runs /usr/lib/systemd/systemd, then /sbin/init, and when that
# does not exist (ENOENT) it starts /bin/sh from the system as PID 1, a root shell on the console (systemd v262,
# do_reexecute). Kernel 7.3's overlayfs answers ENOENT when the ostree object behind a file is missing or is not a regular
# file (lazy lowerdata lookup in ovl_open), so one deleted object would start that shell after a pinned word. Opening the
# file here does the same lookup, and with verity=require checks the object's fs-verity digest too. The check is made
# once, before any word, so that every word below, pinned or not, sees it (review RE372-1 of E-372).
# A start whose init does not open is measured as unpinned and then restarted (KI-152, E-372): nothing crashes at that
# shell, so the initrd's CrashAction=reboot (E-262) does not apply, and in a lab VM the start waited at the prompt for
# 15 minutes (VIRTUAL). A restart is counted like any start that stops before greenboot's check (D-135), so after four
# the PC starts the previous version. General starts keep systemd's shell: when both versions share the broken file it
# is the last way in, and nothing is measured there.
init_missing=""
for init in /sysroot/usr/lib/systemd/systemd /sysroot/sbin/init; do
    if ! [ -f "$init" ] || ! { : < "$init"; } 2> /dev/null; then
        init_missing=$init
        break
    fi
done

measure() {
    if [ -n "$init_missing" ]; then
        local msg="tgos-measure-deployment: the system's init $init_missing does not open; measuring '$1' into PCR 11, then restarting"
        echo "$msg"
        # The restart throws the initrd's journal away; the kernel's log at error level reaches the console even with
        # 'quiet', so the reason can be read there (the release thread's review).
        { echo "<3>$msg" > /dev/kmsg; } 2> /dev/null || true
        "$PCREXTEND" ${GRACEFUL:+"$GRACEFUL"} "$1"
        exit 1
    fi
    echo "tgos-measure-deployment: measuring '$1' into PCR 11${GRACEFUL:+ (no TPM 2.0 in the firmware: --graceful)}"
    exec "$PCREXTEND" ${GRACEFUL:+"$GRACEFUL"} "$1"
}

IFS= read -r cmdline < /proc/cmdline || true
case "$cmdline" in
    *[![:print:]]*) measure "tgos-deployment:unpinned:cmdline" ;;
esac

# D-129: no CAP_SYS_RAWIO in any capability set (bounding, permitted, effective, inheritable, ambient) of PID 1 or of any
# thread still running, nor in the usermode helpers' set. Only the pinned initrd's own programs have run so far (K-10
# identifies it), so the scan looks for an honest process started before the lock, not for one that hides. Kernel threads
# (PF_KTHREAD) are the kernel's own, and an ended thread (state Z or X) runs nothing; a set that cannot be read counts as
# holding the capability. The scan runs twice, so that the child of a process that ended during the first is seen.
# A status file is read in one go and then taken apart (E-370). Read line by line with `read`, bash reads 4 KB and seeks
# back to the end of each line, and each seek makes the kernel write the file anew: when a line before the capability
# sets changes length in between (State, Vm*, as PID 1's do while it starts units), the lines tear, and a process without
# the capability was counted as a holder (rawio-holder on a good start: 1 start in about 22 in E-273's VM case,
# VIRTUAL). A status file is made once for each open, so one read from start to end sees one state.
PROC=/proc
CAP_SYS_RAWIO=17
PF_KTHREAD=$((0x00200000))
holds_rawio() {                                  # $1: a status file. True when a set holds the capability or is unreadable.
    local status key value seen=0
    { status=$(< "$1"); } 2> /dev/null || return 0
    while read -r key value; do
        case "$key" in
            CapInh:|CapPrm:|CapEff:|CapBnd:|CapAmb:) ;;
            *) continue ;;
        esac
        seen=$((seen + 1))
        case "$value" in
            ""|*[!0-9a-fA-F]*) return 0 ;;
        esac
        (( (16#$value >> CAP_SYS_RAWIO) & 1 )) && return 0
    done <<< "$status"
    [ "$seen" = 5 ] && return 1
    return 0
}
name_of() {                                      # a task's name, printable characters only
    local comm=""
    read -r comm 2> /dev/null < "$1/comm"
    comm=${comm//[^[:alnum:]._-]/?}
    echo "${comm:0:32}"
}
scan() {
    local d t stat fields tasks
    for d in "$PROC"/[0-9]*; do
        { stat=$(< "$d/stat"); } 2> /dev/null || continue           # ended meanwhile
        read -r -a fields <<< "${stat##*) }"                         # the fields after "pid (comm) ": flags is the 7th
        case "${fields[6]:-}" in
            ""|*[!0-9]*) ;;
            *) (( fields[6] & PF_KTHREAD )) && continue ;;
        esac
        tasks=("$d"/task/[0-9]*)
        [ -e "${tasks[0]}" ] || tasks=("$d")                          # no task list: the process itself
        for t in "${tasks[@]}"; do
            { stat=$(< "$t/stat"); } 2> /dev/null || continue
            read -r -a fields <<< "${stat##*) }"
            case "${fields[0]:-}" in
                Z|X) continue ;;
            esac
            if holds_rawio "$t/status"; then
                [ -e "$t/stat" ] || continue                          # ended meanwhile
                echo "tgos-measure-deployment: CAP_SYS_RAWIO held by pid ${d##*/}, thread ${t##*/} ($(name_of "$t"))"
                return 0
            fi
        done
    done
    return 1
}
if holds_rawio "$PROC/1/status"; then
    echo "tgos-measure-deployment: PID 1 still holds CAP_SYS_RAWIO (or its sets cannot be read)"
    measure "tgos-deployment:unpinned:rawio"
fi
read -r umh_lo _ 2> /dev/null < "$PROC/sys/kernel/usermodehelper/bset" || umh_lo=""
case "$umh_lo" in
    ""|*[!0-9]*) echo "tgos-measure-deployment: the usermode helpers' set cannot be read"
                 measure "tgos-deployment:unpinned:rawio" ;;
esac
if (( (umh_lo >> CAP_SYS_RAWIO) & 1 )); then
    echo "tgos-measure-deployment: the kernel's usermode helpers still get CAP_SYS_RAWIO"
    measure "tgos-deployment:unpinned:rawio"
fi
set +f
if scan || scan; then
    set -f
    measure "tgos-deployment:unpinned:rawio-holder"
fi
set -f

# ostree-prepare-root takes the FIRST 'ostree=' word, splitting at single spaces (otcore_find_proc_cmdline_key).
target=""
for w in $cmdline; do
    case "$w" in
        ostree=*) target="${w#ostree=}"; break ;;
    esac
done
[ -n "$target" ] || measure "tgos-deployment:unpinned:no-ostree"
case "$target" in
    /ostree/*) ;;
    *) measure "tgos-deployment:unpinned:ostree-path" ;;
esac
case " $cmdline " in
    *" ostree.prepare-root.composefs="*) measure "tgos-deployment:unpinned:composefs-karg" ;;
esac

# After ostree-prepare-root, the physical root is /sysroot/sysroot and the deployment is mounted at /sysroot.
deploy=$(readlink -e "/sysroot/sysroot$target") || measure "tgos-deployment:unpinned:no-deployment"
case "$deploy" in
    /sysroot/sysroot/ostree/deploy/*/deploy/*) ;;
    *) measure "tgos-deployment:unpinned:deployment-path" ;;
esac
cfs="$deploy/.ostree.cfs"
[ -f "$cfs" ] || measure "tgos-deployment:unpinned:no-composefs-image"

# What is mounted at /sysroot: composefs is an overlay whose source is 'composefs'; verity=require is in its options. The
# mount table is read from start to end first, without seeking back, as the status files above are (E-370): read line by
# line, a mount option of another length elsewhere tore lines. A table over 4 KB still takes several reads, each of whole
# lines, so a mount made or removed between two of them may be seen or not.
mode=""
{ mountinfo=$(< /proc/self/mountinfo); } 2> /dev/null || measure "tgos-deployment:unpinned:not-composefs"
while read -r _ _ _ _ mnt _ rest; do
    [ "$mnt" = /sysroot ] || continue
    fs=" $rest"
    fs=${fs#* - }
    set -- $fs
    if [ "${1:-}" = overlay ] && [ "${2:-}" = composefs ]; then
        case ",${3:-}," in
            *,verity=require,*) mode=composefs-verity ;;
            *) mode=composefs ;;
        esac
    else
        mode=""
    fi
done <<< "$mountinfo"
[ -n "$mode" ] || measure "tgos-deployment:unpinned:not-composefs"

# The system's init (checked at the top): a start whose init does not open is never measured as pinned.
[ -z "$init_missing" ] || measure "tgos-deployment:unpinned:init"

# sha256sum prints "<hex>  <file>"
out=$(sha256sum -b < "$cfs") || measure "tgos-deployment:unpinned:digest"
digest=${out%% *}
case "$digest" in
    *[!0-9a-f]*|"") measure "tgos-deployment:unpinned:digest" ;;
esac
[ ${#digest} -eq 64 ] || measure "tgos-deployment:unpinned:digest"
measure "tgos-deployment:$mode:cfs-sha256:$digest"
