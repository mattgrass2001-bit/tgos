#!/usr/bin/env bash
# One-shot reboot of the dashboard agent's own VM (dash-fc45) into a GRUB entry (default: Protected Gaming Mode),
# then wait for SSH. usage: dash-vm-boot.sh [protected|default]
set -uo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
VM=dash-fc45; TARGET="${1:-protected}"
ssh_() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }
if [[ "$TARGET" == protected ]]; then
  ssh_ 'sudo bash -s' <<'EOS'
title="$(grubby --info=ALL | sed -n 's/^title="\(.*Protected Gaming Mode\)"$/\1/p' | head -1)"
echo "one-shot next entry: $title"
grub2-reboot "$title" && grub2-editenv list
EOS
fi
old="$(ssh_ cat /proc/sys/kernel/random/boot_id)"
ssh_ 'sudo systemctl reboot' >/dev/null 2>&1 || true
sleep 10
for i in $(seq 60); do
  new="$(ssh_ cat /proc/sys/kernel/random/boot_id 2>/dev/null)"
  [[ -n "$new" && "$new" != "$old" ]] && break
  sleep 3
done
echo "boot_id old=$old new=$new"
ssh_ 'cat /proc/cmdline; cat /sys/kernel/security/lockdown'
