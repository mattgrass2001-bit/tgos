#!/bin/bash
# FF3-4: the genuine MokManager (mmx64.efi) of shim-x64 16.1-7: from the rpm -K verified Fedora 45 package and from both
# TGOS 0.1.1 images (read-only podman run, no network); Authenticode digest and embedded signatures (tools/refvalues.py).
set -u
W=/srv/tgos-lab/r4-bootpath-b/mm
mkdir -p "$W/pkg" "$W/tgos-dev2" "$W/tgos-nvidia-dev"
PKG=/srv/tgos-lab/keys-src/fedora/shim-x64-20261202T201108Z-638048
echo "== Fedora package (rpm -K):"; cat "$PKG/checksig.log"
find "$PKG/root" -type f -name '*.efi' -printf '%P\n' | sort
cp -a "$PKG/root/." "$W/pkg/"
for img in tgos:dev2 tgos-nvidia:dev; do
  d="$W/$(echo $img | tr : -)"
  podman run --rm --pull=never --network=none --entrypoint /bin/bash "localhost/$img" -c \
    'rpm -q shim-x64 >&2; cd / && tar cf - usr/lib/efi/shim usr/lib/bootupd/updates 2>/dev/null' > "$d.tar" 2>"$d.err"
  tar xf "$d.tar" -C "$d" 2>/dev/null; head -1 "$d.err"
  echo "== $img: $(cat $d.err | head -2 | tr '\n' ' ')"; find "$d" -type f -name '*.efi' -printf '%P\n' | sort
done
cd /srv/tgos-lab/repo
echo "== sha256 of every mmx64.efi / shimx64.efi / fbx64.efi"
find "$W" -type f \( -name 'mmx64.efi' -o -name 'shimx64.efi' -o -name 'fbx64.efi' \) -exec sha256sum {} + | sed "s|$W/||" | sort
echo "== refvalues.py authenticode + signatures (Microsoft CAs) of the package copies"
python3 tools/refvalues.py authenticode "$W"/pkg/usr/lib/efi/shim/16.1-7/EFI/fedora/mmx64.efi "$W"/pkg/usr/lib/efi/shim/16.1-7/EFI/BOOT/fbx64.efi "$W"/pkg/usr/lib/efi/shim/16.1-7/EFI/fedora/shimx64.efi | sed "s|$W/||"
python3 tools/refvalues.py signatures "$W"/pkg/usr/lib/efi/shim/16.1-7/EFI/fedora/mmx64.efi | sed "s|$W/||"
echo "== cross-check: the same files in both 0.1.1 images"
for d in tgos-dev2 tgos-nvidia-dev; do
  for f in usr/lib/efi/shim/16.1-7/EFI/fedora/mmx64.efi usr/lib/efi/shim/16.1-7/EFI/fedora/shimx64.efi usr/lib/efi/shim/16.1-7/EFI/BOOT/fbx64.efi; do
    if [ -f "$W/$d/$f" ]; then cmp -s "$W/$d/$f" "$W/pkg/$f" && echo "$d /$f: byte-identical to the package" || echo "$d /$f: DIFFERS"; else echo "$d /$f: absent"; fi
  done
  ls "$W/$d/usr/lib/bootupd/updates/EFI" 2>/dev/null | head -3
done
