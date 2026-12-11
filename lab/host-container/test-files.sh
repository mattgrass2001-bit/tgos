#!/usr/bin/env bash
# Files in the lab that a few unit tests compare TGOS's reference values with. Without them these tests are skipped.
#
#   lab/host-container.sh run lab/host-container/test-files.sh
#
# Each package comes from its distribution. It is accepted only with the SHA-256 on record from the day its signature was checked (evidence/keys/logs, data/reference/grub-allowlist.json,
# evidence/fixes/round3/bootpath-anchor-grub-allowlist-build.txt), and its signature is checked again with the distribution's key. Unpacked only, never installed.
set -euo pipefail
LAB=${TGOS_LAB:-/srv/tgos-lab}
KEYS=/usr/share/distribution-gpg-keys
DB=$(mktemp -d); trap 'rm -rf "$DB"' EXIT
rpmkeys --dbpath "$DB" --import $KEYS/fedora/RPM-GPG-KEY-fedora-45-primary
rpmkeys --dbpath "$DB" --import $KEYS/alma/RPM-GPG-KEY-AlmaLinux-9

get() {  # SHA-256 URL FOLDER-OF-THE-PACKAGE FOLDER-TO-UNPACK-INTO
  local f=$3/${2##*/}; mkdir -p "$3"
  [ -f "$f" ] || { curl -fsSL --retry 5 --retry-all-errors -o "$f.part" "$2" && mv "$f.part" "$f"; }
  echo "$1  $f" | sha256sum -c --quiet || { echo "${f##*/}: not the package on record" >&2; rm -f "$f"; return 1; }
  rpmkeys --dbpath "$DB" -Kv "$f" | grep -q "signature, key .*: OK" || { echo "${f##*/}: no valid signature" >&2; return 1; }
  [ -d "$4" ] || { mkdir -p "$4.part" && rpm2cpio "$f" | (cd "$4.part" && cpio -idm --quiet --no-absolute-filenames) && mv "$4.part" "$4"; }
  echo "ok  ${f##*/}"
}

KOJI=https://kojipkgs.fedoraproject.org/packages/grub2/2.12; G=$LAB/r3anchor-grub
get 2cebd219fc6101e1bb888e9d51dab41a2e163177a531fc3372fbc798dd0aa198 $KOJI/81.fc45/data/signed/f577861e/x86_64/grub2-efi-x64-2.12-81.fc45.x86_64.rpm "$G" "$G/x-grub2-efi-x64-2.12-81.fc45.x86_64"
get 190badba747947a2e2428f835abf7d85f51cdd776e9b6c00124dee2d7649a198 $KOJI/83.fc45/data/signed/f577861e/x86_64/grub2-efi-x64-2.12-83.fc45.x86_64.rpm "$G" "$G/x-grub2-efi-x64-2.12-83.fc45.x86_64"
get 962d16c1371f86af0a6075d22f6009d23338f72f376412fc22e880bcb8c6e263 $KOJI/83.fc45/data/signed/f577861e/x86_64/grub2-efi-x64-cc-2.12-83.fc45.x86_64.rpm "$G" "$G/cc-x"
A=$LAB/keys-src/almalinux/shim-x64-20261202T201416Z-644741      # the name that the fetch of 2026-12-02 gave it; the test looks there
get 12ab85049f84aef619676c3e6f968d4b66ff36b5574aa80db93e35c2a55271c1 https://repo.almalinux.org/almalinux/9/BaseOS/x86_64/os/Packages/shim-x64-16.1-7.el9.alma.1.x86_64.rpm "$A" "$A/root"
