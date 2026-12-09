#!/usr/bin/env bash
# Cross-check the Python TPM2_MakeCredential against a real (virtual) TPM:
#  1. verifier-side Python makes a credential for the AK captured in tests/vectors/<vm>
#  2. the guest TPM activates it; the recovered secret must equal the original
#  3. a credential bound to a different object Name must be refused by the TPM
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
VM="${1:-fc45-generic}"; V="$REPO/tests/vectors/$VM"; W="$(mktemp -d)"; trap 'rm -rf "$W"' EXIT
load_vm "$VM"; vm_running || die "start $VM first"

PYTHONPATH="$REPO/src" python3 - "$V" "$W" <<'EOF'
import os, sys
from pathlib import Path
from tgos.tpm import structures as s, credential as c
v, w = Path(sys.argv[1]), Path(sys.argv[2])
ek = s.parse_public((v / "ek.pub").read_bytes())
ak = s.parse_public((v / "ak.pub").read_bytes())
assert ak.name == (v / "ak.name").read_bytes(), "computed AK Name differs from tpm2_createak's"
secret = os.urandom(32)
(w / "good.blob").write_bytes(c.tpm2_tools_credential_file(*c.make_credential(ek, secret, ak.name)))
(w / "secret.hex").write_text(secret.hex())
wrong_name = ak.name[:2] + bytes(b ^ 0xFF for b in ak.name[2:])
(w / "wrong.blob").write_bytes(c.tpm2_tools_credential_file(*c.make_credential(ek, os.urandom(32), wrong_name)))
print("AK name check ok; credentials written")
EOF

vm_ssh() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }
vm_ssh "sudo mkdir -p /tmp/tgos-cred"
vm_ssh "sudo tee /tmp/tgos-cred/ak.pub >/dev/null" <"$V/ak.pub"
vm_ssh "sudo tee /tmp/tgos-cred/ak.priv >/dev/null" <"$V/ak.priv"
vm_ssh "sudo tee /tmp/tgos-cred/activate.sh >/dev/null" <"$REPO/lab/guest/activate-credential.sh"

got="$(vm_ssh "sudo bash /tmp/tgos-cred/activate.sh" <"$W/good.blob")"
want="$(cat "$W/secret.hex")"
if [[ "$got" == "$want" ]]; then echo "PASS: TPM recovered the verifier's secret ($want)"; else echo "FAIL: got '$got' want '$want'"; exit 1; fi

if vm_ssh "sudo bash /tmp/tgos-cred/activate.sh" <"$W/wrong.blob" >/dev/null 2>"$W/err"; then
  echo "FAIL: TPM activated a credential bound to the wrong object Name"; exit 1
else
  echo "PASS: TPM refused a credential bound to a different Name ($(grep -o 'TPM_RC_[A-Z_]*\|0x[0-9a-fA-F]*' "$W/err" | head -1))"
fi
