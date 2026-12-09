#!/usr/bin/env bash
# Round 4b protocol engineer, P-SESS: a REAL agent with a real (virtual) TPM behind a real NAT against the round-4b verifier.
# Throwaway VM fix4b-protocol (Fedora-Cloud-Base-Generic-45-1.4 overlay, 2048 MiB, 2 vCPUs, OVMF Secure Boot, swtpm vTPM:
# every result is VIRTUAL) behind QEMU's user-mode NAT: the verifier sees every guest connection as 127.0.0.1. The verifier is
# my own (private tree, port 8094, state /srv/tgos-lab/verifier-r4b-protocol-nat), never tgos-verifier.service.
#   1  three attestations, one after the other
#   2  the same while a second client behind the same address (the lab host itself) keeps all 8 connection slots of that address
#      busy with requests that take about 1 s each: the agent's requests wait for a slot of the address and are served
#   3  the address's 64 sessions are all taken (abandoned ones): the agent reports 429 and the reason; after they expire it works
# The VM and the verifier state are deleted at the end.
# usage (tgos-lab, root): bash nat_attest_live.sh > nat_attest_live.txt 2>&1
set -uo pipefail
TREE=/srv/tgos-lab/r4b-protocol/tree
L=$TREE/lab
VM=fix4b-protocol
PORT=8094
STATE=/srv/tgos-lab/verifier-r4b-protocol-nat
CA=/srv/tgos-lab/swtpm-ca/state
VPID=""
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
case "$VM" in fix4b-*) ;; *) echo "REFUSING: $VM is not a fix4b-* VM"; exit 9;; esac
gssh() { "$L/vm-ssh.sh" "$VM" "$@"; }
cleanup() {
  step "cleanup"
  [[ -d /srv/tgos-lab/vms/$VM ]] && { "$L/vm-stop.sh" "$VM" --timeout 60 2>&1 | tail -1; rm -rf "/srv/tgos-lab/vms/$VM" && echo "removed VM $VM"; }
  [[ -n "$VPID" ]] && kill "$VPID" 2>/dev/null && echo "verifier stopped"
  rm -rf "$STATE" "$STATE.log"
}
trap cleanup EXIT
ss -ltn | grep -q "127.0.0.1:$PORT " && { echo "port $PORT busy - abort"; trap - EXIT; exit 4; }
[[ -e /srv/tgos-lab/vms/$VM ]] && { echo "$VM already exists - abort"; trap - EXIT; exit 3; }

step "my verifier: $TREE (service.py sha256 $(sha256sum "$TREE/src/tgos/verifier/service.py" | cut -c1-16))"
rm -rf "$STATE"
PYTHONPATH=$TREE/src setsid python3 -B -m tgos verifier --host 127.0.0.1 --port $PORT --state "$STATE" \
  --trust-virtual "$CA/swtpm-localca-rootca-cert.pem" --trust-virtual-intermediate "$CA/issuercert.pem" >"$STATE.log" 2>&1 &
VPID=$!
for _ in $(seq 50); do curl -fs "http://127.0.0.1:$PORT/healthz" >/dev/null 2>&1 && break; sleep 0.2; done
KEY=$(curl -fs "http://127.0.0.1:$PORT/v1/verifier" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["public_key"]); print({k: d[k] for k in d if k.startswith("max_") and k != "max_body"}, file=sys.stderr)')

step "VM $VM"
"$L/vm-create.sh" $VM --base Fedora-Cloud-Base-Generic-45-1.4.x86_64.qcow2 --cloud-init --mem 2048 --cpus 2 --size 12G 2>&1 | tail -1
/srv/tgos-lab/repo/lab/vm-start.sh $VM --wait-ssh 300 2>&1 | tail -2
"$L/deploy-tgos.sh" $VM 2>&1 | tail -1
attest() {   # attest LABEL: the real agent in the guest
  gssh "s=\$(date +%s.%N); sudo tgos attest --verifier http://10.0.2.2:$PORT --verifier-key '$KEY' --json >/tmp/a.json 2>/tmp/a.err; rc=\$?; e=\$(date +%s.%N); python3 - \$rc \$s \$e <<'EOF'
import json, sys
rc, s, e = int(sys.argv[1]), float(sys.argv[2]), float(sys.argv[3])
try:
    d = json.load(open('/tmp/a.json')); r = d['result']
    out = (f\"authenticated={d['authenticated']} quote ok={r['quote']['ok']} hardware_trust={r['verdicts']['hardware_trust']} \"
           f\"verdict={r['verdicts']['eac_linux_v2_platform_requirements']['state']}\")
except ValueError:
    out = open('/tmp/a.err').read().strip()[:300]
print(f'   $1: tgos attest exit {rc} after {e - s:.1f} s: {out}')
EOF"
}
step "1. three attestations (exit 1 = not_met: stock Fedora, no protected boot; what counts is the authenticated result)"
for i in 1 2 3; do attest "run $i"; done
echo "   addresses the verifier saw: $(grep -oE '^\[verifier\] [0-9.]+ "POST' "$STATE.log" | sort | uniq -c | tr '\n' ' ')"

step "2. the same address keeps all 8 of its connection slots busy (12 clients on the host, each request takes ~1 s)"
python3 -B - "$PORT" <<'EOF' &
import socket, sys, threading, time
port, stop = int(sys.argv[1]), time.monotonic() + 25


def client():
    while time.monotonic() < stop:
        try:
            s = socket.create_connection(("127.0.0.1", port), timeout=30)
            s.sendall(b"GET /healthz HTTP/1.1\r\nHost: x\r\n")      # the rest of the headers a second later
            time.sleep(1)
            s.sendall(b"\r\n")
            while s.recv(4096):
                pass
            s.close()
        except OSError:
            pass


for t in [threading.Thread(target=client) for _ in range(12)]:
    t.start()
EOF
BUSY=$!
sleep 2
for i in 1 2; do attest "with a busy address, run $i"; done
wait $BUSY

step "3. the address already has 64 open sessions (left by clients that never sent evidence)"
python3 -B - "$PORT" "$TREE/tests/vectors/tgos-dev-protected" <<'EOF'
import base64, json, sys, urllib.error, urllib.request
from pathlib import Path
port, vec = sys.argv[1], Path(sys.argv[2])
b = lambda p: base64.b64encode(p).decode()
der = (vec / "ek-rsa-cert.der").read_bytes(); n = der[1] & 0x7F; der = der[:2 + n + int.from_bytes(der[2:2 + n], "big")]
req = json.dumps({"ek_public": b((vec / "ek.pub").read_bytes()), "ak_public": b((vec / "ak.pub").read_bytes()), "ek_certificate": b(der)}).encode()
opened = 0
while True:
    try:
        urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/v1/sessions", data=req), timeout=10).read()
        opened += 1
    except urllib.error.HTTPError as exc:
        print(f"   opened {opened} more sessions, then HTTP {exc.code}: {json.loads(exc.read())['error']}")
        break
EOF
attest "address full"
echo "   waiting 121 s for the abandoned sessions to expire"; sleep 121
attest "after they expired"
step "done"
