#!/usr/bin/bash
# E-231, reproducibility of TGOS's own initramfs, the NVIDIA variant (lab build, 2 runs): two fresh builds (--no-cache) of the pinning
# prototype at d1476ef on the nvidia-open base that 0.1.8 was built on (lab/bases.sh's NVIDIA_BASE, pinned by digest), with that commit's
# lab/image-build.sh, tagged localhost/tgos-nvidia:pin-d1476ef-ra and -rb, compared with each other: image id, the last three layers, initramfs-tgos.txt's last line, the sha256 of /usr/lib/modules/*/initramfs.img.
# If the initramfs digests differ: both files unpacked (lsinitrd --unpack in the image), diff -r, the lsinitrd listings compared, and the two
# builds' dracut logs (/usr/share/tgos/build/initramfs-tgos.log) compared. The initramfs files are not kept.
export HOME=/root; set -u; S=/srv/tgos-lab/work/e231-src; SHA=d1476ef4278b03dbe4253516673189795fb90612
EV=/srv/tgos-lab/work/e231-evidence/repro; TMP=/srv/tgos-lab/work/e231-repro-nvidia-tmp
NB=ghcr.io/ublue-os/bazzite-nvidia-open@sha256:42a5f8ab10f43f40998ee7ebaca9dc445e347a59439ec11b5f475bf1eb6e8d07
podman image exists "$NB" || { echo "!! the nvidia-open base $NB is not on this PC"; exit 1; }
f=$(df -BG --output=avail /srv | tail -1 | tr -dc 0-9); echo "free on /srv: $f GB"; [[ $f -ge 25 ]] || { echo "!! less than 25 GB free: two builds of about 0.3 GB each would leave too little (the brief: stop below 20 GB)"; exit 1; }
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! a lab VM runs: the builds wait for it"; exit 1; }
cd $S && [[ "$(git rev-parse HEAD)" == "$SHA" ]] || { echo "!! the worktree is not at $SHA"; exit 1; }
[[ -z "$(git status --porcelain)" ]] && echo "the worktree: $SHA, clean" || { echo "!! the worktree has changes:"; git status --porcelain | head; exit 1; }
mkdir -p $EV/nvidia-a $EV/nvidia-b; rm -rf $TMP; mkdir -p $TMP
for x in a b; do
  echo "##### $(date -u +%T) lab/image-build.sh --no-cache --base $NB --variant nvidia-open --tag localhost/tgos-nvidia:pin-d1476ef-r$x --evidence $EV/nvidia-$x"
  s=$(date +%s); bash lab/image-build.sh --no-cache --base $NB --variant nvidia-open --tag localhost/tgos-nvidia:pin-d1476ef-r$x --evidence $EV/nvidia-$x >$EV/nvidia-$x/build.log 2>&1; rc=$?
  echo "image-build exit $rc after $(( $(date +%s) - s )) s"; tail -5 $EV/nvidia-$x/build.log
  [[ $rc == 0 ]] || { echo "!! build $x failed"; exit 1; }
done
echo; echo "##### the three images"
for t in pin-d1476ef-ra pin-d1476ef-rb; do
  T=localhost/tgos-nvidia:$t; echo "== $T"
  echo "image id: $(podman image inspect $T --format '{{.Id}}')"
  echo "last three layers:"; podman image inspect --format '{{range .RootFS.Layers}}{{println .}}{{end}}' $T | grep . | tail -3
  podman run --rm --network=none --entrypoint /usr/bin/sh $T -c 'echo "initramfs-tgos.txt: $(tail -n 1 /usr/share/tgos/build/initramfs-tgos.txt)"; sha256sum /usr/lib/modules/*/initramfs.img'
  podman run --rm --network=none --entrypoint /usr/bin/cat $T /usr/share/tgos/build/initramfs-tgos.log >$TMP/$t.dracut.log 2>&1
done | tee $EV/images-nvidia.txt
n=$(grep -o '^[0-9a-f]\{64\}  /usr/lib/modules' $EV/images-nvidia.txt | sort -u | wc -l)
echo; if [[ $n == 1 ]]; then echo "RESULT: the same initramfs digest in both builds"; else
  echo "RESULT: $n different initramfs digests between the two builds"
  for t in pin-d1476ef-ra pin-d1476ef-rb; do
    mkdir -p $TMP/$t
    podman run --rm --network=none -v $TMP/$t:/w:Z --entrypoint /usr/bin/sh localhost/tgos-nvidia:$t -c 'f=$(ls /usr/lib/modules/*/initramfs.img); lsinitrd "$f" >/w/listing.txt 2>&1; mkdir /w/x && cd /w/x && lsinitrd --unpack "$f" >/dev/null 2>&1; echo "unpacked: $(find /w/x | wc -l) entries"'
  done
  echo "##### diff -r of the two unpacked initramfs (ra, rb)"; diff -rq $TMP/pin-d1476ef-ra/x $TMP/pin-d1476ef-rb/x 2>&1 | sed "s|$TMP/||g" | head -60 | tee $EV/diff-r.txt
  echo "##### the lsinitrd listings (ra, rb): lines that differ"; diff $TMP/pin-d1476ef-ra/listing.txt $TMP/pin-d1476ef-rb/listing.txt | head -60 | tee $EV/diff-listing.txt
  echo "##### the dracut logs (ra, rb): lines that differ"; diff $TMP/pin-d1476ef-ra.dracut.log $TMP/pin-d1476ef-rb.dracut.log | head -40 | tee $EV/diff-dracut-log.txt
fi
echo "##### every file under /usr and /etc, sha256: the lines that differ between -ra and -rb (/etc/hostname and /etc/hosts are podman's, per container)"
for t in pin-d1476ef-ra pin-d1476ef-rb; do
  podman run --rm --network=none --entrypoint /usr/bin/sh localhost/tgos-nvidia:$t -c "find /usr /etc -xdev -type f -print0 2>/dev/null | xargs -0 sha256sum 2>/dev/null" > $TMP/$t.sums
done
diff $TMP/pin-d1476ef-ra.sums $TMP/pin-d1476ef-rb.sums | tee $EV/differences-nvidia.txt | head -30
for f in initramfs-rebuild-base.log initramfs-tgos.log; do echo "## $f: the lines that differ"
  diff <(podman run --rm --network=none --entrypoint /usr/bin/cat localhost/tgos-nvidia:pin-d1476ef-ra /usr/share/tgos/build/$f) \
       <(podman run --rm --network=none --entrypoint /usr/bin/cat localhost/tgos-nvidia:pin-d1476ef-rb /usr/share/tgos/build/$f); done | tee -a $EV/differences-nvidia.txt
echo "##### e231-repro-nvidia done $(date -u +%T)"
