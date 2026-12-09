#!/usr/bin/env bash
# Guest side of the credential-activation cross-check (run as root).
# stdin: a tpm2-tools credential file produced by the verifier for the AK in /tmp/tgos-cred/ak.*.
# stdout: the recovered secret, hex. Recreates the EK from its template; AK blobs come from a previous run.
set -euo pipefail
export TPM2TOOLS_TCTI="device:/dev/tpmrm0"
W=/tmp/tgos-cred; mkdir -p "$W"; cd "$W"
cat >cred.blob
tpm2_createek -c ek.ctx -G rsa -u ek.pub >/dev/null
tpm2_load -C ek.ctx -u ak.pub -r ak.priv -c ak.ctx >/dev/null 2>&1 || {
  # Loading under the EK needs an EK policy session (PolicySecret(TPM_RH_ENDORSEMENT)).
  tpm2_startauthsession --policy-session -S s.ctx >/dev/null
  tpm2_policysecret -S s.ctx -c e >/dev/null
  tpm2_load -C ek.ctx -u ak.pub -r ak.priv -c ak.ctx -P session:s.ctx >/dev/null
  tpm2_flushcontext s.ctx >/dev/null
}
tpm2_startauthsession --policy-session -S s.ctx >/dev/null
tpm2_policysecret -S s.ctx -c e >/dev/null
tpm2_activatecredential -c ak.ctx -C ek.ctx -i cred.blob -o secret.bin -P session:s.ctx >/dev/null
tpm2_flushcontext s.ctx >/dev/null
od -An -v -tx1 secret.bin | tr -d ' \n'; echo
