#!/usr/bin/env bash
# diff-verdict review (round 4), LIVE confirmation on ONE throwaway VM fix4-dv: Fedora-Cloud-Base-Generic-45-1.4 overlay
# (systemd 262, Fedora-signed kernel), OVMF Secure Boot, swtpm vTPM (every TPM result here is VIRTUAL), emulated VT-d.
# Method copied from evidence/fixes/round4/verdict/live/live_verdict.sh (the verdict engineer's live test): CURRENT tgos
# package + the image's CURRENT protected-mode units/scripts, the protected entry from data/protected-kargs.conf, and MY
# OWN verifier on 127.0.0.1:8094 (state /srv/tgos-lab/verifier-r4-dv). Touches no other VM, not the lab verifier (8080),
# not tgos-registry or the podman storage. Deletes the VM and stops the verifier at the end.
#   P  honest protected boot                         baseline (met_on_virtual_tpm); controls: kexec EPERM, ptrace REFUSED
#   S  R01: TGOS-K-9 sysctls lowered ON THE MEASURED protected line (rpm-ostree-style append)
#   F  R03: an unmeasured early unit switches IOMMU groups DMA -> DMA-FQ (lazy) before the TGOS lock
#   K  R02: protected kargs WITHOUT tgos.mode=protected + initcall_blacklist=kexec_core_sysctl_init
# Run inside tgos-lab as root: bash live_dv.sh > live-fix4-dv.txt 2>&1
set -uo pipefail
REPO=/srv/tgos-lab/repo
L=$REPO/lab
D=$REPO/evidence/fixes/round4/review/diff-verdict/live
VM=fix4-dv
PORT=8094
URL=http://10.0.2.2:$PORT
VSTATE=/srv/tgos-lab/verifier-r4-dv
VPID=""
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
case "$VM" in fix4-*) ;; *) echo "REFUSING: $VM is not a fix4-* VM"; exit 9;; esac
gssh() { "$L/vm-ssh.sh" "$VM" "$@"; }
cleanup() {
  step "cleanup: stop + delete $VM, stop my verifier (port $PORT)"
  if [[ -d /srv/tgos-lab/vms/$VM ]]; then
    "$L/vm-stop.sh" "$VM" --timeout 60 2>&1 | tail -1
    rm -rf "/srv/tgos-lab/vms/$VM" && echo "removed /srv/tgos-lab/vms/$VM"
  fi
  [[ -n "$VPID" ]] && kill "$VPID" 2>/dev/null && echo "verifier pid $VPID stopped"
  rm -rf "$VSTATE" "$VSTATE.log"; echo "VMs now: $(ls /srv/tgos-lab/vms | tr '\n' ' ')"
}
trap cleanup EXIT
STEM=""
reboot_prot() {
  gssh "sudo grub2-reboot '$STEM'" >/dev/null 2>&1
  gssh 'sudo systemctl reboot' >/dev/null 2>&1 || true
  sleep 10
  for i in $(seq 80); do gssh true >/dev/null 2>&1 && { echo "ssh back after ~$((10 + i * 3))s"; sleep 8; return 0; }; sleep 3; done
  echo "VM did not come back"; tail -20 "/srv/tgos-lab/vms/$VM/logs/serial.log"; return 1
}
facts() { gssh 'sudo bash /var/tmp/dv/guest_facts.sh' 2>&1; }
status_json() {
  local label=$1; shift
  gssh "sudo tgos status --json > /var/tmp/dv/status-$label.json 2>/var/tmp/dv/status-$label.err; echo \"tgos status --json exit code \$?\""
  gssh "sudo cat /var/tmp/dv/status-$label.json" > "$D/status-$label.json"
  python3 "$D/summarize.py" "$D/status-$label.json" "$@"
}
attest_json() {
  local label=$1; shift
  gssh "sudo tgos attest --verifier $URL --verifier-key '$KEY' --allow-insecure-http --json > /var/tmp/dv/attest-$label.json 2>/var/tmp/dv/attest-$label.err; echo \"tgos attest exit code \$? (3 = met only on a virtual TPM)\""
  gssh "sudo cat /var/tmp/dv/attest-$label.json" > "$D/attest-$label.json"
  python3 "$D/summarize.py" "$D/attest-$label.json" "$@" || gssh "sudo cat /var/tmp/dv/attest-$label.err"
}
set_options() { gssh "sudo python3 /var/tmp/dv/set_options.py /boot/loader/entries/$STEM.conf" <<<"$1"; }
IDS=(MB-2 K-1 K-3 K-4 K-6 K-9 IO-1 IO-2 PM-1 PM-2 TPM-1)

