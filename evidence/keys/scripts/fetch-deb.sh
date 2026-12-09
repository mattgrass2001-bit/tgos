#!/usr/bin/env bash
# fetch-deb.sh DISTRO MIRROR SUITE PACKAGE KEYRING [COMPONENT] [ARCH]
#
# Download one binary package from a Debian-format archive with the archive's own chain of trust:
#   InRelease  --(OpenPGP signature, gpgv against KEYRING)-->  SHA-256 of <component>/binary-<arch>/Packages.xz
#   Packages.xz --(SHA-256 of the package)-->  .deb
# and unpack it into <fresh dir>/root. Prints a log suitable for evidence/keys/logs/.
source "$(dirname "$0")/fetch-lib.sh"

[[ $# -ge 5 ]] || die "usage: $0 DISTRO MIRROR SUITE PACKAGE KEYRING [COMPONENT] [ARCH]"
distro=$1 mirror=${2%/} suite=$3 pkg=$4 keyring=$5 comp=${6:-main} arch=${7:-amd64}

d=$(fresh_dir "$distro" "$suite-$pkg")
log "distro=$distro suite=$suite package=$pkg keyring=$keyring"
log "fresh directory: $d"

dl "$mirror/dists/$suite/InRelease" "$d/InRelease"
if ! gpgv --keyring "$keyring" --output "$d/InRelease.verified" "$d/InRelease" >"$d/gpgv.log" 2>&1; then
  cat "$d/gpgv.log"; die "InRelease OpenPGP verification FAILED"
fi
sed 's/^/    gpgv: /' "$d/gpgv.log"
grep -E '^(Origin|Label|Suite|Codename|Version|Date|Valid-Until):' "$d/InRelease.verified" | sed 's/^/    InRelease: /'

read -r palgo psum psize < <($PY "$SCRIPTS/repometa.py" inrelease-hash "$d/InRelease.verified" "$comp/binary-$arch/Packages.xz")
dl "$mirror/dists/$suite/$comp/binary-$arch/Packages.xz" "$d/Packages.xz"
check_hash "$d/Packages.xz" "$palgo" "$psum"

$PY "$SCRIPTS/repometa.py" deb-find "$d/Packages.xz" "$pkg" "$arch" >"$d/matches.txt"
sed 's/^/    index: /' "$d/matches.txt"
read -r ver parch fname dalgo dsum dsize < <(tail -n 1 "$d/matches.txt")
deb="$d/$(basename "$fname")"
dl "$mirror/$fname" "$deb"
check_hash "$deb" "$dalgo" "$dsum"
log "package: $pkg $ver ($parch) from $mirror/$fname"

mkdir "$d/root"
dpkg-deb -x "$deb" "$d/root"
log "unpacked into $d/root:"
(cd "$d/root" && find . -type f -printf '    %p %s\n' | sort)
echo "RESULT_DIR=$d"
