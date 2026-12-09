#!/usr/bin/env bash
# fetch-ublue.sh
# Universal Blue signing certificate from the digest-pinned Bazzite image (D-002), plus the evidence that this is the
# key that actually verifies Bazzite's kernel and kernel modules, plus the shim comparison against Fedora's package.
source "$(dirname "$0")/fetch-lib.sh"

IMG=ghcr.io/ublue-os/bazzite@sha256:b0c3d9928a0214c65283747ab9d92f8165ba71a80a8920a6398e9b0d77e6cf1d
d=$(fresh_dir ublue bazzite-45.20261125)
log "image: $IMG"
podman image inspect --format '    image id: {{.Id}}  digest: {{.Digest}}  created: {{.Created}}' "$IMG"
log "fresh directory: $d"

# 1. the certificate, read with the image's own cat (as specified by the task) ...
podman run --rm --network=none --entrypoint cat "$IMG" /etc/pki/akmods/certs/akmods-ublue.der >"$d/akmods-ublue.der"
log "podman run ... cat /etc/pki/akmods/certs/akmods-ublue.der -> sha256=$(sha256sum "$d/akmods-ublue.der" | cut -d' ' -f1)"
# ... and every other copy of it inside the image (read-only image mount, no container)
M=$(podman image mount "$IMG")
for f in /etc/pki/akmods/certs/akmods-ublue.der /usr/share/ublue-os/etc/pki/akmods/certs/akmods-ublue.der; do
  [[ -f "$M$f" ]] && log "    image copy $f sha256=$(sha256sum "$M$f" | cut -d' ' -f1)"
done
rpm --root "$M" -qf /etc/pki/akmods/certs/akmods-ublue.der 2>/dev/null | sed 's/^/    owned by rpm: /' || true

# 2. the kernel and a sample of modules (copied out of the read-only mount into the fresh dir)
KVER=$(ls "$M/usr/lib/modules" | head -n 1)
cp "$M/usr/lib/modules/$KVER/vmlinuz" "$d/vmlinuz-$KVER"
log "kernel $KVER vmlinuz sha256=$(sha256sum "$d/vmlinuz-$KVER" | cut -d' ' -f1)"
openssl x509 -inform DER -in "$d/akmods-ublue.der" -out "$d/akmods-ublue.pem"
log "sbverify --list vmlinuz:"
sbverify --list "$d/vmlinuz-$KVER" 2>&1 | sed 's/^/    /'
if sbverify --cert "$d/akmods-ublue.pem" "$d/vmlinuz-$KVER" >/dev/null 2>&1; then
  log "    kernel Authenticode signature chains to akmods-ublue.der: Signature verification OK"
else
  log "    kernel Authenticode signature does NOT chain to akmods-ublue.der"
fi
for ms in microsoft-uefi-ca-2011 fedora-secure-boot-ca-20200709; do
  sbverify --cert "$REPO/data/wellknown-keys/$ms.pem" "$d/vmlinuz-$KVER" >/dev/null 2>&1 \
    && log "    kernel also verifies against $ms" || log "    kernel does not verify against $ms"
done
SKID=$(openssl x509 -inform DER -in "$d/akmods-ublue.der" -noout -ext subjectKeyIdentifier 2>/dev/null | tail -n 1 | tr -d ' :' | tr 'a-f' 'A-F')
log "certificate subjectKeyIdentifier: $SKID"
log "module signers (modinfo -F signer / sig_key), in-tree sample + every out-of-tree module under extra/ and updates/:"
find "$M/usr/lib/modules/$KVER/kernel" -name '*.ko*' | sort >"$d/modules-intree.txt"
find "$M/usr/lib/modules/$KVER/extra" "$M/usr/lib/modules/$KVER/updates" -name '*.ko*' 2>/dev/null | sort >"$d/modules-extra.txt" || true
log "    $(wc -l <"$d/modules-intree.txt") in-tree modules, $(wc -l <"$d/modules-extra.txt") out-of-tree modules"
sed -n '1,3p' "$d/modules-intree.txt" | cat - "$d/modules-extra.txt" | while read -r ko; do
  printf '    %s signer=%s sig_key=%s\n' "${ko#$M/usr/lib/modules/$KVER/}" \
    "$(modinfo -F signer "$ko" 2>/dev/null)" "$(modinfo -F sig_key "$ko" 2>/dev/null | tr -d ':')"
done
log "module signer summary over ALL modules (count, signer, sig_key):"
while read -r ko; do
  printf '%s|%s\n' "$(modinfo -F signer "$ko" 2>/dev/null)" "$(modinfo -F sig_key "$ko" 2>/dev/null | tr -d ':')"
done < <(cat "$d/modules-intree.txt" "$d/modules-extra.txt") | sort | uniq -c | sed 's/^/    /'

# 3. Bazzite's shim vs Fedora's signed package (byte comparison done by the caller with the Fedora fetch log)
log "image shim: $(sha256sum "$M/usr/lib/efi/shim/"*/EFI/fedora/shimx64.efi)"
podman image unmount "$IMG" >/dev/null
log "certificate details:"
$PY "$REPO/tools/wellknown_keys.py" describe "$d/akmods-ublue.der" | sed 's/^/    /'
echo "RESULT_DIR=$d"
