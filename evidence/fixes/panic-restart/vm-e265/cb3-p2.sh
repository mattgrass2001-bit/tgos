#!/usr/bin/bash
# E-265's case 2, its second half (VIRTUAL, dev's head cb3eb86, tgos-dev from cb3-ready): a planted failing greenboot check, in a start
# where greenboot does not restart. With a count armed (as every start from cb3-ready has, E-273), greenboot restarts at once after a
# failed check, before anything can record the start (E-273 case, step 3). So a lab unit (lab-disarm.service, in /etc, before greenboot's
# check) takes the count and greenboot's trigger away from grubenv in that start (`grub2-editenv - unset boot_counter
# greenboot_next_deployment_id fallback tgos_counted`; the first try unset boot_counter only, and greenboot still restarted); greenboot
# then fails the check and, it is hoped, leaves the PC running. Recorded: kernel.panic (stays 30?), tgos-panic-restart-end (not run?), is-system-running (degraded by it?), the
# failed units, the note. The snapshot takes everything back.
export HOME=/root; set +e; set -u
SHA=cb3eb86bd1486941a28932ae2764c8dabb6aca62; S7=${SHA:0:7}; SRC=/srv/tgos-lab/work/dev-$S7-src; RUN=/srv/tgos-lab/run
CX=$RUN/e231-collect10.sh; BT=$RUN/cb3-boot.sh; EV=/srv/tgos-lab/work/dev-$S7-evidence/audit; VM=tgos-dev
cd $SRC && source lab/lib.sh && set +e && set -u; source $RUN/cb3-lib.sh
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! a lab VM runs"; exit 1; }
mkdir -p $EV; trap 'echo; echo "STOPPED EARLY"; lab/vm-stop.sh "$VM" 2>&1 | tail -1' EXIT
step "(p2) a failing greenboot check in a start without a count"
lab/vm-stop.sh "$VM" >/dev/null 2>&1; lab/vm-snapshot.sh "$VM" revert cb3-ready 2>&1 | tail -1; [[ ${PIPESTATUS[0]} == 0 ]] || exit 1
lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1; vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
vssh 'sudo bash -s' <<'EOS' 2>&1 | tee $EV/p2-setup.txt
install -d -m 0755 /etc/greenboot/check/required.d
printf '#!/bin/bash\n# lab (E-265 case 2): a required check that fails\nexit 1\n' >/etc/greenboot/check/required.d/99-lab-fail.sh; chmod 0755 /etc/greenboot/check/required.d/99-lab-fail.sh
cat >/etc/systemd/system/lab-disarm.service <<'U'
[Unit]
Description=Lab: take the count of starts away before greenboot's check (lab VM only)
DefaultDependencies=no
After=local-fs.target
RequiresMountsFor=/boot
Before=greenboot-healthcheck.service sysinit.target

[Service]
Type=oneshot
ExecStart=/usr/bin/bash -c 'mount -o remount,rw /boot; grub2-editenv - unset boot_counter greenboot_next_deployment_id fallback tgos_counted; echo "lab-disarm: grubenv now: $(grub2-editenv list | tr "\n" " ")"'

[Install]
WantedBy=sysinit.target
U
systemctl daemon-reload; systemctl enable lab-disarm.service 2>&1; ls -lZ /etc/greenboot/check/required.d/ /etc/systemd/system/lab-disarm.service
EOS
restart p2-failing || exit 1
vssh 'sudo bash -s' <$BT >$EV/p2-failing-boot.txt 2>&1
vssh 'sudo bash -s' <<'EOS' >$EV/p2-failing-state.txt 2>&1
echo "# uptime $(cut -d' ' -f1 /proc/uptime)"
echo "## greenboot-healthcheck: $(systemctl show -p ActiveState,Result,ExecMainStatus --value greenboot-healthcheck.service | tr '\n' ' ')"
echo "## kernel.panic: $(cat /proc/sys/kernel/panic)"; echo "## /run/tgos-panic-restart: $(ls -lZ /run/tgos-panic-restart 2>&1) '$(cat /run/tgos-panic-restart 2>/dev/null)'"
echo "## tgos-panic-restart-end: $(systemctl show -p ActiveState,Result,ExecMainStatus,ConditionResult,ActiveEnterTimestamp --value tgos-panic-restart-end.service | tr '\n' ' ')"
echo "## greenboot-success.target: $(systemctl show -p ActiveState --value greenboot-success.target)"
echo "## is-system-running: $(systemctl is-system-running 2>&1)"; echo "## failed units:"; systemctl --failed --no-legend 2>&1
echo "## this start's greenboot"; journalctl -b -o short-monotonic --no-pager -u greenboot-healthcheck -u lab-disarm -u tgos-panic-restart-end | grep -vE '^-- |Device:|Identity:|Timeout:|Timeleft:|FLAG|KEEPALIVE|MAGICCLOSE|SETTIMEOUT' | head -30
echo "## grubenv"; grub2-editenv list
EOS
early p2-failing; cat $EV/p2-failing-state.txt | cut -c1-220 | head -20
lab/vm-stop.sh "$VM" 2>&1 | tail -1; trap - EXIT; echo "##### cb3-p2 done $(date -u +%T)"
