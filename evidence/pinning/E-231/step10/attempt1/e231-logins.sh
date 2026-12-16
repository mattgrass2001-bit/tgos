#!/usr/bin/bash
# E-231 step 10, attempt 1 (read-only, VIRTUAL): why no login (not even root's ssh) answered while tgos-verity-migrate ran in the first
# start of e231-mid. VM BOOT-ID EVFILE: starts the VM (as root: its key file was added offline), reads that start's journal (sshd, logind,
# the session scopes, systemd-user-sessions, bazzite-hardware-setup, tuned, greenboot, the migration), and the units' ordering; stops the VM.
export HOME=/root; set +e; set -u
VM=$1; B=${2//-/}; F=$3
cd /srv/tgos-lab/work/e231c-src && source lab/lib.sh && set +e && set -u; load_vm "$VM"
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! a lab VM runs"; exit 1; }
lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
ssh $(ssh_opts) root@127.0.0.1 "timeout 300 systemctl is-system-running --wait >/dev/null; B=$B
  echo '## journalctl --list-boots'; journalctl --list-boots --no-pager | tail -4
  echo \"## the start \$B: sshd, logind, session scopes, user sessions, bazzite-hardware-setup, tuned, greenboot, the migration\"
  journalctl -b \$B -o short-monotonic --no-pager | grep -E 'sshd|systemd-logind|session-[0-9]+\\.scope|user@0|user-runtime-dir@0|systemd-user-sessions|bazzite-hardware-setup|tuned|greenboot-healthcheck|tgos-verity-migrate|nologin|Accepted publickey|pam_' | grep -vE '^ +(Module|#[0-9])' | head -80
  echo '## the ordering: systemd-user-sessions, bazzite-hardware-setup, a session scope'
  systemctl show -p After,Before systemd-user-sessions.service bazzite-hardware-setup.service | tr ' ' '\\n' | grep -E '=|tuned|user-sessions|bazzite|rpm-ostree' | head -20
  echo '## /usr/lib/systemd/system/user@.service After='; grep -E '^(After|Requires)=' /usr/lib/systemd/system/user@.service /usr/lib/systemd/system/user-runtime-dir@.service" 2>&1 | tee "$F"
lab/vm-stop.sh "$VM" 2>&1 | tail -1
