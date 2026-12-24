#!/usr/bin/env bash
# Brings the packages of rpms.txt from Fedora into DIR, before an image build: the build itself has no network. A file counts only with the checksum of the list, and DIR holds nothing
# else afterwards. Fedora's mirror drops a package on the day of its next update. Its build server keeps what each build made, without a signature, and the signature beside it: put
# together they are the same file again, byte for byte. So an older version of TGOS can still be built.
#
# usage: packaging/apps/fetch.sh [DIR]      (default: packaging/apps/rpms, which Git leaves out)
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
dir=${1:-$here/rpms}
key=$(sed -n 's/^base .* key \([0-9a-f]\{8\}\)$/\1/p' "$here/rpms.txt")
[[ $key ]] || { echo "rpms.txt names no key" >&2; exit 1; }
mkdir -p "$dir"

load() {  # load URL FILE: 0, or 1 and the reason in $why
  local code
  code=$(curl --fail --silent --location --retry 3 --retry-connrefused --max-time 300 --output "$2" --write-out '%{http_code}' "$1") && return
  [[ $code == 404 ]] || why="$1 can't be reached (HTTP $code)"
  return 1
}

one() {  # one SHA256 PLACE BUILD: this file, unless it is here already
  local file=$dir/${2##*/} arch=${2%.rpm} why="Fedora no longer has ${2##*/}. Write the list anew: packaging/apps/choose.sh" build=https://kojipkgs.fedoraproject.org/packages/$3
  right() { sha256sum --check --quiet --status <<<"$1  $2" 2>/dev/null; }
  right "$1" "$file" && return
  arch=${arch##*.}
  if load "https://dl.fedoraproject.org/pub/fedora/linux/$2" "$file.part"; then
    right "$1" "$file.part" && { mv "$file.part" "$file"; return; }
    why="https://dl.fedoraproject.org/pub/fedora/linux/$2 has another checksum than rpms.txt says"
  fi
  if load "$build/$arch/${2##*/}" "$file.bare" && load "$build/data/sigcache/$key/$arch/${2##*/}.sig" "$file.sig"; then
    python3 -I - "$file" <<'EOF' || true
import struct, sys
name = sys.argv[1]
bare, signature = (open(name + end, "rb").read() for end in (".bare", ".sig"))
entries, size = struct.unpack(">II", bare[104:112])             # 96 bytes in front, then the signature: its own length, to the next 8
open(name + ".part", "wb").write(bare[:96] + signature + bare[96 + (16 + 16 * entries + size + 7) // 8 * 8:])
EOF
    right "$1" "$file.part" && { mv "$file.part" "$file"; rm -f "$file.bare" "$file.sig"; return; }
    why="$build has another ${2##*/} than rpms.txt says"
  fi
  rm -f "$file.part" "$file.bare" "$file.sig"
  echo "$why" >&2
  return 1
}

list=$(grep -E '^[0-9a-f]{64}  ' "$here/rpms.txt")
work=()
while read -r sum place build; do one "$sum" "$place" "$build" & work+=($!); done <<<"$list"
for w in "${work[@]}"; do wait "$w"; done
find "$dir" -maxdepth 1 -type f | while read -r file; do grep -qF "/${file##*/}" <<<"$list" || rm -f "$file"; done
echo "packaging/apps: $(find "$dir" -name '*.rpm' | wc -l) packages from Fedora"
