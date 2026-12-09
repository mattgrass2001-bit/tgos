#!/usr/bin/env bash
# Round 4 (verdict engineer) LIVE check of PM-2 (D-008; IMG-1, IMG-2, L4) and K-6 on ONE throwaway VM, fix4-verdict.
# Adapted from evidence/fixes/round3/skeptic/image/live/sk_live.sh (same method): Fedora-Cloud-Base-Generic-45-1.4
# overlay (Fedora 45 / systemd 262 like the TGOS image), OVMF Secure Boot on, swtpm vTPM (VIRTUAL TPM: every result
# below is VIRTUAL), emulated VT-d. Installs the CURRENT tgos package and the image's CURRENT protected-mode units and
# scripts (sha256 printed), adds the protected entry from data/protected-kargs.conf, and attests against MY OWN
# verifier (127.0.0.1:8092, state /srv/tgos-lab/verifier-r4-verdict). Never touches tgos-dev, tgos-iso, bench-fc45,
# dash-fc45, fc45-generic, fc45-uki, the lab verifier (8080), tgos-registry or the podman storage. Deletes the VM and
# stops its verifier at the end.
#   A   protected boot, honest                       -> PM-2 must PASS locally and remotely (no false fail)
#   A2  Bazzite's `ujust reisub enable` (restart systemd-sysctl with yama-ptrace-enable's scope-0 file)
#   A3  root lowers kernel.dmesg_restrict (measured)  -> PM-2 drift FAIL, K-9 WARN
#   B   `systemctl mask tgos-protected-hardening.service` (persistent /etc, no PCR) -> PM-2 FAIL locally and remotely
#   C   systemd.mask=tgos-protected-hardening.service on the MEASURED protected line -> K-6 FAIL (TPM-bound)
# Run inside tgos-lab as root:  bash evidence/fixes/round4/verdict/live/live_verdict.sh > .../live/live-fix4-verdict.txt 2>&1
set -uo pipefail
REPO=/srv/tgos-lab/repo
L=$REPO/lab
D=$REPO/evidence/fixes/round4/verdict/live
VM=fix4-verdict
PORT=8092
URL=http://10.0.2.2:$PORT
VSTATE=/srv/tgos-lab/verifier-r4-verdict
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
reboot_prot() {   # one-shot boot of the protected entry, then wait for ssh
  gssh "sudo grub2-reboot '$STEM'" >/dev/null 2>&1
  gssh 'sudo systemctl reboot' >/dev/null 2>&1 || true
  sleep 10
  for i in $(seq 80); do gssh true >/dev/null 2>&1 && { echo "ssh back after ~$((10 + i * 3))s"; sleep 8; return 0; }; sleep 3; done
  echo "VM did not come back"; tail -20 "/srv/tgos-lab/vms/$VM/logs/serial.log"; return 1
}
facts() { gssh 'sudo bash /var/tmp/r4/guest_facts.sh' 2>&1; }
status_json() {   # $1 = label
  gssh "sudo tgos status --json > /var/tmp/r4/status-$1.json 2>/var/tmp/r4/status-$1.err; echo \"tgos status --json exit code \$?\""
  gssh "sudo cat /var/tmp/r4/status-$1.json" > "$D/status-$1.json"
  python3 "$D/summarize.py" "$D/status-$1.json"
}
attest_json() {   # $1 = label
  gssh "sudo tgos attest --verifier $URL --verifier-key '$KEY' --allow-insecure-http --json > /var/tmp/r4/attest-$1.json 2>/var/tmp/r4/attest-$1.err; echo \"tgos attest exit code \$? (3 = met only on a virtual TPM)\""
  gssh "sudo cat /var/tmp/r4/attest-$1.json" > "$D/attest-$1.json"
  python3 "$D/summarize.py" "$D/attest-$1.json" || gssh "sudo cat /var/tmp/r4/attest-$1.err"
}

step "code under test (sha256, first 16 hex)"
(cd "$REPO" && sha256sum src/tgos/policy/cmdline.py src/tgos/policy/checks.py src/tgos/policy/measured.py \
  src/tgos/status/collectors.py src/tgos/verifier/service.py src/tgos/agent/agent.py src/tgos/cli.py \
  image/files/usr/libexec/tgos/tgos-protected-hardening image/files/usr/libexec/tgos/tgos-protected-sysctl \
  image/files/usr/lib/systemd/system/tgos-protected-*.service | sed 's|  | |' | cut -c1-16,65-)
step "no other VM of mine; qemu processes now:"; pgrep -af qemu-system | cut -c1-120 || echo "(none)"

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
gssh 'grep PRETTY /etc/os-release; rpm -q systemd kernel-core'

step "deploy the tgos package (lab/deploy-tgos.sh) + the image's protected-mode units/scripts, laid out as in the image"
"$L/deploy-tgos.sh" $VM 2>&1 | tail -1
gssh 'mkdir -p /var/tmp/r4 && sudo install -d -m 0755 /usr/libexec/tgos /usr/lib/tgos /usr/lib/systemd/system/sysinit.target.wants && sudo ln -sfn /usr/local/lib/tgos/src /usr/lib/tgos/src'
for f in tgos-protected-hardening tgos-protected-sysctl; do gssh "sudo tee /usr/libexec/tgos/$f >/dev/null" < "$REPO/image/files/usr/libexec/tgos/$f"; done
for u in tgos-protected-hardening.service tgos-protected-sysctl.service tgos-protected-selftest.service; do
  gssh "sudo tee /usr/lib/systemd/system/$u >/dev/null" < "$REPO/image/files/usr/lib/systemd/system/$u"; done
