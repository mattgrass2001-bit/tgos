#!/usr/bin/env bash
# Round 4, image engineer: LIVE checks on ONE throwaway VM, fix4-img (Fedora-Cloud-Base-Generic-45-1.4 overlay,
# 4096 MiB, 2 vCPUs, OVMF Secure Boot on, swtpm vTPM - VIRTUAL TPM: every result is VIRTUAL - emulated VT-d), and my
# own verifier on 127.0.0.1:8093 (state /srv/tgos-lab/verifier-r4-image). Never touches the lead's VMs, the lab
# verifier (8080), the registry or the podman storage. Deletes the VM and stops the verifier at the end.
#
# Code under test: a frozen copy of the shared repo (all engineers' round-4 work at the start of this run:
# src/ + data/) for the verifier and the guest's tgos, plus the round-4 image files (units, scripts) laid out as in
# the image. The guest is classic Fedora, not a bootc image: what this run can prove is the behaviour of GRUB 2.12,
# systemd 262, SELinux and the kernel with these files - not the 0.1.2 image itself (the lead runs
# lab/image-runtime-checks.sh on that).
#
#   L  L3 GRUB guard, live: custom.cfg holds the TGOS block written by the round-4 `tgos bootentries regenerate`
#      (classic: one guarded entry per kernel entry) plus a user entry guarded on a kernel that does not exist. After
#      a reboot the TPM event log must show "grub_cmd: [ -f ... ]" before every TGOS menuentry, no menuentry for the
#      missing kernel, and no PCR 9 file event caused by a test.
#   I  IMG-1/IMG-2 artefacts on a real protected boot: result files with boot_id/rawio_holders, the /run/sysctl.d
#      drop-in with its SELinux label, AVC denials.
#   R  lab/image-runtime-checks.sh fix4-img (steps 0, a, b, c, d) - c with a LAB SHIM for rpm-ostree (edits the
#      default BLS entry, then runs tgos bootentries regenerate as the image units would), since classic Fedora has
#      no rpm-ostree.
#   S  the /run/sysctl.d drop-in alone: systemd-sysctl and `sysctl --system` run directly keep the measured values;
#      counterfactual: without the drop-in systemd-sysctl lowers ptrace_scope again.
#   G  General (non-protected) boot: tgos-protected-sysctl stays inactive, `systemctl restart systemd-sysctl` does
#      not start it, no drop-in; ptrace_scope stays the distribution's 0.
set -uo pipefail
REPO=/srv/tgos-lab/repo
L=$REPO/lab
D=$REPO/evidence/fixes/round4/image/live
VM=fix4-img
PORT=8093
URL=http://10.0.2.2:$PORT
VSTATE=/srv/tgos-lab/verifier-r4-image
TREE=/srv/tgos-lab/fix4-image/r2/live-tree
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
  [[ -f "$VSTATE.log" ]] && mv -f "$VSTATE.log" "$D/verifier-$PORT.log" && echo "verifier log -> $D/verifier-$PORT.log"
  rm -rf "$VSTATE"; echo "VMs now: $(ls /srv/tgos-lab/vms | tr '\n' ' ')"; echo "qemu now: $(pgrep -af qemu-system | cut -c1-80 | tr '\n' ';')"
}
trap cleanup EXIT
reboot_wait() {
  local bid0; bid0=$(gssh cat /proc/sys/kernel/random/boot_id 2>/dev/null)
  gssh 'sudo systemctl reboot' >/dev/null 2>&1 || true
  sleep 10
  for i in $(seq 100); do
    if gssh true >/dev/null 2>&1 && [[ "$(gssh cat /proc/sys/kernel/random/boot_id 2>/dev/null)" != "$bid0" ]]; then
      echo "ssh back after ~$((10 + i * 3))s; $(gssh 'timeout 120 systemctl is-system-running --wait' 2>&1 | tail -1)"; return 0
    fi
    sleep 3
  done
  echo "VM did not come back"; tail -30 "/srv/tgos-lab/vms/$VM/logs/serial.log"; return 1
}

