#!/usr/bin/env bash
# General (developer) mode with the changed files: no capability drop, so nothing is recorded and nothing is waited for. usage: general.sh OUT
source /work/tgos/lab/lib.sh
G="$REPO/lab/vm-ssh.sh status-boot"
$G "sudo rm -f /etc/systemd/system.conf.d/90-status-lab.conf; sudo systemctl disable -q status-lab-slow status-lab-stays status-lab-late"
old=$($G cat /proc/sys/kernel/random/boot_id)
$G "sudo tgos mode general --reboot" >/dev/null 2>&1 || true
for _ in $(seq 200); do sleep 3; n=$($G cat /proc/sys/kernel/random/boot_id 2>/dev/null) || true; [[ -n "$n" && "$n" != "$old" ]] && break; done
$G "timeout 600 systemctl is-system-running --wait >/dev/null; echo '# VIRTUAL (lab VM, vTPM). General (developer) mode with the changed files.'; cat /etc/systemd/system/tgos-status.service.d/*; sha256sum /var/lib/status-lab/new/*; tgos mode status | head -1; echo \"files in /run/tgos: \$(ls /run/tgos | tr '\n' ' ')\"; systemctl show tgos-protected-hardening -p ActiveState -p ConditionResult; journalctl -b -o short-monotonic --no-hostname --no-pager -u tgos-status | cut -c1-250" >"$1" 2>&1
cat "$1"