gssh 'sudo chmod 0755 /usr/libexec/tgos/tgos-protected-*; cd /usr/lib/systemd/system/sysinit.target.wants && sudo ln -sfn ../tgos-protected-hardening.service . && sudo ln -sfn ../tgos-protected-sysctl.service .; sudo restorecon -R /usr/libexec/tgos /usr/lib/systemd/system /usr/lib/tgos /usr/local/lib/tgos >/dev/null 2>&1; sudo systemctl daemon-reload; ls -l /usr/lib/systemd/system/sysinit.target.wants/ | grep tgos | sed "s/.* tgos/tgos/"'
gssh 'cat > /var/tmp/r4/guest_facts.sh' < "$D/guest_facts.sh"
step "yama-ptrace-enable (Bazzite ships it: /usr/lib/sysctl.d/10-default-yama-scope.conf, kernel.yama.ptrace_scope = 0)"
gssh 'sudo dnf -y -q install yama-ptrace-enable >/dev/null 2>&1; rpm -q yama-ptrace-enable || { echo "package unavailable: writing the same file by hand"; echo "kernel.yama.ptrace_scope = 0" | sudo tee /usr/lib/sysctl.d/10-default-yama-scope.conf >/dev/null; }'

step "add the Protected Gaming Mode entry (lab/guest/add-protected-entry-grubby.sh < data/protected-kargs.conf)"
gssh 'cat > /var/tmp/r4/add-protected-entry-grubby.sh' < "$L/guest/add-protected-entry-grubby.sh"
gssh 'sudo bash /var/tmp/r4/add-protected-entry-grubby.sh' < "$REPO/data/protected-kargs.conf" 2>&1 | grep -E '^options|Protected'
STEM=$(gssh 'sudo ls /boot/loader/entries/' | sed -n 's/\.conf$//p' | grep -- '-tgos-protected$' | head -1)
[[ -n "$STEM" ]] || { echo "protected entry not found"; exit 6; }
echo "protected entry id: $STEM"

step "A. PROTECTED BOOT, honest (nothing masked): PM-2 must pass locally and remotely"
reboot_prot || exit 1
facts
status_json A
attest_json A
python3 - "$D/attest-A.json" <<'PY'
import json, sys
c = {x["id"]: x for x in json.load(open(sys.argv[1]))["result"]["checks"]}
print("remote PM-2 evidence:", json.dumps(c.get("PM-2", {}).get("evidence"))[:400])
PY

step "A2. Bazzite 'ujust reisub enable' (80-bazzite.just): sysctl.d file + restart systemd-sysctl"
gssh 'echo "kernel.sysrq = 1" | sudo tee /etc/sysctl.d/90-sysrq.conf >/dev/null; sudo systemctl restart systemd-sysctl.service; echo "restart rc=$?"; sleep 2; echo "ptrace_scope now $(cat /proc/sys/kernel/yama/ptrace_scope)"'
status_json A2 K-9 PM-2
gssh 'sudo rm -f /etc/sysctl.d/90-sysrq.conf'

step "A3. root lowers the MEASURED kernel.dmesg_restrict and raises dev.tty.ldisc_autoload"
gssh 'sudo sysctl -q -w kernel.dmesg_restrict=0 dev.tty.ldisc_autoload=1; echo "dmesg_restrict=$(cat /proc/sys/kernel/dmesg_restrict) ldisc_autoload=$(cat /proc/sys/dev/tty/ldisc_autoload)"'
status_json A3 K-9 PM-2

step "B. root: systemctl mask tgos-protected-hardening.service (persistent /etc link, covered by no PCR); protected boot"
gssh 'sudo systemctl mask tgos-protected-hardening.service 2>&1'
reboot_prot || exit 1
facts
status_json B
attest_json B
echo "diff status A -> B:"; python3 "$D/summarize.py" --diff "$D/status-A.json" "$D/status-B.json"
echo "diff attestation A -> B:"; python3 "$D/summarize.py" --diff "$D/attest-A.json" "$D/attest-B.json"

step "C. unmask; MEASURED variant: append systemd.mask=tgos-protected-hardening.service to the protected entry"
gssh "sudo systemctl unmask tgos-protected-hardening.service 2>&1; sudo sed -i '/^options/ s/\$/ systemd.mask=tgos-protected-hardening.service/' /boot/loader/entries/$STEM.conf; sudo grep '^options' /boot/loader/entries/$STEM.conf | grep -o 'tgos.mode=.*'"
reboot_prot || exit 1
facts
status_json C
attest_json C
echo "diff attestation A -> C:"; python3 "$D/summarize.py" --diff "$D/attest-A.json" "$D/attest-C.json"
step "done"
