# The daily update on a metered connection, with the image's uupd.service, its drop-ins, TGOS's retry units and tgos-homebrew-update.service (KI-495, KI-429). Changed for the test as in
# retry.sh: the command, 1 s for 60 s and 10 s for 1 h, and no dependency on the rest of the system. The command stands for uupd and for `tgos-failed-updates after`, which notes why: /run/how
# says "metered" (uupd leaves everything out and ends without an error, with the line that uupd 1.5.10 writes), "busy" or "well". Homebrew's program only counts its starts.
D=/run/systemd/system; mkdir -p $D/tgos-update-retry.timer.d $D/tgos-update-retry.service.d $D/uupd.service.d /var/lib/tgos
cat >/run/update <<'U'
echo try >>/run/tries; how=$(</run/how); echo "{\"why\": \"${how/well/}\"}" >/var/lib/tgos/update-tries.json
case $how in
  busy) echo '{"level":"ERROR","msg":"Hardware checks failed","error":"Network, returned error: network is busy"}'; exit 1;;
  metered) echo '{"level":"INFO","msg":"Skipping updates, network is metered"}';;
  well) echo '{"level":"INFO","msg":"Updates Completed Successfully"}';;
esac
U
sed -e '/network-online/d' -e 's/^\[Unit\]/[Unit]\nDefaultDependencies=no/' -e 's#^ExecStart=.*#ExecStart=/bin/bash /run/update#' -e '/^SELinux/d' -e 's/RestartSec=60s/RestartSec=1s/' /usr/lib/systemd/system/uupd.service > $D/uupd.service
sed -e '/network-online/d' -e 's/^\[Unit\]/[Unit]\nDefaultDependencies=no/' /usr/lib/systemd/system/uupd.timer > $D/uupd.timer
sed -e '/network-online/d' -e 's/^\[Unit\]/[Unit]\nDefaultDependencies=no/' -e 's#^ExecStart=.*#ExecStart=/bin/bash -c "echo brew >>/run/brews"#' /usr/lib/systemd/system/tgos-homebrew-update.service > $D/tgos-homebrew-update.service
printf '[Unit]\nDefaultDependencies=no\n[Timer]\nOnActiveSec=\nOnActiveSec=10s\nAccuracySec=100ms\n' > $D/tgos-update-retry.timer.d/t.conf
printf '[Unit]\nDefaultDependencies=no\n' > $D/tgos-update-retry.service.d/t.conf
printf '[Service]\nExecStartPre=\nExecStopPost=\nEnvironment=\n' > $D/uupd.service.d/99-t.conf
systemctl daemon-reload; systemctl start systemd-journald.service
s() { echo "[$SECONDS s] tries=$(wc -l </run/tries) brews=$(wc -l </run/brews) uupd=$(systemctl show -p ActiveState,Result --value uupd.service | tr '\n' ' ') retry.timer=$(systemctl is-active tgos-update-retry.timer) retry.service=$(systemctl show -p Result,ConditionResult --value tgos-update-retry.service | tr '\n' ' ')"; }
grep -q :1000: /etc/passwd || echo player:x:1000:1000::/:/bin/bash >>/etc/passwd          # an unpacked image has no account yet
touch /run/tries /run/brews; chmod 666 /run/brews; systemctl start uupd.timer; SECONDS=0
echo "A: the connection is metered"; echo metered >/run/how; systemctl start --no-block uupd.service; sleep 3; s; sleep 10; s; sleep 11; s
echo "B: another connection from now on: one more try, then none"; echo well >/run/how; sleep 11; s; sleep 12; s
echo "C: metered again at the next daily run, and a busy network after it"; echo metered >/run/how; systemctl start --no-block uupd.service; sleep 3; s; echo busy >/run/how; sleep 14; s
echo "D: the daily update is switched off while the timer waits"; echo metered >/run/how; sleep 10; s; systemctl -q disable uupd.timer; sleep 12; s; sleep 12; s
systemctl -q enable uupd.timer
