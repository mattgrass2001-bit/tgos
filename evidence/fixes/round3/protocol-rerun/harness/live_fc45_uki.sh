#!/usr/bin/env bash
# Round-3 protocol hardening, LIVE check on the lab VM fc45-uki (VIRTUAL: OVMF Secure Boot + swtpm vTPM under KVM).
# Proves what offline tests cannot: the lab network path (guest -> plain http://10.0.2.2), lab/deploy-tgos.sh's
# ALLOW_INSECURE_HTTP edit on a real guest, the flag detection used by lab/image-*.sh, and the round-3 verifier
# (`tgos verifier` CLI defaults: qualifiedSigner ENFORCED) against a real guest vTPM quote.
# Own verifier instance on 127.0.0.1:8091 (state /srv/tgos-lab/verifier-r3-protocol); the lead's 8080 is not touched.
set -uo pipefail
REPO=/mnt/c/Users/user/AppData/Roaming/Claude/scratch-workspaces/a04c04b0-108a-4edf-9fb0-fbfb817b1c47/9c46e2ad-186c-4051-a3df-c72911d63ff9/scratch-2026-12-01-ca6569
VM=fc45-uki
PORT=8091
UNIT=tgos-verifier-r3-protocol
CA=/srv/tgos-lab/swtpm-ca/state
g() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }

step "own verifier on 127.0.0.1:$PORT (repo code; CLI defaults)"
systemctl stop "$UNIT" 2>/dev/null; systemctl reset-failed "$UNIT" 2>/dev/null
systemd-run --unit="$UNIT" --collect --property=WorkingDirectory="$REPO" --setenv=PYTHONPATH="$REPO/src" \
  python3 -m tgos verifier --host 127.0.0.1 --port "$PORT" --state /srv/tgos-lab/verifier-r3-protocol \
  --trust-virtual "$CA/swtpm-localca-rootca-cert.pem" --trust-virtual-intermediate "$CA/issuercert.pem"
for _ in $(seq 50); do curl -fs "http://127.0.0.1:$PORT/healthz" >/dev/null && break; sleep 0.3; done
INFO=$(curl -fs "http://127.0.0.1:$PORT/v1/verifier")
echo "$INFO" | python3 -c 'import json,sys; d=json.load(sys.stdin); print({k: d[k] for k in ("version","qualified_signer_check","max_connections","require_physical_tpm")}, "key", d["public_key"][:16]+"...")'
KEY=$(echo "$INFO" | python3 -c 'import json,sys; print(json.load(sys.stdin)["public_key"])')

step "boot $VM (Secure Boot on, vTPM, vIOMMU)"
"$REPO/lab/vm-start.sh" "$VM" --sb on --tpm on --iommu on --wait-ssh 600 || { echo "VM did not come up"; exit 1; }

step "deploy the round-3 tgos with lab/deploy-tgos.sh"
"$REPO/lab/deploy-tgos.sh" "$VM" 2>&1 | grep -v "^tar:" | tail -3
g 'echo "--- /etc/tgos/attestation.conf:"; cat /etc/tgos/attestation.conf; echo "--- flag detection as lab/image-*.sh do it:"; tgos attest --help 2>/dev/null | grep -q -e --allow-insecure-http && echo "flag supported"'

attest() {  # attest LABEL ARGS... : run tgos attest in the guest, summarise the JSON
  local label=$1; shift
  echo "--- $label: sudo tgos attest $*"
  g "sudo tgos attest $* --json > /tmp/r3-attest.json 2>/tmp/r3-attest.err; echo rc=\$?; tail -2 /tmp/r3-attest.err | cut -c1-260"
  g "cat /tmp/r3-attest.json" | python3 -c '
import json, sys
raw = sys.stdin.read()
if not raw.strip():
    print("   (no JSON on stdout)"); sys.exit(0)
d = json.loads(raw); r = d["result"]; q = r["quote"]; qs = q.get("qualified_signer", {})
c = {x["id"]: x for x in r["checks"]}
print("   verdict", r["verdicts"]["eac_linux_v2_platform_requirements"]["state"], r["verdicts"]["eac_linux_v2_platform_requirements"]["failing"],
      "| hardware_trust", r["verdicts"]["hardware_trust"], "| quote.ok", q["ok"], "| qualifiedSigner matches", qs.get("matches"),
      "enforced", qs.get("enforced"), "| agent_check", d.get("agent_check"), "| authenticated", d.get("authenticated"),
      "| boot_id recorded", bool(d.get("boot_id")))
print("   MB-3", c["MB-3"]["status"], "-", c["MB-3"]["detail"][:120])
print("   platform basis", r["platform"].get("basis", {}).get("virtualization"), "| seal", r["boot"]["boot_seal"]["state"])'
}

step "attestation over the lab path (plain http://10.0.2.2:$PORT)"
attest "pinned, ALLOW_INSECURE_HTTP=yes from deploy-tgos.sh" --verifier "http://10.0.2.2:$PORT" --verifier-key "$KEY"
attest "UNPINNED" --verifier "http://10.0.2.2:$PORT"
g 'echo "--- tgos status, last attestation line:"; sudo tgos status 2>&1 | grep "^Last remote attestation" | cut -c1-260'
g 'sudo sed -i "/^ALLOW_INSECURE_HTTP=/d" /etc/tgos/attestation.conf'
attest "pinned, allowance REMOVED from attestation.conf" --verifier "http://10.0.2.2:$PORT" --verifier-key "$KEY"
attest "pinned, explicit --allow-insecure-http" --verifier "http://10.0.2.2:$PORT" --verifier-key "$KEY" --allow-insecure-http
g 'printf "ALLOW_INSECURE_HTTP=yes\n" | sudo tee -a /etc/tgos/attestation.conf >/dev/null; echo "--- conf restored:"; grep -c ALLOW_INSECURE_HTTP=yes /etc/tgos/attestation.conf'

step "verifier audit (last 6 events)"
tail -6 /srv/tgos-lab/verifier-r3-protocol/audit.jsonl | python3 -c '
import json, sys
for line in sys.stdin:
    e = json.loads(line); print("  ", e["event"], e.get("verdict", ""), e.get("trust", ""), (e.get("reason") or "")[:120])'

step "shut down"
"$REPO/lab/vm-stop.sh" "$VM" || "$REPO/lab/vm-stop.sh" "$VM" --force
systemctl stop "$UNIT"
echo "done"