step "freeze the shared repo's src/ + data/ for this run ($TREE)"
rm -rf "$TREE"; mkdir -p "$TREE"
tar -C "$REPO" -cf - --exclude='__pycache__' src/tgos data | tar -C "$TREE" -xf -
(cd "$TREE" && find src data -type f | LC_ALL=C sort | xargs sha256sum | sha256sum | cut -c1-16 | sed 's/^/tree digest /')
(cd "$REPO" && sha256sum src/tgos/bootentries.py src/tgos/mode.py src/tgos/policy/checks.py src/tgos/status/collectors.py \
  image/files/usr/libexec/tgos/tgos-protected-* image/files/usr/lib/systemd/system/tgos-protected-*.service lab/image-runtime-checks.sh \
  | cut -c1-16,65-)
(cd "$TREE" && PYTHONPATH=src python3 -B -m tgos --version 2>&1 | head -1)

step "start my verifier on 127.0.0.1:$PORT (VIRTUAL trust anchors = lab swtpm CA), frozen tree"
ss -ltn | grep -q ":$PORT " && { echo "port $PORT busy - abort"; trap - EXIT; exit 4; }
mkdir -p "$VSTATE"
cd "$TREE" || exit 1
PYTHONPATH=$TREE/src python3 -m tgos verifier --host 127.0.0.1 --port $PORT --state "$VSTATE" \
  --trust-virtual /srv/tgos-lab/swtpm-ca/state/swtpm-localca-rootca-cert.pem \
  --trust-virtual-intermediate /srv/tgos-lab/swtpm-ca/state/issuercert.pem >"$VSTATE.log" 2>&1 &
VPID=$!
for _ in $(seq 50); do curl -fs "http://127.0.0.1:$PORT/v1/verifier" >/dev/null 2>&1 && break; sleep 0.3; done
KEY=$(curl -fs "http://127.0.0.1:$PORT/v1/verifier" | python3 -c 'import json,sys; print(json.load(sys.stdin)["public_key"])') || { echo "verifier did not start"; cat "$VSTATE.log"; exit 5; }
echo "verifier pid $VPID, public key $KEY"; head -2 "$VSTATE.log"
cd "$REPO" || exit 1

step "create + boot $VM"
[[ -e /srv/tgos-lab/vms/$VM ]] && { echo "$VM already exists"; trap - EXIT; exit 3; }
"$L/vm-create.sh" $VM --base Fedora-Cloud-Base-Generic-45-1.4.x86_64.qcow2 --cloud-init --mem 4096 --cpus 2 --size 12G 2>&1 | tail -1
"$L/vm-start.sh" $VM --wait-ssh 300 2>&1 | tail -1 || exit 1
gssh 'grep PRETTY /etc/os-release; rpm -q systemd grub2-efi-x64 grub2-tools kernel-core selinux-policy-targeted; getenforce'

step "deploy the frozen tgos tree (as lab/deploy-tgos.sh does) + the round-4 image files, laid out as in the image"
gssh "rpm -q python3-cryptography python3-pyyaml tpm2-tools >/dev/null 2>&1 || sudo dnf -y -q install python3-cryptography python3-pyyaml tpm2-tools >/dev/null; rpm -q python3-cryptography python3-pyyaml tpm2-tools | tr '\n' ' '"
tar -C "$TREE" -cf - src/tgos data | gssh "sudo rm -rf /usr/local/lib/tgos && sudo mkdir -p /usr/local/lib/tgos && sudo tar -C /usr/local/lib/tgos -xf -"
gssh "printf '#!/bin/sh\nexport PYTHONPATH=/usr/local/lib/tgos/src\nexec python3 -m tgos \"\$@\"\n' | sudo tee /usr/local/bin/tgos >/dev/null && sudo chmod 755 /usr/local/bin/tgos && sudo ln -sfn /usr/local/lib/tgos/data /usr/local/lib/tgos/src/data"
gssh "sudo install -d -m 0755 /etc/tgos && printf '# LAB ONLY: the lab verifier is plain http://10.0.2.2\nALLOW_INSECURE_HTTP=yes\n' | sudo tee /etc/tgos/attestation.conf >/dev/null"
gssh 'mkdir -p /var/tmp/r4 && sudo install -d -m 0755 /usr/libexec/tgos /usr/lib/tgos /usr/lib/systemd/system/sysinit.target.wants /usr/lib/bootc/kargs.d && sudo ln -sfn /usr/local/lib/tgos/src /usr/lib/tgos/src'
for f in tgos-protected-hardening tgos-protected-sysctl; do gssh "sudo tee /usr/libexec/tgos/$f >/dev/null" < "$REPO/image/files/usr/libexec/tgos/$f"; done
for u in tgos-protected-hardening.service tgos-protected-sysctl.service tgos-protected-selftest.service; do
  gssh "sudo tee /usr/lib/systemd/system/$u >/dev/null" < "$REPO/image/files/usr/lib/systemd/system/$u"; done
