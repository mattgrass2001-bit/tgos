#!/usr/bin/env bash
# Builds both kickstart texts with lab/image-iso.sh's own functions (as tests/test_installer.py does), and the interactive defaults file of iso-interactive-finish.sh.
set -eu
REPO=$1; O=$2; mkdir -p "$O/ev"
src="$REPO/lab/image-iso.sh"
part=$(awk '/^write_cfg\(\) \{/{f=1} /^make_qcow2_cfg\(\) \{/{f=0} f' "$src")
die() { echo "$1" >&2; exit 1; }; ensure_lab_key() { :; }
KS="$REPO/image/installer"; OUT=$O; LAB_KEYS=$O; EVID=$O/ev; echo "ssh-ed25519 AAAAkey lab" >"$O/lab_ed25519.pub"
openssl() { echo '$6$hash'; }; INTERACTIVE_CFG=$O/interactive.toml; UNATTENDED_CFG=$O/unattended.toml
eval "$part"
make_interactive_cfg; make_unattended_cfg
