#!/usr/bin/env bash
# M5: validate the TGOS lab disk image in a VM - VIRTUAL hardware throughout (OVMF Secure Boot, swtpm vTPM,
# emulated Intel VT-d). Nothing here establishes physical platform trust.
#
#   lab/image-validate.sh create      create VM tgos-dev from the newest LAB qcow2; enroll the Universal Blue kernel
#                                     key as a MOK in the VM's Secure Boot variable store (LAB SHORTCUT, see below)
#   lab/image-validate.sh protected   boot the default entry and record what is enforced and measured
#   lab/image-validate.sh general     switch to General (developer) mode with `tgos mode general --reboot`, record,
#                                     then return to Protected Gaming Mode the same way
#   lab/image-validate.sh all         create + protected + general
#
# Evidence: evidence/M5/tgos-dev-*.txt (+ JSON from `tgos status --json` and `tgos attest --json`).
#
# MOK shortcut: on real hardware the installer queues the enrollment (image/installer/interactive.ks, password
# "universalblue") and the person at the machine confirms it in MokManager. Here the same certificate - read from the
# image itself, and checked to be the Universal Blue key on TGOS's well-known list - is written into MokList with
# virt-fw-vars while the VM is stopped. shim then exposes it as MokListRT and measures it into PCR 14 exactly as after
# a MokManager enrollment. The ISO installation test (tgos-iso) exercises the real queue-and-confirm flow.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need podman virt-fw-vars openssl curl python3

VM=tgos-dev
EV="$REPO/evidence/M5"
mkdir -p "$EV"
SHIM_GUID=605dab50-e046-4300-abb6-3dd810dd8b23
UBKEY="$LAB_ROOT/keys/akmods-ublue.der"
VERIFIER=http://10.0.2.2:8080
gssh() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }

wait_ssh() {  # wait_ssh SECONDS
  local t0=$SECONDS
  while (( SECONDS - t0 < $1 )); do gssh true >/dev/null 2>&1 && { echo "ssh up after $((SECONDS - t0))s"; return 0; }; sleep 3; done
  echo "ssh did not come up within $1s"; tail -40 "$(vm_dir "$VM")/logs/serial.log" 2>/dev/null; return 1
}

reboot_wait() {  # reboot_wait "<in-guest reboot command>"
  gssh "$1" >/dev/null 2>&1 || true
  sleep 10
  wait_ssh 420
}

PROBE='set +e
echo "--- /proc/cmdline"; cat /proc/cmdline
echo "--- lockdown: $(cat /sys/kernel/security/lockdown)"
echo "--- lsm: $(cat /sys/kernel/security/lsm)"
echo "--- kexec_load_disabled=$(cat /proc/sys/kernel/kexec_load_disabled) kexec_loaded=$(cat /sys/kernel/kexec_loaded 2>/dev/null)"
echo "--- module.sig_enforce=$(cat /sys/module/module/parameters/sig_enforce 2>/dev/null)"
echo "--- yama.ptrace_scope=$(cat /proc/sys/kernel/yama/ptrace_scope) unprivileged_bpf_disabled=$(cat /proc/sys/kernel/unprivileged_bpf_disabled) kptr_restrict=$(cat /proc/sys/kernel/kptr_restrict)"
echo "--- iommu groups: $(ls /sys/kernel/iommu_groups | wc -l); types: $(cat /sys/kernel/iommu_groups/*/type 2>/dev/null | sort | uniq -c | tr "\n" " ")"
echo "--- dmesg (iommu/lockdown/DMAR/Secure boot)"; dmesg | grep -i -E "DMAR: (IOMMU|Intel|Using)|iommu: Default domain|Kernel is locked down|lockdown|secureboot|Secure boot" | head -15
echo "--- mokutil --sb-state: $(mokutil --sb-state 2>&1 | tr "\n" " ")"
echo "--- MOKs enrolled:"; mokutil --list-enrolled 2>/dev/null | grep -E "^ *(Subject|Issuer):" | sed "s/^ *//"
echo "--- virtualization (disclosed, never hidden): $(systemd-detect-virt)"
echo "--- PID 1 $(grep CapBnd /proc/1/status) | root shell $(grep CapBnd /proc/self/status)"
echo "--- tgos units"; systemctl --no-pager --plain list-units "tgos-*" --all 2>/dev/null | head -12
journalctl -b --no-pager -o cat -u tgos-protected-hardening.service -u tgos-mok-check.service -u tgos-bootentries.service -u tgos-protected-selftest.service 2>/dev/null | tail -25
echo "--- /run/tgos/mok-check.json"; cat /run/tgos/mok-check.json 2>/dev/null; echo
echo "--- tgos mode status"; tgos mode status 2>&1
echo "--- bootc status"; bootc status 2>&1 | head -30
echo "--- os-release"; grep -E "^(NAME|VERSION|ID|VARIANT_ID|IMAGE_VERSION|BUILD_ID|RELEASE_TYPE)=" /etc/os-release
echo "--- uname: $(uname -r)"'