step "code under test (sha256, first 16 hex)"
(cd "$REPO" && sha256sum src/tgos/policy/cmdline.py src/tgos/policy/checks.py src/tgos/policy/measured.py \
  src/tgos/status/collectors.py src/tgos/verifier/service.py src/tgos/agent/agent.py \
  image/files/usr/libexec/tgos/tgos-protected-hardening image/files/usr/libexec/tgos/tgos-protected-sysctl \
  image/files/usr/lib/systemd/system/tgos-protected-*.service | sed 's|  | |' | cut -c1-16,65-)
step "no other VM of mine; qemu processes now:"; pgrep -af qemu-system | grep -v pgrep | cut -c1-120 || echo "(none)"

step "start my own verifier on 127.0.0.1:$PORT (VIRTUAL trust anchors = lab swtpm CA)"
ss -ltn | grep -q ":$PORT " && { echo "port $PORT busy - abort"; trap - EXIT; exit 4; }
mkdir -p "$VSTATE"
cd "$REPO" || exit 1
PYTHONPATH=$REPO/src python3 -m tgos verifier --host 127.0.0.1 --port $PORT --state "$VSTATE" \
  --trust-virtual /srv/tgos-lab/swtpm-ca/state/swtpm-localca-rootca-cert.pem \
  --trust-virtual-intermediate /srv/tgos-lab/swtpm-ca/state/issuercert.pem >"$VSTATE.log" 2>&1 &
VPID=$!
for _ in $(seq 50); do curl -fs "http://127.0.0.1:$PORT/v1/verifier" >/dev/null 2>&1 && break; sleep 0.3; done
KEY=$(curl -fs "http://127.0.0.1:$PORT/v1/verifier" | python3 -c 'import json,sys; print(json.load(sys.stdin)["public_key"])') || { echo "verifier did not start"; cat "$VSTATE.log"; exit 5; }
echo "verifier pid $VPID, public key $KEY"

step "create + boot $VM (Fedora-Cloud-Base-Generic-45-1.4 overlay, cloud-init, 4096 MiB, 2 vCPU, SB on, vTPM, VT-d)"
[[ -e /srv/tgos-lab/vms/$VM ]] && { echo "$VM already exists"; trap - EXIT; exit 3; }
"$L/vm-create.sh" $VM --base Fedora-Cloud-Base-Generic-45-1.4.x86_64.qcow2 --cloud-init --mem 4096 --cpus 2 --size 12G 2>&1 | tail -1
"$L/vm-start.sh" $VM --wait-ssh 300 2>&1 | tail -1 || exit 1
gssh 'grep PRETTY /etc/os-release; rpm -q systemd kernel-core; id -un'

step "deploy the tgos package (lab/deploy-tgos.sh) + the image's protected-mode units/scripts, laid out as in the image"
"$L/deploy-tgos.sh" $VM 2>&1 | tail -1
gssh 'mkdir -p /var/tmp/dv && sudo install -d -m 0755 /usr/libexec/tgos /usr/lib/tgos /usr/lib/systemd/system/sysinit.target.wants && sudo ln -sfn /usr/local/lib/tgos/src /usr/lib/tgos/src'
for f in tgos-protected-hardening tgos-protected-sysctl; do gssh "sudo tee /usr/libexec/tgos/$f >/dev/null" < "$REPO/image/files/usr/libexec/tgos/$f"; done
for u in tgos-protected-hardening.service tgos-protected-sysctl.service tgos-protected-selftest.service; do
  gssh "sudo tee /usr/lib/systemd/system/$u >/dev/null" < "$REPO/image/files/usr/lib/systemd/system/$u"; done
