#!/usr/bin/env bash
# Skeptic (image lens, round 3) LIVE check of IMG-1 / IMG-2 / IMG-3 on ONE throwaway VM, fix3-skimg:
# Fedora-Cloud-Base-Generic-45-1.4 overlay (Fedora 45 / systemd like the TGOS image), OVMF Secure Boot on, swtpm vTPM
# (VIRTUAL TPM: every result below is VIRTUAL), emulated VT-d. Installs the REAL TGOS 0.1.1 protected-mode units and
# scripts (sha256-identical to localhost/tgos:dev2) + the tgos package, adds the protected entry from
# data/protected-kargs.conf, and attests against the skeptic's OWN verifier (127.0.0.1:8094, state
# /srv/tgos-lab/verifier-r3-skimg). Never touches tgos-dev, tgos-iso, fc45-generic, bench-fc45, dash-fc45, fc45-uki,
# the lab verifier (8080) or the podman storage. Deletes the VM and stops its verifier at the end.
#   A  protected boot, lock active        -> status, attest; then IMG-2: Bazzite's `ujust reisub enable` commands
#   B  `systemctl mask` (persistent /etc)  -> status, attest, diff with A; N-11 identity write; status after it
#   C  systemd.mask=... on the measured protected line + IMG-3 word sysctl..sys.kernel.mm.transparent_hugepage.khugepaged.defrag=0
set -uo pipefail
REPO=/mnt/c/Users/user/AppData/Roaming/Claude/scratch-workspaces/a04c04b0-108a-4edf-9fb0-fbfb817b1c47/9c46e2ad-186c-4051-a3df-c72911d63ff9/scratch-2026-12-01-ca6569
L=$REPO/lab
D=$REPO/evidence/fixes/round3/skeptic/image/live
VM=fix3-skimg
PORT=8094
URL=http://10.0.2.2:$PORT
VSTATE=/srv/tgos-lab/verifier-r3-skimg
VPID=""
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
case "$VM" in fix3-*) ;; *) echo "REFUSING: $VM is not a fix3-* VM"; exit 9;; esac
gssh() { "$L/vm-ssh.sh" "$VM" "$@"; }
cleanup() {
  step "cleanup: stop + delete $VM, stop the skeptic verifier (port $PORT)"
  if [[ -d /srv/tgos-lab/vms/$VM ]]; then
    "$L/vm-stop.sh" "$VM" --timeout 60 2>&1 | tail -1
    rm -rf "/srv/tgos-lab/vms/$VM" && echo "removed /srv/tgos-lab/vms/$VM"
  fi
  [[ -n "$VPID" ]] && kill "$VPID" 2>/dev/null && echo "verifier pid $VPID stopped"
  rm -rf "$VSTATE"; echo "VMs now: $(ls /srv/tgos-lab/vms | tr '\n' ' ')"
}
trap cleanup EXIT
STEM=""
reboot_prot() {   # one-shot boot of the protected entry (like the prover's grub2-reboot), then wait for ssh
  gssh "sudo grub2-reboot '$STEM'" >/dev/null 2>&1
  gssh 'sudo systemctl reboot' >/dev/null 2>&1 || true
  sleep 10
  for i in $(seq 80); do gssh true >/dev/null 2>&1 && { echo "ssh back after ~$((10 + i * 3))s"; sleep 5; return 0; }; sleep 3; done
  echo "VM did not come back"; tail -20 "/srv/tgos-lab/vms/$VM/logs/serial.log"; return 1
}
facts() { gssh 'sudo bash /var/tmp/sk/sk_guest_facts.sh' 2>&1; }
status_json() {   # $1 = label
  gssh "sudo tgos status --json > /var/tmp/sk/status-$1.json 2>/var/tmp/sk/status-$1.err; echo \"tgos status --json exit code \$?\""
  gssh "sudo cat /var/tmp/sk/status-$1.json" > "$D/status-$1.json"
  python3 "$D/sk_summarize.py" "$D/status-$1.json"
}
attest_json() {   # $1 = label
  gssh "sudo tgos attest --verifier $URL --verifier-key '$KEY' --allow-insecure-http --json > /var/tmp/sk/attest-$1.json 2>/var/tmp/sk/attest-$1.err; echo \"tgos attest exit code \$? (3 = met only on a virtual TPM)\""
  gssh "sudo cat /var/tmp/sk/attest-$1.json" > "$D/attest-$1.json"
  python3 "$D/sk_summarize.py" "$D/attest-$1.json" || gssh "sudo cat /var/tmp/sk/attest-$1.err"
}

step "code under test (sha256, first 16 hex)"
(cd "$REPO" && sha256sum src/tgos/policy/cmdline.py src/tgos/policy/checks.py src/tgos/policy/measured.py src/tgos/verifier/service.py \
  src/tgos/status/collectors.py src/tgos/cli.py src/tgos/agent/agent.py image/files/usr/libexec/tgos/tgos-protected-hardening \
  image/files/usr/libexec/tgos/tgos-protected-sysctl image/files/usr/lib/systemd/system/tgos-protected-*.service | sed 's|  | |' | cut -c1-16,65-)

