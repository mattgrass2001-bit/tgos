#!/bin/bash
# FSR 4 by default (D-550) in the unpacked base: the build step changes the base's own recipe and Setup Portal's list, and then the base's own bash, just, ujust and systemd generators
# run for a made-up account on made-up graphics cards. About 20 seconds.
#
#     python3 -I tools/unpack-base.py /some/folder        # once: 11 GB
#     sudo evidence/fixes/fsr4-default/on-the-base.sh /some/folder
#
# For a throwaway container, not for a PC that somebody uses. The changes go to an overlay in FOLDER.fsr4 that is removed at the end. Own namespaces, no device.
set -eu
[ $# = 1 ] && [ -f "$1/usr/lib/os-release" ] && [ "$(id -u)" = 0 ] || { sed -n '2,8p' "$0"; exit 2; }
here=$(cd "$(dirname "$0")" && pwd); repo=$here/../../..; base=$(cd "$1" && pwd); work=$base.fsr4; R=$work/root
mkdir "$work"
trap 'umount "$R" 2>/dev/null; rm -rf -- "$work"' EXIT
mkdir "$R" "$work/up" "$work/wk"
mount -t overlay overlay -o "lowerdir=$base,upperdir=$work/up,workdir=$work/wk" "$R"
echo "== the base: $(sed -n 's/^OSTREE_VERSION=//p' "$R/usr/lib/os-release")"
chroot "$R" useradd -M -u 1000 gamer 2>/dev/null || true
mkdir "$R/fsr4test"; cp "$here/in-the-base.sh" "$R/fsr4test/"
inside() {
  unshare -m -p -n -i -u -f --propagation private bash -c '
    R=$1; shift
    mount -t proc proc "$R/proc"; mount -t tmpfs tmpfs "$R/sys"; mkdir -p "$R/sys/bus/pci/devices"; chmod 777 "$R/sys/bus/pci/devices"
    mount -t tmpfs tmpfs "$R/dev"; mknod -m 666 "$R/dev/null" c 1 3; ln -s /proc/self/fd "$R/dev/fd"
    mount -t tmpfs tmpfs "$R/run"; mount -t tmpfs tmpfs "$R/tmp"; chmod 1777 "$R/tmp"; mkdir -p "$R/run/user/1000"; chown 1000:1000 "$R/run/user/1000"
    exec chroot "$R" setpriv --reuid 1000 --regid 1000 --clear-groups env -i PATH=/usr/bin:/usr/sbin HOME=/tmp/home XDG_RUNTIME_DIR=/run/user/1000 LC_ALL=C.UTF-8 "$@"' bash "$R" "$@"
}
inside /usr/bin/bash /fsr4test/in-the-base.sh base
echo; echo "== the build step"
g=usr/lib/systemd/user-environment-generators/20-tgos-upscaling
install -D -m 755 "$repo/image/files/$g" "$R/$g"
mkdir "$R/fsr4test/build"; cp "$repo/image/build/fsr4-default.py" "$R/fsr4test/build/"
chroot "$R" /usr/bin/python3 -I /fsr4test/build/fsr4-default.py
diff -r -u "$base/usr/share/ublue-os/just" "$R/usr/share/ublue-os/just" | sed 's/^\(---\|+++\) .*\/\([^/\t]*\)\t.*/\1 \2/; /^diff /d' || true
diff "$base/usr/share/yafti/yafti.yml" "$R/usr/share/yafti/yafti.yml" || true
echo; inside /usr/bin/bash /fsr4test/in-the-base.sh tgos
