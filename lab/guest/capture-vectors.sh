#!/usr/bin/env bash
# Capture genuine TPM attestation material from a lab guest (run as root) for verifier development/tests.
# Output: /tmp/tgos-vectors/ (tar it back to the host). Uses tpm2-tools only; nothing here is synthesized.
set -euo pipefail
command -v tpm2_quote >/dev/null || dnf -y -q install tpm2-tools >/dev/null
OUT=/tmp/tgos-vectors; rm -rf "$OUT"; mkdir -p "$OUT"; cd "$OUT"
export TPM2TOOLS_TCTI="device:/dev/tpmrm0"
hex() { od -An -v -tx1 "$1" | tr -d ' \n'; }   # xxd is not installed on minimal images

# Endorsement key (default RSA-2048 template, L-1) and its certificates from TPM NV (TCG EK credential profile indices).
tpm2_createek -c ek.ctx -G rsa -u ek.pub >/dev/null
tpm2_readpublic -c ek.ctx -o ek.pem -f pem >/dev/null
tpm2_nvread 0x01c00002 -o ek-rsa-cert.der 2>/dev/null || echo "no RSA EK cert" >ek-rsa-cert.missing
tpm2_nvread 0x01c0000a -o ek-ecc-cert.der 2>/dev/null || echo "no ECC EK cert" >ek-ecc-cert.missing
tpm2_getcap handles-nv-index >nv-indices.yaml

# Attestation key: restricted RSA signing key under the EK, RSASSA/SHA-256.
tpm2_createak -C ek.ctx -c ak.ctx -G rsa -g sha256 -s rsassa -u ak.pub -n ak.name -r ak.priv >ak.yaml
tpm2_readpublic -c ak.ctx -o ak.pem -f pem >/dev/null

# Quote over all 16 PCRs in SHA-256 with a fresh 32-byte nonce.
head -c 32 /dev/urandom >nonce.bin
NONCE="$(hex nonce.bin)"; [[ ${#NONCE} -eq 64 ]] || { echo "nonce generation failed" >&2; exit 1; }
tpm2_quote -c ak.ctx -l sha256:0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15 -q "$NONCE" \
  -m quote.msg -s quote.sig -o quote.pcrs -g sha256 >quote.yaml
tpm2_checkquote -u ak.pub -m quote.msg -s quote.sig -f quote.pcrs -g sha256 -q "$NONCE" >checkquote.yaml \
  && echo ok >checkquote.result || echo FAIL >checkquote.result
tpm2_pcrread sha256:all+sha1:all >pcrs.yaml

# Measured-boot and runtime logs, plus the MOK variables shim measured into PCR 14.
cp /sys/kernel/security/tpm0/binary_bios_measurements eventlog.bin
tpm2_eventlog eventlog.bin >eventlog.yaml 2>&1 || true
cp /sys/kernel/security/ima/binary_runtime_measurements ima.bin 2>/dev/null || true
mkdir -p mok
for v in /sys/firmware/efi/mok-variables/*; do [[ -f "$v" ]] && cp "$v" "mok/$(basename "$v")"; done
for v in /sys/firmware/efi/efivars/{SecureBoot,SetupMode,PK,KEK,db,dbx,MokListRT,MokListXRT,SbatLevelRT}-*; do
  [[ -f "$v" ]] && cp "$v" "mok/efivar-$(basename "$v")" || true
done

# Context about the boot (for humans; the verifier must not trust these without measurements).
{ uname -r; cat /proc/cmdline; cat /sys/kernel/security/lockdown; cat /sys/kernel/security/lsm; echo; } >runtime.txt
rm -f ek.ctx ak.ctx  # transient handles are meaningless off-box
ls -la
