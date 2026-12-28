#!/bin/bash
# The settings that TGOS turns on by default (docs/tweaks.md) in the unpacked base: first without TGOS's files, then with them. The base's own programs run (systemd's generators, udev, just,
# ujust, sudo, visudo, modprobe) for a made-up account and with made-up cards. About 5 seconds.
#
#     python3 -I tools/unpack-base.py /some/folder        # once: 11 GB
#     sudo evidence/fixes/tweaks-on-by-default/on-the-base.sh /some/folder
#
# For a throwaway container, not for a PC that somebody uses. The changes go to an overlay in FOLDER.tweaks that is removed at the end. Own namespaces, no device.
set -eu
[ $# = 1 ] && [ -f "$1/usr/lib/os-release" ] && [ "$(id -u)" = 0 ] || { sed -n '2,8p' "$0"; exit 2; }
here=$(cd "$(dirname "$0")" && pwd); repo=$here/../../..; base=$(cd "$1" && pwd); work=$base.tweaks; R=$work/root
mkdir "$work"
trap 'umount "$R" 2>/dev/null; rm -rf -- "$work"' EXIT
mkdir "$R" "$work/up" "$work/wk"
mount -t overlay overlay -o "lowerdir=$base,upperdir=$work/up,workdir=$work/wk" "$R"
echo "== the base: $(sed -n 's/^OSTREE_VERSION=//p' "$R/usr/lib/os-release")"
chroot "$R" useradd -M -u 1000 -G wheel -p "$(openssl passwd -6 only-for-this-test)" gamer 2>/dev/null
# tools/unpack-base.py says why these links can be plain files with their target in them
for f in "$R"/etc/pam.d/*; do [ -L "$f" ] || [[ $(head -c 100 "$f" | tr -d '\0') != /etc/authselect/* ]] || ln -sf "$(cat "$f")" "$f"; done
mkdir -p "$R/tweaks/build"; cp "$here"/{fsr4,the-rest}.sh "$here"/{type-a-password,answer-the-questions}.py "$R/tweaks/"; cp "$repo/image/build/fsr4-default.py" "$R/tweaks/build/"
inside() {                                                 # PROGRAM...: runs as root in the base, with a made-up /sys
  unshare -m -p -n -i -u -f --propagation private bash -c '
    R=$1; shift
    mount -t proc proc "$R/proc"
    mount -t tmpfs tmpfs "$R/sys"; mkdir -p "$R/sys/bus/pci/devices"; chmod -R 777 "$R/sys"
    mount -t tmpfs tmpfs "$R/dev"; mkdir "$R/dev/pts" "$R/dev/shm"; mount -t devpts -o newinstance,ptmxmode=0666,mode=0620,gid=5 devpts "$R/dev/pts"; ln -s pts/ptmx "$R/dev/ptmx"; ln -s /proc/self/fd "$R/dev/fd"
    for n in null:1:3 zero:1:5 random:1:8 urandom:1:9 tty:5:0; do IFS=: read -r a b c <<<"$n"; mknod -m 666 "$R/dev/$a" c "$b" "$c"; done
    mount -t tmpfs tmpfs "$R/run"; mount -t tmpfs tmpfs "$R/tmp"; chmod 1777 "$R/tmp"; mkdir -p "$R/run/user/1000"; chown 1000:1000 "$R/run/user/1000"
    exec chroot "$R" env -i PATH=/usr/bin:/usr/sbin LC_ALL=C.UTF-8 "$@"' bash "$R" "$@"
}
both() {
  inside setpriv --reuid 1000 --regid 1000 --clear-groups env HOME=/tmp/home XDG_RUNTIME_DIR=/run/user/1000 bash /tweaks/fsr4.sh "$1"
  inside bash /tweaks/the-rest.sh "$1"
}
both base
echo; echo "== TGOS's files and the lines of image/build/build.sh"
for f in etc/sudoers.d/enable-pwfeedback usr/lib/systemd/user-environment-generators/20-tgos-upscaling usr/lib/udev/rules.d/72-tgos-{broadcom-wifi,mediatek-wifi,logitech-wheels,disk-wakes-nothing}.rules; do
  mode=$(sed -n '/^  case "\$f" in$/,/^  esac$/p' "$repo/image/build/build.sh" | cat <(echo "f=./$f") - <(echo 'echo $mode') | bash); echo "$mode $f"
  install -D -m "$mode" "$repo/image/files/$f" "$R/$f"
done
chroot "$R" /usr/bin/python3 -I /tweaks/build/fsr4-default.py
sed -n '/^while read -r list line; do$/,/^LINES$/p' "$repo/image/build/build.sh" >"$R/tweaks/lines.sh"; [ -s "$R/tweaks/lines.sh" ]; inside bash -eu /tweaks/lines.sh; echo "the lines of the base on which the rules stand are there"
inside udevadm verify --no-summary /usr/lib/udev/rules.d/72-tgos-{broadcom-wifi,mediatek-wifi,logitech-wheels,disk-wakes-nothing}.rules >"$work/said" 2>&1 || { cat "$work/said"; exit 1; }; echo "udev finds nothing wrong with the rules"
for f in usr/share/ublue-os/just/99-bazzite-fsr4.just usr/share/yafti/yafti.yml; do echo "-- $f"; diff "$base/$f" "$R/$f" || true; done
echo; both tgos
