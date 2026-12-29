#!/usr/bin/env bash
# Copy the tgos Python package (+ well-known key data) into a lab guest and install its runtime deps.
# The guest then runs: sudo tgos status | sudo tgos attest --verifier http://10.0.2.2:8080 --verifier-key <lab key>
# (the lab key is "public_key" of http://127.0.0.1:8080/v1/verifier on the lab host; without it the result is
# UNAUTHENTICATED, exit 5).
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
VM="${1:?usage: deploy-tgos.sh VM}"
load_vm "$VM"
vm_ssh() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }
vm_ssh "rpm -q python3-cryptography python3-pyyaml tpm2-tools >/dev/null 2>&1 || sudo dnf -y -q install python3-cryptography python3-pyyaml tpm2-tools >/dev/null"
tar -C "$REPO" -cf - --exclude='__pycache__' src/tgos data/wellknown-keys data/reference data/protected-kargs.conf | vm_ssh "sudo rm -rf /usr/local/lib/tgos && sudo mkdir -p /usr/local/lib/tgos && sudo tar -C /usr/local/lib/tgos -xf -"
vm_ssh "sudo tee /usr/local/bin/tgos >/dev/null <<'EOF'
#!/bin/sh
export PYTHONPATH=/usr/local/lib/tgos/src
exec python3 -m tgos \"\$@\"
EOF
sudo chmod 755 /usr/local/bin/tgos"
# Point the default well-known key location at the deployed data directory.
vm_ssh "sudo ln -sfn /usr/local/lib/tgos/data /usr/local/lib/tgos/src/data 2>/dev/null; true"
# LAB ONLY: guests reach the lab verifier over QEMU user networking at plain http://10.0.2.2 (non-loopback), which tgos
# refuses unless explicitly allowed. Allow it in the guest's attestation.conf, keeping every other setting there.
vm_ssh "sudo install -d -m 0755 /etc/tgos && sudo touch /etc/tgos/attestation.conf && \
  sudo sed -i -e '/^[[:space:]]*ALLOW_INSECURE_HTTP=/d' -e '/^# LAB ONLY (lab\/deploy-tgos.sh)/d' /etc/tgos/attestation.conf && \
  printf '# LAB ONLY (lab/deploy-tgos.sh): the lab verifier is plain http://10.0.2.2 over QEMU user networking\nALLOW_INSECURE_HTTP=yes\n' | \
  sudo tee -a /etc/tgos/attestation.conf >/dev/null"
log "deployed tgos to $VM (ALLOW_INSECURE_HTTP=yes set in its /etc/tgos/attestation.conf: lab only)"
