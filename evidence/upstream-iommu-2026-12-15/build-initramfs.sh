#!/bin/sh
# build-initramfs.sh TEST OUT.cpio.gz: an initramfs whose /init is tests/header.sh followed by tests/TEST.sh.
# Needs a static busybox (Ubuntu: busybox-static) and a C compiler for dropcap.c.
set -e
HERE=$(cd "$(dirname "$0")" && pwd); T=$1; OUT=$(realpath "$2"); D=$(mktemp -d)
mkdir -p $D/bin $D/dev $D/proc $D/sys $D/tmp
cp /bin/busybox $D/bin/busybox
gcc -static -O2 -o $D/bin/dropcap "$HERE/dropcap.c"
cat "$HERE/tests/header.sh" "$HERE/tests/$T.sh" > $D/init; chmod +x $D/init
(cd $D && find . | cpio -o -H newc --quiet | gzip -9) > "$OUT"
rm -rf $D
