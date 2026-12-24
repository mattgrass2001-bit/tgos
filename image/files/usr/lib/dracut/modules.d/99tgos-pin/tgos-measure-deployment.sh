#!/bin/bash
# TGOS (D-115): measure the deployment that ostree-prepare-root mounted into PCR 11, between systemd's
# enter-initrd and leave-initrd barriers. Once D-129's check has passed, the start's security state is measured first
# (E-377, D-180, TGOS-MB-4; the verifier's check K-13 reads it):
#   tgos-posture:v3;lockdown=<level>;lsm=<list>;sig_enforce=<Y|N>;kexec_load_disabled=<0|1>;iommus=<n>;
#                   groups=<type>:<n>,...;no_group=<class>:<n>,...;kernel=<release>;mem_encrypt=<0|1>;
#                   identity=<device>+...,...;guard=<on|off>                              (one word, no line break)
# lockdown and lsm from securityfs, sig_enforce from the module parameter, the kexec latch from /proc/sys, the IOMMUs in
# /sys/class/iommu, how many IOMMU groups have each default domain type, and how many PCI devices without a group have
# each class (base class and subclass, as the device reports it: on AMD the IOMMU's own function 0806 and the host bridge
# 0600 have none, review RP77-1); `none` for an empty list, `?` for what cannot be read, a missing directory too.
# Version 2 (E-471, D-216, KI-210) adds the running kernel's release, whether the CPU flags show memory encryption (sme or
# sev), and the devices of each identity (passthrough) group, groups separated by `,` and a group's devices by `+`, each
# <vendor>.<class>.<bridge>.<iommu>.<removable>.<driver>.<drm>: what IO-1 reads to recognise the GPU in an AMD APU, which
# Linux 7.4's AMD IOMMU driver puts into an identity domain whatever amd_iommu=force_isolation says (identity_device()).
# Version 3 (E-670, D-345, KI-385) adds guard: on when tgos-memory-guard, tried out just before, keeps a program of root
# from the memory of one that it did not start, and lets nobody take it out again.
# Each stays true for the start: lockdown only rises, the security modules are fixed at boot,
# sig_enforce and kexec_load_disabled cannot be switched off,
# and a group's type needs CAP_SYS_RAWIO to change, which D-129's lock (checked below) takes from every process. The
# words measured before or by that check (unpinned:cmdline, unpinned:rawio, unpinned:rawio-holder) have no posture word.
# Then one word that counts the local settings which differ from the ones the system came with (E-650, D-335, TGOS-MB-5; the
# verifier's check K-14 reads it): tgos-settings:v1;<kind>=<n>;... , made by tgos-read-settings, or tgos-settings:unreadable.
# Then one word for the deployment, which K-11 reads:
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
# case 5b, VIRTUAL: with --graceful and no TPM both units went on). The drivers of a PC's usual TPMs are built into the kernel
# (CONFIG_TCG_TPM, _TIS, _CRB =y). The firmware can still name a TPM that Linux finds no device for: one that failed, or that the
# board only lists (KI-535). Then nothing can be measured, the start ends here like any other failed measurement, and
# tgos-cannot-measure, which the unit runs before the restart, leads the PC to General mode instead of round and round.
set -u
set -f                       # no pathname expansion of command-line words
PCREXTEND=/usr/lib/systemd/systemd-pcrextend
MEMORY_GUARD=/usr/libexec/tgos/tgos-memory-guard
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
        exit 3                       # tgos-cannot-measure knows this case by it: General mode would run the same broken system
    fi
    echo "tgos-measure-deployment: measuring '$1' into PCR 11${GRACEFUL:+ (no TPM 2.0 in the firmware: --graceful)}"
    exec "$PCREXTEND" ${GRACEFUL:+"$GRACEFUL"} "$1"
}

# E-377: the security state, read and measured once D-129's check below has found no process with CAP_SYS_RAWIO, before
# every deployment word that follows that check. A part that cannot be read is `?`; the word stays under the 512
# characters that the verifier reads of a PCR 11 word (eventlog/systemd_log.py MAX_WORD).
SYS=/sys
GROUP_TYPES="DMA DMA-FQ blocked identity unknown unmanaged"   # what iommu_group_show_type() writes (Linux v7.3), in order
# The word's limits, which keep it under 512 characters whatever the PC has (tests/test_posture.py): more classes without a
# group, more devices in identity groups, a longer list of security modules or kernel release, or a count over 9999 give `?`.
MAX_CLASSES=6
MAX_IDENTITY=2
MAX_LSM=96
MAX_KERNEL=48
MAX_COUNT=9999
CPU_FLAGS=$'(^|\n)flags[[:blank:]]*:([^\n]*)'                 # the first `flags` line of /proc/cpuinfo (x86)

