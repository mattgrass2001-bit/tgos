#!/bin/bash
# Read-only facts from the TGOS 0.1.1 images (podman run --rm --pull=never --network=none; nothing is modified).
# Run as root inside tgos-lab:  bash evidence/fixes/round3/review/falsefail/image_facts.sh
set -u
echo "== $(date -u)"
echo "== localhost/tgos:dev2: bootloader payload, automatic ESP update, downgrade handling, mokutil options"
podman run --rm --pull=never --network=none localhost/tgos:dev2 bash -c '
  rpm -q bootupd grub2-efi-x64 shim-x64 mokutil
  echo "bootloader-update.service: $(systemctl is-enabled bootloader-update.service)"
  systemctl cat bootloader-update.service 2>/dev/null | grep -E "^ExecStart"
  echo "bootupd payload metadata: $(cat /usr/lib/bootupd/updates/EFI.json)"
  echo "bootupctl strings about downgrades:"; strings /usr/bin/bootupctl | grep -o -E "Ignoring downgrade|would-downgrade" | sort -u
  echo "mokutil options mentioning policy/ignore-db:"; mokutil --help 2>&1 | grep -i -E "policy|ignore-db"
  echo "kargs.d:"; ls /usr/lib/bootc/kargs.d/'
echo "== localhost/tgos-nvidia:dev: negativo17 nvidia-boot-update (kernel arguments it removes; skipped on ostree)"
podman run --rm --pull=never --network=none localhost/tgos-nvidia:dev bash -c '
  f=/usr/bin/nvidia-boot-update; rpm -qf $f; grep -n -E "^CMDLINE_ARGS_ALWAYS_REMOVE|ostree-booted" $f'
