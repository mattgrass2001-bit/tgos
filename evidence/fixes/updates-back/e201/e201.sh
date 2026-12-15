#!/usr/bin/bash
# E-201: E-170 again (lab/updates-back-test.sh --from m6-protected-0.1.8) on a dev image that has the fix of PR 95 (ca69862; E-178, D-089, KI-116).
# From the lab-side clone /srv/tgos-lab/work/dev-checkout, moved to the latest dev. The v0.1.7 build stays under localhost/tgos:0.1.7-lab; localhost/tgos:dev is rebuilt.
export HOME=/root
set -u; C=/srv/tgos-lab/work/dev-checkout; K=/srv/tgos-lab/work/kept-2026-12-15-dev-checkout-before-e201
step() { echo; echo "##### $(date -u +%H:%M:%S) $*"; }
cd $C
step "dev-checkout to the latest dev; E-200's untracked records (copied to the repository already) kept in $K"
git log --oneline -1; mkdir -p $K; git status --short > $K/status.txt
for f in $(git ls-files --others --exclude-standard); do mkdir -p "$K/untracked/$(dirname "$f")"; mv "$f" "$K/untracked/$f"; done
git diff --quiet || { git diff > $K/tracked.diff; git checkout -q -- .; }
git fetch -q origin && git checkout -q --detach origin/dev && git log --oneline -1
git merge-base --is-ancestor ca69862 HEAD && echo "has ca69862 (PR 95)" || { echo "!! ca69862 is not in this checkout"; exit 1; }
step "images before: the v0.1.7 build under its own tag"
for t in dev 0.1.7-lab dev-0a90a9e; do echo "localhost/tgos:$t $(podman image inspect localhost/tgos:$t --format '{{.Id}} {{ index .Labels "io.tgos.version" }} {{.Created.UTC}}' 2>&1)"; done
[[ "$(podman image inspect localhost/tgos:0.1.7-lab --format '{{ index .Labels "io.tgos.version" }}')" == 0.1.7 ]] || { echo "!! no v0.1.7 build under localhost/tgos:0.1.7-lab"; exit 1; }
step "lab/image-build.sh (localhost/tgos:dev from $(git rev-parse --short HEAD))"
bash lab/image-build.sh 2>&1 | tail -12
echo "localhost/tgos:dev $(podman image inspect localhost/tgos:dev --format '{{.Id}} {{ index .Labels "io.tgos.version" }} {{.Created.UTC}}')"
echo "--- the fix in the image:"
podman run --rm --network=none --entrypoint /usr/bin/sh localhost/tgos:dev -c 'grep -c "unfinalized" /usr/libexec/tgos/tgos-failed-updates; cat /usr/lib/systemd/system/greenboot-healthcheck.service.d/20-tgos-unfinalized.conf 2>&1; grep -n "flush=True" /usr/libexec/tgos/tgos-failed-updates | head -3'
step "lab/updates-back-test.sh --from m6-protected-0.1.8"
bash lab/updates-back-test.sh --from m6-protected-0.1.8; rc=$?
echo "##### e201 exit $rc"
