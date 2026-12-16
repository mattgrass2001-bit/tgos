#!/bin/sh
# TGOS (D-115): on Protected Gaming Mode boots ostree-prepare-root mounts composefs with fs-verity required, once the
# deployment's files have fs-verity. prepare-root reads /usr/lib/ostree/prepare-root.conf, then
# /etc/ostree/prepare-root.conf; the last file found replaces the whole configuration, so this file must carry every
# setting.
#
# Until the files have fs-verity - the first protected start after the update that brings this initramfs, until
# tgos-verity-migrate.service on the running system has run `ostree admin post-copy` - the initramfs's own
# configuration stays (composefs without fs-verity), and tgos-measure-deployment measures 'composefs' instead of
# 'composefs-verity', so K-11 shows the deployment as not pinned. Requiring fs-verity on files that lack it stops the
# start: PID 1 cannot run /sbin/init (E-231 A, VIRTUAL). post-copy gives every object fs-verity first and each
# deployment's composefs image last (ostree_sysroot_update_post_copy, ostree 2026.4), so the image's fs-verity is the
# sign that the migration finished. The measurement reads what was mounted (/proc/self/mountinfo), not this decision.
set -u
set -f                       # no pathname expansion of command-line words

IFS= read -r cmdline < /proc/cmdline || cmdline=""
target=""
for w in $cmdline; do        # ostree-prepare-root takes the FIRST 'ostree=' word (otcore_find_proc_cmdline_key)
    case "$w" in
        ostree=*) target="${w#ostree=}"; break ;;
    esac
done
case "$target" in
    /ostree/*) ;;
    *) echo "tgos-pin-config: no usable ostree= word; the initramfs's configuration stays (no fs-verity)"; exit 0 ;;
esac

# Before ostree-prepare-root the physical root is mounted at /sysroot; the boot.N links are relative.
cfs="/sysroot$target/.ostree.cfs"
if ! fsverity measure "$cfs" > /dev/null 2>&1; then
    echo "tgos-pin-config: $cfs has no fs-verity yet (tgos-verity-migrate has not finished): composefs without fs-verity on this start, so the deployment is not pinned (K-11)"
    exit 0
fi

mkdir -p /etc/ostree
cat > /etc/ostree/prepare-root.conf.tmp <<'CONF'
[composefs]
enabled = verity
[sysroot]
readonly = true
CONF
mv /etc/ostree/prepare-root.conf.tmp /etc/ostree/prepare-root.conf
echo "tgos-pin-config: composefs with fs-verity required on this start"
