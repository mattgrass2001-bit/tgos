#!/bin/bash
# Runs the programs of the unpacked base with TGOS's files of items 17 and 18 (docs/linux-annoyances.md) on made-up hardware: its TuneD with tuned-ppd, and its PipeWire with WirePlumber. About 50 seconds.
#
#     python3 -I tools/unpack-base.py /some/folder        # once: 11 GB
#     sudo evidence/fixes/everyday-sound/on-the-base.sh /some/folder
#
# It needs root and `unshare` and is meant for a throwaway container, not for a PC that somebody uses. The base's folder is not changed: everything is written to an overlay in FOLDER.work, which is
# removed at the end. The programs run in their own namespaces (mounts, processes, network) with a made-up /sys and a /dev of seven files, so they reach no device of this machine; /proc/sys is read-only.
set -eu
[ $# = 1 ] && [ -f "$1/usr/lib/os-release" ] && [ "$(id -u)" = 0 ] || { sed -n '2,9p' "$0"; exit 2; }
here=$(cd "$(dirname "$0")" && pwd); image=$here/../../../image; base=$(cd "$1" && pwd); work=$base.work; R=$work/root
mkdir "$work"
trap 'umount "$R" 2>/dev/null; rm -rf -- "$work"' EXIT
mkdir "$R" "$work/up" "$work/wk"
mount -t overlay overlay -o "lowerdir=$base,upperdir=$work/up,workdir=$work/wk" "$R"

inside() {  # script, arguments: runs a script of this folder in the base
  local with=/usr/bin/bash
  [[ $1 != *.py ]] || with="/usr/bin/python3 -I"
  unshare -m -p -n -i -u -f --propagation private bash -c '
    R=$1; shift
    mount -t proc proc "$R/proc"; mount --bind "$R/proc/sys" "$R/proc/sys"; mount -o remount,bind,ro "$R/proc/sys"
    mount -t tmpfs tmpfs "$R/dev"; mkdir "$R/dev/shm" "$R/dev/pts"; chmod 1777 "$R/dev/shm"; ln -s /proc/self/fd "$R/dev/fd"
    for n in null:1:3 zero:1:5 full:1:7 random:1:8 urandom:1:9 tty:5:0; do IFS=: read -r a b c <<<"$n"; mknod -m 666 "$R/dev/$a" c "$b" "$c"; done
    mount -t tmpfs tmpfs "$R/run"; mount -t tmpfs tmpfs "$R/tmp"; chmod 1777 "$R/tmp"
    with=$1; shift; exec chroot "$R" $with "$@"' bash "$R" "$with" "$@" 2> >(grep -vE '^dbus-|rtkit' >&2)
}

echo "== the base: $(sed -n 's/^OSTREE_VERSION=//p' "$R/usr/lib/os-release")"
(cd "$image/files" && find usr/lib/tuned usr/share/wireplumber -type f) | while read -r f; do
  mode=644; [ "${f##*/}" != script.sh ] || mode=755
  install -D -m $mode "$image/files/$f" "$R/$f"
done
mkdir "$R/wptest"
cp -a "$base/usr/lib/tuned/profiles" "$R/wptest/base-profiles"
python3 -I "$image/build/sound-profiles.py" --root "$R"
diff -r "$R/wptest/base-profiles" "$R/usr/lib/tuned/profiles" | grep '^[<>O]' || true
cp "$here"/base/*.sh "$here"/base/*.py "$R/wptest/"
cat "$here/base/fake-devices-head.lua" "$R/usr/share/wireplumber/scripts/monitors/alsa.lua" "$here/base/fake-devices-tail.lua" >"$R/wptest/fake-alsa.lua"
bash "$here/base/fake-sys.sh" "$R/sys"
[ -s "$R/etc/machine-id" ] || echo 0123456789abcdef0123456789abcdef >"$R/etc/machine-id"
chroot "$R" systemd-sysusers >/dev/null 2>&1 || true                                          # the users of dbus-daemon and polkit
chroot "$R" useradd -M -u 1000 gamer 2>/dev/null
inside /wptest/wireplumber.sh >"$work/wireplumber.txt" & sound=$!                              # at the same time as TuneD: they share nothing but read-only files
for x in new laptop off leave; do inside /wptest/tuned.sh $x; done
inside /wptest/selinux.py
wait $sound
cat "$work/wireplumber.txt"
