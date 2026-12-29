#!/usr/bin/env bash
# Exchanges the base's Xwayland, the X server for every X11 program and game, for the repaired one in this folder, as long as the base has one with known flaws (D-585, KI-735). A
# base with a repaired one keeps its own. image/Containerfile runs it in the layer of the packages, before packaging/rpm-list.sh. No network.
#
# usage: packaging/xwayland/packages.sh         KEEP_NEWER=1 (a test image, which has a package of this folder already): a newer one of this folder takes its place, though both are repaired
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
. "$here/repaired.sh"
stop() { echo "packaging/xwayland: $*" >&2; exit 1; }

ours=("$here"/*.rpm)
[[ ${#ours[@]} == 1 && -f ${ours[0]} ]] || stop "one package belongs here, not: ${ours[*]##*/}"
# a list of keys with this one alone, so no other key that the base trusts counts
keys=$(mktemp -d); trap 'rm -rf "$keys"' EXIT
rpmkeys --dbpath "$keys" --import "$here/RPM-GPG-KEY-terra45-extras"
said=$(rpmkeys --dbpath "$keys" --checksig "${ours[0]}" 2>&1) && [[ $said == *": digests signatures OK" ]] || stop "not signed with Terra's key: $said"
read -r name version release < <(rpm -qp --qf '%{NAME} %{VERSION} %{RELEASE}\n' "${ours[0]}")
its=$(rpm -qf --qf '%{NAME} %{VERSION} %{RELEASE}\n' /usr/bin/Xwayland) || stop "the base has no package with Xwayland in the place where KWin looks for it: $its"
read -r its_name its_version its_release <<<"$its"
newer() { [[ $its_name == "$name" && $its_version-$its_release != "$version-$release" ]] && printf '%s\n' "$its_version-$its_release" "$version-$release" | LC_ALL=C sort -VC; }

if [[ "$its_name $its_version $its_release" == "$name $version $release" ]]; then
  echo "packaging/xwayland: $version is there already"
elif repaired "$its_version" && ! { [[ ${KEEP_NEWER:-} ]] && newer; }; then
  echo "packaging/xwayland: NOTE the base has a repaired Xwayland itself, $its_version. It stays, and this folder can go"
else
  repaired "$version" || stop "the package here, $version, has known flaws itself: bring a repaired one (README.md)"
  [[ $its_name == "$name" ]] || stop "the base has Xwayland from another package now, $its_name $its_version, and it has known flaws: read README.md"
  # rpm writes the time of the installation into its list; the package's own time instead of the clock's
  SOURCE_DATE_EPOCH=$(rpm -qp --qf '%{BUILDTIME}' "${ours[0]}"); export SOURCE_DATE_EPOCH
  rpm --upgrade --oldpackage "${ours[0]}"
  # The base holds dnf to the version that it installed. Whoever builds an image of their own on TGOS would get the flawed one back with "dnf upgrade", because its number is higher
  lock=/etc/dnf/versionlock.toml
  if [[ -e $lock ]]; then
    sed -i "/^name = \"$name\"\$/,/^value = /s/^value = .*/value = \"$version-$release\"/" "$lock"
    ! grep -qF "$its_version-$its_release" <<<"$(grep -F -A9 "$name" "$lock")" || stop "$lock still holds dnf to $its_version-$its_release: it is written in another way now"
  fi
  echo "packaging/xwayland: $version-$release in the place of the base's $its_version-$its_release"
fi
