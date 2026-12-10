#!/bin/bash
# Check 2: the boot chain of the four bases against data/reference, with my own Authenticode code (authenticode.py) and two
# other implementations (pesign, osslsigncode); signers with sbverify against TGOS's pinned certificates.
source "$(dirname "$0")/common.sh"
mount_all; trap umount_all EXIT
legend
WK="$REPO/data/wellknown-keys"
echo "sha256 of the reference lists used: $(cd "$REPO" && sha256sum data/reference/shim-allowlist.json data/reference/grub-allowlist.json | tr '\n' ' ')"
for n in "${NAMES[@]}"; do
  R=${MNT[$n]}
  echo
  echo "=================== $n"
  echo "--- files under usr/lib/efi (sha256, size)"
  ( cd "$R" && find usr/lib/efi \( -type f -o -type l \) -printf '%y %s %p\n' | sort -k3 | while read -r t s p; do
      if [ "$t" = l ]; then echo "link $p -> $(readlink "$p")"; else echo "$(sha256sum < "$p" | cut -c1-16) $s $p"; fi; done )
  echo "--- authenticode.py (own code) on every .efi file; list = data/reference lookup"
  ( cd "$R" && find usr/lib/efi -type f -iname '*.efi' | sort | xargs python3 -B -I "$HERE/authenticode.py" "$REPO" ) | sed 's/^/  /'
  for f in $(cd "$R" && find usr/lib/efi -type f \( -iname 'shimx64.efi' -o -iname 'mmx64.efi' -o -iname 'fbx64.efi' -o -iname 'grubx64.efi' -o -iname 'BOOTX64.EFI' \) | sort); do
    echo "--- $f"
    printf '  pesign hash:        '; { pesign -h -d sha256 -i "$R/$f" 2>&1 || true; } | tail -1 | cut -d' ' -f1
    printf '  osslsigncode:       '; { osslsigncode verify -in "$R/$f" 2>&1 || true; } | { grep -E 'Calculated message digest|Current message digest|Number of signatures' || true; } | tr -s ' ' | tr '\n' ';'; echo
    echo "  sbverify --list:"; { sbverify --list "$R/$f" 2>&1 || true; } | { grep -E 'signature [0-9]|subject:|issuer:' || true; } | sed 's/^/    /'
    for ca in microsoft-uefi-ca-2011 microsoft-uefi-ca-2023 fedora-secure-boot-ca-20200709 universal-blue-ksign-20240711; do
      printf '  sbverify --cert %-34s ' "$ca:"; { sbverify --cert "$WK/$ca.pem" "$R/$f" 2>&1 || true; } | tail -1
    done
  done
done
echo
echo "=================== diffs (diff -r --no-dereference)"
for p in "old-desktop new-desktop" "old-nvidia new-nvidia" "new-desktop new-nvidia"; do
  set -- $p
  for d in usr/lib/efi usr/lib/bootupd; do
    rc=0; out=$(diff -r --no-dereference "${MNT[$1]}/$d" "${MNT[$2]}/$d" 2>&1) || rc=$?
    echo "--- $d: <$1> -> <$2>: exit status $rc"
    [ -n "$out" ] && printf '%s\n' "$out" | tidy | head -20 | sed 's/^/    /'
  done
done
echo "=== done $(date -u +%H:%M:%SZ)"
