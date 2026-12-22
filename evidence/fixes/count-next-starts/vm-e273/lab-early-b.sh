#!/usr/bin/bash
# Lab probe B (lab VM only): right after greenboot's check, passed or failed. Records into /var/lib/lab-early/<boot id>/b.txt: the
# check's result, kernel.panic, the panic note, tgos-panic-restart-end, is-system-running, the failed units: once at once ("instant"),
# and once more when the panic note is gone or the end unit has ended, at most 20 s later ("settled"): tgos-panic-restart-end runs
# after greenboot-success.target, alongside this probe.
O=/var/lib/lab-early/$(tr -d - </proc/sys/kernel/random/boot_id); mkdir -p $O
rec() { echo "# $1: uptime $(cut -d' ' -f1 /proc/uptime)"
  echo "## greenboot-healthcheck: $(systemctl show -p ActiveState,Result,ExecMainStatus --value greenboot-healthcheck.service | tr '\n' ' ')"
  echo "## kernel.panic: $(cat /proc/sys/kernel/panic)"
  echo "## /run/tgos-panic-restart: $(ls -lZ /run/tgos-panic-restart 2>&1)"
  echo "## tgos-panic-restart-end: $(systemctl show -p ActiveState,Result,ExecMainStatus,ConditionResult --value tgos-panic-restart-end.service | tr '\n' ' ')"
  echo "## is-system-running: $(systemctl is-system-running 2>&1)"; systemctl --failed --no-legend 2>&1
  echo "## grubenv"; grub2-editenv list 2>&1; }
{ rec instant
  for _ in $(seq 40); do
    { [ ! -e /run/tgos-panic-restart ] || [ "$(systemctl show -p ActiveState --value tgos-panic-restart-end.service)" = failed ]; } && break
    sleep 0.5; done
  rec settled; } >$O/b.txt 2>&1
sync $O/b.txt $O
