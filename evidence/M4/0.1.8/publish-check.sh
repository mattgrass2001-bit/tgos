#!/usr/bin/bash
# Publishing step 4 (VIRTUAL): a 0.1.7 VM takes GitHub's signed :0.1.8 under TGOS's signature rule, starts it, and attests.
# tgos-dev from m6-protected-0.1.7 (its rule for ghcr.io/mattgrass2001-bit and TGOS's two keys come with the 0.1.7 image), then
# sudo bootc switch --enforce-container-sigpolicy ghcr.io/mattgrass2001-bit/tgos:0.1.8, a restart, and the checks.
set -u; cd /work/tgos; VM=tgos-dev; g() { lab/vm-ssh.sh $VM "$@"; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
step "tgos-dev from m6-protected-0.1.7"
lab/vm-stop.sh $VM --force >/dev/null 2>&1 || true
lab/vm-snapshot.sh $VM revert m6-protected-0.1.7 2>&1 | tail -1
lab/vm-start.sh $VM --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
g 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
g "sudo bash -c 'grep ^IMAGE_VERSION= /etc/os-release; echo \"--- TGOS rule for ghcr.io/mattgrass2001-bit:\"; python3 -c \"import json; print(json.dumps(json.load(open(\\\"/etc/containers/policy.json\\\"))[\\\"transports\\\"][\\\"docker\\\"].get(\\\"ghcr.io/mattgrass2001-bit\\\")))\"; ls -l /etc/pki/containers/ | grep tgos-updates; echo \"--- registries.d:\"; grep -rh -A2 mattgrass2001-bit /etc/containers/registries.d/ 2>/dev/null'" 2>&1
step "sudo bootc switch --enforce-container-sigpolicy ghcr.io/mattgrass2001-bit/tgos:0.1.8"
g 'sudo bootc switch --enforce-container-sigpolicy ghcr.io/mattgrass2001-bit/tgos:0.1.8' 2>&1 | grep -vE 'Fetching layer|^\s*$' | tail -15
g 'sudo bootc status 2>&1 | head -30' 2>&1
step "the restart"
OLD=$(g 'cat /proc/sys/kernel/random/boot_id'); g 'sudo systemctl reboot' >/dev/null 2>&1 || true
for i in $(seq 120); do sleep 5; NEW=$(g 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null || true); [[ -n "$NEW" && "$NEW" != "$OLD" ]] && break; done
echo "system state: $(g 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1)"
step "what runs now"
g "sudo bootc status --format=json" 2>/dev/null | python3 -c 'import json,sys; d=json.load(sys.stdin); s=d["spec"]["image"]; b=d["status"]["booted"]["image"]; print("origin:", s["image"], "| transport:", s["transport"], "| signature:", s.get("signature")); print("booted:", b["image"]["image"], b.get("version"), "| imageDigest:", b["imageDigest"])'
g "grep ^IMAGE_VERSION= /etc/os-release; uname -r; ostree admin status 2>/dev/null | head -4; rpm-ostree status --booted 2>/dev/null | head -5" 2>&1
g 'ls -l /usr/lib/greenboot/green.d/50-tgos-failed-updates' 2>&1
step "tgos status and an attestation"
rc=0; g "sudo tgos status --json" > /srv/tgos-lab/work/publish-status.json 2>&1 || rc=$?; echo "tgos status rc=$rc: $(python3 -c 'import json,sys; t=open(sys.argv[1]).read(); print(json.loads(t[t.index("{"):])["verdict"]["state"])' /srv/tgos-lab/work/publish-status.json)"
key=$(curl -fs http://127.0.0.1:8080/v1/verifier | python3 -c 'import json,sys; print(json.load(sys.stdin)["public_key"])')
rc=0; g "sudo tgos attest --verifier http://10.0.2.2:8080 --verifier-key $key --allow-insecure-http --json" > /srv/tgos-lab/work/publish-attest.json 2>&1 || rc=$?
echo "tgos attest rc=$rc: $(python3 -c 'import json,sys; t=open(sys.argv[1]).read(); d=json.loads(t[t.index("{"):]); r=d["result"]; print(r["verdicts"]["eac_linux_v2_platform_requirements"]["state"], d.get("agent_check"), r["boot"]["mode"])' /srv/tgos-lab/work/publish-attest.json)"
lab/vm-stop.sh $VM 2>&1 | tail -1