# One device of an identity group: what IO-1 needs to recognise the GPU in an AMD APU (src/tgos/policy/checks.py
# amd_apu_igpu_identity_groups, status/collectors.py iommu_group_identity), read the same way, `?` for what cannot be read:
#   vendor, class     four hex digits (class: base class and subclass)
#   bridge            the vendor of the PCI device above it in sysfs (its upstream bridge), or `root` on a root bus
#   iommu             ivhd (AMD-Vi) or dmar (Intel VT-d), the kind of IOMMU unit its `iommu` link names; `-` without one
#   removable         f (fixed), r (removable), u (unknown), `-` without the file
#   driver            the bound driver's name, `-` without one
#   drm               1 when the device has a drm directory: its GPU driver has registered a card, which it does at the
#                     end of a probe that went through. The driver link alone appears before the probe (drivers/base/dd.c
#                     really_probe() adds it, then probes), so a device a GPU driver refuses has one for a moment.
identity_device() {
    local real parent v vendor='?' class='?' bridge='?' iommu='?' rem='?' driver='?' drm=0
    real=$(readlink -f "$1" 2> /dev/null) || real=''
    if [ -n "$real" ] && [ -d "$real" ]; then
        if { v=$(< "$real/vendor"); } 2> /dev/null; then
            case "$v" in 0x[0-9a-f][0-9a-f][0-9a-f][0-9a-f]) vendor=${v:2:4} ;; esac
        fi
        if { v=$(< "$real/class"); } 2> /dev/null; then
            case "$v" in 0x[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]) class=${v:2:4} ;; esac
        fi
        parent=${real%/*}
        case "${parent##*/}" in
            [0-9a-f][0-9a-f][0-9a-f][0-9a-f]:[0-9a-f][0-9a-f]:[0-9a-f][0-9a-f].[0-7]|\
            [0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]:[0-9a-f][0-9a-f]:[0-9a-f][0-9a-f].[0-7])
                if [ -e "$parent/vendor" ]; then
                    if { v=$(< "$parent/vendor"); } 2> /dev/null; then
                        case "$v" in 0x[0-9a-f][0-9a-f][0-9a-f][0-9a-f]) bridge=${v:2:4} ;; esac
                    fi
                else
                    bridge=root
                fi ;;
            *) bridge=root ;;
        esac
        if [ -L "$real/iommu" ]; then
            v=$(readlink -f "$real/iommu" 2> /dev/null) || v=''
            case "${v##*/}" in
                ivhd[0-9]*) iommu=ivhd ;;
                dmar[0-9]*) iommu=dmar ;;
            esac
        else
            iommu=-
        fi
        if [ -e "$real/removable" ]; then
            if { v=$(< "$real/removable"); } 2> /dev/null; then
                case "$v" in fixed) rem=f ;; removable) rem=r ;; unknown) rem=u ;; esac
            fi
        else
            rem=-
        fi
        if [ -L "$real/driver" ]; then
            v=$(readlink -f "$real/driver" 2> /dev/null) || v=''
            v=${v##*/}
            case "$v" in
                ""|*[!a-z0-9_-]*) ;;
                *) [ "${#v}" -le 16 ] && driver=$v ;;
            esac
        else
            driver=-
        fi
        [ -d "$real/drm" ] && drm=1
    fi
    echo "$vendor.$class.$bridge.$iommu.$rem.$driver.$drm"
}

# Review RV471-2 of E-471: the initrd may read the state while the GPU driver is still probing an AMD APU's GPU, which
# Linux 7.4 puts into an identity group, and K-13 then says unknown (no registered card yet). Where an identity group holds
# a device of AMD's vendor (0x1002) and a display class that has no drm directory, and no driver but amdgpu or radeon has
# it, the script waits for the card, at most GPU_WAIT tenths of a second. Every other PC reads at once.
GPU_WAIT=50
gpu_pending() {
    local d dev t v c drv
    for d in "$SYS"/kernel/iommu_groups/*; do
        { t=$(< "$d/type"); } 2> /dev/null || continue
        [ "$t" = identity ] || continue
        for dev in "$d"/devices/*; do
            [ -e "$dev" ] && ! [ -d "$dev/drm" ] || continue
            { v=$(< "$dev/vendor"); c=$(< "$dev/class"); } 2> /dev/null || continue
            case "$v:$c" in
                0x1002:0x0300??|0x1002:0x0380??) ;;
                *) continue ;;
            esac
            if [ -L "$dev/driver" ]; then
                drv=$(readlink -f "$dev/driver" 2> /dev/null) || drv=''
                case "${drv##*/}" in amdgpu|radeon) ;; *) continue ;; esac
            fi
            return 0
        done
    done
    return 1
}

