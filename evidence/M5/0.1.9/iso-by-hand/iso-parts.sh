#!/usr/bin/bash
# The interactive installer ISO of the release run (candidate 4), in four parts under 2 GiB for a GitHub release (NAME.part1 .. NAME.part4,
# as `split -n 4` cut 0.1.8's in three), with the SHA-256 of the ISO and of each part. Nothing is uploaded. Read-only on the ISO.
set -euo pipefail
SRC=${SRC:-/srv/tgos-lab/images/tgos}; OUT=${OUT:-/srv/tgos-lab/release/0.1.9}
ISO=$(ls -t $SRC/tgos-*-tgos.0.1.9-x86_64-installer.iso | head -1); N=$(basename $ISO)
mkdir -p $OUT; echo "ISO: $ISO ($(stat -c %s $ISO) bytes, $(date -u -r $ISO +%FT%TZ))"
grep -h "$N" $SRC/SHA256SUMS $ISO.sha256 2>/dev/null | head -2
cd $OUT && rm -f $N.part*; split -n 4 --numeric-suffixes=1 -a 1 $ISO $N.part
ls -l $N.part*; for p in $N.part*; do s=$(stat -c %s $p); (( s < 2147483648 )) || { echo "!! $p is 2 GiB or more"; exit 1; }; done
sha256sum $ISO | sed "s#  $ISO#  $N#" > SHA256SUMS; sha256sum $N.part* >> SHA256SUMS; cat SHA256SUMS
cat $N.part1 $N.part2 $N.part3 $N.part4 | sha256sum | sed "s/-$/(the four parts joined)/"
echo "##### iso-parts done $(date -u +%T)"
