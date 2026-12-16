#!/usr/bin/bash
# E-231 step 10, attempt 2 (read-only, VIRTUAL): what start 3 of e231-mid2 waited for (its migration took 12 min 37 s, against 64 s in
# step 9). VM BOOT-ID EVFILE: starts the VM (root's key file), reads that start's journal, stops the VM.
export HOME=/root; set +e; set -u
VM=$1; B=${2//-/}; F=$3
cd /srv/tgos-lab/work/e231c-src && source lab/lib.sh && set +e && set -u; load_vm "$VM"
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! a lab VM runs"; exit 1; }
lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
ssh $(ssh_opts) root@127.0.0.1 "timeout 300 systemctl is-system-running --wait >/dev/null; B=$B
  echo '## journalctl --list-boots'; journalctl --list-boots --no-pager | tail -6
  echo \"## the start \$B: the kernel's warnings (hung tasks, btrfs, memory)\"
  journalctl -b \$B -k -o short-monotonic --no-pager | grep -iE 'blocked for more than|hung_task|btrfs|verity|oom|out of memory|page allocation|INFO: task' | head -40
  echo '## the units that used the most time (Consumed ... wall clock), the start jobs that timed out, the failed units'
  journalctl -b \$B -o short-monotonic --no-pager | grep -E 'Consumed .* wall clock' | awk '{for(i=1;i<=NF;i++) if(\$i==\"over\") {print \$(i+1), \$0; break}}' | sort -t' ' -k1 -rh | head -25 | cut -d' ' -f2-
  journalctl -b \$B -o short-monotonic --no-pager | grep -E 'timed out|Failed to start|failed with result|dumped core' | grep -vE '^ +(Module|#)' | head -20
  echo '## tuned, greenboot-healthcheck, bootloader-update, tgos-verity-migrate (that start)'
  journalctl -b \$B -o short-monotonic --no-pager -u tuned -u greenboot-healthcheck -u bootloader-update -u tgos-verity-migrate -u systemd-user-sessions | grep -vE '^-- |^ +(Module |#[0-9]|Stack trace)|^ *\$|Device:|Identity:|Timeout:|Timeleft:|FLAG|KEEPALIVEPING|MAGICCLOSE|SETTIMEOUT' | head -60
  echo '## memory: the VM and the zram swap now'; free -m; swapon --show" 2>&1 | tee "$F"
lab/vm-stop.sh "$VM" 2>&1 | tail -1
