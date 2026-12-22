#!/usr/bin/bash
# E-206: localhost/tgos:dev from the latest dev, which holds PR 119 (E-226, KI-51: the clock section's %onerror), and a LAB-unattended
# ISO from it. The previous dev build (bca03ec) is kept as localhost/tgos:dev-bca03ec. The dev image calls itself 45.20261207-tgos.0.1.8,
# so image-iso.sh would write over the lab's 0.1.8 unattended ISO: that ISO is moved aside first and put back afterwards, and the new
# ISO goes to its own folder (not next to TGOS's ISOs, where lab/image-install-test.sh takes the newest).
export HOME=/root; set -u; C=/srv/tgos-lab/work/dev-checkout; K=/srv/tgos-lab/work/kept-2026-12-15-dev-checkout-before-e206
I=/srv/tgos-lab/images/tgos; ISO018=tgos-45.20261207-tgos.0.1.8-x86_64-LAB-unattended.iso; ASIDE=$I/kept-2026-12-15-during-e206
NEW=/srv/tgos-lab/images/e206; EVB=/srv/tgos-lab/work/e206-iso-evidence
cd $C
echo "##### $(date -u +%T) dev-checkout to the latest dev; its untracked records (E-204, in the repository already) kept in $K"
git log --oneline -1; mkdir -p $K; git status --short > $K/status.txt
for f in $(git ls-files --others --exclude-standard); do mkdir -p "$K/untracked/$(dirname "$f")"; mv "$f" "$K/untracked/$f"; done
git diff --quiet || { git diff > $K/tracked.diff; git checkout -q -- .; }
git fetch -q origin && git checkout -q --detach origin/dev && git log --oneline -1
git merge-base --is-ancestor f4bd713 HEAD && echo "has f4bd713 (PR 119, E-226)" || { echo "!! f4bd713 is not in this checkout"; exit 1; }
grep -n '^%onerror' image/installer/clock.ks || { echo "!! clock.ks has no %onerror"; exit 1; }
echo "##### keep the previous dev build"
podman tag localhost/tgos:dev localhost/tgos:dev-bca03ec
for t in dev dev-bca03ec 0.1.8; do echo "localhost/tgos:$t $(podman image inspect localhost/tgos:$t --format '{{.Id}} {{ index .Labels "org.opencontainers.image.revision" }} {{.Created.UTC}}')"; done
echo "##### $(date -u +%T) lab/image-build.sh from $(git rev-parse --short HEAD)"
bash lab/image-build.sh 2>&1 | tail -8
echo "localhost/tgos:dev $(podman image inspect localhost/tgos:dev --format '{{.Id}} {{.Created.UTC}} {{ index .Labels "org.opencontainers.image.version" }}')"
echo "##### $(date -u +%T) the lab's 0.1.8 unattended ISO moved aside to $ASIDE"
mkdir -p $ASIDE $NEW $EVB
for f in $ISO018 $ISO018.sha256; do [[ -e $I/$f ]] && mv -n $I/$f $ASIDE/ && echo "moved $f"; done
sha256sum $ASIDE/$ISO018 | cut -c1-16
echo "##### $(date -u +%T) lab/image-iso.sh --iso-unattended (EVID=$EVB)"
EVID=$EVB bash lab/image-iso.sh --iso-unattended 2>&1 | tail -15; rc=${PIPESTATUS[0]}
echo "image-iso exit $rc"
for f in $ISO018 $ISO018.sha256; do [[ -e $I/$f ]] && mv -n $I/$f $NEW/tgos-dev-$(git rev-parse --short HEAD)-e206-${f#tgos-45.20261207-tgos.0.1.8-x86_64-} && echo "new $f -> $NEW"; done
for f in $ISO018 $ISO018.sha256; do [[ -e $ASIDE/$f && ! -e $I/$f ]] && mv -n $ASIDE/$f $I/ && echo "put back $f"; done
sha256sum $I/$ISO018 | cut -c1-16; rmdir $ASIDE 2>/dev/null; ls -la $I $NEW
echo "##### the new ISO's kickstart: its sections and the clock section's %onerror"
xorriso -osirrox on -indev $NEW/*e206-LAB-unattended.iso -extract /osbuild.ks $EVB/osbuild.ks 2>/dev/null
grep -n '^%\|^timezone\|^clearpart\|^zerombr' $EVB/osbuild.ks
grep -c 'tgos-clock-onerror-ran' $EVB/osbuild.ks
echo "##### e206-build exit"
