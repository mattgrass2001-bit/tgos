#!/usr/bin/env bash
# inspect-package.sh FETCH_LOG
# Inspect every shim binary (shim*.efi*, BOOT*.EFI) unpacked by fetch-deb.sh / fetch-rpm.sh (RESULT_DIR in FETCH_LOG).
# Identical files are inspected once. Vendor-certificate DER copies go to <RESULT_DIR>/vendor-certs/<n>/.
source "$(dirname "$0")/fetch-lib.sh"
[[ $# -eq 1 ]] || die "usage: $0 FETCH_LOG"
d=$(grep -o 'RESULT_DIR=.*' "$1" | tail -n 1 | cut -d= -f2)
[[ -d "$d/root" ]] || die "no unpacked root for $1"
[[ ! -e "$d/vendor-certs" ]] || die "$d/vendor-certs already exists"
declare -A seen
n=0
while read -r f; do
  h=$(sha256sum "$f" | cut -d' ' -f1)
  rel=${f#$d/root}
  if [[ -n "${seen[$h]:-}" ]]; then log "$rel is identical to ${seen[$h]} (sha256 $h)"; continue; fi
  seen[$h]=$rel
  if ! $PY "$REPO/tools/wellknown_keys.py" from-shim "$f" >/dev/null 2>&1; then log "$rel: no .vendor_cert section (not a shim), skipped"; continue; fi
  n=$((n + 1))
  log "===== $rel"
  describe_shim "$f" "$d/vendor-certs/$n"
done < <(find "$d/root" -type f \( -iname 'shim*.efi*' -o -iname 'boot*.efi' -o -iname 'shim*.nx.efi*' \) | sort)
log "inspected $n distinct shim binaries"
