#!/bin/bash
# Build data/reference/grub-allowlist.json from the OpenPGP-verified Fedora 45 grub2-efi-x64 packages (round 3).
set -euo pipefail
REPO=/mnt/c/Users/user/AppData/Roaming/Claude/scratch-workspaces/a04c04b0-108a-4edf-9fb0-fbfb817b1c47/9c46e2ad-186c-4051-a3df-c72911d63ff9/scratch-2026-12-01-ca6569
W=/srv/tgos-lab/r3anchor-grub
B=/mnt/c/Users/user/AppData/Local/Temp/claude/5d91b9c1173169cc/2a31d1c1-94ff-41b1-8676-eade562ebfc7/scratchpad/r3anchor/bin
cd "$REPO"
echo "# $(date -u +%FT%TZ) build of data/reference/grub-allowlist.json (tools/refvalues.py add-grub)"
echo "## Fedora 45 primary key in the lab rpmdb:"; rpm -qa 'gpg-pubkey*' --qf '%{NAME}-%{VERSION}-%{RELEASE} %{SUMMARY}\n'
for v in 81 83; do
  rpmf=$W/grub2-efi-x64-2.12-$v.fc45.x86_64.rpm
  echo "## grub2-efi-x64-2.12-$v.fc45: $(sha256sum $rpmf | cut -d' ' -f1)"
  rpm -K -v "$rpmf" | sed 's/^/   /'
