#!/usr/bin/env bash
# Writes rpms.txt: the everyday programs and all that the base lacks for them, at the versions that Fedora has today. Needed with every new base, and when Fedora has repaired one of
# them. As root, in a container of the base, with the network (docs/build-and-test.md):
#   podman run --rm -v "$PWD/packaging/apps:/apps:z" "$DESKTOP_BASE" bash /apps/choose.sh
set -euo pipefail
PROGRAMS=(koko haruna elisa-player okular kalk)              # Photos, Videos, Music, PDF Viewer, Calculator (D-530)

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
fedora=$(rpm -E %fedora); mirror=https://dl.fedoraproject.org/pub/fedora/linux
places=(--repofrompath="tgos-f,$mirror/releases/$fedora/Everything/x86_64/os/" --repofrompath="tgos-u,$mirror/updates/$fedora/Everything/x86_64/" --repo=tgos-f,tgos-u)
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
dnf() { dnf5 -y "${places[@]}" --no-gpgchecks --setopt=install_weak_deps=False --setopt=cachedir="$work" --setopt=system_cachedir="$work" "$@"; }      # packages.sh asks for Fedora's signature

dnf install --downloadonly "${PROGRAMS[@]}"
mapfile -t files < <(find "$work" -name '*.rpm' | LC_ALL=C sort -t/ -k99)
(( ${#files[@]} )) || { echo "nothing to install: the base has all of them" >&2; exit 1; }
{
  grep '^#' "$here/rpms.txt"
  echo "base $(sed -n 's/^VERSION="\?\([^ "]*\).*/\1/p' /usr/lib/os-release) key $(rpm -qp --qf '%{RSAHEADER:pgpsig}%{OPENPGP:pgpsig}\n' "${files[0]}" 2>/dev/null | grep -o 'Key ID [0-9a-f]*' | tail -c 9)"
  for f in "${files[@]}"; do
    at=$(dnf -q repoquery --location "$(rpm -qp --qf '%{NAME}-%{EPOCHNUM}:%{VERSION}-%{RELEASE}.%{ARCH}' "$f" 2>/dev/null)" | tail -1)
    [[ ${at##*/} == "${f##*/}" ]] || { echo "Fedora names no place for ${f##*/}: '$at'" >&2; exit 1; }
    from=$(rpm -qp --qf '%{SOURCERPM}' "$f" 2>/dev/null); from=${from%.src.rpm}; release=${from##*-}; from=${from%-*}
    echo "${f##*/}	$(sha256sum <"$f" | cut -d' ' -f1)  ${at#"$mirror/"}  ${from%-*}/${from##*-}/$release"
  done | LC_ALL=C sort | cut -f2
} >"$work/rpms.txt"
cat "$work/rpms.txt" >"$here/rpms.txt"
echo "$(grep -cE '^[0-9a-f]{64}  ' "$here/rpms.txt") packages"
