#!/usr/bin/env bash
# The NVIDIA-open image from GitHub's registry, the way a user gets it (VIRTUAL lab, NO NVIDIA GPU in the VM; GitHub's real registry and the real keys):
# `ujust tgos-updates nvidia` on a PC that runs the desktop image of the current version and follows the published address, a restart, the state of the NVIDIA image,
# then `ujust tgos-updates desktop` and a restart back.
#
#   lab/github-nvidia-test.sh [VM]       (default tgos-iso, as lab/github-update-test.sh leaves it: the current version, following the published address)
#
# Needs the lab verifier on port 8080 (lab/github-update-test.sh starts it). Evidence: evidence/M5/VERSION/github-nvidia.txt, which ends in RESULT: PASS or FAIL.
# The helper runs as root (sudo ujust), as in lab/github-update-test.sh: over ssh, pkexec has no agent to ask in.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need python3 curl skopeo
VM="${1:-tgos-iso}"
VER=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$REPO/src/tgos/__init__.py")
read -r DESK NV TAG < <(python3 -I -c 'import json, sys; s = json.load(open(sys.argv[1])); print(s["desktop"], s["nvidia-open"], s["tag"])' "$REPO/data/update-source.json")
SRC="$DESK:$TAG"; SRC_NV="$NV:$TAG"
EV="$REPO/evidence/M5/$VER"
curl -fs http://127.0.0.1:8080/v1/verifier >/dev/null || die "no lab verifier on port 8080 (run lab/github-update-test.sh first, or \$LAB_ROOT/snap/release-$VER/lab/verifier-start.sh 8080)"
gssh() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
expect() { if grep -qE -- "$2" <<<"$1"; then echo "+++ ok: $3"; else echo "+++ FAILED: $3"; fi; }
state() {
  gssh 'set +e
    sudo bootc status --format=json | python3 -c "import json, sys
d = json.load(sys.stdin); i = d[\"spec\"][\"image\"]; b = d[\"status\"][\"booted\"][\"image\"]; s = (d[\"status\"].get(\"staged\") or {}).get(\"image\")
print(\"--- running:\", b[\"version\"], b[\"imageDigest\"][:19], \"| origin:\", i[\"image\"], i.get(\"signature\"), \"| staged:\", s and (s[\"version\"] + \" \" + s[\"image\"][\"image\"]))"
    echo "--- update rule: $(sudo python3 -I -c "import json
want, have = json.load(open(\"/usr/share/tgos/update-rules.json\")), json.load(open(\"/etc/containers/policy.json\"))[\"transports\"][\"docker\"]
print(\"in force\" if all(have.get(k) == v for k, v in want.items()) else \"MISSING\")" 2>&1)"
    echo "--- variant: $(grep ^VARIANT_ID= /etc/os-release)"
    sudo tgos status >/dev/null 2>&1; echo "--- tgos status: exit $? (3 = met on a virtual TPM)"' 2>&1
}
reboot_wait() {
  local old new; old=$(gssh 'cat /proc/sys/kernel/random/boot_id')
  gssh 'sudo systemctl reboot' >/dev/null 2>&1 || true
  for _ in $(seq 1 180); do
    sleep 5
    new=$(gssh 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null || true)
    [[ -n "$new" && "$new" != "$old" ]] && break
  done
  gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1 || true
}
mkdir -p "$EV"
{
step "the published NVIDIA image, read without a login as a PC does"
pub=$(skopeo inspect --no-creds --no-tags --format '{{.Digest}}' "docker://$SRC_NV" 2>&1 | tail -1)
tested=$(python3 -I "$REPO/tools/tested-images.py" show "$VER" tgos-nvidia)
echo "$SRC_NV $pub, tested $tested"
expect "$pub" "^${tested:-none}\$" "$SRC_NV is the NVIDIA image that passed the release test"
[[ -n "$tested" && "$pub" == "$tested" ]] || die "GitHub does not serve the tested NVIDIA image at :$TAG"

step "the PC before: the desktop image of $VER, following $SRC"
"$REPO/lab/vm-start.sh" "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
for p in $(pgrep -f "process=tgos-$VM"); do echo -900 >"/proc/$p/oom_score_adj"; done
gssh 'sudo systemctl disable --now uupd.timer' >/dev/null 2>&1   # no daily run while the test switches images
s=$(state); echo "$s"
expect "$s" "running: [^ ]*tgos\.$VER .*origin: $SRC containerPolicy" "the desktop image of $VER runs and follows $SRC"
grep -qE "running: [^ ]*tgos\.$VER .*origin: $SRC containerPolicy" <<<"$s" || { "$REPO/lab/vm-stop.sh" "$VM" --force >/dev/null 2>&1; die "the VM does not run the desktop image of $VER from $SRC"; }

step "ujust tgos-updates nvidia, answered yes"
o=$(gssh "yes | sudo ujust tgos-updates nvidia 2>&1; echo helper=\${PIPESTATUS[1]}"); echo "$o"
s=$(state); echo "$s"
expect "$o" "^helper=0$" "the helper succeeds"
expect "$s" "staged: [^ ]*tgos\.$VER $SRC_NV\$" "the NVIDIA image of $VER from $SRC_NV waits for the next start"

step "restart into the NVIDIA image"
reboot_wait
s=$(state); echo "$s"
expect "$s" "running: [^ ]*tgos\.$VER ${tested:0:19} " "the NVIDIA image of $VER runs, with the tested digest"
expect "$s" "origin: $SRC_NV containerPolicy" "it follows $SRC_NV, and its updates must be signed"
expect "$s" "update rule: in force" "the rule for TGOS's namespace is in force"
expect "$s" "variant: VARIANT_ID=\"?bazzite-nvidia-open\"?$" "the NVIDIA-open variant"
expect "$s" "tgos status: exit 3" "the verdict: met on a virtual TPM"
o=$(gssh 'set +e
  for m in nvidia nvidia_modeset nvidia_drm nvidia_uvm nvidia_peermem; do echo "module $m signer: $(modinfo -F signer $m 2>/dev/null)"; done
  echo "--- loading nvidia in Protected Gaming Mode (no NVIDIA card in this VM)"; sudo modprobe nvidia 2>&1 | tail -1
  sudo dmesg | grep -i -E "module verification|Key was rejected|Loading of unsigned|Required key" | tail -3; echo "--- end"' 2>&1); echo "$o"
expect "$o" "module nvidia signer: ublue kernel" "the nvidia module is signed by Universal Blue's key"
expect "$o" "No such device" "the kernel accepts the driver's signature in Protected Gaming Mode (without a card the driver itself stops: No such device)"
if grep -qE "Key was rejected|Loading of unsigned|Required key" <<<"$o"; then echo "+++ FAILED: no signature refusal in the kernel log"; else echo "+++ ok: no signature refusal in the kernel log"; fi
key=$(curl -fs http://127.0.0.1:8080/v1/verifier | python3 -c 'import json,sys; print(json.load(sys.stdin)["public_key"])')
a=$(gssh "sudo tgos attest --verifier http://10.0.2.2:8080 --verifier-key $key --allow-insecure-http --json" 2>&1 | python3 -c 'import json, sys
raw = sys.stdin.read()
try:
    d = json.loads(raw[raw.index("{"):])
    r = d["result"]; v = r["verdicts"]
    print("--- attestation:", v["eac_linux_v2_platform_requirements"]["state"], "| trust:", v["hardware_trust"],
          "| authenticated:", d.get("agent_check"), "| measured mode:", r["boot"]["mode"], "| seal:", r["boot"]["boot_seal"]["state"])
except (ValueError, KeyError, TypeError) as e:
    print("--- attestation: unparseable", e, raw[-300:])'); echo "$a"
expect "$a" "attestation: met_on_virtual_tpm" "remote attestation: met on a virtual TPM"

step "ujust tgos-updates desktop, answered yes, and a restart back"
o=$(gssh "yes | sudo ujust tgos-updates desktop 2>&1; echo helper=\${PIPESTATUS[1]}"); echo "$o"
expect "$o" "^helper=0$" "the helper succeeds"
reboot_wait
s=$(state); echo "$s"
expect "$s" "running: [^ ]*tgos\.$VER .*origin: $SRC containerPolicy" "back on the desktop image of $VER, following $SRC"
expect "$s" "variant: VARIANT_ID=\"?bazzite\"?$" "the desktop variant again"
expect "$s" "tgos status: exit 3" "the verdict: met on a virtual TPM"
"$REPO/lab/vm-stop.sh" "$VM" 2>&1 | tail -1
} 2>&1 | tee "$EV/github-nvidia.txt" || echo "+++ FAILED: the test stopped early (see above)" | tee -a "$EV/github-nvidia.txt"
if grep -q "^+++ FAILED" "$EV/github-nvidia.txt"; then echo "RESULT: FAIL" | tee -a "$EV/github-nvidia.txt"; exit 1; fi
echo "RESULT: PASS ($(grep -c '^+++ ok' "$EV/github-nvidia.txt") checks)" | tee -a "$EV/github-nvidia.txt"
