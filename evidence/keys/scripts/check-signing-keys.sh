#!/usr/bin/env bash
# check-signing-keys.sh
# Cross-check the OpenPGP keys that verified the downloaded packages/indexes (taken from Fedora's own signed packages
# distribution-gpg-keys and debian-keyring, and from Debian's ubuntu-keyring) against the copies or fingerprint
# lists the distributions publish on their own HTTPS sites. A fingerprint is reported FOUND only if it appears in
# the official copy.
source "$(dirname "$0")/fetch-lib.sh"
d=$(fresh_dir signing-keys official)
log "fresh directory: $d"

fprs() { gpg --show-keys --with-colons "$1" 2>/dev/null | awk -F: '$1=="fpr"{print $10}'; }
check() {  # check LABEL FINGERPRINT FILE...
  local label=$1 fpr=$2; shift 2
  if cat "$@" 2>/dev/null | tr -d ' \r' | tr 'a-f' 'A-F' | grep -q "$fpr" || { for f in "$@"; do fprs "$f"; done | grep -qx "$fpr"; }; then
    log "FOUND     $label $fpr"
  else
    log "NOT FOUND $label $fpr"
  fi
}

dl https://fedoraproject.org/fedora.gpg "$d/fedora.gpg"
check "Fedora 45 primary (verified shim-x64-16.1-7)" 4F50A6114CD5C6976A7F1179655A4B02F577861E "$d/fedora.gpg"

dl https://ftp-master.debian.org/keys/archive-key-13.asc "$d/debian-archive-key-13.asc"
dl https://ftp-master.debian.org/keys/release-13.asc "$d/debian-release-13.asc"
dl https://ftp-master.debian.org/keys/archive-key-12.asc "$d/debian-archive-key-12.asc"
dl https://ftp-master.debian.org/keys/release-12.asc "$d/debian-release-12.asc"
check "Debian Archive Automatic Signing Key (13/trixie)" 04B54C3CDCA79751B16BC6B5225629DF75B188BD "$d/debian-archive-key-13.asc"
check "Debian Stable Release Key (13/trixie)" 41587F7DB8C774BCCF131416762F67A0B2C39DE4 "$d/debian-release-13.asc"
check "Debian Archive Automatic Signing Key (12/bookworm)" B8B80B5B623EAB6AD8775C45B7C5D7D6350947F8 "$d/debian-archive-key-12.asc"
check "Debian Stable Release Key (12/bookworm)" 4D64FEC119C2029067D6E791F8D2585B8783D481 "$d/debian-release-12.asc"

dl "https://keyserver.ubuntu.com/pks/lookup?op=get&search=0xF6ECB3762474EDA9D21B7022871920D1991BC93C" "$d/ubuntu-archive-2018.asc"
check "Ubuntu Archive Automatic Signing Key (2018)" F6ECB3762474EDA9D21B7022871920D1991BC93C "$d/ubuntu-archive-2018.asc"

for v in 10 9 8; do
  dl "https://dl.rockylinux.org/pub/rocky/RPM-GPG-KEY-Rocky-$v" "$d/RPM-GPG-KEY-Rocky-$v"
  for f in $(fprs /usr/share/distribution-gpg-keys/rocky/RPM-GPG-KEY-Rocky-$v); do check "Rocky Linux $v release key" "$f" "$d/RPM-GPG-KEY-Rocky-$v"; done
  dl "https://repo.almalinux.org/almalinux/RPM-GPG-KEY-AlmaLinux-$v" "$d/RPM-GPG-KEY-AlmaLinux-$v"
  for f in $(fprs /usr/share/distribution-gpg-keys/alma/RPM-GPG-KEY-AlmaLinux-$v); do check "AlmaLinux $v release key" "$f" "$d/RPM-GPG-KEY-AlmaLinux-$v"; done
done

dl https://download.opensuse.org/tumbleweed/repo/oss/repodata/repomd.xml.key "$d/opensuse-tumbleweed-repomd.xml.key"
check "openSUSE Project Signing Key" AD485664E901B867051AB15F35A2F86E29B700A4 "$d/opensuse-tumbleweed-repomd.xml.key"
dl https://www.suse.com/support/security/keys/ "$d/suse-security-keys.html"
check "SUSE Package Signing Key (SLE 12/15, verified Leap 15.6 shim)" FEAB502539D846DB2C0961CA70AF9E8139DB7C82 "$d/suse-security-keys.html"
check "SUSE 16 Package Signing Key (verified SLE 16 / Leap 16.0 shim)" 1C59D66FCD52563A16933DBCFEC28EAF09D9EA69 "$d/suse-security-keys.html"
echo "RESULT_DIR=$d"
