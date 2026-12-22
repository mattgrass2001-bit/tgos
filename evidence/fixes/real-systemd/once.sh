# tgos-disk-health.service without and with RemainAfterExit=yes, while sysinit.target (here a-*.target) still waits for a slow unit and other units that need it are started (E-329).
D=/run/systemd/system
printf '[Unit]\nDefaultDependencies=no\n[Service]\nType=oneshot\nExecStart=/bin/sleep 4\n' > $D/slow.service
for v in without with; do
  sed -e '/^Condition/d' -e '/^RefuseManual/d' -e 's#^ExecStart=.*#ExecStart=/bin/bash -c "echo run >>/run/tgos-disk-health/runs"#' /usr/lib/systemd/system/tgos-disk-health.service |
    grep -vE '^(Protect|Private|NoNew|Capab|Device|Restrict|Lock|Memory|SystemCall|Documentation|Before|Conflicts)' | sed "s/tgos-disk-health/dh-$v/g" > $D/dh-$v.service
  [[ $v == with ]] || sed -i '/^RemainAfterExit/d' $D/dh-$v.service
  printf '[Unit]\nDefaultDependencies=no\nWants=dh-%s.service slow.service\nAfter=slow.service\n' $v > $D/a-$v.target
  for n in 1 2 3; do printf '[Unit]\nDefaultDependencies=no\nWants=a-%s.target\n[Service]\nType=oneshot\nExecStart=/bin/true\n' $v > $D/b$n-$v.service; done
  systemctl daemon-reload; for n in 1 2 3; do systemctl start --no-block b$n-$v.service; sleep 1; done; sleep 3
  echo "$v RemainAfterExit=yes: $(wc -l < /run/dh-$v/runs) runs, then $(systemctl is-active dh-$v.service)"
done
