#!/usr/bin/bash
# Prepare the exact GRUB source of the image's grub2-efi-x64-2.12-83.fc45 (upstream grub-2.12.tar.xz + every Fedora
# patch of grub.patches, in order) from the SRPM already in the lab (/srv/tgos-lab/r3anchor-grub/srpm, extracted in
# round 3), into /srv/tgos-lab/fix4-image/r2/grub-2.12. Read-only towards the SRPM directory.
set -euo pipefail
SRPM=/srv/tgos-lab/r3anchor-grub/srpm
W=/srv/tgos-lab/fix4-image/r2
rm -rf "$W/grub-2.12"; mkdir -p "$W"
tar -C "$W" -xJf "$SRPM/grub-2.12.tar.xz"
cd "$W/grub-2.12"
git init -q . && git add -A >/dev/null && git -c user.name=x -c user.email=x@x commit -qm upstream
n=0; bad=0
while read -r tag file; do
  [[ "$tag" == Patch* ]] || continue
  if git apply --whitespace=nowarn "$SRPM/$file" 2>/dev/null; then n=$((n + 1)); else bad=$((bad + 1)); echo "FAILED: $file"; fi
done <"$SRPM/grub.patches"
echo "applied $n Fedora patches, $bad failed"
rpm -qp --qf '%{NVR}\n' "$SRPM/../grub2-2.12-83.fc45.src.rpm" 2>/dev/null || true
sha256sum grub-core/commands/test.c grub-core/script/execute.c grub-core/script/parser.y grub-core/commands/tpm.c
