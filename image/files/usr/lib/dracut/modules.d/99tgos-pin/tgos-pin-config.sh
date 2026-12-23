#!/bin/sh
# TGOS (D-115): on Protected Gaming Mode boots ostree-prepare-root mounts composefs with fs-verity required, once the
# deployment's files have fs-verity. prepare-root reads /usr/lib/ostree/prepare-root.conf, then
# /etc/ostree/prepare-root.conf; the last file found replaces the whole configuration, so this file must carry every
# setting.
#
# Until the files have fs-verity - the first protected start after the update that brings this initramfs, until
# tgos-verity-migrate.service on the running system has given it to them - the initramfs's own
# configuration stays (composefs without fs-verity), and tgos-measure-deployment measures 'composefs' instead of
# 'composefs-verity', so K-11 shows the deployment as not pinned. Requiring fs-verity on files that lack it stops the
# start: PID 1 cannot run /sbin/init (E-231 A, VIRTUAL). The image's own fs-verity is no sign that the files have it:
# ostree of 0.1.9 and 0.1.10 writes the image of a new deployment with fs-verity as soon as the migration has begun, and the files
# that the deployment shares with older ones get theirs later (KI-254, D-214). So tgos-verity-migrate marks a deployment once it
# has seen every file of it with fs-verity: the sticky bit of its .ostree.cfs. The mark is no evidence. Without it the
# start is measured as not pinned, and a mark that somebody sets by hand can only stop the start. The measurement reads
# what was mounted (/proc/self/mountinfo), not this decision.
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
# lsattr's V flag is FS_VERITY_FL from FS_IOC_GETFLAGS: btrfs and ext4 report it for a file with fs-verity (Linux
# fs/btrfs/ioctl.c, fs/ext4/ext4.h; e2fsprogs lib/e2p/pf.c). No answer, or no V in the flags field, is "no fs-verity".
flags=$(lsattr -- "$cfs" 2>/dev/null) || flags=""
case "${flags%% *}" in
    *V*) ;;
    *)
        echo "tgos-pin-config: $cfs has no fs-verity yet (tgos-verity-migrate has not finished): composefs without fs-verity on this start, so the deployment is not pinned (K-11)"
        exit 0 ;;
esac
if ! [ -k "$cfs" ]; then
    echo "tgos-pin-config: tgos-verity-migrate has not marked $cfs: composefs without fs-verity on this start, so the deployment is not pinned (K-11)"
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
