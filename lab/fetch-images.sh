#!/usr/bin/env bash
# Download and cryptographically verify Fedora base images for the lab.
# Verification: the CHECKSUM file must carry a valid OpenPGP signature from the Fedora 45 primary key
# (shipped in fedora-gpg-keys on the lab distro), then each image must match its SHA-256 line.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need curl gpgv gpg sha256sum

REL="${FEDORA_RELEASE:-45}"
COMPOSE="${FEDORA_COMPOSE:-1.4}"
BASE="https://download.fedoraproject.org/pub/fedora/linux/releases/$REL/Cloud/x86_64/images"
SUM="Fedora-Cloud-$REL-$COMPOSE-x86_64-CHECKSUM"
FILES=("Fedora-Cloud-Base-Generic-$REL-$COMPOSE.x86_64.qcow2" "Fedora-Cloud-Base-UEFI-UKI-$REL-$COMPOSE.x86_64.qcow2")
# Fedora 45 ships its keys under /usr/share/pki/rpm-gpg (older releases: /etc/pki/rpm-gpg).
KEY=""
for k in "/usr/share/pki/rpm-gpg/RPM-GPG-KEY-fedora-$REL-primary" "/etc/pki/rpm-gpg/RPM-GPG-KEY-fedora-$REL-primary"; do
  [[ -f "$k" ]] && { KEY="$k"; break; }
done

mkdir -p "$LAB_IMAGES"; cd "$LAB_IMAGES"
for f in "$SUM" "${FILES[@]}"; do
  if [[ -s "$f" ]]; then log "have $f"; continue; fi
  log "downloading $f"
  curl -fsSL --retry 3 -o "$f.part" "$BASE/$f" && mv "$f.part" "$f"
done

[[ -n "$KEY" ]] || die "Fedora $REL primary OpenPGP key not found (dnf install fedora-gpg-keys)"
log "using OpenPGP key $KEY"
KR="$(mktemp)"; trap 'rm -f "$KR"' EXIT
gpg --dearmor <"$KEY" >"$KR"
log "verifying OpenPGP signature on $SUM"
gpgv --keyring "$KR" "$SUM" 2>&1 | sed 's/^/  /'
log "verifying SHA-256 digests"
for f in "${FILES[@]}"; do
  want="$(grep -E "^SHA256 \($f\) = " "$SUM" | awk '{print $NF}')"
  [[ -n "$want" ]] || die "no digest for $f in $SUM"
  have="$(sha256sum "$f" | awk '{print $1}')"
  if [[ "$want" == "$have" ]]; then echo "  OK  $f  $have"; else die "digest mismatch for $f"; fi
done
