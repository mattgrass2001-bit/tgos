#!/usr/bin/bash
# A lab build of one dev commit (SHA=<full sha> EV=<evidence folder>): from a clean worktree of the lab clone, with that commit's own
# lab/image-build.sh, tagged localhost/tgos:pin-<sha7>; then the image's facts. (E-231 step 11's e231-11-build.sh, made general.)
export HOME=/root; set +e; set -u
SHA=${SHA:?}; S7=${SHA:0:7}; SRC=/srv/tgos-lab/work/dev-$S7-src; TAG=localhost/tgos:pin-$S7; EV=${EV:?}
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! a lab VM runs"; exit 1; }
pgrep -f "bootc-image-builder|osbuild" >/dev/null && { echo "!! an image build runs"; exit 1; }
f=$(df -BG --output=avail /srv | tail -1 | tr -dc 0-9); echo "free on /srv: $f GB"; [[ $f -ge 100 ]] || exit 1
cd /srv/tgos-lab/work/dev-checkout && git fetch -q origin dev && git cat-file -e $SHA^{commit} || { echo "!! no $SHA"; exit 1; }
[[ -e $SRC ]] || git worktree add --detach $SRC $SHA
cd $SRC && [[ "$(git rev-parse HEAD)" == "$SHA" && -z "$(git status --porcelain)" ]] || { echo "!! $SRC is not a clean $SHA"; exit 1; }
mkdir -p $EV; s=$(date +%s); bash lab/image-build.sh --tag $TAG --evidence $EV >$EV/build.log 2>&1; rc=$?
echo "image-build exit $rc after $(( $(date +%s) - s )) s"; tail -3 $EV/build.log | cut -c1-200; [[ $rc == 0 ]] || exit 1
cat >$EV/facts.sh <<'EOS'
echo "initramfs-tgos.txt: $(tail -n 1 /usr/share/tgos/build/initramfs-tgos.txt)"; sha256sum /usr/lib/modules/*/initramfs.img
echo "## versions"; rpm -q tuned bootc ostree rpm-ostree greenboot smartmontools; grep -E '^(VERSION|OSTREE_VERSION)=' /usr/lib/os-release
echo "## 99tgos-pin in the image"; ls /usr/lib/dracut/modules.d/99tgos-pin/
echo "## the initramfs's TGOS units (lsinitrd)"; lsinitrd /usr/lib/modules/*/initramfs.img 2>/dev/null | grep -E "tgos|crash-reboot|99-tgos" | awk '{print $NF}' | sort | head -40
EOS
podman run --rm --network=none -v $EV/facts.sh:/f.sh:ro,z --entrypoint /usr/bin/bash $TAG /f.sh 2>&1 | tee $EV/image-facts.txt
echo "##### lab-build $S7 done $(date -u +%T)"
