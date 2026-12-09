#!/usr/bin/env bash
# Shared helpers for the well-known-key provenance fetchers (run inside the tgos-lab WSL distro as root).
#
# Rules these helpers enforce:
#   * HTTPS only (curl --proto =https), fail on HTTP errors, no silent redirects to other protocols.
#   * Every download goes into a NEW, EMPTY directory under $KEYSRC/<distro>/ (never reused, never on /mnt/c).
#   * Every downloaded file is logged with its URL, SHA-256 and size so the provenance record can cite it.
#   * Downloaded content is data: helper scripts live in evidence/keys/scripts and are run with `python3 -I`
#     against absolute paths; nothing is executed from a download directory.
set -euo pipefail

KEYSRC="${KEYSRC:-/srv/tgos-lab/keys-src}"
SCRIPTS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$SCRIPTS/../../.." && pwd)"
PY="python3 -I"

log() { echo "[$(date -u +%H:%M:%SZ)] $*"; }
die() { echo "ERROR: $*" >&2; exit 1; }

# fresh_dir DISTRO LABEL -> prints a newly created, empty directory
fresh_dir() {
  local base="$KEYSRC/$1" d
  mkdir -p "$base"
  d="$base/$2-$(date -u +%Y%m%dT%H%M%SZ)-$$"
  mkdir "$d" || die "could not create fresh directory $d"
  [[ -z "$(ls -A "$d")" ]] || die "$d is not empty"
  echo "$d"
}

# dl URL DEST  (HTTPS only; logs sha256 + size)
dl() {
  local url="$1" dest="$2"
  [[ "$url" == https://* ]] || die "refusing non-HTTPS URL: $url"
  curl --proto '=https' --proto-redir '=https' --tlsv1.2 -fsSL --retry 3 --retry-delay 2 -o "$dest" "$url" \
    || die "download failed: $url"
  log "GET $url"
  log "    -> $(basename "$dest") sha256=$(sha256sum "$dest" | cut -d' ' -f1) size=$(stat -c %s "$dest")"
}

# check_hash FILE ALGO EXPECTED
check_hash() {
  local f="$1" algo="$2" want="$3" got
  case "$algo" in
    sha256) got=$(sha256sum "$f" | cut -d' ' -f1) ;;
    sha512) got=$(sha512sum "$f" | cut -d' ' -f1) ;;
    sha1)   got=$(sha1sum "$f" | cut -d' ' -f1) ;;
    *) die "unsupported checksum type $algo" ;;
  esac
  [[ "$got" == "$want" ]] || die "$algo mismatch for $(basename "$f"): got $got expected $want"
  log "    $algo OK for $(basename "$f") ($got)"
}

# describe_shim SHIM.efi : vendor certificates (tools/wellknown_keys.py from-shim) + Microsoft signature checks
describe_shim() {
  local shim="$1" outdir="$2"
  log "shim: $shim sha256=$(sha256sum "$shim" | cut -d' ' -f1)"
  log "sbverify --list:"
  sbverify --list "$shim" 2>&1 | sed 's/^/    /'
  local ms
  for ms in microsoft-uefi-ca-2011 microsoft-uefi-ca-2023; do
    if sbverify --cert "$REPO/data/wellknown-keys/$ms.pem" "$shim" >/dev/null 2>&1; then
      log "    Authenticode chain to $ms: Signature verification OK"
    else
      log "    Authenticode chain to $ms: no (not signed under this CA)"
    fi
  done
  log "embedded vendor certificates (.vendor_cert section):"
  $PY "$REPO/tools/wellknown_keys.py" from-shim "$shim" --out "$outdir" 2>&1 | sed 's/^/    /'
}
