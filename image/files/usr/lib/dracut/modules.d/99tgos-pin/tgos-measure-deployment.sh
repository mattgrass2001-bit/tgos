#!/bin/bash
# TGOS (D-115, PROTOTYPE): measure the deployment that ostree-prepare-root mounted into PCR 11, between systemd's
# enter-initrd and leave-initrd barriers. One word is measured, and the verifier's check (K-11) reads it:
#   tgos-deployment:composefs-verity:sha256:<hex>  composefs is mounted with fs-verity required (overlayfs verity=require)
#   tgos-deployment:composefs:sha256:<hex>         composefs is mounted, the files behind it are not checked
#   tgos-deployment:unpinned:<reason>              anything else
# <hex> is the fs-verity digest (SHA-256, 4 KiB blocks) of the deployment's .ostree.cfs, computed from its content: verity
# mode does not check that file itself, so this measurement is what pins it. Only a failed measurement fails the unit
# (FailureAction=reboot-force, as systemd's own barrier); without a TPM nothing is measured (--graceful).
set -u
PCREXTEND=/usr/lib/systemd/systemd-pcrextend

measure() {
    echo "tgos-measure-deployment: measuring '$1' into PCR 11"
    exec "$PCREXTEND" --graceful "$1"
}

IFS= read -r cmdline < /proc/cmdline || true
case "$cmdline" in
    *[![:print:]]*) measure "tgos-deployment:unpinned:cmdline" ;;
esac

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

# fsverity-utils prints "sha256:<hex> <file>"
out=$(fsverity digest --hash-alg=sha256 --block-size=4096 "$cfs") || measure "tgos-deployment:unpinned:digest"
digest=${out%% *}
digest=${digest#sha256:}
case "$digest" in
    *[!0-9a-f]*|"") measure "tgos-deployment:unpinned:digest" ;;
esac
[ ${#digest} -eq 64 ] || measure "tgos-deployment:unpinned:digest"
measure "tgos-deployment:$mode:sha256:$digest"
