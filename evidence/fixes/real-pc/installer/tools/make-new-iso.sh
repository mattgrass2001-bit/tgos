#!/usr/bin/env bash
# make-new-iso.sh OUT.iso [TREE]: the interactive ISO of 0.1.7 with the kickstart text and the product.img of TREE (default: the work tree). Same steps as lab/image-iso.sh, except that
# bootc-image-builder does not run again: its ISO of 0.1.7 gets the new kickstart text, then TREE's own lab/iso-interactive-finish.sh makes the rest.
set -euo pipefail
OUT="${1:?OUT.iso}"; TREE="${2:-/work/tgos}"; H=/srv/tgos-lab/work/installer; T=$(mktemp -d -p "$H"); trap 'rm -r "$T"' EXIT
text() {  # the kickstart text that TREE's image-iso.sh gives to bootc-image-builder
  local src="$1/lab/image-iso.sh" part
  part=$(python3 -I -c 'import sys; s = open(sys.argv[1]).read(); print(s[s.index("write_cfg() {"):s.index("lab_password_hash() {")] + s[s.index("make_interactive_cfg() {"):s.index("make_unattended_cfg() {")])' "$src")
  mkdir -p "$T/ev"; KS="$1/image/installer" INTERACTIVE_CFG="$T/cfg.toml" EVID="$T/ev" bash -euc "die() { echo \"\$1\" >&2; exit 1; }
$part
make_interactive_cfg"
  python3 -I -c 'import sys, tomllib; sys.stdout.write("%include /run/install/repo/osbuild-base.ks\n" + tomllib.load(open(sys.argv[1], "rb"))["customizations"]["installer"]["kickstart"]["contents"])' "$T/cfg.toml"
}
xorriso -osirrox on -indev "$H/bib-0.1.7.iso" -extract /osbuild.ks "$T/old.ks" 2>/dev/null
text /srv/tgos-lab/src/v0.1.7 >"$T/check.ks"
cmp "$T/old.ks" "$T/check.ks" && echo "checked: made the same way from the source of 0.1.7, the text is the one of the 0.1.7 medium, byte for byte"
text "$TREE" >"$T/osbuild.ks"
xorriso -indev "$H/bib-0.1.7.iso" -outdev "$T/bib.iso" -boot_image any replay -map "$T/osbuild.ks" /osbuild.ks >"$T/log" 2>&1 || { tail "$T/log"; exit 1; }
implantisomd5 --force "$T/bib.iso" >/dev/null
bash "$TREE/lab/iso-interactive-finish.sh" "$T/bib.iso" "$OUT"
ls -la "$OUT"; sha256sum "$OUT"
