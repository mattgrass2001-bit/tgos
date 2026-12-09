#!/bin/bash
# Round 4b bootpath, addendum: shim 15.4 sources (the allowlisted Ubuntu shimx64.efi.signed.previous build,
# SBAT shim.ubuntu,1,Ubuntu,shim,15.4-0ubuntu9). Text only, never executed; appended to fetch_sources.log.
set -u
OUT=/srv/tgos-lab/r4b-bootpath/src
LOG=/srv/tgos-lab/repo/evidence/fixes/round4b/bootpath/fetch_sources.log
echo "fetched $(date -u +%FT%TZ) (addendum: shim 15.4)" >> "$LOG"
for f in mok.c include/mok.h; do
  name="shim-15.4_$(echo $f | tr / _)"; url="https://raw.githubusercontent.com/rhboot/shim/15.4/$f"
  code=$(curl -sS -L --max-time 90 -o "$OUT/$name" -w '%{http_code}' "$url")
  printf '%s %s %s %s %s\n' "$code" "$(stat -c %s "$OUT/$name")" "$(sha256sum "$OUT/$name" | cut -c1-64)" "$name" "$url" >> "$LOG"
done
tail -2 "$LOG"
