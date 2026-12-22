# Runs inside the image's systemd (run.sh). A real user manager with Plasma's real targets; Plasma's programs are `sleep`, the dmem files are
# plain files in /run/fake, and the booster is a stand-in that writes what the real one writes. Only the program's path to the control groups is changed.
set -uo pipefail
{ groupadd -g 1000 u; useradd -M -u 1000 -g 1000 -d /tmp/h u; } 2>/dev/null
mkdir -p /tmp/h /run/user/1000 && chown 1000:1000 /tmp/h /run/user/1000 && chmod 700 /run/user/1000
rm -rf /etc/systemd/system/user@.service.wants /usr/lib/systemd/system/user@.service.d
cat >/run/systemd/system/user@1000.service <<'UNIT'
[Unit]
DefaultDependencies=no
[Service]
User=1000
Type=notify-reload
ExecStart=/usr/lib/systemd/systemd --user
Slice=user-1000.slice
ReloadSignal=RTMIN+25
KillMode=mixed
Delegate=pids memory cpu
DelegateSubgroup=init.scope
Environment=XDG_RUNTIME_DIR=/run/user/1000 HOME=/tmp/h
UNIT
M=/run/fake/user.slice/user-1000.slice/user@1000.service; card=drm/0000:03:00.0/vram; size=17095983104
mkdir -p $M/app.slice $M/session.slice
echo "$card $size" >/run/fake/dmem.capacity; echo "$card 0" >$M/app.slice/dmem.low; echo "$card 0" >$M/session.slice/dmem.low; chown -R 1000 /run/fake
sed -i 's#Path("/sys/fs/cgroup")#Path("/run/fake")#' /usr/libexec/tgos/tgos-desktop-vram
E=/etc/systemd/user
for f in /usr/lib/systemd/user/{plasma-*,uresourced,spice-vdagent,kunifiedpush-distributor,bazzite-*,kde-baloo,xdg-user-dirs}.service; do
  [ -e "$f" ] || continue
  { sed -n '/^\[Unit\]/,/^\[Service\]/p' "$f"; echo "Type=simple"; echo "ExecStart=/usr/bin/sleep infinity"; grep ^Slice= "$f"; } >"$E/${f##*/}"; done
rm -rf $E/{basic,sockets,default,timers}.target.wants $E/xdg-desktop-autostart.target.wants $E/*.wants/bazzite*
for x in $E/graphical-session-pre.target.wants/*; do ln -sfn "/usr/lib/systemd/user/${x##*/}" "$x"; done
booster() {   # after how many seconds the stand-in writes; "off" masks it
  rm -rf $E/dmemcg-booster-user.service $E/dmemcg-booster-user.service.d
  if [ "$1" = off ]; then ln -s /dev/null $E/dmemcg-booster-user.service; else
    mkdir $E/dmemcg-booster-user.service.d; printf '[Service]\nExecStart=\nExecStart=/usr/libexec/stand-in %s\n' "$1" >$E/dmemcg-booster-user.service.d/z.conf; fi; }
printf '#!/bin/bash\nsleep $1; echo "%s %s" >%s/app.slice/dmem.low; exec sleep infinity\n' $card $size $M >/usr/libexec/stand-in; chmod 755 /usr/libexec/stand-in
booster 0
as_user() { setpriv --reuid 1000 --regid 1000 --clear-groups -- env XDG_RUNTIME_DIR=/run/user/1000 "$@"; }
S() { as_user systemctl --user --no-pager "$@"; }
unit=tgos-desktop-vram.service
state() { echo "   session.slice: $(cut -d' ' -f2 $M/session.slice/dmem.low)   unit: $(S show -P LoadState -P ActiveState -P Result $unit | tr '\n' ' ')"; }
login() { local a=$(date +%s%N); S start plasma-workspace-wayland.target; echo "   login took $((($(date +%s%N) - a) / 1000000)) ms, graphical-session.target is $(S is-active graphical-session.target)"; }
logout() { local a=$(date +%s%N); S stop graphical-session.target; echo "   logout took $((($(date +%s%N) - a) / 1000000)) ms"; sleep 0.5; }
fresh() { S stop dmemcg-booster-user.service 2>/dev/null; echo "$card 0" >$M/session.slice/dmem.low; echo "$card 0" >$M/app.slice/dmem.low; S daemon-reload; }
systemctl daemon-reload; systemctl start systemd-journald.service; systemctl start user@1000.service || journalctl -n 20 --no-pager

echo "1 login, then logout while the user's systemd lives on, then a second login"; login; sleep 1; state; logout; state; login; sleep 1; state
echo "2 daemon-reload and daemon-reexec during the session"; S daemon-reload; state; S daemon-reexec; sleep 1; state
echo "3 the way to switch it off: stop, then mask"; S stop $unit; S mask $unit 2>/dev/null; state; logout; login; sleep 0.5; state
echo "4 and on again: unmask, then start"; S unmask $unit 2>/dev/null; S start $unit; state
echo "5 mask --now: the known trap, the value stays"; S mask --now $unit 2>/dev/null; sleep 0.5; state; S unmask $unit 2>/dev/null; logout
echo "6 the booster comes 4 s late"; booster 4; fresh; login; state; sleep 6; state; logout; state
echo "7 no booster, and a logout while the unit still waits"; booster off; fresh; login; state; logout; state; echo "   failed units: $(S list-units --state=failed --plain --no-legend | grep -c tgos)"
echo "8 somebody else has written the whole card already"; booster 0; fresh; echo "$card $size" >$M/session.slice/dmem.low; login; sleep 0.5; state; logout; state
echo "9 the file cannot be written"; fresh; chown 0 $M/session.slice $M/session.slice/dmem.low; chmod 444 $M/session.slice/dmem.low; login; sleep 0.5; state; logout; chown 1000 $M/session.slice $M/session.slice/dmem.low; chmod 644 $M/session.slice/dmem.low
echo "10 what the unit wrote into the journal"; journalctl --no-pager -o cat -t tgos-desktop-vram | sort | uniq -c
echo "11 ordering cycles: $(journalctl --no-pager | grep -ci 'ordering cycle')"
mkdir -p $E/$unit.d; printf '[Unit]\nBefore=graphical-session-pre.target\n' >$E/$unit.d/c.conf; S daemon-reload; S start plasma-workspace-wayland.target; sleep 0.5
echo "   with a planted one: $(journalctl --no-pager | grep -ci 'ordering cycle')"
