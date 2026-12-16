#!/usr/bin/bash
# E-231 step 11 (and the E-273 lab case): the build of dev's head e921e7f (E-263, #177, merged; it contains E-273/D-135, #174, 2a1f551)
# with that commit's lab/image-build.sh, from a clean worktree of the lab clone, tagged localhost/tgos:pin-e921e7f.
export HOME=/root; set +e; set -u
SHA=e921e7f66e462ca3298417724a9e2e508fadad8d; S7=${SHA:0:7}; SRC=/srv/tgos-lab/work/e263-src; TAG=localhost/tgos:pin-$S7
EV=/srv/tgos-lab/work/e231-evidence/step11/build
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! a lab VM runs"; exit 1; }
pgrep -f "bootc-image-builder|osbuild" >/dev/null && { echo "!! an image build runs"; exit 1; }
f=$(df -BG --output=avail /srv | tail -1 | tr -dc 0-9); echo "free on /srv: $f GB"; [[ $f -ge 100 ]] || exit 1
cd /srv/tgos-lab/work/dev-checkout && git fetch -q origin dev && git cat-file -e $SHA^{commit} || { echo "!! no $SHA"; exit 1; }
[[ -e $SRC ]] || git worktree add --detach $SRC $SHA
cd $SRC && [[ "$(git rev-parse HEAD)" == "$SHA" && -z "$(git status --porcelain)" ]] || { echo "!! $SRC is not a clean $SHA"; exit 1; }
git merge-base --is-ancestor 2a1f551 HEAD && git merge-base --is-ancestor 2b029a79e790ff9bf15ba4abf580d55eb59188bf HEAD && echo "$SHA contains 2a1f551 (#174) and #177's head 2b029a7"
mkdir -p $EV; s=$(date +%s); bash lab/image-build.sh --tag $TAG --evidence $EV >$EV/build.log 2>&1; rc=$?
echo "image-build exit $rc after $(( $(date +%s) - s )) s"; tail -4 $EV/build.log | cut -c1-200; [[ $rc == 0 ]] || exit 1
podman run --rm --network=none --entrypoint /usr/bin/sh $TAG -c 'echo "initramfs-tgos.txt: $(tail -n 1 /usr/share/tgos/build/initramfs-tgos.txt)"; sha256sum /usr/lib/modules/*/initramfs.img; cat /usr/lib/ostree/prepare-root.conf
  echo "## the migration's units"; cat /usr/lib/systemd/system/tgos-verity-migrate.timer; grep -vE "^#" /usr/lib/systemd/system/tgos-verity-migrate.service; ls -l /usr/lib/systemd/system/timers.target.wants/tgos-verity-migrate.timer; ls /usr/lib/systemd/system/multi-user.target.wants/ | grep -c tgos-verity-migrate
  echo "## versions"; rpm -q tuned bootc ostree rpm-ostree greenboot; cat /usr/lib/tgos/version 2>/dev/null; grep -E "^(VERSION|IMAGE_VERSION|OSTREE_VERSION)=" /usr/lib/os-release' 2>&1 | tee $EV/image-facts.txt
echo "##### e231-11-build done $(date -u +%T)"
