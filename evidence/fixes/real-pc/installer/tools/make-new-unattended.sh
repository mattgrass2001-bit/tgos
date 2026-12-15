#!/usr/bin/env bash
# make-new-unattended.sh OUT.iso [TREE]: the unattended LAB installer with the kickstart text of TREE (default: the work tree), on the raw ISO of 0.1.7 from bootc-image-builder.
# Like lab/image-iso.sh, but without running bootc-image-builder again. It wipes the VM's disk without asking; for lab VMs only.
set -euo pipefail
OUT="${1:?OUT.iso}"; TREE="${2:-/work/tgos}"; H=/srv/tgos-lab/work/installer; T=$(mktemp -d -p "$H"); trap 'rm -r "$T"' EXIT
mkdir -p "$T/ev" "$H/unattended"
part=$(python3 -I -c 'import sys; s = open(sys.argv[1]).read(); print(s[s.index("write_cfg() {"):s.index("make_qcow2_cfg() {")])' "$TREE/lab/image-iso.sh")
( source "$TREE/lab/lib.sh"; KS="$TREE/image/installer"; UNATTENDED_CFG="$T/cfg.toml"; EVID="$T/ev"; OUT="$H/unattended"; eval "$part"; make_unattended_cfg )
python3 -I -c 'import sys, tomllib; sys.stdout.write("%include /run/install/repo/osbuild-base.ks\n" + tomllib.load(open(sys.argv[1], "rb"))["customizations"]["installer"]["kickstart"]["contents"])' "$T/cfg.toml" >"$T/osbuild.ks"
xorriso -indev "$H/bib-0.1.7.iso" -outdev "$T/bib.iso" -boot_image any replay -map "$T/osbuild.ks" /osbuild.ks >"$T/log" 2>&1 || { tail "$T/log"; exit 1; }
implantisomd5 --force "$T/bib.iso" >/dev/null
mv "$T/bib.iso" "$OUT"; ls -la "$OUT"; sha256sum "$OUT"
