#!/usr/bin/bash
# E-231 step 1: the deployment-pinning prototype (D-115, PROTOTYPE, PR 130) built exactly at d1476ef, in its own worktree of the lab clone,
# with that commit's lab/image-build.sh, tagged localhost/tgos:pin-d1476ef (--tag: localhost/tgos:dev and the other tags stay as they are).
export HOME=/root; set -u; C=/srv/tgos-lab/work/dev-checkout; S=/srv/tgos-lab/work/e231-src; SHA=d1476ef4278b03dbe4253516673189795fb90612
EV=/srv/tgos-lab/work/e231-evidence; TAG=localhost/tgos:pin-d1476ef
cd $C && git fetch -q origin refs/pull/130/head && echo "PR 130's head: $(git rev-parse FETCH_HEAD)"
git cat-file -e $SHA^{commit} || { echo "!! $SHA not here"; exit 1; }
[[ -d $S ]] || git worktree add -q --detach $S $SHA
cd $S && git checkout -q --detach $SHA && echo "the worktree: $(git rev-parse HEAD)"
[[ "$(git rev-parse HEAD)" == "$SHA" ]] || { echo "!! wrong commit"; exit 1; }
mkdir -p $EV
for t in dev dev-e4595a8 dev-bca03ec dev-ca69862 0.1.7-lab; do echo "before: localhost/tgos:$t $(podman image inspect localhost/tgos:$t --format '{{.Id}}' 2>&1 | cut -c1-24)"; done
echo "##### $(date -u +%T) lab/image-build.sh --tag $TAG --evidence $EV (from $(git rev-parse --short HEAD))"
s=$(date +%s); bash lab/image-build.sh --tag $TAG --evidence $EV 2>&1 | tail -12; rc=${PIPESTATUS[0]}; echo "image-build exit $rc after $(( $(date +%s) - s )) s"
for t in pin-d1476ef dev dev-e4595a8 dev-bca03ec dev-ca69862 0.1.7-lab; do echo "after: localhost/tgos:$t $(podman image inspect localhost/tgos:$t --format '{{.Id}}' 2>&1 | cut -c1-24)"; done
echo "##### the build's reports in the image (/usr/share/tgos/build)"
mkdir -p $EV/from-image
podman run --rm --network=none --entrypoint /usr/bin/sh $TAG -c 'ls -l /usr/share/tgos/build/' 2>&1
for f in initramfs-reproducible.txt initramfs-tgos.txt initramfs-tgos.log boot-files.txt initramfs-programs.txt; do
  podman run --rm --network=none --entrypoint /usr/bin/cat $TAG /usr/share/tgos/build/$f >$EV/from-image/$f 2>&1; echo "$f: $(wc -c <$EV/from-image/$f) bytes"; done
echo "##### bootc container lint"
podman run --rm --network=none --entrypoint /usr/bin/bootc $TAG container lint >$EV/bootc-container-lint.txt 2>&1; echo "bootc container lint exit $?"; tail -15 $EV/bootc-container-lint.txt
echo "##### prepare-root.conf, the kernel parameters, the dracut module"
podman run --rm --network=none --entrypoint /usr/bin/sh $TAG -c 'cat /usr/lib/ostree/prepare-root.conf; ls /usr/lib/dracut/modules.d/ | grep tgos; grep -rn "tpm2_measured_os" /usr/lib/bootc/kargs.d/ /usr/share/tgos/ 2>/dev/null | head -5; command -v fsverity || echo "no fsverity program"' 2>&1
echo "##### e231-build exit"
