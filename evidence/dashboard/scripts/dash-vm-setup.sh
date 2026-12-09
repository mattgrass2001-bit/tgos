#!/usr/bin/env bash
# Dashboard agent's own lab VM (dash-fc45): Fedora 45 Cloud Generic under OVMF Secure Boot + swtpm vTPM + vIOMMU.
# Used to capture real `tgos status --json` in General and Protected Gaming Mode boots (fc45-generic belongs to the
# security-suite agent and must not be rebooted), and to test the dashboard's root helper units / polkit / GUI.
# ALL RESULTS FROM THIS VM ARE VIRTUAL (OVMF + swtpm): they validate the software path, not physical platform trust.
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
VM=dash-fc45
L="$REPO/lab"
if [[ ! -d /srv/tgos-lab/vms/$VM ]]; then
  "$L/vm-create.sh" "$VM" --base Fedora-Cloud-Base-Generic-45-1.4.x86_64.qcow2 --size 20G --mem 3072 --cpus 2 --cloud-init
fi
source "$L/lib.sh"; load_vm "$VM"
vm_running || "$L/vm-start.sh" "$VM" --wait-ssh 300
"$L/deploy-tgos.sh" "$VM"
ssh_() { "$L/vm-ssh.sh" "$VM" "$@"; }
if ! ssh_ 'sudo ls /boot/loader/entries/ | grep -q tgos-protected'; then
  ssh_ 'cat > /tmp/add-protected-entry.sh' <"$L/guest/add-protected-entry-grubby.sh"
  ssh_ 'sudo bash /tmp/add-protected-entry.sh' <"$REPO/data/protected-kargs.conf"
fi
ssh_ 'sudo grubby --default-title; sudo ls /boot/loader/entries/; cat /proc/cmdline'
