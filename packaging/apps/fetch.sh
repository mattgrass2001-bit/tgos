#!/usr/bin/env bash
# Brings the packages of rpms.txt from Fedora into DIR, before an image build: the build itself has no network. A file counts only with the checksum of the list, and DIR holds nothing
# else afterwards. Fedora's mirror keeps only the newest update of each package; its build server has the same signed files for longer.
#
# usage: packaging/apps/fetch.sh [DIR]      (default: packaging/apps/rpms, which Git leaves out)
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
dir=${1:-$here/rpms}
key=$(sed -n 's/^base .* key \([0-9a-f]\{8\}\)$/\1/p' "$here/rpms.txt")
[[ $key ]] || { echo "rpms.txt names no key" >&2; exit 1; }
mkdir -p "$dir"

one() {  # one SHA256 PLACE: this file, unless it is here already
  local file=$dir/${2##*/} name=${2##*/} arch version release url
  sha256sum --check --quiet --status <<<"$1  $file" 2>/dev/null && return
  name=${name%.rpm}; arch=${name##*.}; name=${name%.*}; release=${name##*-}; name=${name%-*}; version=${name##*-}; name=${name%-*}
  for url in "https://dl.fedoraproject.org/pub/fedora/linux/$2" "https://kojipkgs.fedoraproject.org/packages/$name/$version/$release/data/signed/$key/$arch/${2##*/}"; do
    curl --fail --silent --show-error --location --retry 3 --retry-connrefused --max-time 300 --output "$file.part" "$url" || continue
    if sha256sum --check --quiet --status <<<"$1  $file.part"; then mv "$file.part" "$file"; return; fi
    echo "$url has another checksum than rpms.txt says" >&2
  done
  rm -f "$file.part"
  echo "Fedora no longer has ${2##*/}. Write the list anew: packaging/apps/choose.sh" >&2
  return 1
}

list=$(grep -E '^[0-9a-f]{64}  ' "$here/rpms.txt")
work=()
while read -r sum place; do one "$sum" "$place" & work+=($!); done <<<"$list"
for w in "${work[@]}"; do wait "$w"; done
find "$dir" -maxdepth 1 -type f | while read -r file; do grep -qF "/${file##*/}" <<<"$list" || rm -f "$file"; done
echo "packaging/apps: $(find "$dir" -name '*.rpm' | wc -l) packages from Fedora"