# Runtime IOMMU downgrade attempt (M6 N-11 / R2): unbind an idle device, try to switch its group to identity from a
# root shell and from a fresh systemd unit, then restore. Expected: EPERM in Protected Gaming Mode, success in General.
ATTACK='set -u
dev=""; for d in /sys/bus/pci/devices/*; do [ "$(cat $d/vendor)" = 0x1af4 ] && [ "$(cat $d/device)" = 0x1044 ] && dev=${d##*/}; done
[ -n "$dev" ] || { echo "no virtio-rng device - attack not executable"; exit 0; }
grp=$(basename "$(readlink /sys/bus/pci/devices/$dev/iommu_group)")
drv=$(basename "$(readlink /sys/bus/pci/devices/$dev/driver)")
echo "device=$dev (virtio-rng) group=$grp driver=$drv type_before=$(cat /sys/kernel/iommu_groups/$grp/type)"
echo "$dev" > /sys/bus/pci/devices/$dev/driver/unbind; echo "unbind rc=$?"
echo identity > /sys/kernel/iommu_groups/$grp/type; echo "write identity (root shell) rc=$?"
echo "type_after=$(cat /sys/kernel/iommu_groups/$grp/type)"
systemd-run --quiet --wait --pipe --collect sh -c "echo identity > /sys/kernel/iommu_groups/$grp/type; echo \"write identity (new systemd unit) rc=\$?\""
echo "type_after_systemd_run=$(cat /sys/kernel/iommu_groups/$grp/type)"
echo DMA > /sys/kernel/iommu_groups/$grp/type 2>/dev/null; echo "$dev" > /sys/bus/pci/drivers/$drv/bind
echo "restored: type=$(cat /sys/kernel/iommu_groups/$grp/type) driver=$(basename "$(readlink /sys/bus/pci/devices/$dev/driver)")"'

# The guest reaches the lab verifier over QEMU user networking, i.e. plain http:// to the non-loopback 10.0.2.2, which
# tgos refuses unless explicitly allowed (EK certificate and event log in clear). Allow it for these lab runs - only
# when the guest's tgos knows the flag (older builds in an image neither have it nor refuse plain http).
insecure_flag() { gssh "tgos attest --help 2>/dev/null | grep -q -e --allow-insecure-http" && echo --allow-insecure-http || true; }

