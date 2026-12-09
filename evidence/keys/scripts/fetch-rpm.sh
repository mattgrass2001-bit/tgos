#!/usr/bin/env bash
# fetch-rpm.sh DISTRO BASEURL PACKAGE ARCH KEYFILE [KEYFILE...]
#
# Download the newest PACKAGE.ARCH from an RPM repository with the distribution's own chain of trust:
#   repomd.xml (+ repomd.xml.asc OpenPGP signature when the repository publishes one)
#     --(checksum)--> primary.xml --(checksum)--> PACKAGE.rpm --(RPM header OpenPGP signature, rpmkeys
#     against ONLY the given distribution key files, imported into a throw-away rpm root)--> unpack.
source "$(dirname "$0")/fetch-lib.sh"

[[ $# -ge 5 ]] || die "usage: $0 DISTRO BASEURL PACKAGE ARCH KEYFILE [KEYFILE...]"
distro=$1 base=${2%/} pkg=$3 arch=$4
shift 4
keys=("$@")

d=$(fresh_dir "$distro" "$pkg")
log "distro=$distro repo=$base package=$pkg.$arch"
log "fresh directory: $d"
for k in "${keys[@]}"; do
  log "trusted key file: $k (sha256=$(sha256sum "$k" | cut -d' ' -f1))"
  gpg --show-keys --with-fingerprint --with-colons "$k" 2>/dev/null | awk -F: '$1=="fpr"{print "    fingerprint: "$10} $1=="uid"{print "    uid: "$10}'
done

dl "$base/repodata/repomd.xml" "$d/repomd.xml"
if curl --proto '=https' -fsSL -o "$d/repomd.xml.asc" "$base/repodata/repomd.xml.asc" 2>/dev/null; then
  log "GET $base/repodata/repomd.xml.asc"
  mkdir "$d/trust"
  for k in "${keys[@]}"; do gpg --dearmor <"$k" >>"$d/trust/keyring.gpg"; done
  if ! gpgv --keyring "$d/trust/keyring.gpg" "$d/repomd.xml.asc" "$d/repomd.xml" >"$d/gpgv.log" 2>&1; then
    cat "$d/gpgv.log"; die "repomd.xml OpenPGP verification FAILED"
  fi
  sed 's/^/    gpgv: /' "$d/gpgv.log"
else
  rm -f "$d/repomd.xml.asc"
  log "repository publishes no repomd.xml.asc: index integrity rests on HTTPS; the package itself is verified by its RPM signature below"
fi

read -r phref ptype psum < <($PY "$SCRIPTS/repometa.py" repomd-data "$d/repomd.xml" primary)
primary="$d/$(basename "$phref")"
dl "$base/$phref" "$primary"
check_hash "$primary" "$ptype" "$psum"

$PY "$SCRIPTS/repometa.py" rpm-find "$primary" "$pkg" "$arch" | sort -V >"$d/matches.txt"
sed 's/^/    index: /' "$d/matches.txt"
read -r evr parch href ctype csum size < <(tail -n 1 "$d/matches.txt")
rpmf="$d/$(basename "$href")"
dl "$base/$href" "$rpmf"
check_hash "$rpmf" "$ctype" "$csum"

rr=$(mktemp -d)
for k in "${keys[@]}"; do rpmkeys --root "$rr" --import "$k"; done
rpmkeys --root "$rr" --checksig -v "$rpmf" >"$d/checksig.log" 2>&1 || true
sed 's/^/    rpmkeys: /' "$d/checksig.log"
rm -rf "$rr"
# rpm 4.x prints "Header V4 RSA/SHA256 Signature, key ID xxxx: OK", rpm 6 "Header OpenPGP V4 ... signature, key fingerprint: xxxx: OK"
if grep -q -E 'NOKEY|BAD|NOTTRUSTED|NOTFOUND' "$d/checksig.log" || ! grep -q -i -E 'signature, key (id|fingerprint):? ?[0-9a-f]+: OK' "$d/checksig.log"; then
  die "RPM signature verification FAILED for $(basename "$rpmf")"
fi
log "package: $pkg $evr ($parch) RPM signature OK"
rpm -qp --qf '    rpm: %{NAME}-%{VERSION}-%{RELEASE}.%{ARCH} buildtime=%{BUILDTIME:date} vendor=%{VENDOR} packager=%{PACKAGER} sourcerpm=%{SOURCERPM}\n' "$rpmf" 2>/dev/null || true

mkdir "$d/root"
rpm2cpio "$rpmf" | (cd "$d/root" && cpio -idm --no-absolute-filenames --quiet)
log "unpacked into $d/root:"
(cd "$d/root" && find . -type f -printf '    %p %s\n' | sort)
echo "RESULT_DIR=$d"
