#!/usr/bin/env bash
# layer_probe.ko for a Bazzite base's kernel, with that base's own compiler and headers. LAB ONLY; root.
#   lab/kernel-layer/probe/build.sh BASE OUT      BASE: the folder of tools/unpack-base.py
set -euo pipefail
base=$(realpath "$1"); here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd); mkdir -p "$2"; out=$(realpath "$2"); version=$(basename "$base"/usr/lib/modules/*)
work=$(mktemp -d); trap 'rm -rf -- "$work"' EXIT; cp "$here"/{Kbuild,layer_probe.c} "$work/"
mkdir -p "$base/tmp/layer_probe"
# LD: "ld" is a link to /etc/alternatives, which tar may have written as a plain file (tools/unpack-base.py)
unshare -m bash -euc 'mount --bind "$1" "$2/tmp/layer_probe"; mount --bind /dev "$2/dev"; mount -t proc p "$2/proc"
  exec chroot "$2" /usr/bin/env -i PATH=/usr/bin LC_ALL=C.UTF-8 make -s -C "/usr/src/kernels/$3" M=/tmp/layer_probe LD=ld.bfd modules' _ "$work" "$base" "$version"
cp "$work/layer_probe.ko" "$out/"; sha256sum "$out/layer_probe.ko"
