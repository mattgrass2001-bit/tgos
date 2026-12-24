#!/usr/bin/env bash
# The NVIDIA-open edition on a lab VM that runs the desktop image (VIRTUAL lab, NO NVIDIA GPU in the VM).
#
#   lab/image-nvidia-test.sh VERSION [VM]                      (default VM tgos-dev; registry.tgos.lab:5000/tgos-nvidia:VERSION must be signed)
#   lab/image-nvidia-test.sh update OLD VERSION [VM]           the VM runs OLD, a published version
#
# The first: `bootc switch --enforce-container-sigpolicy` from the desktop image to the NVIDIA image of the same version, a restart, and what then runs. The second is the way of
# a PC that has the NVIDIA edition already (D-486): the published NVIDIA image of OLD from GitHub's registry, a restart, the update to VERSION, a restart, `bootc rollback`, a restart.
#
# What is written down after each restart: Protected Gaming Mode's parameters, services that failed, the rule for signed updates, the local status, a remote attestation (verifier on
# 127.0.0.1:8080), who signed the NVIDIA modules, and what the kernel does when asked to load the driver with module.sig_enforce=1 and lockdown=integrity. Without a GPU the driver's
# own init must fail ("No such device"); a signature refusal would say "Key was rejected by service" / "Required key not available".
# Records facts; lab/release_judge.py nvidia and nvidia-update decide. Revert the VM's snapshot afterwards (lab/release-test.sh does).
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need curl python3
OLD=""; [[ "${1:-}" != update ]] || { OLD="${2:?usage: image-nvidia-test.sh update OLD VERSION [VM]}"; shift 2; }
VER="${1:?usage: image-nvidia-test.sh [update OLD] VERSION [VM]}"; VM="${2:-tgos-dev}"
REG=registry.tgos.lab:5000
PUBLISHED=$(python3 -I -c 'import json, sys; print(json.load(open(sys.argv[1]))["nvidia-open"])' "$REPO/data/update-source.json")
gssh() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }

switch_to() {  # switch_to IMAGE
  step "bootc switch --enforce-container-sigpolicy $1"
  gssh "sudo bootc switch --enforce-container-sigpolicy $1 2>&1 | tail -5; echo rc=\${PIPESTATUS[0]}"
}
restart() {  # restart TITLE: a restart, and what runs then
  local bid0 bid t0=$SECONDS key out
  step "$1"
  bid0=$(gssh cat /proc/sys/kernel/random/boot_id)
  gssh "sudo systemctl reboot" >/dev/null 2>&1 || true
  while :; do
    bid=$(gssh cat /proc/sys/kernel/random/boot_id 2>/dev/null || true)
    [[ -n "$bid" && "$bid" != "$bid0" ]] && break
    (( SECONDS - t0 < 900 )) || die "no new boot within 900s"
    sleep 3
  done
  echo "new boot reached ssh after $((SECONDS - t0))s; $(vm_state "$VM")"
  gssh 'set +e
    echo "--- os-release: $(grep -E "^(NAME|VERSION|IMAGE_VERSION|BUILD_ID|VARIANT_ID)=" /etc/os-release | tr "\n" " ")"
    sudo bootc status --format=json | python3 -c "import json,sys; i=json.load(sys.stdin)[\"status\"][\"booted\"][\"image\"]; print(\"booted   \", i[\"image\"][\"image\"], i[\"version\"], i[\"imageDigest\"][:19])"
    echo "--- /proc/cmdline: $(cat /proc/cmdline)"
    echo "--- lockdown: $(cat /sys/kernel/security/lockdown) sig_enforce=$(cat /sys/module/module/parameters/sig_enforce) kexec_load_disabled=$(cat /proc/sys/kernel/kexec_load_disabled) ptrace_scope=$(cat /proc/sys/kernel/yama/ptrace_scope) iommu types: $(cat /sys/kernel/iommu_groups/*/type | sort | uniq -c | tr "\n" " ")"
    echo "--- NVIDIA modules and their signers"
    for m in nvidia nvidia_modeset nvidia_drm nvidia_uvm nvidia_peermem; do printf "module %-15s %s | signer: %s | sig_key: %s\n" "$m" "$(modinfo -F version $m 2>/dev/null)" "$(modinfo -F signer $m 2>/dev/null)" "$(modinfo -F sig_key $m 2>/dev/null | cut -c1-30)"; done
    echo "--- display devices: $(lspci -nn 2>/dev/null | grep -i -E "vga|3d|display" | tr "\n" ";")"
    echo "--- loading nvidia in Protected Gaming Mode"; sudo modprobe nvidia 2>&1 | tail -2
    sudo dmesg | grep -i -E "NVRM|nvidia|module verification|Key was rejected|Loading of unsigned|PKCS#7" | tail -8
    echo "--- local status: $(sudo tgos status --json | python3 -c "import json,sys; v=json.load(sys.stdin)[\"verdict\"]; print(v[\"state\"], v.get(\"failing\"), v.get(\"unverified\"))")"' 2>&1
  vm_update_rule "$VM"
  key=$(curl -fs http://127.0.0.1:8080/v1/verifier | python3 -c 'import json,sys; print(json.load(sys.stdin)["public_key"])')
  out=$(mktemp)
  gssh "sudo tgos attest --verifier http://10.0.2.2:8080 --verifier-key $key --allow-insecure-http --json" >"$out" 2>&1 || true
  python3 - "$out" <<'EOF'
import json, sys
raw = open(sys.argv[1]).read()
try:
    d = json.loads(raw[raw.index("{"):])
    r = d["result"]; v = r["verdicts"]
    print("--- attestation:", v["eac_linux_v2_platform_requirements"]["state"], "| trust:", v["hardware_trust"],
          "| authenticated:", d.get("agent_check"), "| measured mode:", r["boot"]["mode"], "| seal:", r["boot"]["boot_seal"]["state"],
          "| key proof:", (r.get("attestation_key") or {}).get("proof", "none"), "| failing:", ",".join(v["eac_linux_v2_platform_requirements"].get("failing") or []) or "none")
except (ValueError, KeyError, TypeError) as e:
    print("--- attestation: unparseable", e, raw[-300:])
EOF
  rm -f "$out"
}

step "guest policy: the lab update key is required for $REG/tgos-nvidia"
gssh "sudo python3 - <<'EOF'
import json
p = '/etc/containers/policy.json'
d = json.load(open(p))
d['transports']['docker']['$REG/tgos-nvidia'] = [{'type': 'sigstoreSigned', 'keyPath': '/etc/pki/containers/tgos-lab-updates.pub',
                                                 'signedIdentity': {'type': 'matchRepository'}}]
json.dump(d, open(p, 'w'), indent=4)
print(json.dumps(d['transports']['docker']['$REG/tgos-nvidia']))
EOF"
if [[ -n "$OLD" ]]; then
  switch_to "$PUBLISHED:$OLD"
  restart "reboot into the NVIDIA image of $OLD"
fi
switch_to "$REG/tgos-nvidia:$VER"
restart "reboot into the NVIDIA image of $VER"
if [[ -n "$OLD" ]]; then
  step "bootc rollback (the NVIDIA image of $OLD becomes the default)"
  gssh "sudo bootc rollback 2>&1 | tail -3; echo rc=\${PIPESTATUS[0]}"
  restart "reboot: back on the NVIDIA image of $OLD"
fi
