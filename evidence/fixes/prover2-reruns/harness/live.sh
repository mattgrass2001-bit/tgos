#!/usr/bin/env bash
# Independent prover (re-run 2026-12-03) - live attacks against the CURRENT verifier code in the lab.
# Throwaway VM fix2-grub (created + deleted here) and the stopped VM fc45-uki (started + stopped again).
# Never touches fc45-generic, tgos-dev, tgos-iso or bench-fc45.
# usage: live.sh phase0|grub|protected|cleanup|uki|stopverifier
set -uo pipefail
REPO=/mnt/c/Users/user/AppData/Roaming/Claude/scratch-workspaces/a04c04b0-108a-4edf-9fb0-fbfb817b1c47/9c46e2ad-186c-4051-a3df-c72911d63ff9/scratch-2026-12-01-ca6569
L=$REPO/lab
P=/mnt/c/Users/user/AppData/Local/Temp/claude/5d91b9c1173169cc/2a31d1c1-94ff-41b1-8676-eade562ebfc7/scratchpad/prove/live
RES=/srv/tgos-lab/verifier/results
URL=http://10.0.2.2:8080
step() { echo; echo "=================== [$(date -u +%Y-%m-%dT%H:%M:%SZ)] $*"; }
guard() { case "$1" in fc45-generic|tgos-dev|tgos-iso|bench-fc45|dash-fc45) echo "REFUSING to touch protected VM $1"; exit 9;; esac; }
gssh() { guard "$1"; "$L/vm-ssh.sh" "$@"; }
mark() { touch /tmp/prover2-live.mark; }  # on the WSL file system (drvfs clock differs)
new_results() { find "$RES" -maxdepth 1 -newer /tmp/prover2-live.mark -name '*-*.json' ! -name 'evidence-*' | sort | xargs -r python3 "$P/summarize_result.py"; }
reboot_wait() {
  gssh "$1" 'sudo systemctl reboot' >/dev/null 2>&1 || true
  sleep 10
  for i in $(seq 80); do gssh "$1" true >/dev/null 2>&1 && { echo "ssh back after ~$((10 + i * 3))s"; return 0; }; sleep 3; done
  echo "VM $1 did not come back"; tail -30 "/srv/tgos-lab/vms/$1/logs/serial.log"; return 1
}
pin_key() {  # pin the verifier key in the guest so the agent authenticates every result
  local key; key=$(curl -fs http://127.0.0.1:8080/v1/verifier | python3 -c 'import json,sys; print(json.load(sys.stdin)["public_key"])')
  gssh "$1" "sudo mkdir -p /etc/tgos && printf 'VERIFIER_URL=$URL\nVERIFIER_PUBLIC_KEY=%s\n' '$key' | sudo tee /etc/tgos/attestation.conf"
}
guest_facts() {
  gssh "$1" 'echo "kernel: $(uname -r)"; echo "cmdline: $(cat /proc/cmdline)"; echo "lockdown: $(cat /sys/kernel/security/lockdown)";
    mokutil --sb-state 2>/dev/null; sudo head -2 /sys/kernel/security/ima/ascii_runtime_measurements;
    echo "IMA entries: $(sudo cat /sys/kernel/security/ima/ascii_runtime_measurements | wc -l)";
    sudo env TPM2TOOLS_TCTI=device:/dev/tpmrm0 tpm2_pcrread sha256:8,10 2>&1 | tail -3'
}
fingerprint() {
  step "code under test (sha256 of the verifier/policy/agent sources at this moment)"
  (cd "$REPO" && sha256sum src/tgos/verifier/service.py src/tgos/eventlog/ima.py src/tgos/eventlog/tcg.py src/tgos/policy/measured.py \
     src/tgos/policy/checks.py src/tgos/policy/cmdline.py src/tgos/policy/wellknown.py src/tgos/evidence.py src/tgos/agent/agent.py \
     src/tgos/cli.py data/reference/shim-allowlist.json lab/guest/append-attack.py lab/guest/append-attack-uki.py)
}

case "${1:-}" in
phase0)
  fingerprint
  step "restart the lab verifier on the current code (lab/verifier-start.sh)"
  "$L/verifier-start.sh" 2>&1 | tail -3
  systemctl status tgos-verifier --no-pager 2>&1 | sed -n '1,6p'
  ;;
grub)
  VM=fix2-grub; guard $VM
  step "create throwaway VM $VM (Fedora-Cloud-Base-Generic-45-1.4 overlay; OVMF Secure Boot on, swtpm vTPM sha1+sha256, emulated VT-d)"
  [[ -e /srv/tgos-lab/vms/$VM ]] && { echo "$VM already exists - remove it first"; exit 3; }
  "$L/vm-create.sh" $VM --base Fedora-Cloud-Base-Generic-45-1.4.x86_64.qcow2 --cloud-init --mem 4096 --cpus 4 --size 12G 2>&1 | tail -2
  "$L/vm-start.sh" $VM --wait-ssh 300 2>&1 | tail -2 || exit 1
  step "deploy tgos (lab/deploy-tgos.sh $VM)"
  "$L/deploy-tgos.sh" $VM 2>&1 | tail -2
  fingerprint
  pin_key $VM
  step "guest facts (general boot)"
  guest_facts $VM
  step "BASELINE: honest general-mode attestation (expected not_met; seal ok)"
  mark; gssh $VM "sudo tgos attest --verifier $URL"; echo "exit code: $?"; new_results
  step "LIVE GRUB APPEND ATTACK (task a): lab/guest/append-attack.py (expected not_met)"
  gssh $VM 'cat > /tmp/append-attack.py' < "$L/guest/append-attack.py"
  mark; gssh $VM "sudo python3 /tmp/append-attack.py $URL"; echo "exit code: $?"; new_results
  step "same boot (PCR 8 still extended): attacker withholds the IMA list / submits a forged one (expected not_met)"
  gssh $VM 'cat > /tmp/ima-strategies-grub.py' < "$P/ima_strategies_grub.py"
  mark; gssh $VM "sudo python3 /tmp/ima-strategies-grub.py $URL"; echo "exit code: $?"; new_results
  ;;