step "start the skeptic's own verifier on 127.0.0.1:$PORT (VIRTUAL trust anchors = lab swtpm CA)"
ss -ltn | grep -q ":$PORT " && { echo "port $PORT busy - abort"; trap - EXIT; exit 4; }
mkdir -p "$VSTATE"
# (The 2026-12-03 run used `setsid python3 ... & echo $!`, which recorded setsid's PID, so cleanup did not stop the
#  verifier; it was stopped by hand afterwards - see the note at the end of live-fix3-skimg.txt. Fixed here.)
cd "$REPO" || exit 1
PYTHONPATH=$REPO/src python3 -m tgos verifier --host 127.0.0.1 --port $PORT --state "$VSTATE" \
  --trust-virtual /srv/tgos-lab/swtpm-ca/state/swtpm-localca-rootca-cert.pem \
  --trust-virtual-intermediate /srv/tgos-lab/swtpm-ca/state/issuercert.pem >"$VSTATE.log" 2>&1 &
VPID=$!
for _ in $(seq 50); do curl -fs "http://127.0.0.1:$PORT/v1/verifier" >/dev/null 2>&1 && break; sleep 0.3; done
KEY=$(curl -fs "http://127.0.0.1:$PORT/v1/verifier" | python3 -c 'import json,sys; print(json.load(sys.stdin)["public_key"])') || { echo "verifier did not start"; cat "$VSTATE.log"; exit 5; }
echo "verifier pid $VPID, public key $KEY"; head -3 "$VSTATE.log"

step "create + boot $VM (Fedora-Cloud-Base-Generic-45-1.4 overlay, cloud-init, 4096 MiB, 2 vCPU, SB on, vTPM, VT-d)"
[[ -e /srv/tgos-lab/vms/$VM ]] && { echo "$VM already exists"; trap - EXIT; exit 3; }
"$L/vm-create.sh" $VM --base Fedora-Cloud-Base-Generic-45-1.4.x86_64.qcow2 --cloud-init --mem 4096 --cpus 2 --size 12G 2>&1 | tail -1
"$L/vm-start.sh" $VM --wait-ssh 300 2>&1 | tail -1 || exit 1
gssh 'grep PRETTY /etc/os-release; rpm -q systemd kernel-core'

step "deploy the tgos package (lab/deploy-tgos.sh) + the REAL protected-mode units/scripts, laid out as in the image"
"$L/deploy-tgos.sh" $VM 2>&1 | tail -1
gssh 'mkdir -p /var/tmp/sk && sudo install -d -m 0755 /usr/libexec/tgos /usr/lib/tgos /usr/lib/systemd/system/sysinit.target.wants && sudo ln -sfn /usr/local/lib/tgos/src /usr/lib/tgos/src'
for f in tgos-protected-hardening tgos-protected-sysctl; do gssh "sudo tee /usr/libexec/tgos/$f >/dev/null" < "$REPO/image/files/usr/libexec/tgos/$f"; done
for u in tgos-protected-hardening.service tgos-protected-sysctl.service tgos-protected-selftest.service; do
  gssh "sudo tee /usr/lib/systemd/system/$u >/dev/null" < "$REPO/image/files/usr/lib/systemd/system/$u"; done
gssh 'sudo chmod 0755 /usr/libexec/tgos/tgos-protected-*; cd /usr/lib/systemd/system/sysinit.target.wants && sudo ln -sfn ../tgos-protected-hardening.service . && sudo ln -sfn ../tgos-protected-sysctl.service .; sudo restorecon -R /usr/libexec/tgos /usr/lib/systemd/system /usr/lib/tgos /usr/local/lib/tgos >/dev/null 2>&1; sudo systemctl daemon-reload; ls -l /usr/lib/systemd/system/sysinit.target.wants/ | grep tgos | sed "s/.* tgos/tgos/"; sha256sum /usr/libexec/tgos/tgos-protected-* /usr/lib/systemd/system/tgos-protected-*.service | sed "s|  | |" | cut -c1-16,65-'
for f in sk_guest_facts.sh sk_guest_n11.sh; do gssh "cat > /var/tmp/sk/$f" < "$D/$f"; done
step "yama-ptrace-enable (Bazzite ships it: /usr/lib/sysctl.d/10-default-yama-scope.conf, kernel.yama.ptrace_scope = 0)"
gssh 'sudo dnf -y -q install yama-ptrace-enable >/dev/null 2>&1; rpm -q yama-ptrace-enable || { echo "package unavailable: writing the same file by hand"; echo "kernel.yama.ptrace_scope = 0" | sudo tee /usr/lib/sysctl.d/10-default-yama-scope.conf >/dev/null; }; grep -v "^#" /usr/lib/sysctl.d/10-default-yama-scope.conf | grep -v "^$"'

