#!/usr/bin/env bash
# Boot the NVIDIA-open variant on a lab VM that runs the desktop image (VIRTUAL lab, NO NVIDIA GPU in the VM).
#
#   lab/image-nvidia-test.sh VERSION [VM]          (default VM tgos-dev; registry.tgos.lab:5000/tgos-nvidia:VERSION must be signed)
#
# `bootc switch --enforce-container-sigpolicy` to the NVIDIA image, reboot, then: Protected Gaming Mode parameters, local
# status, remote attestation (verifier on 127.0.0.1:8080), who signed the NVIDIA modules, and what the kernel does when
# asked to load the driver with module.sig_enforce=1 and lockdown=integrity. Without a GPU the driver's own init must fail
# ("No such device"); a signature refusal would say "Key was rejected by service" / "Required key not available".
# Records facts; lab/release_judge.py nvidia decides. Revert the VM's snapshot afterwards (lab/release-test.sh does).
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need curl python3
VER="${1:?usage: image-nvidia-test.sh VERSION [VM]}"; VM="${2:-tgos-dev}"
REG=registry.tgos.lab:5000
gssh() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }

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
step "bootc switch --enforce-container-sigpolicy $REG/tgos-nvidia:$VER"
gssh "sudo bootc switch --enforce-container-sigpolicy $REG/tgos-nvidia:$VER 2>&1 | tail -5; echo rc=\${PIPESTATUS[0]}"
step "reboot into the NVIDIA image"
bid0=$(gssh cat /proc/sys/kernel/random/boot_id); t0=$SECONDS
gssh "sudo systemctl reboot" >/dev/null 2>&1 || true
while :; do
  bid=$(gssh cat /proc/sys/kernel/random/boot_id 2>/dev/null || true)
  [[ -n "$bid" && "$bid" != "$bid0" ]] && break
  (( SECONDS - t0 < 900 )) || die "no new boot within 900s"
  sleep 3
done
echo "new boot reached ssh after $((SECONDS - t0))s; system state: $(gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1)"

step "NVIDIA image: state"
gssh 'set +e
  echo "--- os-release: $(grep -E "^(NAME|VERSION|IMAGE_VERSION|BUILD_ID|VARIANT_ID)=" /etc/os-release | tr "\n" " ")"
  sudo bootc status --format=json | python3 -c "import json,sys; i=json.load(sys.stdin)[\"status\"][\"booted\"][\"image\"]; print(\"booted   \", i[\"image\"][\"image\"], i[\"version\"], i[\"imageDigest\"][:19])"
  echo "--- /proc/cmdline: $(cat /proc/cmdline)"
  echo "--- lockdown: $(cat /sys/kernel/security/lockdown) sig_enforce=$(cat /sys/module/module/parameters/sig_enforce) kexec_load_disabled=$(cat /proc/sys/kernel/kexec_load_disabled) ptrace_scope=$(cat /proc/sys/kernel/yama/ptrace_scope) iommu types: $(cat /sys/kernel/iommu_groups/*/type | sort | uniq -c | tr "\n" " ")"
  echo "--- failed units (this VM has no NVIDIA card): $(systemctl --failed --no-legend --plain | cut -d" " -f1 | tr "\n" " ")"
  for u in $(systemctl --failed --no-legend --plain | cut -d" " -f1); do echo "$u: $(sudo journalctl -b -u "$u" -o cat --no-pager 2>/dev/null | tail -2 | tr "\n" " " | cut -c1-300)"; done
  echo "--- NVIDIA modules and their signers"
  for m in nvidia nvidia_modeset nvidia_drm nvidia_uvm nvidia_peermem; do printf "module %-15s %s | signer: %s | sig_key: %s\n" "$m" "$(modinfo -F version $m 2>/dev/null)" "$(modinfo -F signer $m 2>/dev/null)" "$(modinfo -F sig_key $m 2>/dev/null | cut -c1-30)"; done
  echo "--- display devices: $(lspci -nn 2>/dev/null | grep -i -E "vga|3d|display" | tr "\n" ";")"
  echo "--- loading nvidia in Protected Gaming Mode"; sudo modprobe nvidia 2>&1 | tail -2
  sudo dmesg | grep -i -E "NVRM|nvidia|module verification|Key was rejected|Loading of unsigned|PKCS#7" | tail -8
  echo "--- local status: $(sudo tgos status --json | python3 -c "import json,sys; v=json.load(sys.stdin)[\"verdict\"]; print(v[\"state\"], v.get(\"failing\"), v.get(\"unverified\"))")"' 2>&1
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
