# A run that uupd put off, and the PC is switched off before the hour is over: does the next start try again? Run it twice with boot.sh: the first is the start on a metered connection, the second one
# the start after it on another (KI-495, D-163). Units and changes as in retry-metered.sh; the timer is started by the image's link in timers.target.wants, which is made here as the build makes it.
D=/run/systemd/system; V=/var/lib/tgos-test; mkdir -p $D/tgos-update-retry.timer.d $D/tgos-update-retry.service.d $D/uupd.service.d $V /var/log/journal
until systemctl list-units >/dev/null 2>&1; do sleep 1; done
cat >/run/update <<'U'
echo try >>/var/lib/tgos-test/tries
case $(</run/how) in
  metered) echo '{"level":"INFO","msg":"Skipping updates, network is metered"}';;
  well) echo '{"level":"INFO","msg":"Updates Completed Successfully"}';;
esac
U
sed -e '/network-online/d' -e 's/^\[Unit\]/[Unit]\nDefaultDependencies=no/' -e 's#^ExecStart=.*#ExecStart=/bin/bash /run/update#' -e '/^SELinux/d' /usr/lib/systemd/system/uupd.service > $D/uupd.service
sed -e '/network-online/d' -e 's/^\[Unit\]/[Unit]\nDefaultDependencies=no/' /usr/lib/systemd/system/uupd.timer > $D/uupd.timer
printf '[Unit]\nDefaultDependencies=no\n[Timer]\nOnActiveSec=\nOnActiveSec=5s\nAccuracySec=100ms\n' > $D/tgos-update-retry.timer.d/t.conf
printf '[Unit]\nDefaultDependencies=no\n' > $D/tgos-update-retry.service.d/t.conf
printf '[Unit]\nOnSuccess=\n[Service]\nExecStartPre=\nExecStopPost=\nExecCondition=\nEnvironment=\n' > $D/uupd.service.d/99-t.conf
printf '[Unit]\nDefaultDependencies=no\nWants=tgos-update-retry.timer\n' > $D/start.target
ln -sfn ../tgos-update-retry.timer /usr/lib/systemd/system/timers.target.wants/tgos-update-retry.timer
systemctl daemon-reload; systemctl start systemd-journald.service; journalctl --flush; systemctl start uupd.timer
s() { echo "[$SECONDS s] tries=$(wc -l <$V/tries) uupd=$(systemctl is-active uupd.service) retry.timer=$(systemctl is-active tgos-update-retry.timer)"; }
SECONDS=0
if [[ ! -e $V/tries ]]; then
  echo "The first start, on a metered connection:"; echo metered >/run/how; systemctl start uupd.service; sleep 1; journalctl --sync; s; echo "switched off before the hour is over"
else
  echo "The next start, on another connection: is the timer a part of it? $(systemctl show -P Wants timers.target | tr ' ' '\n' | grep -x tgos-update-retry.timer)"
  echo well >/run/how; systemctl start start.target; sleep 1; s; sleep 8; s; sleep 8; systemctl start tgos-update-retry.timer; sleep 8; echo "one more hour:"; s
fi
