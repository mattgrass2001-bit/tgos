#!/usr/bin/bash
# E-204: localhost/tgos:dev from the latest dev, which holds PR 113 (E-224, D-112). The previous dev build (ca69862) is kept as localhost/tgos:dev-ca69862.
export HOME=/root; set -u; C=/srv/tgos-lab/work/dev-checkout; K=/srv/tgos-lab/work/kept-2026-12-15-dev-checkout-before-e204
cd $C
echo "##### $(date -u +%T) dev-checkout to the latest dev; its untracked records (E-201 to E-203, copied to the repository already) kept in $K"
git log --oneline -1; mkdir -p $K; git status --short > $K/status.txt
for f in $(git ls-files --others --exclude-standard); do mkdir -p "$K/untracked/$(dirname "$f")"; mv "$f" "$K/untracked/$f"; done
git diff --quiet || { git diff > $K/tracked.diff; git checkout -q -- .; }
git fetch -q origin && git checkout -q --detach origin/dev && git log --oneline -1
git merge-base --is-ancestor 9054bc3 HEAD && echo "has 9054bc3 (PR 113, E-224)" || { echo "!! 9054bc3 is not in this checkout"; exit 1; }
echo "##### keep the previous dev build"
podman tag localhost/tgos:dev localhost/tgos:dev-ca69862
for t in dev dev-ca69862 0.1.8; do echo "localhost/tgos:$t $(podman image inspect localhost/tgos:$t --format '{{.Id}} {{ index .Labels "org.opencontainers.image.revision" }} {{.Created.UTC}}')"; done
echo "##### $(date -u +%T) lab/image-build.sh from $(git rev-parse --short HEAD)"
bash lab/image-build.sh 2>&1 | tail -8
echo "localhost/tgos:dev $(podman image inspect localhost/tgos:dev --format '{{.Id}} {{.Created.UTC}}')"
echo "##### the arm drop-in and greenboot in the image"
podman run --rm --network=none --entrypoint /usr/bin/sh localhost/tgos:dev -c 'ls /usr/lib/systemd/system/greenboot-set-rollback-trigger.service.d/; cat /usr/lib/systemd/system/greenboot-set-rollback-trigger.service.d/20-tgos-count-starts.conf; grep -c "def arm\|\"arm\"" /usr/libexec/tgos/tgos-failed-updates; rpm -q greenboot; cat /usr/lib/systemd/system/greenboot-set-rollback-trigger.service; ls /usr/lib/systemd/user/ | grep -i grub-boot; ls /usr/lib/systemd/system/ | grep -i grub-boot; cat /usr/lib/bootc/kargs.d/*.toml 2>/dev/null | head -20; ls /usr/lib/bootc/kargs.d/'
echo "##### e204-build exit"
