#!/usr/bin/env bash
# Round 4 (PROTO-1): an HONEST agent with a GENUINE large IMA measurement list against the round-4 verifier.
# Throwaway VM fix4-protocol (Fedora-Cloud-Base-Generic-45, cloud-init, 4096 MiB, 2 vCPUs, swtpm vTPM = VIRTUAL TPM)
# booted with ima_policy=tcb; root then reads files under /usr so IMA measures them (tcb: FILE_CHECK MAY_READ uid=0).
# The real tgos agent (private tree: snapshot + protocol files, lab/deploy-tgos.sh) attests to MY OWN verifier
# (port 8094, unit r4protocol-verifier, MemoryMax=2G via the round-4 lab/verifier-start.sh). Never touches the lead's
# VMs or tgos-verifier.service. Everything is VIRTUAL. The VM and the verifier state are deleted at the end.
# usage (tgos-lab, root): bash live_tcb_vm.sh [PORT]
set -u
PORT="${1:-8094}"
TREE=/srv/tgos-lab/r4-protocol/tree
VM=fix4-protocol
UNIT=r4protocol-verifier
STATE=/srv/tgos-lab/verifier-r4-protocol
LAB="$TREE/lab"
vssh() { timeout 900 bash "$LAB/vm-ssh.sh" "$VM" "$@"; }
cleanup() {
  bash "$LAB/vm-stop.sh" "$VM" --timeout 60 >/dev/null 2>&1
  rm -rf "/srv/tgos-lab/vms/$VM"
  systemctl stop "$UNIT.service" 2>/dev/null; systemctl reset-failed "$UNIT.service" 2>/dev/null; rm -rf "$STATE"
  echo "# $(date -u +%FT%TZ) cleanup: VM $VM stopped and /srv/tgos-lab/vms/$VM deleted; $UNIT stopped, $STATE removed"
}
trap cleanup EXIT
echo "# $(date -u +%FT%TZ) running qemu before: $(pgrep -c qemu-system || true); port $PORT free: $(ss -ltn | grep -q "127.0.0.1:$PORT " && echo NO || echo yes)"
ss -ltn | grep -q "127.0.0.1:$PORT " && { echo "port busy - abort"; exit 1; }
[[ -e "/srv/tgos-lab/vms/$VM" ]] && { echo "VM $VM exists - abort"; trap - EXIT; exit 1; }

bash "$LAB/vm-create.sh" "$VM" --base Fedora-Cloud-Base-Generic-45-1.4.x86_64.qcow2 --cloud-init --mem 4096 --cpus 2 2>&1 | tail -2
bash "$LAB/vm-start.sh" "$VM" --wait-ssh 300 2>&1 | tail -2
vssh "cat /proc/cmdline; uname -r" 2>&1 | tail -2
echo "## boot 2 with ima_policy=tcb (added with grubby; measured on the GRUB kernel_cmdline)"
vssh "sudo grubby --update-kernel=ALL --args=ima_policy=tcb >/dev/null && sudo systemctl reboot" >/dev/null 2>&1
sleep 20
for _ in $(seq 60); do vssh true >/dev/null 2>&1 && break; sleep 5; done
vssh "grep -o 'ima_policy=[^ ]*' /proc/cmdline; echo -n 'IMA entries after boot: '; sudo cat /sys/kernel/security/ima/runtime_measurements_count; echo -n 'binary list bytes: '; sudo cat /sys/kernel/security/ima/binary_runtime_measurements | wc -c"
echo "## deploy tgos (private tree) and its runtime deps (dnf, as root: measured too)"
bash "$LAB/deploy-tgos.sh" "$VM" 2>&1 | tail -1
echo "## root reads files under /usr (tcb measures every file root opens for reading)"
vssh "sudo find /usr -xdev -type f -size -4M -print0 2>/dev/null | sudo xargs -0 -P2 cat >/dev/null 2>&1; echo -n 'IMA entries now: '; sudo cat /sys/kernel/security/ima/runtime_measurements_count; echo -n 'binary list bytes: '; sudo cat /sys/kernel/security/ima/binary_runtime_measurements | wc -c"
echo "## my verifier ($TREE, MemoryMax via the round-4 lab/verifier-start.sh)"
VERIFIER_UNIT=$UNIT VERIFIER_STATE=$STATE bash "$LAB/verifier-start.sh" "$PORT" >/dev/null 2>&1
KEY=$(curl -fs "http://127.0.0.1:$PORT/v1/verifier" | python3 -c 'import json,sys; print(json.load(sys.stdin)["public_key"])')
echo "# verifier key $KEY; $(systemctl show -p MemoryMax -p MemorySwapMax "$UNIT.service" | tr '\n' ' ')"
echo "## the real agent: sudo tgos attest (HTTP to 10.0.2.2:$PORT, lab only)"
vssh "sudo tgos attest --verifier http://10.0.2.2:$PORT --verifier-key $KEY --allow-insecure-http --json > /tmp/r.json 2>/tmp/r.err; echo \"tgos attest exit code \$?\"; tail -c 300 /tmp/r.err; python3 -c '
import json; d = json.load(open(\"/tmp/r.json\")); r = d[\"result\"]
print(\"verdict:\", r[\"verdicts\"][\"eac_linux_v2_platform_requirements\"][\"state\"], \"| hardware_trust:\", r[\"verdicts\"][\"hardware_trust\"],
      \"| quote ok:\", r[\"quote\"][\"ok\"], \"| boot_seal:\", r[\"boot\"][\"boot_seal\"][\"state\"], \"| authenticated:\", d[\"authenticated\"])
print(\"MB-1:\", [c[\"detail\"][:160] for c in r[\"checks\"] if c[\"id\"] == \"MB-1\"][0])
print(\"expires_at - issued_at:\", r[\"expires_at\"] - r[\"issued_at\"])'"
echo "## what the verifier received and spent"
ls -l "$STATE/results/" | awk '/evidence-/{print "evidence body stored (canonical JSON): " $5 " bytes"}'
python3 - "$STATE" <<'EOF'
import base64, glob, json, sys
for p in glob.glob(sys.argv[1] + "/results/evidence-*.json"):
    d = json.load(open(p))
    raw = base64.b64decode(d.get("ima_log") or "")
    n, pos = 0, 0
    import struct
    while pos + 28 <= len(raw):
        nl = struct.unpack_from("<I", raw, pos + 24)[0]; p2 = pos + 28 + nl
        dl = struct.unpack_from("<I", raw, p2)[0]; pos = p2 + 4 + dl; n += 1
    print(f"IMA list in the evidence: {len(raw)} bytes, {n} entries; agent request as sent (json.dumps): {len(json.dumps(d))} bytes")
EOF
echo "# verifier cgroup memory.peak: $(( $(cat /sys/fs/cgroup/system.slice/$UNIT.service/memory.peak 2>/dev/null || echo 0) / 1048576 )) MiB; memory.events: $(tr '\n' ' ' < /sys/fs/cgroup/system.slice/$UNIT.service/memory.events 2>/dev/null)"
tail -3 "$STATE/audit.jsonl" 2>/dev/null | cut -c1-240