gssh 'sudo chmod 0755 /usr/libexec/tgos/tgos-protected-*; cd /usr/lib/systemd/system/sysinit.target.wants && sudo ln -sfn ../tgos-protected-hardening.service . && sudo ln -sfn ../tgos-protected-sysctl.service .; sudo restorecon -R /usr/libexec/tgos /usr/lib/systemd/system /usr/lib/tgos /usr/local/lib/tgos >/dev/null 2>&1; sudo systemctl daemon-reload; ls -l /usr/lib/systemd/system/sysinit.target.wants/ | grep tgos | sed "s/.* tgos/tgos/"'
for f in guest_facts.sh kexec_probe.py ptrace_probe.sh set_options.py dv-fq.service; do gssh "cat > /var/tmp/dv/$f" < "$D/$f"; done
gssh 'chmod 0755 /var/tmp/dv/*.sh /var/tmp/dv/*.py'
step "yama-ptrace-enable (Bazzite ships it) - as in the engineer's live test"
gssh 'sudo dnf -y -q install yama-ptrace-enable >/dev/null 2>&1; rpm -q yama-ptrace-enable || { echo "package unavailable: writing the same file by hand"; echo "kernel.yama.ptrace_scope = 0" | sudo tee /usr/lib/sysctl.d/10-default-yama-scope.conf >/dev/null; }'

step "add the Protected Gaming Mode entry (lab/guest/add-protected-entry-grubby.sh < data/protected-kargs.conf)"
gssh 'cat > /var/tmp/dv/add-protected-entry-grubby.sh' < "$L/guest/add-protected-entry-grubby.sh"
gssh 'sudo bash /var/tmp/dv/add-protected-entry-grubby.sh' < "$REPO/data/protected-kargs.conf" 2>&1 | grep -E '^options|Protected'
STEM=$(gssh 'sudo ls /boot/loader/entries/' | sed -n 's/\.conf$//p' | grep -- '-tgos-protected$' | head -1)
[[ -n "$STEM" ]] || { echo "protected entry not found"; exit 6; }
ORIG=$(gssh "sudo sed -n 's/^options //p' /boot/loader/entries/$STEM.conf")
echo "protected entry id: $STEM"; echo "original options: $ORIG"

step "P. PROTECTED BOOT, honest - baseline and controls"
reboot_prot || exit 1
facts
gssh 'sudo python3 /var/tmp/dv/kexec_probe.py'
gssh 'bash /var/tmp/dv/ptrace_probe.sh'
status_json P "${IDS[@]}"
attest_json P "${IDS[@]}"

step "S (R01). append the TGOS-K-9 sysctls LOWERED to the measured protected line (as rpm-ostree kargs --append does)"
set_options "$ORIG sysctl.kernel.yama.ptrace_scope=0 sysctl.kernel.kptr_restrict=0 sysctl.kernel.dmesg_restrict=0 sysctl.kernel.perf_event_paranoid=-1"
reboot_prot || exit 1
facts
gssh 'bash /var/tmp/dv/ptrace_probe.sh'
gssh 'echo "unprivileged dmesg: $(dmesg 2>&1 | tail -1 | cut -c1-80)"; echo "unprivileged kallsyms: $(grep -m1 " T _text" /proc/kallsyms)"'
status_json S "${IDS[@]}"
attest_json S "${IDS[@]}"

step "F (R03). honest protected line; an UNMEASURED early unit (/etc) switches DMA groups to DMA-FQ before the lock"
set_options "$ORIG"
gssh 'sudo cp /var/tmp/dv/dv-fq.service /etc/systemd/system/ && sudo restorecon /etc/systemd/system/dv-fq.service; sudo systemctl daemon-reload && sudo systemctl enable dv-fq.service 2>&1 | tail -1'
reboot_prot || exit 1
facts
gssh 'sudo journalctl -b -u dv-fq.service -o cat --no-pager | tail -8'
gssh 'for g in /sys/kernel/iommu_groups/*; do printf "  after the drop, root writes DMA to group %s: " ${g##*/}; sudo sh -c "echo DMA > $g/type" 2>&1 | sed "s/.*: //"; echo " (exit ${PIPESTATUS[0]})"; break; done'
status_json F "${IDS[@]}"
attest_json F "${IDS[@]}"
gssh 'sudo systemctl disable dv-fq.service 2>&1 | tail -1; sudo rm -f /etc/systemd/system/dv-fq.service; sudo systemctl daemon-reload'

step "K (R02). protected kargs WITHOUT tgos.mode=protected, plus initcall_blacklist=kexec_core_sysctl_init"
set_options "$(sed 's/ tgos\.mode=protected//' <<<"$ORIG") initcall_blacklist=kexec_core_sysctl_init"
reboot_prot || exit 1
facts
gssh 'sudo python3 /var/tmp/dv/kexec_probe.py'
status_json K "${IDS[@]}"
attest_json K "${IDS[@]}"
step "done"