step "add the Protected Gaming Mode entry (lab/guest/add-protected-entry-grubby.sh < data/protected-kargs.conf)"
gssh 'cat > /var/tmp/sk/add-protected-entry-grubby.sh' < "$L/guest/add-protected-entry-grubby.sh"
gssh 'sudo bash /var/tmp/sk/add-protected-entry-grubby.sh' < "$REPO/data/protected-kargs.conf" 2>&1 | grep -E '^options|Protected'
STEM=$(gssh 'sudo ls /boot/loader/entries/' | sed -n 's/\.conf$//p' | grep -- '-tgos-protected$' | head -1)
[[ -n "$STEM" ]] || { echo "protected entry not found"; exit 6; }
echo "protected entry id: $STEM"

step "A. PROTECTED BOOT, lock active (unit not masked)"
reboot_prot || exit 1
facts
step "A. tgos status --json (local) and remote attestation (own verifier, VIRTUAL TPM)"
status_json A
attest_json A
step "A. IMG-2: Bazzite 'ujust reisub enable' commands (80-bazzite.just:133-134): sysctl.d file + restart systemd-sysctl"
gssh 'B=$(systemctl show -p ExecMainStartTimestampMonotonic --value tgos-protected-sysctl.service); echo "kernel.sysrq = 1" | sudo tee /etc/sysctl.d/90-sysrq.conf >/dev/null; sudo systemctl restart systemd-sysctl.service; echo "restart rc=$?"; sleep 1; echo "tgos-protected-sysctl ExecMainStart before=$B after=$(systemctl show -p ExecMainStartTimestampMonotonic --value tgos-protected-sysctl.service) (equal = not re-run)"'
facts | grep -E '^sysctls|protected-sysctl.json|tgos-protected-sysctl.service'
status_json A2 K-9
step "A. root lowers dmesg_restrict and raises ldisc_autoload (both set by protected mode) - does status change?"
gssh 'sudo sysctl -q -w kernel.dmesg_restrict=0 dev.tty.ldisc_autoload=1; echo "dmesg_restrict=$(cat /proc/sys/kernel/dmesg_restrict) ldisc_autoload=$(cat /proc/sys/dev/tty/ldisc_autoload)"'
status_json A3 K-9
echo "diff status A2 -> A3:"; python3 "$D/sk_summarize.py" --diff "$D/status-A2.json" "$D/status-A3.json"
echo "diff status A -> A2 (after the reisub commands):"; python3 "$D/sk_summarize.py" --diff "$D/status-A.json" "$D/status-A2.json"
gssh 'sudo rm -f /etc/sysctl.d/90-sysrq.conf'

step "B. root: systemctl mask tgos-protected-hardening.service (persistent /etc link, covered by no PCR); protected boot"
gssh 'sudo systemctl mask tgos-protected-hardening.service 2>&1'
reboot_prot || exit 1
facts
step "B. tgos status --json and remote attestation"
status_json B
attest_json B
echo "diff status A (lock active) -> B (unit masked):"; python3 "$D/sk_summarize.py" --diff "$D/status-A.json" "$D/status-B.json"
echo "diff attestation A -> B:"; python3 "$D/sk_summarize.py" --diff "$D/attest-A.json" "$D/attest-B.json"
step "B. N-11 (threat-model R2) as root on this masked protected boot: identity domain for the unbound virtio-rng group"
gssh 'sudo bash /var/tmp/sk/sk_guest_n11.sh attack'
step "B. tgos status while that group IS in an identity domain (does the runtime IO-1 catch an actual downgrade?)"
status_json B2 IO-1
gssh 'sudo bash /var/tmp/sk/sk_guest_n11.sh restore'

step "C. unmask; MEASURED variant: append systemd.mask=tgos-protected-hardening.service and the IMG-3 word to the protected entry"
gssh "sudo systemctl unmask tgos-protected-hardening.service 2>&1; sudo sed -i '/^options/ s/\$/ systemd.mask=tgos-protected-hardening.service sysctl..sys.kernel.mm.transparent_hugepage.khugepaged.defrag=0/' /boot/loader/entries/$STEM.conf; sudo grep '^options' /boot/loader/entries/$STEM.conf | grep -o 'tgos.mode=.*'"
reboot_prot || exit 1
facts
step "C. tgos status --json and remote attestation"
status_json C
attest_json C
python3 - "$D/attest-C.json" <<'PY'
import json, sys
r = json.load(open(sys.argv[1]))["result"]
line = r["boot"]["measured_kernel_cmdline"] or ""
print("result boot.measured_kernel_cmdline (TPM-bound) ends: ..." + line[-170:])
print("  contains systemd.mask=tgos-protected-hardening.service:", "systemd.mask=tgos-protected-hardening.service" in line,
      "| contains sysctl..sys.kernel.mm.transparent_hugepage.khugepaged.defrag=0:",
      "sysctl..sys.kernel.mm.transparent_hugepage.khugepaged.defrag=0" in line, "| boot.mode:", r["boot"].get("mode"))
PY
echo "diff attestation A -> C:"; python3 "$D/sk_summarize.py" --diff "$D/attest-A.json" "$D/attest-C.json"
step "done"
