#!/bin/bash
# The base's own programs (KDE's kreadconfig6, systemd's generators, NetworkManager, WirePlumber, Python) read the files of the everyday fixes (docs/linux-annoyances.md) in the unpacked base, first without and
# then with TGOS's files. About 30 seconds.
#
#     python3 -I tools/unpack-base.py /some/folder        # once: 11 GB
#     sudo evidence/fixes/everyday-on-the-base/on-the-base.sh /some/folder
#
# For a throwaway container, not for a PC that somebody uses. As evidence/fixes/everyday-sound/on-the-base.sh: an overlay in FOLDER.work that is removed at the end, own namespaces, /proc/sys read-only, no device.
set -eu
[ $# = 1 ] && [ -f "$1/usr/lib/os-release" ] && [ "$(id -u)" = 0 ] || { sed -n '2,8p' "$0"; exit 2; }
here=$(cd "$(dirname "$0")" && pwd); image=$here/../../../image; sound=$here/../everyday-sound/base; base=$(cd "$1" && pwd); work=$base.work; R=$work/root
mkdir "$work"
trap 'umount "$R" 2>/dev/null; rm -rf -- "$work"' EXIT
mkdir "$R" "$work/up" "$work/wk"
mount -t overlay overlay -o "lowerdir=$base,upperdir=$work/up,workdir=$work/wk" "$R"
inside() {
  unshare -m -p -n -i -u -f --propagation private bash -c '
    R=$1; shift
    mount -t proc proc "$R/proc"; mount --bind "$R/proc/sys" "$R/proc/sys"; mount -o remount,bind,ro "$R/proc/sys"
    mount -t tmpfs tmpfs "$R/dev"; mkdir "$R/dev/shm" "$R/dev/pts"; chmod 1777 "$R/dev/shm"; ln -s /proc/self/fd "$R/dev/fd"
    for n in null:1:3 zero:1:5 full:1:7 random:1:8 urandom:1:9 tty:5:0; do IFS=: read -r a b c <<<"$n"; mknod -m 666 "$R/dev/$a" c "$b" "$c"; done
    mount -t tmpfs tmpfs "$R/run"; mount -t tmpfs tmpfs "$R/tmp"; chmod 1777 "$R/tmp"
    exec chroot "$R" "$@"' bash "$R" "$@" 2> >(grep -vE '^dbus-|rtkit' >&2)
}
echo "== the base: $(sed -n 's/^OSTREE_VERSION=//p' "$R/usr/lib/os-release")"
mkdir "$R/wptest"; cp "$here"/in-the-base.sh "$here"/wireplumber.sh "$R/wptest/"
chroot "$R" systemd-sysusers >/dev/null 2>&1 || true
chroot "$R" useradd -M -u 1000 gamer 2>/dev/null
inside /usr/bin/bash /wptest/in-the-base.sh base
(cd "$image/files" && find etc usr -type f) | while read -r f; do
  mode=644; case $f in usr/bin/*|usr/libexec/*|*.sh) mode=755 ;; esac
  install -D -m $mode "$image/files/$f" "$R/$f"
done
inside /usr/bin/bash /wptest/in-the-base.sh tgos
# the made-up devices of E-290; the null sink also takes over the property that the tweak sets
sed 's/\["object.linger"\]=true/["object.linger"]=true, ["session.suspend-timeout-seconds"]=p["session.suspend-timeout-seconds"]/' "$sound/fake-devices-head.lua" |
  cat - "$R/usr/share/wireplumber/scripts/monitors/alsa.lua" "$sound/fake-devices-tail.lua" >"$R/wptest/fake-alsa.lua"
inside /usr/bin/bash -c 'mkdir -p /run/user/1000 /tmp/h; chown 1000:1000 /run/user/1000 /tmp/h
  exec setpriv --reuid 1000 --regid 1000 --clear-groups env -i PATH=/usr/bin HOME=/tmp/h XDG_RUNTIME_DIR=/run/user/1000 LC_ALL=C.UTF-8 dbus-run-session -- bash /wptest/wireplumber.sh'