done
echo "## where the same files were seen"
sha256sum "$B/tgos-grubx64-2.12-83.fc45.efi" "$B/fc45cloud-1.4-grubx64.efi" \
  "$W"/x-grub2-efi-x64-2.12-8?.fc45.x86_64/usr/lib/efi/grub2/*/EFI/fedora/grubx64.efi \
  /srv/tgos-lab/build/bib-store/stage/uuid-c3f00b9052b54453a33338c50810b19e/data/tree/boot/efi/EFI/fedora/grubx64.efi
rm -f data/reference/grub-allowlist.json
python3 tools/refvalues.py add-grub "$W/x-grub2-efi-x64-2.12-83.fc45.x86_64" --distro Fedora --release 45 \
  --package grub2-efi-x64 --version 2.12-83.fc45 \
  --package-url https://kojipkgs.fedoraproject.org/packages/grub2/2.12/83.fc45/data/signed/f577861e/x86_64/grub2-efi-x64-2.12-83.fc45.x86_64.rpm \
  --package-sha256 "$(sha256sum $W/grub2-efi-x64-2.12-83.fc45.x86_64.rpm | cut -d' ' -f1)" \
  --verified "rpm -K: Header OpenPGP V4 RSA/SHA256 signature, key fingerprint 4f50a6114cd5c6976a7f1179655a4b02f577861e (Fedora 45 primary): OK; payload SHA256 OK" \
  --seen-in "TGOS image localhost/tgos:dev (image id eddfbd386bbf80fe, created 2026-11-25): /usr/lib/efi/grub2/1:2.12-83.fc45/EFI/fedora/grubx64.efi, the bootupd payload (EFI.json: grub2-1:2.12-83.fc45,shim-16.1-7) - byte-identical" \
  --seen-in "bootc-image-builder ESP tree of the TGOS disk build (/srv/tgos-lab/build/bib-store/.../boot/efi/EFI/fedora/grubx64.efi) - byte-identical" \
  --log evidence/fixes/round3/bootpath-anchor-grub-allowlist-build.txt --retrieved 2026-12-03
python3 tools/refvalues.py add-grub "$W/x-grub2-efi-x64-2.12-81.fc45.x86_64" --distro Fedora --release 45 \
  --package grub2-efi-x64 --version 2.12-81.fc45 \
  --package-url https://kojipkgs.fedoraproject.org/packages/grub2/2.12/81.fc45/data/signed/f577861e/x86_64/grub2-efi-x64-2.12-81.fc45.x86_64.rpm \
  --package-sha256 "$(sha256sum $W/grub2-efi-x64-2.12-81.fc45.x86_64.rpm | cut -d' ' -f1)" \
  --verified "rpm -K: Header OpenPGP V4 RSA/SHA256 signature, key fingerprint 4f50a6114cd5c6976a7f1179655a4b02f577861e (Fedora 45 primary): OK; payload SHA256 OK" \
  --seen-in "Fedora-Cloud-Base-Generic-45-1.4 ESP (/EFI/fedora/grubx64.efi, read with guestfish --ro from the throwaway overlay fix3-grubsrc) - byte-identical; its Authenticode digest is PCR 4 event #37 of the genuine vector tests/vectors/fc45-generic" \
  --log evidence/fixes/round3/bootpath-anchor-grub-allowlist-build.txt --retrieved 2026-12-03
echo "## verify-grub (structure + re-hash against the unpacked packages)"
python3 tools/refvalues.py verify-grub --root "$W/x-grub2-efi-x64-2.12-83.fc45.x86_64" --root "$W/x-grub2-efi-x64-2.12-81.fc45.x86_64"
echo "## match-eventlog on the genuine vectors"
for vm in fc45-generic fc45-uki; do echo "### $vm"; python3 tools/refvalues.py match-eventlog tests/vectors/$vm/eventlog.bin; done
echo "## Fedora 45 grub2-efi-x64-cc 2.12-83.fc45 (the 'confidential computing' variant) - must be REFUSED"
ccrpm=$W/grub2-efi-x64-cc-2.12-83.fc45.x86_64.rpm
echo "## grub2-efi-x64-cc-2.12-83.fc45: $(sha256sum $ccrpm | cut -d' ' -f1)"; rpm -K -v "$ccrpm" | sed 's/^/   /'
python3 tools/refvalues.py add-grub "$W/cc-x" --distro Fedora --release 45 --package grub2-efi-x64-cc \
  --version 2.12-83.fc45 --package-url https://kojipkgs.fedoraproject.org/packages/grub2/2.12/83.fc45/data/signed/f577861e/x86_64/grub2-efi-x64-cc-2.12-83.fc45.x86_64.rpm \
  --package-sha256 "$(sha256sum $ccrpm | cut -d' ' -f1)" --verified "rpm -K OK (Fedora 45 primary)" \
  --grub-allowlist /tmp/r3-cc-refusal.json --retrieved 2026-12-03 || true
test ! -s /tmp/r3-cc-refusal.json || { echo "cc allowlist content:"; cat /tmp/r3-cc-refusal.json; }
rm -f /tmp/r3-cc-refusal.json
echo "## core-image objects of all three Fedora-signed images"
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=$REPO/src python3 /mnt/c/Users/user/AppData/Local/Temp/claude/5d91b9c1173169cc/2a31d1c1-94ff-41b1-8676-eade562ebfc7/scratchpad/r3anchor/grub_objects.py \
  $W/x-grub2-efi-x64-2.12-81.fc45.x86_64/usr/lib/efi/grub2/*/EFI/fedora/grubx64.efi \
  $W/x-grub2-efi-x64-2.12-83.fc45.x86_64/usr/lib/efi/grub2/*/EFI/fedora/grubx64.efi \
  $W/cc-x/usr/lib/efi/grub2/*/EFI/fedora/cc/grubx64-cc.efi
echo "## Fedora grub2 2.12-83.fc45 source RPM: the cc image is built with --disable-tpm-string-pcr (patch 0447)"
srpm=$W/grub2-2.12-83.fc45.src.rpm; echo "src.rpm sha256 $(sha256sum $srpm | cut -d' ' -f1)"; { rpm -K -v $srpm || true; } | sed 's/^/   /' | head -3; echo "   (koji unsigned copy of the source: informational only; the marker is proven on the signed binary above)"
grep -n 'disable-tpm-string-pcr' $W/srpm/grub-cc.macros
grep -n '^Subject\|tpm_string_pcr_disabled = 1\|return GRUB_ERR_NONE;' $W/srpm/0447-tpm-Only-skip-TPM-string-PCR-measurements-with-expli.patch | head -6
echo "## match-eventlog on the genuine TGOS image vectors"
for vm in tgos-dev-protected tgos-dev-general; do echo "### $vm"; python3 tools/refvalues.py match-eventlog tests/vectors/$vm/eventlog.bin; done
