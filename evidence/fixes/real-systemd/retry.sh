# The daily update that fails, with the image's uupd.service, its drop-ins and TGOS's retry units (E-327). Changed for the test: the command, 1 s for 60 s and 10 s for 1 h, and
# no dependency on the rest of the system. The command stands for uupd: /run/how says "busy" (uupd refuses, with the line that uupd 1.5.10 writes), "broken" (a part of the
# update fails) or "well". The journal is the image's own journald.
D=/run/systemd/system; mkdir -p $D/tgos-update-retry.timer.d $D/tgos-update-retry.service.d $D/uupd.service.d
cat >/run/update <<'U'
echo try >>/run/tries
case $(</run/how) in
  busy) echo '{"level":"ERROR","msg":"Hardware checks failed","error":"Network, returned error: network is busy"}'; exit 1;;
  broken) echo '{"level":"WARN","msg":"Exited with failed updates."}'; exit 1;;
esac
U
sed -e '/network-online/d' -e 's/^\[Unit\]/[Unit]\nDefaultDependencies=no/' -e 's#^ExecStart=.*#ExecStart=/bin/bash /run/update#' -e '/^SELinux/d' -e 's/RestartSec=60s/RestartSec=1s/' /usr/lib/systemd/system/uupd.service > $D/uupd.service
sed -e '/network-online/d' -e 's/^\[Unit\]/[Unit]\nDefaultDependencies=no/' /usr/lib/systemd/system/uupd.timer > $D/uupd.timer
printf '[Unit]\nDefaultDependencies=no\n[Timer]\nOnActiveSec=\nOnActiveSec=10s\nAccuracySec=100ms\n' > $D/tgos-update-retry.timer.d/t.conf
printf '[Unit]\nDefaultDependencies=no\n' > $D/tgos-update-retry.service.d/t.conf
printf '[Service]\nExecStartPre=\nExecStopPost=\nEnvironment=\n' > $D/uupd.service.d/99-t.conf
systemctl daemon-reload; systemctl start systemd-journald.service
s() { echo "[$SECONDS s] tries=$(wc -l </run/tries) uupd=$(systemctl show -p ActiveState,SubState,Result --value uupd.service | tr '\n' ' ') retry.timer=$(systemctl is-active tgos-update-retry.timer) retry.service=$(systemctl show -p Result,ExecMainStatus,ConditionResult --value tgos-update-retry.service | tr '\n' ' ')"; }
: > /run/tries; systemctl start uupd.timer; SECONDS=0
echo "A: the network is busy at every try"; echo busy >/run/how; systemctl start --no-block uupd.service; sleep 1.5; s; sleep 5; s; sleep 6; s; sleep 4; s
echo "B: quiet from now on"; echo well >/run/how; sleep 9; s; sleep 12; s
echo "C: a part of the update fails"; echo broken >/run/how; systemctl start --no-block uupd.service; sleep 5; s; sleep 9; s; sleep 9; s
echo "D: the daily update is switched off after a refusal"; echo busy >/run/how; systemctl reset-failed uupd.service; systemctl start --no-block uupd.service; sleep 5; systemctl -q disable uupd.timer; s; sleep 14; s
systemctl -q enable uupd.timer
