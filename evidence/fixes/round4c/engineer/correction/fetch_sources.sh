#!/bin/bash
# Round 4c, correction pass: the upstream sources behind the log-console rule (COVER residual 1), with a provenance log (HTTP code, size,
# SHA-256, URL). Text files only, never executed. Output: /srv/tgos-lab/r4c-fix/src (lab-local).   usage (tgos-lab): bash fetch_sources.sh
set -u
OUT=/srv/tgos-lab/r4c-fix/src; mkdir -p "$OUT"
LOG=$(dirname "$(readlink -f "$0")")/fetch_sources.log
echo "fetched $(date -u +%FT%TZ)" > "$LOG"
K='https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/plain'
for f in "$@"; do
  name="linux-v7.3.5_$(echo "$f" | tr / _)"
  code=$(curl -sS -L --max-time 90 -o "$OUT/$name" -w '%{http_code}' "$K/$f?h=v7.3.5")
  printf '%s %s %s %s\n' "$code" "$(stat -c %s "$OUT/$name")" "$(sha256sum "$OUT/$name" | cut -c1-64)" "$K/$f?h=v7.3.5" >> "$LOG"
done
cat "$LOG"