gssh "cat > /var/tmp/r4/rpm-ostree" < "$D/rpm-ostree-shim"
gssh "cat > /var/tmp/r4/gen-kargs.py" < "$REPO/image/build/gen-kargs.py"
gssh 'sudo chmod 0755 /usr/libexec/tgos/tgos-protected-*; sudo chmod 0644 /usr/lib/systemd/system/tgos-protected-*.service
  sudo install -m 0755 /var/tmp/r4/rpm-ostree /usr/local/bin/rpm-ostree
  cd /usr/lib/systemd/system/sysinit.target.wants && sudo ln -sfn ../tgos-protected-hardening.service . && sudo ln -sfn ../tgos-protected-sysctl.service .
  sudo python3 /var/tmp/r4/gen-kargs.py --conf /usr/local/lib/tgos/data/protected-kargs.conf --modules /usr/lib/modules \
    --out /usr/lib/bootc/kargs.d/10-tgos-protected.toml --report /var/tmp/r4/kargs-report.json >/dev/null && echo "kargs.d: $(grep -c "\"" /usr/lib/bootc/kargs.d/10-tgos-protected.toml) lines"
  sudo restorecon -R /usr/libexec/tgos /usr/lib/systemd/system /usr/lib/tgos /usr/local/lib/tgos /usr/local/bin /usr/lib/bootc >/dev/null 2>&1
  sudo systemctl daemon-reload
  ls -lZ /usr/libexec/tgos/ /usr/lib/systemd/system/tgos-protected-*.service | sed "s/^/  /"
  sha256sum /usr/libexec/tgos/tgos-protected-* /usr/lib/systemd/system/tgos-protected-*.service | cut -c1-16,65-'

step "yama-ptrace-enable (Bazzite ships it: /usr/lib/sysctl.d/10-default-yama-scope.conf, kernel.yama.ptrace_scope = 0)"
gssh 'sudo dnf -y -q install yama-ptrace-enable >/dev/null 2>&1; rpm -q yama-ptrace-enable || { echo "package unavailable: writing the same file by hand"; echo "kernel.yama.ptrace_scope = 0" | sudo tee /usr/lib/sysctl.d/10-default-yama-scope.conf >/dev/null; }; grep -v "^#" /usr/lib/sysctl.d/10-default-yama-scope.conf | grep -v "^$"'

step "the Protected Gaming Mode entry (lab/guest/add-protected-entry-grubby.sh < data/protected-kargs.conf), made the DEFAULT"
gssh 'cat > /var/tmp/r4/add-protected-entry-grubby.sh' < "$L/guest/add-protected-entry-grubby.sh"
gssh 'sudo bash /var/tmp/r4/add-protected-entry-grubby.sh' < "$REPO/data/protected-kargs.conf" 2>&1 | grep -E '^options|Protected' | cut -c1-200
STEM=$(gssh 'sudo ls /boot/loader/entries/' | sed -n 's/\.conf$//p' | grep -- '-tgos-protected$' | head -1)
ORIG=${STEM%-tgos-protected}
[[ -n "$STEM" ]] || { echo "protected entry not found"; exit 6; }
gssh "sudo grub2-set-default '$STEM' && sudo grub2-editenv list | grep -E '^saved_entry'; grep -nE 'custom.cfg|blscfg|next_entry' /boot/grub2/grub.cfg | head -8"

