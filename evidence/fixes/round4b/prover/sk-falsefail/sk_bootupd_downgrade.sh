#!/bin/bash
# Skeptic (falsefail FF3-1): does bootupd 0.3.2 - the exact binary in TGOS 0.1.1 - put an OLDER deployment's GRUB back
# on the ESP after a rollback? Runs `bootupctl status` / `bootupctl update` (what bootloader-update.service runs on
# every boot) inside a throwaway, unprivileged, network-less container of localhost/tgos:dev2. The container's own
# /boot/bootupd-state.json is written to describe what the ESP holds: the case "ESP newer" is the state after a
# rollback (a newer deployment's bootloader-update.service already put its GRUB there). No ESP, block device, VM or
# image is touched: the container has none, and it is removed afterwards (--rm).
# Run as root inside tgos-lab:  bash evidence/fixes/round3/skeptic/falsefail/sk_bootupd_downgrade.sh
set -u
echo "== $(date -u)  image localhost/tgos:dev2 ($(podman image inspect --format '{{.Id}}' localhost/tgos:dev2 | cut -c1-12))"
podman run --rm --pull=never --network=none localhost/tgos:dev2 bash -c '
set -u
rpm -q bootupd
# bootupctl re-executes itself through systemd-run unless it already runs in a systemd unit (INVOCATION_ID set).
export INVOCATION_ID=skeptic-container
echo "this deployment payload (/usr/lib/bootupd/updates/EFI.json): $(cat /usr/lib/bootupd/updates/EFI.json)"
mkdir -p /boot
for case in esp-newer esp-older esp-same; do
  case $case in
    esp-newer) ts="2027-01-15T00:00:00Z"; ver="grub2-1:2.12-84.fc45,shim-16.1-7" ;;
    esp-older) ts="2026-10-01T00:00:00Z"; ver="grub2-1:2.12-81.fc45,shim-16.1-7" ;;
    esp-same)  ts="2026-11-25T02:10:04.527285991Z"; ver="grub2-1:2.12-83.fc45,shim-16.1-7" ;;
  esac
  printf "{\"installed\":{\"EFI\":{\"meta\":{\"timestamp\":\"%s\",\"version\":\"%s\"},\"filetree\":null,\"adopted-from\":null}},\"pending\":null,\"static-configs\":null}\n" "$ts" "$ver" > /boot/bootupd-state.json
  echo
  echo "=== $case: ESP (bootupd-state.json) records $ver @ $ts"
  echo "--- bootupctl status"; bootupctl status 2>&1 | head -8
  echo "--- bootupctl status --json"; bootupctl status --json 2>&1 | tr -d "\n" | head -c 700; echo
  if [ $case != esp-older ]; then
    echo "--- bootupctl update (bootloader-update.service ExecStart); rc and output:"
    bootupctl update 2>&1 | head -6; echo "rc=${PIPESTATUS[0]}"
    echo "--- state afterwards: $(cat /boot/bootupd-state.json | head -c 300)"
  fi
done'
