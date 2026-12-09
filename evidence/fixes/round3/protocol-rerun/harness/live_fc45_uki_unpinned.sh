#!/usr/bin/env bash
# Round-3 live check, part 2 on fc45-uki: the UNPINNED path on a real guest. fc45-uki's /etc/tgos/attestation.conf
# pins the lab 8080 verifier's key, so part 1's "unpinned" run was in fact pinned to a different verifier (and correctly
# refused). Here VERIFIER_PUBLIC_KEY is commented out for the run and the file is restored byte-for-byte afterwards.
set -uo pipefail
REPO=/mnt/c/Users/user/AppData/Roaming/Claude/scratch-workspaces/a04c04b0-108a-4edf-9fb0-fbfb817b1c47/9c46e2ad-186c-4051-a3df-c72911d63ff9/scratch-2026-12-01-ca6569
VM=fc45-uki
PORT=8091
UNIT=tgos-verifier-r3-protocol
CA=/srv/tgos-lab/swtpm-ca/state
g() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }

step "own verifier on 127.0.0.1:$PORT (same state dir as part 1, so the same key)"
systemctl stop "$UNIT" 2>/dev/null; systemctl reset-failed "$UNIT" 2>/dev/null
systemd-run --unit="$UNIT" --collect --property=WorkingDirectory="$REPO" --setenv=PYTHONPATH="$REPO/src" \
  python3 -m tgos verifier --host 127.0.0.1 --port "$PORT" --state /srv/tgos-lab/verifier-r3-protocol \
  --trust-virtual "$CA/swtpm-localca-rootca-cert.pem" --trust-virtual-intermediate "$CA/issuercert.pem"
for _ in $(seq 50); do curl -fs "http://127.0.0.1:$PORT/healthz" >/dev/null && break; sleep 0.3; done
KEY=$(curl -fs "http://127.0.0.1:$PORT/v1/verifier" | python3 -c 'import json,sys; print(json.load(sys.stdin)["public_key"])')
echo "verifier key ${KEY:0:16}..."

step "boot $VM"
"$REPO/lab/vm-start.sh" "$VM" --sb on --tpm on --iommu on --wait-ssh 600 || { echo "VM did not come up"; exit 1; }
g 'sudo cp -p /etc/tgos/attestation.conf /root/attestation.conf.r3-saved && sudo sed -i "s/^VERIFIER_PUBLIC_KEY=/#R3-TEMP VERIFIER_PUBLIC_KEY=/" /etc/tgos/attestation.conf && echo "--- conf during the run:" && cat /etc/tgos/attestation.conf'

step "UNPINNED attestation (no --verifier-key, no VERIFIER_PUBLIC_KEY)"
g "sudo tgos attest --verifier http://10.0.2.2:$PORT > /tmp/r3-unpinned.txt 2>&1; echo rc=\$?; grep -E 'UNAUTHENTICATED|EAC Linux v2' /tmp/r3-unpinned.txt | cut -c1-200"
g "sudo tgos attest --verifier http://10.0.2.2:$PORT --json 2>/tmp/r3-unpinned.err > /tmp/r3-unpinned.json; echo rc=\$?; cut -c1-160 /tmp/r3-unpinned.err; python3 -c 'import json; d=json.load(open(\"/tmp/r3-unpinned.json\")); print(\"   JSON: agent_check\", d[\"agent_check\"], \"| authenticated\", d[\"authenticated\"], \"| verdict\", d[\"result\"][\"verdicts\"][\"eac_linux_v2_platform_requirements\"][\"state\"], \"| qualifiedSigner\", d[\"result\"][\"quote\"][\"qualified_signer\"][\"matches\"])'"
g 'echo "--- saved latest.json annotations:"; sudo python3 -c "import json; d=json.load(open(\"/var/lib/tgos/attestation/latest.json\")); print({k: d.get(k) for k in (\"agent_check\", \"authenticated\", \"boot_id\", \"verifier_url\")})"'
g 'echo "--- tgos status (no key pinned):"; sudo tgos status 2>&1 | grep "^Last remote attestation" | cut -c1-240'
g "echo '--- verify-result on the saved file:'; sudo tgos verify-result /var/lib/tgos/attestation/latest.json; echo rc=\$?; sudo tgos verify-result /var/lib/tgos/attestation/latest.json --public-key $KEY; echo rc=\$?"

step "restore the guest's attestation.conf exactly"
g 'sudo cp -p /root/attestation.conf.r3-saved /etc/tgos/attestation.conf && sudo rm -f /root/attestation.conf.r3-saved && grep -c "^VERIFIER_PUBLIC_KEY=" /etc/tgos/attestation.conf'

step "shut down"
"$REPO/lab/vm-stop.sh" "$VM" || "$REPO/lab/vm-stop.sh" "$VM" --force
systemctl stop "$UNIT"
echo "done"
