#!/bin/bash
# enter.sh CASE.sh   Runs CASE.sh in a real Plasma session of the unpacked Bazzite base, without a VM and without a graphics card.
# As root, with an unpacked base (tools/unpack-base.py) in $BASE. Nothing in the base or in the checkout is changed.
#   TREE     the TGOS checkout whose notices are used (default: this one)
#   OUTPUTS  number of virtual screens, side by side (default 1); W and H their size, SC their scale
#   PRE      a file that is sourced before the session starts; $R is then the root of the session's file system
#   SECONDS_AT_MOST  the end of the whole run (default 120)
D=$(dirname "$(readlink -f "$0")"); CASE=$1
export D CASE BASE=${BASE:-/srv/base/root} TREE=${TREE:-$(readlink -f "$D/../../..")} T=${SECONDS_AT_MOST:-120} OUT=${OUT:-$(mktemp -d /tmp/plasma-XXXXXX)}
[ -d "$BASE/usr/bin" ] || { echo "no unpacked base in $BASE"; exit 9; }
mkdir -p "$OUT"
gcc -shared -fPIC -o "$OUT/shim.so" "$D/shim.c" -ldl || exit 9
chmod 777 "$OUT"
timeout -k 5 $((T + 10)) unshare -m -p -n -i -f --kill-child bash -c '
mount --make-rprivate /
O=$OUT/fs; mkdir -p $O; mount -t tmpfs -o size=700M tmpfs $O; mkdir -p $O/{up,work,root}; R=$O/root
mount -t overlay overlay -o lowerdir=$BASE,upperdir=$O/up,workdir=$O/work $R || exit 9
mount -t proc proc $R/proc; mount -t sysfs -o ro sys $R/sys; mount -t tmpfs tmpfs $R/run; mount -t tmpfs tmpfs $R/tmp; mount -t tmpfs tmpfs $R/dev
for d in null zero full random urandom; do touch $R/dev/$d; mount --bind /dev/$d $R/dev/$d; done
mkdir -p $R/dev/shm; chmod 1777 $R/dev/shm $R/tmp; ln -s /proc/self/fd $R/dev/fd
touch $R/dev/udmabuf; mount --bind /dev/null $R/dev/udmabuf   # shim.c answers for it
mkdir -p $R/run/user/1000 $R/run/kit $R/run/out $R/tmp/.X11-unix $R/var/home/player/.config; chmod 1777 $R/tmp/.X11-unix
mount --bind $D $R/run/kit; mount --bind $OUT $R/run/out
cp -r $TREE/src/tgos $(ls -d $R/usr/lib/python3*/site-packages | head -1)/
mkdir -p $R/usr/libexec/tgos; cp $TREE/image/files/usr/libexec/tgos/{tgos-show-notice,tgos-disk-health} $R/usr/libexec/tgos/; chmod 755 $R/usr/libexec/tgos/*
cp $TREE/packaging/dashboard/*.desktop $R/usr/share/applications/
for f in $R/usr/share/kde-settings/kde-profile/default/xdg/kwinrc $R/etc/xdg/kwinrc; do [ -f $f ] && sed -i /InputMethod/d $f; done
grep -q ^player: $R/etc/passwd || echo player:x:1000:1000::/var/home/player:/bin/bash >> $R/etc/passwd
grep -q ^player: $R/etc/group || echo player:x:1000: >> $R/etc/group
[ -n "$PRE" ] && . "$D/$PRE"
chown -R 1000:1000 $R/run/user/1000 $R/var/home/player; chmod 700 $R/run/user/1000
ip link set lo up 2>/dev/null
exec chroot $R setpriv --reuid 1000 --regid 1000 --clear-groups env -i PATH=/usr/bin:/usr/sbin HOME=/var/home/player USER=player LANG=C.UTF-8 \
 XDG_RUNTIME_DIR=/run/user/1000 XDG_SESSION_TYPE=wayland XDG_CURRENT_DESKTOP=KDE KDE_FULL_SESSION=true KDE_SESSION_VERSION=6 LIBGL_ALWAYS_SOFTWARE=1 \
 QT_FORCE_STDERR_LOGGING=1 QT_LOGGING_RULES="kwin_scripting.debug=true;js.debug=true" \
 XDG_DATA_DIRS=/usr/share/kde-settings/kde-profile/default/share:/usr/local/share:/usr/share XDG_CONFIG_DIRS=/var/home/player/.config/kdedefaults:/etc/xdg \
 CASE=$CASE OUTPUTS=${OUTPUTS:-1} W=${W:-1920} H=${H:-1080} SC=${SC:-1} timeout -k 3 $T dbus-run-session bash /run/kit/session.sh' > "$OUT/all.log" 2>&1
echo "exit $?, everything in $OUT"; cat "$OUT/case.log"
