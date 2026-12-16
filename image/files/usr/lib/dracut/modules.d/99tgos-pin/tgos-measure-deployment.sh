#!/bin/bash
# TGOS (D-115): measure the deployment that ostree-prepare-root mounted into PCR 11, between systemd's
# enter-initrd and leave-initrd barriers. One word is measured, and the verifier's check (K-11) reads it:
#   tgos-deployment:composefs-verity:cfs-sha256:<hex>  composefs is mounted with fs-verity required (overlayfs verity=require)
#   tgos-deployment:composefs:cfs-sha256:<hex>         composefs is mounted, the files behind it are not checked
#   tgos-deployment:unpinned:<reason>                  anything else
# The reasons rawio and rawio-holder say that the IOMMU domain type lock is missing (D-129): the deployment is measured as
# pinned only where PID 1, the kernel's usermode helpers and every process still running lack CAP_SYS_RAWIO
# (tgos-rawio-lock.service dropped it). Every later process descends from one of them, so none can change an IOMMU group's
# type for the rest of the boot, whatever the real root's /etc says.
# <hex> is the SHA-256 of the deployment's .ostree.cfs, read from its content. sha256sum (coreutils) replaces the fsverity
# program: with it, dracut refused the module in PR 130's first CI build without naming the missing program. Verity mode
# does not check that file itself, so this measurement is what pins it. Only a failed measurement fails the unit
# (FailureAction=reboot-force, as systemd's own barrier).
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

measure() {
    echo "tgos-measure-deployment: measuring '$1' into PCR 11${GRACEFUL:+ (no TPM 2.0 in the firmware: --graceful)}"
    exec "$PCREXTEND" ${GRACEFUL:+"$GRACEFUL"} "$1"
}

IFS= read -r cmdline < /proc/cmdline || true
case "$cmdline" in
    *[![:print:]]*) measure "tgos-deployment:unpinned:cmdline" ;;
esac

# D-129: no CAP_SYS_RAWIO in PID 1's bounding set, in the usermode helpers' set, or in any process still running. Kernel
# threads (PF_KTHREAD) are the kernel's own, and a zombie runs nothing. An unreadable value counts as the capability.
PROC=/proc
CAP_SYS_RAWIO=17
PF_KTHREAD=$((0x00200000))
rawio_in() {
    case "$1" in
        ""|*[!0-9a-fA-F]*) return 0 ;;
    esac
    (( (16#$1 >> CAP_SYS_RAWIO) & 1 ))
}
capbnd_of() {
    local key value
    { while read -r key value; do
        [ "$key" = CapBnd: ] && { echo "$value"; return 0; }
    done < "$1"; } 2> /dev/null
    return 1
}
bnd=$(capbnd_of "$PROC/1/status") || bnd=""
rawio_in "$bnd" && measure "tgos-deployment:unpinned:rawio"
read -r umh_lo _ < "$PROC/sys/kernel/usermodehelper/bset" 2> /dev/null || umh_lo=""
case "$umh_lo" in
    ""|*[!0-9]*) measure "tgos-deployment:unpinned:rawio" ;;
esac
(( (umh_lo >> CAP_SYS_RAWIO) & 1 )) && measure "tgos-deployment:unpinned:rawio"
set +f
for d in "$PROC"/[0-9]*; do
    { stat=$(< "$d/stat"); } 2> /dev/null || continue            # gone meanwhile
    read -r -a fields <<< "${stat##*) }"                          # the fields after "pid (comm) ": state is the first
    [ "${fields[0]:-}" = Z ] && continue
    case "${fields[6]:-}" in
        ""|*[!0-9]*) ;;
        *) (( fields[6] & PF_KTHREAD )) && continue ;;
    esac
    bnd=$(capbnd_of "$d/status") || continue
    rawio_in "$bnd" && { set -f; measure "tgos-deployment:unpinned:rawio-holder"; }
done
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

# What is mounted at /sysroot: composefs is an overlay whose source is 'composefs'; verity=require is in its options.
mode=""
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
done < /proc/self/mountinfo
[ -n "$mode" ] || measure "tgos-deployment:unpinned:not-composefs"

# sha256sum prints "<hex>  <file>"
out=$(sha256sum -b < "$cfs") || measure "tgos-deployment:unpinned:digest"
digest=${out%% *}
case "$digest" in
    *[!0-9a-f]*|"") measure "tgos-deployment:unpinned:digest" ;;
esac
[ ${#digest} -eq 64 ] || measure "tgos-deployment:unpinned:digest"
measure "tgos-deployment:$mode:cfs-sha256:$digest"
