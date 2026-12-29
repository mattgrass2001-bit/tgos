# The daily update while a game is played, with the image's uupd.service, its drop-ins and tgos-update-may-start, TGOS's retry units and tgos-homebrew-update@.service (KI-740, D-433, D-434).
# Changed for the test as in retry-metered.sh: the update command, 1 s for 60 s, 10 s for 1 h and 4 s for 10 min, 3 looks of 1 s for 12 of 5 s, and no dependency on the rest of the system. The game is
# a busy loop in a control group with the name that Steam's games have. /run/how says "well" or "busy", as uupd 1.5.10 writes it.
D=/run/systemd/system; mkdir -p $D/tgos-update-retry.timer.d $D/tgos-update-after-game.timer.d $D/tgos-update-retry.service.d $D/uupd.service.d /var/lib/tgos
cat >/run/update <<'U'
echo try >>/run/tries; grep ^0:: /proc/self/cgroup | cut -d: -f3 >/run/where; how=$(</run/how)
case $how in
  busy) echo '{"level":"ERROR","msg":"Hardware checks failed","error":"Network, returned error: network is busy"}'; exit 1;;
  well) echo '{"level":"INFO","msg":"Updates Completed Successfully"}';;
esac
U
sed -e '/network-online/d' -e 's/^\[Unit\]/[Unit]\nDefaultDependencies=no/' -e 's#^ExecStart=.*#ExecStart=/bin/bash /run/update#' -e '/^SELinux/d' -e 's/RestartSec=60s/RestartSec=1s/' /usr/lib/systemd/system/uupd.service > $D/uupd.service
sed -e '/network-online/d' -e 's/^\[Unit\]/[Unit]\nDefaultDependencies=no/' /usr/lib/systemd/system/uupd.timer > $D/uupd.timer
sed -e '/network-online/d' -e 's/^\[Unit\]/[Unit]\nDefaultDependencies=no/' -e 's#^ExecStart=.*#ExecStart=/bin/bash /run/homebrew-update#' '/usr/lib/systemd/system/tgos-homebrew-update@.service' > $D/tgos-homebrew-update@.service
sed -e 's#/usr/libexec/tgos/tgos-own-homebrew#/bin/true#' -e 's#^brew=.*#brew=/run/brew#' /usr/libexec/tgos/tgos-homebrew-update >/run/homebrew-update
printf '#!/bin/bash\n[[ $1 != update ]] || echo brew >>/run/brews\n' >/run/brew; chmod 755 /run/brew
printf '[Unit]\nDefaultDependencies=no\n[Timer]\nOnActiveSec=\nOnActiveSec=10s\nAccuracySec=100ms\n' > $D/tgos-update-retry.timer.d/t.conf
printf '[Unit]\nDefaultDependencies=no\n[Timer]\nOnActiveSec=\nOnActiveSec=4s\nAccuracySec=100ms\n' > $D/tgos-update-after-game.timer.d/t.conf
printf '[Unit]\nDefaultDependencies=no\n' > $D/tgos-update-retry.service.d/t.conf
sed 's/^PLAYED, LOOK, LOOKS = 0.2, 5, 12 /PLAYED, LOOK, LOOKS = 0.2, 1, 3 /' /usr/libexec/tgos/tgos-update-may-start >/run/may-start; grep -q 'LOOKS = 0.2, 1, 3 ' /run/may-start; chmod 755 /run/may-start
cat >/run/after <<'U'
echo "$SERVICE_RESULT, EXIT_CODE ${EXIT_CODE-not set};" >>/run/afters
[[ $SERVICE_RESULT != success ]] || rm -f /var/lib/tgos/update-after-game.json          # as tgos-failed-updates does after an update that worked
U
{ printf '[Service]\nExecStartPre=\nExecStopPost=\nExecStopPost=/bin/bash /run/after\nEnvironment=\nExecCondition=\n'; grep ^ExecCondition= /usr/lib/systemd/system/uupd.service.d/70-tgos-games.conf | sed 's#/usr/libexec/tgos/tgos-update-may-start#/run/may-start#'; } > $D/uupd.service.d/99-t.conf
# On a PC uupd-manual.service is always loaded, because other units of TGOS name it in Before=. systemd tells the end of a run to the unit after it only when no other loaded unit could have started that one.
printf '[Unit]\nDefaultDependencies=no\nBefore=uupd-manual.service\n' > $D/names-the-other-updater.target
until systemctl list-units >/dev/null 2>&1; do sleep 1; done; systemctl daemon-reload; systemctl start systemd-journald.service names-the-other-updater.target
n() { wc -l <"/run/$1"; }
s() { echo "[$SECONDS s] tries=$(n tries) brews=$(n brews) uupd=$(systemctl show -p ActiveState,Result --value uupd.service | tr '\n' ' ') after-game.timer=$(systemctl is-active tgos-update-after-game.timer) retry.timer=$(systemctl is-active tgos-update-retry.timer) note=$(cat /var/lib/tgos/update-after-game.json 2>/dev/null || echo none)" | sed -E 's/"since": [0-9]+/"since": .../'; }
G=/sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/app.slice/app-steam-app440-1.scope
game() { mkdir -p $G; bash -c "echo \$\$ >$G/cgroup.procs; $1" & }
stop() { echo 1 >$G/cgroup.kill; wait $! 2>/dev/null; sleep 0.3; rmdir $G; }
grep -q :1000: /etc/passwd || echo player:x:1000:1000::/:/bin/bash >>/etc/passwd          # an unpacked image has no account yet
rm -f /var/lib/tgos/update-after-game.json /var/lib/tgos/update-tries.json; touch /run/tries /run/brews /run/afters; chmod 666 /run/brews; systemctl start uupd.timer; SECONDS=0; echo well >/run/how
echo "loaded beside uupd.service: $(systemctl list-units --all --no-legend --plain uupd-manual.service | xargs)"
echo "A: a game is played when the daily update comes"; game 'while :; do :; done'; sleep 0.5; systemctl start --no-block uupd.service; sleep 3; s; sleep 6; s; sleep 6; s
echo "B: it ends: one try, in the slice of the updates"; stop; sleep 8; s; echo "in $(grep . /run/where), CPUWeight=$(systemctl show -P CPUWeight tgosbackground.slice)"
echo "In that slice too: $(systemctl show -P Slice rpm-ostreed.service tgos-homebrew-update@uupd.service tgos-verity-migrate.service fstrim.service | xargs)"
echo "C: a game that is only left open"; game 'sleep 1000'; sleep 0.5; systemctl start --no-block uupd.service; sleep 6; s; stop; sleep 12
echo "D: a game is played, and the network is busy after it"; echo busy >/run/how; game 'while :; do :; done'; sleep 0.5; systemctl start --no-block uupd.service; sleep 3; s; stop; sleep 5; s
echo "E: three days have passed since the first run that was left out; the updater itself finds the PC busy at first"; sleep 12; systemctl stop tgos-update-retry.timer tgos-update-after-game.timer; systemctl reset-failed; game 'while :; do :; done'; sleep 0.5
echo "{\"since\": $(($(date +%s) - 3 * 86400))}" >/var/lib/tgos/update-after-game.json; systemctl start --no-block uupd.service; sleep 6; s; sleep 12; s; echo well >/run/how; sleep 13; s
echo "F: the daily update is switched off while it waits for a game"; systemctl stop tgos-update-retry.timer; systemctl start --no-block uupd.service; sleep 3; s; systemctl -q disable uupd.timer; stop; sleep 12; s
systemctl -q enable --now uupd.timer 2>/dev/null
echo "G: uupd.service is masked while it waits"; game 'while :; do :; done'; sleep 0.5; systemctl start --no-block uupd.service; sleep 3; s
mv $D/uupd.service /run/kept.service; ln -s /dev/null $D/uupd.service; systemctl daemon-reload; stop; sleep 7; s; echo "tgos-update-retry.service: $(systemctl show -p ActiveState,Result --value tgos-update-retry.service | xargs)"
mv -f /run/kept.service $D/uupd.service; systemctl daemon-reload
echo "H: stopped while the program looks for a game"; systemctl stop tgos-update-retry.timer tgos-update-after-game.timer; : >/run/afters; game 'sleep 1000'; systemctl start --no-block uupd.service; sleep 1; systemctl stop uupd.service 2>/dev/null; s; echo "told: $(xargs </run/afters)"; systemctl reset-failed; stop
echo "I: the program is gone, has a mistake, is killed, and nobody plays"; cp /run/may-start /run/kept
for how in 'mv /run/may-start /run/gone' 'echo "def x(:" >/run/may-start' 'printf "#!/bin/bash\nkill -9 \$\$\n" >/run/may-start'; do eval "$how"; chmod 755 /run/may-start 2>/dev/null; systemctl start uupd.service; s; done; mv /run/kept /run/may-start
echo "What the commands after a run were told, from H on: $(sort /run/afters | uniq -c | xargs)"
echo "What the journal says:"; journalctl -q -u uupd.service -o cat --no-pager | grep -E "game|Skipped|Condition|multiple trigger" | sort | uniq -c
