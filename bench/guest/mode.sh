#!/usr/bin/env bash
# Boot-mode helper for the bench (run as root for `next`).
#   mode.sh current            -> protected | general   (from the tgos.mode= marker on /proc/cmdline)
#   mode.sh next MODE          -> arrange a ONE-SHOT boot into MODE (protected|general, or a lab diagnostic
#                                 variant such as diag-protected-lazy) at the next reboot
#   mode.sh describe           -> how modes are selected on this machine
# Selection backends, in order:
#   1. lab prototype on classic Fedora: a BLS entry "*-tgos-protected.conf" (lab/guest/add-protected-entry-grubby.sh);
#      the entry it was cloned from is the general entry. One-shot selection via grub2-reboot.
#   2. TGOS (bootc) images: `tgos mode protected|general` (D-003: protected = default deployment entry,
#      general = generated entry in /boot/grub2/custom.cfg, one-shot via grub2-reboot/next_entry).
set -euo pipefail
ENTRIES=/boot/loader/entries
CMDLINE="${TGOS_BENCH_CMDLINE:-/proc/cmdline}"   # override for unit tests only

current() {
  local m
  # `|| true`: no marker (the lab prototype's general entry) makes grep fail, which under `set -e -o pipefail`
  # used to abort the script silently instead of printing "general" (lab finding M7).
  m="$(grep -o 'tgos\.mode=[^ ]*' "$CMDLINE" | tail -1 | cut -d= -f2 || true)"
  echo "${m:-general}"
}

lab_entry() { ls -1 "$ENTRIES"/*-tgos-protected.conf 2>/dev/null | head -1; }
title_of() { sed -n 's/^title[[:space:]]\+//p' "$1" | head -1; }

describe() {
  local p; p="$(lab_entry || true)"
  if [[ -n "$p" ]]; then
    echo "backend=lab-bls protected_entry=$(basename "$p") general_entry=$(basename "${p%-tgos-protected.conf}.conf")"
  elif [[ -e /run/ostree-booted ]] && command -v tgos >/dev/null && tgos mode status >/dev/null 2>&1; then
    echo "backend=tgos-mode"
  else
    echo "backend=none"
  fi
}

next_mode() {
  local want="$1" p src d
  [[ "$want" =~ ^[a-z0-9-]+$ ]] || { echo "bad mode name $want" >&2; exit 2; }
  p="$(lab_entry || true)"
  if [[ -n "$p" ]]; then
    if [[ "$want" != protected && "$want" != general ]]; then
      # lab diagnostic variant: entry *-tgos-<mode>.conf (see bench/guest/add-diag-entry.sh)
      d="$(ls -1 "$ENTRIES"/*-tgos-"$want".conf 2>/dev/null | head -1)"
      [[ -n "$d" ]] || { echo "no lab entry for mode $want" >&2; exit 3; }
      grub2-reboot "$(title_of "$d")"
    elif [[ "$want" == protected ]]; then
      grub2-reboot "$(title_of "$p")"
    else
      src="${p%-tgos-protected.conf}.conf"
      [[ -f "$src" ]] || { echo "general (source) entry $src missing" >&2; exit 3; }
      grub2-reboot "$(title_of "$src")"
    fi
    grub2-editenv list | grep '^next_entry=' >&2
    return 0
  fi
  if [[ -e /run/ostree-booted ]] && command -v tgos >/dev/null; then
    [[ "$want" == protected || "$want" == general ]] || { echo "tgos mode supports protected|general only" >&2; exit 2; }
    tgos mode "$want"
    return 0
  fi
  echo "no boot-mode backend on this machine (see: mode.sh describe)" >&2
  exit 4
}

case "${1:-}" in
  current) current ;;
  describe) describe ;;
  next) next_mode "${2:?mode}" ;;
  *) echo "usage: mode.sh current|describe|next protected|general" >&2; exit 2 ;;
esac
