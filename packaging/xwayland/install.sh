#!/usr/bin/env bash
# Looks at the Xwayland of the finished image: it comes whole from a package, that package has the repairs that repaired.sh asks for, and it starts. Puts nothing anywhere: packages.sh has done that.
#
# usage: packaging/xwayland/install.sh /
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
. "$here/repaired.sh"
stop() { echo "xwayland-check: $*" >&2; exit 1; }

file=/usr/bin/Xwayland
its=$(rpm -qf --qf '%{NAME} %{VERSION} %{RELEASE}\n' "$file") || stop "$file is missing, or from no package: $its"
read -r name version release <<<"$its"
repaired "$version" || stop "$name $version has known flaws (packaging/xwayland/README.md)"
sum=$(rpm -q --qf '[%{FILEDIGESTS} %{FILENAMES}\n]' "$name" | sed -n "s|^\([0-9a-f]\{64\}\) $file\$|\1|p")
[[ $sum && $(sha256sum <"$file") == "$sum "* ]] || stop "$file is not the file of its package $name"
said=$("$file" -version 2>&1) || stop "$file does not start: $said"
echo "xwayland-check: $name $version-$release, which says: $(head -n 1 <<<"$said")"
