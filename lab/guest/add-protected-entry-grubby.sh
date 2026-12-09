#!/usr/bin/env bash
# Classic (non-ostree) Fedora: add a "Protected Gaming Mode" BLS entry that is a copy of the default entry plus
# the protected kernel parameters. stdin: data/protected-kargs.conf. Run as root. Prints the entry title.
# (Atomic/bootc TGOS images use tgos-bootentries instead; this is the lab prototype for package-based systems.)
#
# The entry is cloned from the default BLS file rather than built by `grubby --add-kernel`, because grubby
# rewrites linux/initrd paths assuming a separate /boot partition (wrong when /boot lives inside the root
# btrfs subvolume, as on Fedora Cloud) — lab finding E-012.
set -euo pipefail
KARGS_FILE=/tmp/tgos-protected-kargs.conf
cat >"$KARGS_FILE"
LSM_LIST="$(grep -E '^CONFIG_LSM=' "/boot/config-$(uname -r)" | cut -d'"' -f2)"
[[ ",$LSM_LIST," == *",bpf,"* ]] || LSM_LIST="$LSM_LIST,bpf"
ARGS="$(grep -v -E '^\s*(#|$)' "$KARGS_FILE" | sed "s/@LSM@/$LSM_LIST/" | tr '\n' ' ' | sed 's/ $//')"

ENTRIES=/boot/loader/entries
DEFAULT_IDX="$(grubby --info=DEFAULT | sed -n 's/^index=//p')"
SRC=""
for f in "$ENTRIES"/*.conf; do
  [[ "$f" == *tgos-protected* ]] && continue
  if [[ "$(grubby --info="$(sed -n 's/^linux[[:space:]]*//p' "$f")" 2>/dev/null | sed -n 's/^index=//p' | head -1)" == "$DEFAULT_IDX" ]]; then SRC="$f"; break; fi
done
[[ -n "$SRC" ]] || SRC="$(ls -1 "$ENTRIES"/*.conf | grep -v tgos-protected | sort -V | tail -1)"
VER="$(sed -n 's/^version[[:space:]]*//p' "$SRC")"
TITLE="Fedora Linux ($VER) — Protected Gaming Mode"
DST="$ENTRIES/$(basename "$SRC" .conf | sed 's/$/-tgos-protected/').conf"
awk -v title="$TITLE" -v args="$ARGS" '
  /^title[[:space:]]/   { print "title " title; next }
  /^options[[:space:]]/ { print $0 " " args; next }
  /^id[[:space:]]/      { print $0 "-tgos-protected"; next }
  { print }' "$SRC" >"$DST"
grep -q '^options' "$DST" || echo "options $(cat /proc/cmdline | sed 's/^BOOT_IMAGE=[^ ]* //') $ARGS" >>"$DST"
echo "source entry: $SRC" >&2
cat "$DST" >&2
echo "$TITLE"
