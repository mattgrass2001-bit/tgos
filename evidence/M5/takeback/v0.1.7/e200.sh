#!/usr/bin/bash
# E-200 (KI-09, D-088): does a PC with a layered package take a take-back image built with the date floor? Run from the lab-side clone
# /srv/tgos-lab/work/dev-checkout, moved to the latest dev. localhost/tgos:dev is the lab's v0.1.7 build for this run only (layered-update-test.sh
# takes v0.1.7 from there); E-170's dev image is kept as localhost/tgos:dev-0a90a9e and put back at the end.
export HOME=/root   # git reads its safe.directory setting from /root/.gitconfig; systemd-run gives no HOME
set -u; C=/srv/tgos-lab/work/dev-checkout; K=/srv/tgos-lab/work/kept-2026-12-15-dev-checkout-before-e200
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
step "dev-checkout to the latest dev; its changed and untracked files (E-170's image build, E-147's copies) kept in $K"
cd $C; mkdir -p $K/untracked
git log --oneline -1; git status --short > $K/status.txt; git diff > $K/tracked.diff
for f in $(git diff --name-only); do mkdir -p "$K/tracked/$(dirname "$f")"; cp -a "$f" "$K/tracked/$f"; done
for f in $(git ls-files --others --exclude-standard); do mkdir -p "$K/untracked/$(dirname "$f")"; mv "$f" "$K/untracked/$f"; done
git checkout -q -- . && git fetch -q origin && git checkout -q --detach origin/dev && git log --oneline -1
echo "kept: $(wc -l < $K/status.txt) entries; status now: $(git status --short | wc -l) changes"
step "localhost/tgos:dev for this run: the lab's v0.1.7 build (localhost/tgos:0.1.7-lab); E-170's image kept as localhost/tgos:dev-0a90a9e"
podman tag localhost/tgos:dev localhost/tgos:dev-0a90a9e
podman tag localhost/tgos:0.1.7-lab localhost/tgos:dev
for t in dev dev-0a90a9e 0.1.7-lab; do echo "localhost/tgos:$t $(podman image inspect localhost/tgos:$t --format '{{.Id}} {{ index .Labels "io.tgos.version" }} {{.Created.UTC}}')"; done
step "lab/takeback-image.sh v0.1.7 2026-12-07T04:44:02Z"
bash lab/takeback-image.sh v0.1.7 2026-12-07T04:44:02Z; rc1=$?; echo "takeback-image.sh rc=$rc1"
rc2=-
if [[ $rc1 == 0 ]]; then
  step "lab/layered-update-test.sh 0.1.8 cowsay 0.1.7-floor"
  bash lab/layered-update-test.sh 0.1.8 cowsay 0.1.7-floor; rc2=$?; echo "layered-update-test.sh rc=$rc2"
fi
step "localhost/tgos:dev back to E-170's image"
podman tag localhost/tgos:dev-0a90a9e localhost/tgos:dev
echo "localhost/tgos:dev $(podman image inspect localhost/tgos:dev --format '{{.Id}} {{ index .Labels "io.tgos.version" }}')"
git status --short | head -20
echo "##### e200 exit takeback=$rc1 layered=$rc2"
