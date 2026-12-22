#!/usr/bin/bash
# E-207: an image with PR 123's drop-in (E-227, D-113, KI-117), built from PR 123's head 587ee61 (not merged yet) in a worktree of the lab
# clone, tagged localhost/tgos:pr123-587ee61. lab/image-build.sh always tags localhost/tgos:dev: the dev build of e4595a8 is kept as
# localhost/tgos:dev-e4595a8 first and put back under localhost/tgos:dev afterwards. localhost/tgos:dev-bca03ec (no drop-in) is the control.
export HOME=/root; set -u; C=/srv/tgos-lab/work/dev-checkout; S=/srv/tgos-lab/work/e207-src; SHA=587ee6147f87177d1e5694f076e5c1e1ea659fb7
DROPIN=/usr/lib/systemd/user/grub-boot-success.service.d/20-tgos-greenboot.conf
cd $C && git fetch -q origin claude/project-thread-28iwsi && git cat-file -e $SHA^{commit} || { echo "!! $SHA not fetched"; exit 1; }
[[ -d $S ]] || git worktree add -q --detach $S $SHA
cd $S && git checkout -q --detach $SHA && git log --oneline -1
[[ -f image/files$DROPIN ]] && echo "the drop-in is in the tree" || { echo "!! no drop-in in $SHA"; exit 1; }
echo "##### keep the current dev build"
podman tag localhost/tgos:dev localhost/tgos:dev-e4595a8
for t in dev dev-e4595a8 dev-bca03ec; do echo "localhost/tgos:$t $(podman image inspect localhost/tgos:$t --format '{{.Id}} {{.Created.UTC}}')"; done
echo "##### $(date -u +%T) lab/image-build.sh from $(git rev-parse --short HEAD)"
bash lab/image-build.sh 2>&1 | tail -8
podman tag localhost/tgos:dev localhost/tgos:pr123-587ee61
podman tag localhost/tgos:dev-e4595a8 localhost/tgos:dev
for t in pr123-587ee61 dev dev-e4595a8 dev-bca03ec; do echo "localhost/tgos:$t $(podman image inspect localhost/tgos:$t --format '{{.Id}} {{.Created.UTC}} {{ index .Labels "org.opencontainers.image.version" }}')"; done
echo "##### the drop-in and greenboot in both images"
for t in pr123-587ee61 dev-bca03ec; do echo "--- $t:"; podman run --rm --network=none --entrypoint /usr/bin/sh localhost/tgos:$t -c "cat $DROPIN 2>&1 | grep -v '^#'; ls -l /usr/libexec/greenboot/greenboot; rpm -q greenboot grub2-tools; cat /usr/lib/systemd/user/grub-boot-success.timer | grep -E 'Condition|OnActive'"; done
echo "##### e207-build exit"