attest() {  # attest TAG : tgos status + tgos attest against the lab verifier (pinned key), JSON kept as evidence
  local tag=$1 key flag
  key=$(curl -fs http://127.0.0.1:8080/v1/verifier | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("public_key") or d.get("ed25519_public_key") or "")')
  [[ -n "$key" ]] || { echo "lab verifier not reachable or no public key - run lab/verifier-start.sh"; return 1; }
  flag=$(insecure_flag)
  local rc=0
  gssh "sudo tgos status --json" > "$EV/tgos-dev-$tag-status.json" 2>&1 || rc=$?
  echo "tgos status --json rc=$rc (0 met, 1 not met, 3 met on a virtual TPM) -> evidence/M5/tgos-dev-$tag-status.json"
  gssh "sudo tgos status" 2>&1 | tail -40 || true
  rc=0
  gssh "sudo tgos attest --verifier $VERIFIER --verifier-key $key $flag --json" > "$EV/tgos-dev-$tag-attest.json" 2>&1 || rc=$?
  echo "tgos attest rc=$rc (0 met, 1 not met, 2 error/refused, 3 met on a virtual TPM, 5 unauthenticated) -> evidence/M5/tgos-dev-$tag-attest.json"
  python3 - "$EV/tgos-dev-$tag-attest.json" <<'EOF'
import json, sys
raw = open(sys.argv[1]).read()
try:
    d = json.loads(raw[raw.index("{"):])
except Exception as e:
    print("could not parse attest output:", e, raw[-400:]); sys.exit(0)
r = d.get("result", d)
v = r.get("verdicts", {})
print("EAC v2 platform requirements:", v.get("eac_linux_v2_platform_requirements", {}).get("state"),
      "| hardware_trust:", v.get("hardware_trust"), "| result authenticated:", d.get("agent_check"),
      "| measured mode:", r.get("boot", {}).get("mode"), "| boot seal:", r.get("boot", {}).get("boot_seal", {}).get("state"))
for c in r.get("checks", []):
    if c.get("status") != "PASS":
        print(f"  {c.get('id'):7} {c.get('status'):8} {c.get('detail', '')[:150]}")
EOF
}

capture() {  # capture MODE : genuine attestation vectors from this boot -> tests/vectors/tgos-dev-MODE (real vTPM output)
  local mode=$1 dst="$REPO/tests/vectors/tgos-dev-$1"
  gssh "sudo bash -s" < "$REPO/lab/guest/capture-vectors.sh" > "$EV/tgos-dev-$mode-capture.txt" 2>&1 || { echo "capture failed"; tail -5 "$EV/tgos-dev-$mode-capture.txt"; return 1; }
  rm -rf "$dst"; mkdir -p "$dst"
  gssh "sudo tar -C /tmp/tgos-vectors -cf - ." | tar -C "$dst" -xf -
  echo "vectors ($mode): $(ls "$dst" | wc -l) files -> tests/vectors/tgos-dev-$mode (checkquote: $(cat "$dst/checkquote.result" 2>/dev/null))"
}

do_create() {
  step "create $VM"
  local qcow
  qcow=$(ls -t "$LAB_IMAGES"/tgos/tgos-*-x86_64-LAB.qcow2 2>/dev/null | head -1)
  [[ -n "$qcow" ]] || die "no LAB qcow2 in $LAB_IMAGES/tgos - run lab/image-iso.sh --qcow2"
  echo "base disk image: $qcow ($(du -h "$qcow" | cut -f1)), sha256 $(cut -d' ' -f1 "$qcow.sha256" 2>/dev/null || echo n/a)"
  mkdir -p "$(dirname "$UBKEY")"
  podman run --rm --pull=never --network=none localhost/tgos:dev cat /etc/pki/akmods/certs/akmods-ublue.der > "$UBKEY"
  echo "Universal Blue kernel key from the image: $(openssl x509 -inform der -in "$UBKEY" -noout -subject -fingerprint -sha256 | tr '\n' ' ')"
  PYTHONPATH="$REPO/src" python3 - "$UBKEY" <<'EOF' || die "the image's kernel key is not the well-known Universal Blue key"
import sys
from cryptography import x509
from tgos.policy.wellknown import WellKnownKeys, spki_sha256
cert = x509.load_der_x509_certificate(open(sys.argv[1], "rb").read())
fp = spki_sha256(cert)
m = WellKnownKeys.load().match(fp)
print("SPKI sha256:", fp, "| well-known entry:", (m.id, m.name, m.roles, "epic_listed" if m.epic_listed else "NOT epic-listed") if m else None)
sys.exit(0 if m and m.epic_listed and "universal blue" in m.name.lower() else 1)
EOF
  "$REPO/lab/vm-create.sh" "$VM" --base "$qcow" --size 64G --mem 6144 --cpus 4
  local d; d=$(vm_dir "$VM")
  local vars; vars=$(ls "$d"/vars-sb.* | head -1)
  cp "$vars" "$vars.orig"
  virt-fw-vars --input "$vars.orig" --output "$vars" --add-mok "$SHIM_GUID" "$UBKEY"
  echo "--- MokList in $vars after enrollment (lab shortcut for the MokManager confirmation):"
  virt-fw-vars --input "$vars" --print 2>/dev/null | grep -i -A3 'MokList' | head -12
  # Bazzite ships sshd disabled and bootc-image-builder's disk-image customizations cannot enable a service, so the
  # lab enables it once over the serial console (lab user + generated lab console password). The first boot may
  # reboot once by itself (bazzite-hardware-setup appends hardware kargs), so retry until SSH answers.
  step "first boot: enable sshd over the serial console (lab only)"
  "$REPO/lab/vm-start.sh" "$VM" --sb on --tpm on --iommu on
  local i
  for i in 1 2 3; do
    python3 "$REPO/lab/vm-console.py" "$VM" --timeout 600 -- 'sudo systemctl enable --now sshd.service' \
      'systemctl is-active sshd' 2>&1 | tail -4 || true
    wait_ssh 120 && break
  done
  gssh 'systemctl is-enabled sshd; cat /etc/bazzite/fixups/* 2>/dev/null | head -3; journalctl -b -1 -u bazzite-hardware-setup --no-pager -o cat 2>/dev/null | tail -4' 2>&1
  "$REPO/lab/vm-stop.sh" "$VM"
}

do_protected() {
  step "boot $VM (default entry = Protected Gaming Mode), Secure Boot on, vTPM, vIOMMU"
  "$REPO/lab/vm-start.sh" "$VM" --sb on --tpm on --iommu on --wait-ssh 600 || { tail -60 "$(vm_dir "$VM")/logs/serial.log"; return 1; }
  step "probe (protected)"; gssh "sudo bash -c '$PROBE'" 2>&1 || true
  step "status + remote attestation (protected)"; attest protected
  step "Bazzite's own EAC v2 readiness check (independent, runtime-based)"; gssh "sudo ujust check-anticheat" 2>&1 | sed 's/\x1b\[[0-9;]*m//g' || true
  step "capture genuine vectors (protected)"; capture protected || true
  step "runtime IOMMU downgrade attempt (protected: expect EPERM)"; gssh "sudo bash -c '$ATTACK'" 2>&1 || true
}

do_general() {
  step "switch to General (developer) mode: tgos mode general --reboot"
  reboot_wait "sudo tgos mode general --reboot"
  step "probe (general)"; gssh "sudo bash -c '$PROBE'" 2>&1 || true
  step "status + remote attestation (general: expect not_met)"; attest general
  step "Bazzite's own EAC v2 readiness check (general)"; gssh "sudo ujust check-anticheat" 2>&1 | sed 's/\x1b\[[0-9;]*m//g' || true
  step "capture genuine vectors (general)"; capture general || true
  step "runtime IOMMU downgrade attempt (general: expected to succeed - not protected)"; gssh "sudo bash -c '$ATTACK'" 2>&1 || true
  step "back to Protected Gaming Mode: tgos mode protected --reboot"
  reboot_wait "sudo tgos mode protected --reboot"
  gssh 'cat /proc/cmdline; tgos mode status' 2>&1
}

case "${1:-}" in
  create) do_create 2>&1 | tee "$EV/tgos-dev-create.txt" ;;
  protected) do_protected 2>&1 | tee "$EV/tgos-dev-protected.txt" ;;
  general) do_general 2>&1 | tee "$EV/tgos-dev-general.txt" ;;
  all) do_create 2>&1 | tee "$EV/tgos-dev-create.txt"
       do_protected 2>&1 | tee "$EV/tgos-dev-protected.txt"
       do_general 2>&1 | tee "$EV/tgos-dev-general.txt" ;;
  *) sed -n '2,20p' "$0"; exit 2 ;;
esac