protected)
  VM=fix2-grub; guard $VM
  step "HONEST PROTECTED BOOT (task c): add the protected entry (lab/guest/add-protected-entry-grubby.sh < data/protected-kargs.conf)"
  gssh $VM 'cat > /tmp/add-protected-entry-grubby.sh' < "$L/guest/add-protected-entry-grubby.sh"
  gssh $VM 'sudo bash /tmp/add-protected-entry-grubby.sh' < "$REPO/data/protected-kargs.conf"
  STEM=$(gssh $VM 'sudo ls /boot/loader/entries/' | sed -n 's/\.conf$//p' | grep -- '-tgos-protected$' | head -1)
  [[ -n "$STEM" ]] || { echo "protected entry not found"; exit 4; }
  echo "protected entry id: $STEM"
  gssh $VM "sudo grub2-reboot '$STEM' && sudo grub2-editenv list"
  reboot_wait $VM || exit 1
  step "guest facts (protected boot)"
  guest_facts $VM
  step "HONEST PROTECTED ATTESTATION (expected MET_ON_VIRTUAL_TPM, exit code 3)"
  mark; gssh $VM "sudo tgos attest --verifier $URL"; echo "exit code: $?"; new_results
  step "local view on the same boot: sudo tgos status (expected met_on_virtual_tpm locally too, exit code 3)"
  gssh $VM "sudo tgos status"; echo "exit code: $?"
  ;;
cleanup)
  VM=fix2-grub; guard $VM
  step "stop + delete throwaway VM $VM"
  "$L/vm-stop.sh" $VM 2>&1 | tail -1
  [[ -d /srv/tgos-lab/vms/$VM ]] && cp "/srv/tgos-lab/vms/$VM/logs/serial.log" "$P/fix2-grub-serial.log" 2>/dev/null
  rm -rf "/srv/tgos-lab/vms/$VM" && echo "removed /srv/tgos-lab/vms/$VM"
  ls /srv/tgos-lab/vms
  ;;
uki)
  VM=fc45-uki; guard $VM
  step "start the stopped VM $VM (lab/vm-start.sh $VM --wait-ssh 240)"
  "$L/vm-start.sh" $VM --wait-ssh 240 2>&1 | tail -2 || exit 1
  step "deploy tgos (lab/deploy-tgos.sh $VM)"
  "$L/deploy-tgos.sh" $VM 2>&1 | tail -2
  fingerprint
  pin_key $VM
  step "guest facts (shim -> UKI boot; PCR 8 genuinely empty)"
  guest_facts $VM
  step "BASELINE: honest UKI attestation (expected not_met; seal ok)"
  mark; gssh $VM "sudo tgos attest --verifier $URL"; echo "exit code: $?"; new_results
  step "LIVE UKI ATTACK 1 (task b, eventlog-1 as reported): one forged protected kernel_cmdline extended into the empty PCR 8 + appended"
  gssh $VM 'cat > /tmp/append-attack-uki.py' < "$L/guest/append-attack-uki.py"
  mark; gssh $VM "sudo python3 /tmp/append-attack-uki.py $URL single honest none forged"; echo "exit code: $?"; new_results
  step "reboot (PCR 8 back to empty)"
  reboot_wait $VM || exit 1
  gssh $VM 'sudo env TPM2TOOLS_TCTI=device:/dev/tpmrm0 tpm2_pcrread sha256:8'
  step "LIVE UKI ATTACK 2 (task b, policy-2): well-formed forged GRUB kernel load (grub_cmd: linux + kernel_cmdline) - the PCR 8 grammar accepts it, so only the boot_aggregate seal can reject it"
  gssh $VM 'cat > /tmp/append-attack-uki.py' < "$L/guest/append-attack-uki.py"   # /tmp is cleared by the reboot
  mark; gssh $VM "sudo python3 /tmp/append-attack-uki.py $URL grubchain honest none forged"; echo "exit code: $?"; new_results
  step "stop $VM again"
  "$L/vm-stop.sh" $VM 2>&1 | tail -1
  ;;
stopverifier)
  step "stop the lab verifier again (it was not running before this prover run)"
  systemctl stop tgos-verifier.service 2>&1; systemctl is-active tgos-verifier.service
  ;;
*) echo "usage: live.sh phase0|grub|protected|cleanup|uki|stopverifier"; exit 2;;
esac
