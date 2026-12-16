#!/usr/bin/bash
# E-231, reproducibility of TGOS's own initramfs (lab build, 2 runs): two fresh builds (--no-cache) of the pinning prototype at d1476ef,
# with that commit's lab/image-build.sh, tagged localhost/tgos:pin-d1476ef-ra and -rb, compared with each other and with the first build
# localhost/tgos:pin-d1476ef: image id, the last three layers, initramfs-tgos.txt's last line, the sha256 of /usr/lib/modules/*/initramfs.img.
# If the initramfs digests differ: both files unpacked (lsinitrd --unpack in the image), diff -r, the lsinitrd listings compared, and the two
# builds' dracut logs (/usr/share/tgos/build/initramfs-tgos.log) compared. The initramfs files are not kept.
export HOME=/root; set -u; S=/srv/tgos-lab/work/e231-src; SHA=d1476ef4278b03dbe4253516673189795fb90612
EV=/srv/tgos-lab/work/e231-evidence/repro; TMP=/srv/tgos-lab/work/e231-repro-tmp
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! a lab VM runs: the builds wait for it"; exit 1; }
cd $S && [[ "$(git rev-parse HEAD)" == "$SHA" ]] || { echo "!! the worktree is not at $SHA"; exit 1; }
[[ -z "$(git status --porcelain)" ]] && echo "the worktree: $SHA, clean" || { echo "!! the worktree has changes:"; git status --porcelain | head; exit 1; }
mkdir -p $EV/a $EV/b; rm -rf $TMP; mkdir -p $TMP
for x in a b; do
  echo "##### $(date -u +%T) lab/image-build.sh --no-cache --tag localhost/tgos:pin-d1476ef-r$x --evidence $EV/$x"
  s=$(date +%s); bash lab/image-build.sh --no-cache --tag localhost/tgos:pin-d1476ef-r$x --evidence $EV/$x >$EV/$x/build.log 2>&1; rc=$?
  echo "image-build exit $rc after $(( $(date +%s) - s )) s"; tail -5 $EV/$x/build.log
  [[ $rc == 0 ]] || { echo "!! build $x failed"; exit 1; }
done
echo; echo "##### the three images"
for t in pin-d1476ef pin-d1476ef-ra pin-d1476ef-rb; do
  T=localhost/tgos:$t; echo "== $T"
  echo "image id: $(podman image inspect $T --format '{{.Id}}')"
  echo "last three layers:"; podman image inspect --format '{{range .RootFS.Layers}}{{println .}}{{end}}' $T | grep . | tail -3
  podman run --rm --network=none --entrypoint /usr/bin/sh $T -c 'echo "initramfs-tgos.txt: $(tail -n 1 /usr/share/tgos/build/initramfs-tgos.txt)"; sha256sum /usr/lib/modules/*/initramfs.img'
  podman run --rm --network=none --entrypoint /usr/bin/cat $T /usr/share/tgos/build/initramfs-tgos.log >$TMP/$t.dracut.log 2>&1
done | tee $EV/images.txt
n=$(grep -o '^[0-9a-f]\{64\}  /usr/lib/modules' $EV/images.txt | sort -u | wc -l)
echo; if [[ $n == 1 ]]; then echo "RESULT: the same initramfs digest in all three builds"; else
  echo "RESULT: $n different initramfs digests among the three builds"
  for t in pin-d1476ef-ra pin-d1476ef-rb; do
    mkdir -p $TMP/$t
    podman run --rm --network=none -v $TMP/$t:/w:Z --entrypoint /usr/bin/sh localhost/tgos:$t -c 'f=$(ls /usr/lib/modules/*/initramfs.img); lsinitrd "$f" >/w/listing.txt 2>&1; mkdir /w/x && cd /w/x && lsinitrd --unpack "$f" >/dev/null 2>&1; echo "unpacked: $(find /w/x | wc -l) entries"'
  done
  echo "##### diff -r of the two unpacked initramfs (ra, rb)"; diff -rq $TMP/pin-d1476ef-ra/x $TMP/pin-d1476ef-rb/x 2>&1 | sed "s|$TMP/||g" | head -60 | tee $EV/diff-r.txt
  echo "##### the lsinitrd listings (ra, rb): lines that differ"; diff $TMP/pin-d1476ef-ra/listing.txt $TMP/pin-d1476ef-rb/listing.txt | head -60 | tee $EV/diff-listing.txt
  echo "##### the dracut logs (ra, rb): lines that differ"; diff $TMP/pin-d1476ef-ra.dracut.log $TMP/pin-d1476ef-rb.dracut.log | head -40 | tee $EV/diff-dracut-log.txt
fi
echo "##### e231-repro done $(date -u +%T)"
