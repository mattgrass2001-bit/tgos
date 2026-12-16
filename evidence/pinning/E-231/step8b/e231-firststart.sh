#!/usr/bin/bash
# E-231 steps 8b and 9, follow-up (read-only, VIRTUAL): why the first start of the pin build (the one that ran tgos-verity-migrate) ended
# 'degraded' and finished only after the migration. VM BOOT-ID EVFILE: starts the VM (no change to the disk beyond a start), reads that
# earlier start's journal: tuned, greenboot-healthcheck, the core dumps, the migration, systemd-user-sessions; stops the VM.
export HOME=/root; set +e; set -u
VM=$1; B=${2//-/}; F=$3
cd /srv/tgos-lab/work/dev-checkout && source lab/lib.sh && set +e && set -u
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! a lab VM runs"; exit 1; }
lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
lab/vm-ssh.sh "$VM" "timeout 300 systemctl is-system-running --wait >/dev/null; B=$B
  echo '## journalctl --list-boots'; sudo journalctl --list-boots --no-pager | tail -8
  echo \"## the start \$B: first and last lines, the units' states\"; sudo journalctl -b \$B -o short-iso-precise --no-pager | sed -n '1p;\$p'
  echo '## tuned, greenboot-healthcheck, systemd-user-sessions, tgos-verity-migrate (that start)'
  sudo journalctl -b \$B -o short-monotonic --no-pager -u tuned -u greenboot-healthcheck -u systemd-user-sessions -u tgos-verity-migrate | grep -vE '^-- ' | head -60
  echo '## core dumps in that start'; sudo journalctl -b \$B -o short-monotonic --no-pager | grep -iE 'dumped core|systemd-coredump\\[|Process [0-9]+ \\(' | head -20
  echo '## coredumpctl list'; sudo coredumpctl list --no-pager 2>&1 | tail -10
  echo '## failed units in that start'; sudo journalctl -b \$B -o short-monotonic --no-pager | grep -E 'Failed to start|failed with result|Failed with result' | head -20" 2>&1 | tee "$F"
lab/vm-stop.sh "$VM" 2>&1 | tail -1