posture_word() {
    local v lockdown='?' lsm='?' sig='?' kexec='?' iommus=0 groups='' no_group='' order='' d k n t c
    local kernel='?' mem='?' identity='' members dev devices=0 over guard=off
    local -A count=() ungrouped=()
    if { v=$(< "$SYS/kernel/security/lockdown"); } 2> /dev/null; then
        case "$v" in
            *"[none]"*) lockdown=none ;;
            *"[integrity]"*) lockdown=integrity ;;
            *"[confidentiality]"*) lockdown=confidentiality ;;
        esac
    fi
    if { v=$(< "$SYS/kernel/security/lsm"); } 2> /dev/null; then
        case "$v" in
            ""|*[!a-z0-9_,]*) ;;
            *) [ "${#v}" -le "$MAX_LSM" ] && lsm=$v ;;
        esac
    fi
    if { v=$(< "$SYS/module/module/parameters/sig_enforce"); } 2> /dev/null; then
        case "$v" in
            Y|N) sig=$v ;;
        esac
    fi
    if { v=$(< "$PROC/sys/kernel/kexec_load_disabled"); } 2> /dev/null; then
        case "$v" in
            0|1) kexec=$v ;;
        esac
    fi
    if { v=$(< "$PROC/sys/kernel/osrelease"); } 2> /dev/null; then
        case "$v" in
            ""|*[!0-9A-Za-z._+-]*) ;;
            *) [ "${#v}" -le "$MAX_KERNEL" ] && kernel=$v ;;
        esac
    fi
    # IO-1 takes either CPU flag, sme or sev, as memory encryption, which rules the identity domain of an APU's GPU out;
    # so does K-13. Whether the flag also shows that the kernel uses it is not read here (review RV471-6).
    if { v=$(< "$PROC/cpuinfo"); } 2> /dev/null && [[ $v =~ $CPU_FLAGS ]]; then
        case " ${BASH_REMATCH[2]} " in
            *[[:blank:]]sme[[:blank:]]*|*[[:blank:]]sev[[:blank:]]*) mem=1 ;;
            *) mem=0 ;;
        esac
    fi
    set +f
    for d in "$SYS"/class/iommu/*; do
        [ -e "$d" ] && iommus=$((iommus + 1))
    done
    for d in "$SYS"/kernel/iommu_groups/*; do
        [ -e "$d" ] || continue
        if ! { t=$(< "$d/type"); } 2> /dev/null; then
            groups='?'
            break
        fi
        case "$t" in
            DMA|DMA-FQ|blocked|identity|unknown|unmanaged) ;;
            *) groups='?'; break ;;
        esac
        count[$t]=$(( ${count[$t]:-0} + 1 ))
        [ "$t" = identity ] && [ "$identity" != '?' ] || continue
        members=''
        for dev in "$d"/devices/*; do
            [ -e "$dev" ] || continue
            devices=$((devices + 1))
            if [ "$devices" -gt "$MAX_IDENTITY" ]; then
                members=''
                break
            fi
            members="${members:+$members+}$(identity_device "$dev")"
        done
        if [ -z "$members" ]; then
            identity='?'                       # more devices than the word holds, or a group without a device to name
        else
            identity="${identity:+$identity,}$members"
        fi
    done
    for d in "$SYS"/bus/pci/devices/*; do                     # in the order of their addresses
        [ -e "$d" ] || continue
        [ -e "$d/iommu_group" ] && continue
        if ! { c=$(< "$d/class"); } 2> /dev/null; then
            no_group='?'
            break
        fi
        case "$c" in
            0x[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]) c=${c:2:4} ;;
            *) no_group='?'; break ;;
        esac
        if [ -z "${ungrouped[$c]:-}" ]; then
            order="${order:+$order }$c"
            ungrouped[$c]=0
        fi
        ungrouped[$c]=$(( ${ungrouped[$c]} + 1 ))
    done
    set -f
    [ -d "$SYS/class/iommu" ] || iommus='?'
    [ "$iommus" = '?' ] || [ "$iommus" -le "$MAX_COUNT" ] || iommus='?'
    [ -d "$SYS/kernel/iommu_groups" ] || groups='?'
    [ -d "$SYS/bus/pci/devices" ] || no_group='?'
    if [ "$no_group" != '?' ]; then
        set -- $order
        if [ "$#" -gt "$MAX_CLASSES" ]; then
            no_group='?'
        else
            over=''
            for c in $order; do
                no_group="${no_group:+$no_group,}$c:${ungrouped[$c]}"
                [ "${ungrouped[$c]}" -le "$MAX_COUNT" ] || over=1
            done
            no_group=${no_group:-none}
            [ -z "$over" ] || no_group='?'
        fi
    fi
    if [ "$groups" != '?' ]; then
        over=''
        for k in $GROUP_TYPES; do
            n=${count[$k]:-0}
            [ "$n" -gt 0 ] && groups="${groups:+$groups,}$k:$n"
            [ "$n" -le "$MAX_COUNT" ] || over=1
        done
        groups=${groups:-none}
        [ -z "$over" ] || groups='?'
    fi
    if [ "$groups" = '?' ]; then
        identity='?'
    else
        identity=${identity:-none}
    fi
    "$MEMORY_GUARD" check > /dev/null && guard=on
    echo "tgos-posture:v3;lockdown=$lockdown;lsm=$lsm;sig_enforce=$sig;kexec_load_disabled=$kexec;iommus=$iommus;groups=$groups;no_group=$no_group;kernel=$kernel;mem_encrypt=$mem;identity=$identity;guard=$guard"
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

# E-377: no process holds CAP_SYS_RAWIO now, and none can get it (PID 1's bounding set and the usermode helpers' set lack
# it), so no IOMMU group's type can change from here on (iommu_group_store_type). The state is read now and measured,
# after the wait for an APU's GPU card above (gpu_pending), which is bounded and changes nothing that is read.
set +f
waited=0
while [ "$waited" -lt "$GPU_WAIT" ] && gpu_pending; do
    sleep 0.1
    waited=$((waited + 1))
done
set -f
[ "$waited" -eq 0 ] || echo "tgos-measure-deployment: waited ${waited}00 ms for the GPU driver's card of an AMD APU"
posture=$(posture_word)
# A function that stopped early (an unset variable under set -u, say) gives an empty word, which pcrextend refuses: the
# start would restart every time. Such a word is measured as unreadable instead, and K-13 says so (release thread's note).
case "$posture" in
    "tgos-posture:v3;"*) ;;
    *) posture="tgos-posture:unreadable" ;;
esac
echo "tgos-measure-deployment: measuring '$posture' into PCR 11${GRACEFUL:+ (no TPM 2.0 in the firmware: --graceful)}"
"$PCREXTEND" ${GRACEFUL:+"$GRACEFUL"} "$posture" || exit 1     # a failed measurement stops the start, as measure()'s does

# E-650: the local settings, compared now, before anything of the system runs and before the initrd mounts what the system's
# /etc/fstab asks for (Before=initrd-parse-etc.service). A comparison that fails or takes too long is measured as unreadable:
# it never stops a start.
SETTINGS_LIMIT=60
settings=$(timeout -s KILL "$SETTINGS_LIMIT" /usr/libexec/tgos-read-settings) || settings=""
case "$settings" in
    *[!a-z0-9:\;=?-]*) settings="" ;;
esac
case "$settings" in
    "tgos-settings:v1;"*) ;;
    *) settings="tgos-settings:unreadable"
       umount /run/tgos-settings/var 2> /dev/null || true           # left there when the time was over
       rm -f /run/tgos-settings/tree.was /run/tgos-settings/tree.is /run/tgos-settings/changed ;;
esac
echo "tgos-measure-deployment: measuring '$settings' into PCR 11${GRACEFUL:+ (no TPM 2.0 in the firmware: --graceful)}"
"$PCREXTEND" ${GRACEFUL:+"$GRACEFUL"} "$settings" || exit 1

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
# With composefs, ostree-prepare-root mounts nothing at or below /sysroot/usr, except the folder of changes that `ostree admin
# unlock --hotfix` leaves in the deployment (.usr-ovl-upper): then /usr is not the measured one, although /sysroot is (KI-376).
mode=""
covered=""
{ mountinfo=$(< /proc/self/mountinfo); } 2> /dev/null || measure "tgos-deployment:unpinned:not-composefs"
while read -r _ _ _ _ mnt _ rest; do
    case "$mnt" in /sysroot/usr|/sysroot/usr/*) covered=$mnt ;; esac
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
[ -z "$covered" ] || measure "tgos-deployment:unpinned:usr-covered"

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
