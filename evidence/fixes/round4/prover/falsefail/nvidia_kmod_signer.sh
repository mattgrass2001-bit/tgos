#!/bin/bash
# Control (read-only): the NVIDIA kmods in localhost/tgos-nvidia:dev are signed by the key SB-3 already accepts
# (data/wellknown-keys/universal-blue-ksign-20240711.pem), so NVIDIA users need no extra MOK. Nothing is modified.
# Run as root inside tgos-lab:  cd <repo> && bash evidence/fixes/round3/review/falsefail/nvidia_kmod_signer.sh
set -u
echo "== $(date -u)"
echo "well-known key: $(openssl x509 -in data/wellknown-keys/universal-blue-ksign-20240711.pem -noout -subject -fingerprint -sha256 | tr '\n' ' ')"
podman run --rm --pull=never --network=none localhost/tgos-nvidia:dev bash -c '
  for c in /etc/pki/akmods/certs/*.der; do echo "image MOK cert $c: $(openssl x509 -inform der -in $c -noout -subject -fingerprint -sha256 | tr "\n" " ")"; done
  k=$(ls /usr/lib/modules | head -1); f=$(find /usr/lib/modules/$k -name "nvidia.ko*" | head -1)
  echo "kernel $k; $f signer: $(modinfo -F signer $f); sig_key: $(modinfo -F sig_key $f)"
  echo "/usr/lib/bootc/kargs.d: $(ls /usr/lib/bootc/kargs.d/)"; grep -c initcall_blacklist /usr/lib/bootc/kargs.d/* /usr/libexec/bazzite-hardware-setup'