step "L. custom.cfg: the round-4 TGOS block (tgos bootentries regenerate) + a user entry guarded on a missing kernel"
gssh 'sudo tgos bootentries regenerate 2>&1 | cut -c1-200; printf "%s\n" "# fix4 test (not TGOS): an entry whose kernel does not exist" "if [ -f (\$root)/vmlinuz-0.0.0-fix4-missing ]; then" "menuentry '"'"'fix4 MISSING kernel test'"'"' --id fix4-missing {" "	linux (\$root)/vmlinuz-0.0.0-fix4-missing" "}" "fi" | sudo tee -a /boot/grub2/custom.cfg >/dev/null
  sudo grub2-script-check /boot/grub2/custom.cfg && echo "grub2-script-check ok"
  sudo grep -nE "^(if \[ -f|menuentry|fi$|### )" /boot/grub2/custom.cfg | cut -c1-170
  sudo tgos bootentries status; echo "bootentries status exit $?"' 2>&1 | cut -c1-200

step "I. reboot into the protected default"
reboot_wait || exit 1
gssh 'cat /proc/cmdline | cut -c1-120; echo "..."; grep -o "tgos.mode=[a-z]*" /proc/cmdline'
step "L. PCR 8/9 events from custom.cfg on (TPM event log of this boot)"
gssh "sudo python3 -I -c '
import sys; sys.path.insert(0, \"/usr/local/lib/tgos/src\")
from tgos.eventlog import tcg
log = tcg.parse(open(\"/sys/kernel/security/tpm0/binary_bios_measurements\", \"rb\").read())
on = False
for e in log.events:
    t = e.data.rstrip(bytes(1)).decode(\"utf-8\", \"replace\")
    if \"custom.cfg\" in t: on = True
    if on and e.pcr in (8, 9):
        print(\"  #%d PCR%d %s\" % (e.index, e.pcr, t.split(chr(10))[0][:160]))
    if on and t.startswith(\"kernel_cmdline\"): break
'"
step "I. result files, drop-in, SELinux labels, AVC denials (protected boot)"
gssh 'set +e
  echo "boot_id $(cat /proc/sys/kernel/random/boot_id)"
  sudo python3 -I -c "import json; d=json.load(open(\"/run/tgos/protected-hardening.json\")); l=d[\"iommu_type_lock\"]; print(\"protected-hardening.json: schema\", d[\"schema\"], \"result\", d[\"result\"], \"boot_id\", d[\"boot_id\"], \"lock active\", l[\"active\"], \"PID 1 CapBnd\", l[\"pid1_capbnd_before\"], \"->\", l[\"pid1_capbnd_after\"], \"self-test\", l[\"self_test\"][\"iommu_type_write\"]); print(\"  rawio_holders:\", d[\"rawio_holders\"], \"| earlier_processes_with_cap_sys_rawio:\", l[\"earlier_processes_with_cap_sys_rawio\"])"
  sudo python3 -I -c "import json; d=json.load(open(\"/run/tgos/protected-sysctl.json\")); print(\"protected-sysctl.json: result\", d[\"result\"], \"boot_id\", d[\"boot_id\"], \"errors\", d[\"errors\"], \"sysctl_d\", d[\"sysctl_d\"]); [print(\"  applied:\", i) for i in d[\"applied\"]]"
  ls -ldZ /run/sysctl.d /run/sysctl.d/* /run/tgos /run/tgos/*
  cat /run/sysctl.d/99-tgos-protected.conf
  echo "ptrace_scope=$(cat /proc/sys/kernel/yama/ptrace_scope)"
  for u in tgos-protected-hardening.service tgos-protected-sysctl.service; do echo "$u: $(systemctl show -p ActiveState -p Result -p ExecMainStartTimestampMonotonic $u | tr "\n" " ")"; done
  systemctl show -p ConsistsOf systemd-sysctl.service
  echo "AVC denials this boot: $(sudo journalctl -b -k --grep "avc:  denied" --no-pager -q 2>/dev/null | wc -l) (kernel log); $(sudo ausearch -m avc -ts boot 2>/dev/null | grep -c "denied") (audit)"
  sudo journalctl -b -u tgos-protected-sysctl.service -u tgos-protected-hardening.service --no-pager -q -o cat | cut -c1-220'

step "R. lab/image-runtime-checks.sh $VM $URL <key> (steps 0, a, b, c with the rpm-ostree LAB SHIM, d)"
OUT=$D/runtime-checks bash "$L/image-runtime-checks.sh" "$VM" "$URL" "$KEY" 2>&1
echo "image-runtime-checks.sh exit code: $?"

step "S. the drop-in alone: sysctl.d readers run directly (no unit restart, so PartOf= plays no part); counterfactual without it"
gssh 'set +e
  echo "ptrace_scope=$(cat /proc/sys/kernel/yama/ptrace_scope) before; tgos-protected-sysctl ExecMainStartTimestampMonotonic=$(systemctl show -p ExecMainStartTimestampMonotonic --value tgos-protected-sysctl.service)"
  sudo /usr/lib/systemd/systemd-sysctl; echo "/usr/lib/systemd/systemd-sysctl run directly: rc=$? -> ptrace_scope=$(cat /proc/sys/kernel/yama/ptrace_scope)"
  sudo sysctl --system >/dev/null 2>&1; echo "sysctl --system (procps): rc=$? -> ptrace_scope=$(cat /proc/sys/kernel/yama/ptrace_scope)"
  echo "tgos-protected-sysctl ExecMainStartTimestampMonotonic=$(systemctl show -p ExecMainStartTimestampMonotonic --value tgos-protected-sysctl.service) (unchanged: the unit did not run)"
  sudo mv /run/sysctl.d/99-tgos-protected.conf /var/tmp/r4/dropin.bak
  sudo /usr/lib/systemd/systemd-sysctl; echo "COUNTERFACTUAL, drop-in moved away: systemd-sysctl run directly -> ptrace_scope=$(cat /proc/sys/kernel/yama/ptrace_scope)"
  sudo systemctl restart tgos-protected-sysctl.service; echo "systemctl restart tgos-protected-sysctl -> ptrace_scope=$(cat /proc/sys/kernel/yama/ptrace_scope), /run/sysctl.d: $(ls /run/sysctl.d/)"
  echo "AVC denials this boot: $(sudo journalctl -b -k --grep "avc:  denied" --no-pager -q 2>/dev/null | wc -l)"'

step "G. General (non-protected) boot of the same kernel ($ORIG): no drop-in, the sysctl unit stays inactive"
gssh "sudo grub2-reboot '$ORIG' && sudo grub2-editenv list | grep next_entry"
reboot_wait || exit 1
gssh 'set +e
  grep -o "tgos.mode=[a-z]*" /proc/cmdline || echo "no tgos.mode on /proc/cmdline (General/unmarked boot)"
  echo "tgos-protected-sysctl: $(systemctl show -p ActiveState -p ConditionResult -p ExecMainStartTimestampMonotonic tgos-protected-sysctl.service | tr "\n" " ")"
  echo "before restart: ptrace_scope=$(cat /proc/sys/kernel/yama/ptrace_scope); drop-in: $(ls /run/sysctl.d/ 2>&1)"
  sudo systemctl restart systemd-sysctl.service; echo "restart systemd-sysctl rc=$?"; sleep 1
  echo "after restart:  tgos-protected-sysctl $(systemctl show -p ActiveState -p ExecMainStartTimestampMonotonic tgos-protected-sysctl.service | tr "\n" " "); ptrace_scope=$(cat /proc/sys/kernel/yama/ptrace_scope); drop-in: $(ls /run/sysctl.d/ 2>&1)"'
step "back to the protected default (so the VM is left as it was, then deleted)"
reboot_wait || exit 1
gssh 'grep -o "tgos.mode=[a-z]*" /proc/cmdline'
step "done"
