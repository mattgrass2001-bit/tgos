#!/usr/bin/bash
# The VM c019-checks: a copy of tgos-dev's snapshot m6-protected-0.1.8 (its disk as an overlay on the same base image, its firmware variables
# and its TPM state as the snapshot captured them), with its own name, folder and ssh port. tgos-dev is not running and is only read.
set -eu
S=/srv/tgos-lab/vms/tgos-dev; D=/srv/tgos-lab/vms/c019-checks; T=m6-protected-0.1.8
pgrep -f "^qemu-system-x86_64 -name tgos-tgos-dev" >/dev/null && { echo "!! tgos-dev runs"; exit 1; }
[[ ! -e $D ]] || { echo "!! $D exists"; exit 1; }
B=$(qemu-img info --output=json $S/disk.qcow2 | python3 -I -c 'import json,sys; print(json.load(sys.stdin)["full-backing-filename"])')
mkdir -p $D/run $D/logs $D/snapshots
s=$(date +%s); qemu-img convert -O qcow2 -B "$B" -F qcow2 -l snapshot.name=$T $S/disk.qcow2 $D/disk.qcow2; echo "disk copied in $(( $(date +%s) - s )) s"
cp $S/snapshots/$T/vars-*.qcow2 $D/; tar -C $D -xf $S/snapshots/$T/tpm.tar
sed -e 's/^NAME=.*/NAME=c019-checks/' -e 's/^SSH_PORT=.*/SSH_PORT=2240/' -e "s/^CREATED=.*/CREATED=$(date -Is) (a copy of tgos-dev's snapshot $T)/" $S/vm.conf >$D/vm.conf
qemu-img info $D/disk.qcow2 | grep -E "backing file:|virtual size|disk size"; ls $D; cat $D/vm.conf
echo "##### c019-make done $(date -u +%T)"
