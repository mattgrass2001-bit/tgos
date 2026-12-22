#!/bin/bash
# KI-206: is the platform checked again after a sleep? A real systemd (this machine's, started in a container over an overlay of /), with the
# real units of packaging/dashboard. Stand-ins: the kernel's sleep (a unit that waits 3 s) and the check itself (it writes down the time).
# Needs root and systemd-nspawn. It writes only into a new temporary directory, whose name it prints and which it leaves there,
# with an overlay mount in it.
#   after_sleep.sh TREE      a tree that packaging/dashboard/install.sh filled (its usr/lib/systemd/system is used)
set -eu
tree=$1
sleeps="suspend hibernate hybrid-sleep suspend-then-hibernate"
work=$(mktemp -d /tmp/after-sleep.XXXXXX)
echo "files: $work"
mkdir "$work/units" "$work/out" "$work/libexec"
cp -a "$tree/usr/lib/systemd/system/." "$work/units/"
ln -s /usr/lib/systemd/system/multi-user.target "$work/units/default.target"

cat >"$work/libexec/tgos-dashboard-helper" <<'X'
#!/bin/sh
echo "$(cut -d' ' -f1 /proc/uptime) check: $*" >>/out/log
X
cat >"$work/libexec/pretend-sleep" <<'X'
#!/bin/sh
echo "$(cut -d' ' -f1 /proc/uptime) $1: asleep" >>/out/log
sleep 3
echo "$(cut -d' ' -f1 /proc/uptime) $1: awake" >>/out/log
X
cat >"$work/libexec/case" <<X
#!/bin/sh
for s in $sleeps; do systemctl start \$s.target; sleep 2; done
systemctl --failed --no-legend >>/out/failed
X
chmod 755 "$work"/libexec/*

for s in $sleeps; do
  mkdir "$work/units/systemd-$s.service.d"
  printf '[Service]\nExecStart=\nExecStart=/usr/libexec/tgos/pretend-sleep %s\n' "$s" >"$work/units/systemd-$s.service.d/x.conf"
done
# No TPM and no protection of the file system here, so that the stand-in can write its line.
mkdir "$work/units/tgos-status.service.d"
printf '[Service]\nDeviceAllow=\nDevicePolicy=auto\nProtectSystem=no\n' >"$work/units/tgos-status.service.d/x.conf"
cat >"$work/units/case.service" <<'X'
[Unit]
After=multi-user.target
[Service]
Type=oneshot
ExecStart=/usr/libexec/tgos/case
ExecStopPost=/bin/systemctl --no-block poweroff
X
mkdir -p "$work/units/multi-user.target.wants"
ln -s ../case.service "$work/units/multi-user.target.wants/case.service"

mkdir "$work/fs"
mount -t tmpfs t "$work/fs"          # what the container writes to its / goes here, into memory
mkdir "$work/fs/up" "$work/fs/wk" "$work/root"
mount -t overlay o -o "lowerdir=/,upperdir=$work/fs/up,workdir=$work/fs/wk" "$work/root"
timeout 120 systemd-nspawn -q -D "$work/root" --register=no --keep-unit --link-journal=no --uuid="$(cat /proc/sys/kernel/random/uuid)" --bind="$work/out:/out" --bind-ro="$work/units:/etc/systemd/system" \
  --bind-ro="$work/libexec:/usr/libexec/tgos" -b >"$work/console" 2>&1 || tail -20 "$work/console"
grep -i "ordering cycle" "$work/console" || true
cat "$work/out/log"
echo "failed units: $(cut -d' ' -f1-2 "$work/out/failed" | tr '\n' ' ')"
