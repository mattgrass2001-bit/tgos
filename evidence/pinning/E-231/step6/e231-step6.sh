#!/usr/bin/bash
# E-231 step 6 (the research note's question 2): do two machines that deploy the same pinning image get the same .ostree.cfs?
# Fresh side (a lab install to a disk image): the lab's own bootc-image-builder path (dev's lab/image-iso.sh --qcow2, btrfs, as the lab
# VMs were made) installs localhost/tgos:pin-d1476ef into a new folder; the qcow2 is converted to a sparse raw file and its btrfs root is
# mounted read-only through a loop with an offset (ro,rescue=nologreplay): nothing is written to it, and no host disk is named.
# Updated side (VIRTUAL): tgos-dev from the offline snapshot e231-migrated (the switch of 0.1.8 to tgos:e231, then case B), started; the
# booted e231 deployment's .ostree.cfs is copied out over ssh. For both: the deployment's commit checksum, sha256 of .ostree.cfs, the
# commit's metadata keys (ostree show), and composefs-info dump, diffed. The images and copies are deleted at the end.
export HOME=/root; set +e; set -u
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144
W=/srv/tgos-lab/work/e231-step6; EV=/srv/tgos-lab/work/e231-evidence/step6; S=/srv/tgos-lab/work/e231-src; IMG=localhost/tgos:pin-d1476ef
VM=tgos-dev; SNAP=e231-migrated; MNT=$W/mnt
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! a lab VM runs"; exit 1; }
f=$(df -BG --output=avail /srv | tail -1 | tr -dc 0-9); echo "free on /srv: $f GB"; [[ $f -ge 80 ]] || { echo "!! less than 80 GB free"; exit 1; }
[[ -e $W ]] && { echo "!! $W exists from an earlier run"; exit 1; }
mkdir -p $W/out $MNT $EV
cleanup() { mountpoint -q $MNT && umount $MNT; cd /srv/tgos-lab/work/dev-checkout && lab/vm-stop.sh "$VM" >/dev/null 2>&1; rm -rf $W; echo "cleanup: $W removed"; }
trap 'echo "STOPPED EARLY"; cleanup' EXIT

# The prototype's own lab/image-iso.sh (d1476ef) has no --out and would write into the released 0.1.8 folder; dev's (750f390) has --out,
# its release guard, and EVID for the evidence folder. Its qcow2 type is bootc-image-builder's install of the image, which the TGOS
# scripts do not change apart from the lab login.
step "fresh: EVID=$EV/image-iso-evidence lab/image-iso.sh --qcow2 --image $IMG --out $W/out (dev's lab script at $(git -C /srv/tgos-lab/work/dev-checkout rev-parse --short HEAD))"
cd /srv/tgos-lab/work/dev-checkout && s=$(date +%s) && EVID=$EV/image-iso-evidence bash lab/image-iso.sh --qcow2 --image $IMG --out $W/out >$EV/image-iso.log 2>&1; rc=$?
echo "image-iso exit $rc after $(( $(date +%s) - s )) s"; tail -5 $EV/image-iso.log
Q=$(ls $W/out/*.qcow2 2>/dev/null | head -1); [[ $rc == 0 && -f $Q ]] || { echo "!! no qcow2"; exit 1; }
qemu-img convert -O raw "$Q" $W/fresh.raw && rm -f "$Q" && echo "raw: $(du -h --apparent-size $W/fresh.raw | cut -f1) apparent, $(du -h $W/fresh.raw | cut -f1) used"
sfdisk -J $W/fresh.raw | tee $EV/fresh-partitions.json | python3 -I -c 'import json,sys; [print(p["node"].split("/")[-1], p["start"], p["size"], p.get("type"), p.get("name","")) for p in json.load(sys.stdin)["partitiontable"]["partitions"]]'
read -r start size < <(sfdisk -J $W/fresh.raw | python3 -I -c 'import json,sys; p=max(json.load(sys.stdin)["partitiontable"]["partitions"], key=lambda p: p["size"]); print(p["start"]*512, p["size"]*512)')
mount -o ro,rescue=nologreplay,loop,offset=$start,sizelimit=$size $W/fresh.raw $MNT && echo "mounted read-only: $(findmnt -no FSTYPE,OPTIONS $MNT)" || { echo "!! mount failed"; exit 1; }
R=$(ls -d $MNT/*/ostree 2>/dev/null | head -1); R=${R:-$MNT/ostree}; echo "ostree at: ${R#$MNT}"
{ echo "## the fresh install's deployments (folder names: <commit>.<serial>)"; ls $R/deploy/default/deploy/ | grep -v origin
  for d in $R/deploy/default/deploy/*.0; do echo "## $(basename $d)"; sha256sum $d/.ostree.cfs | sed "s|$MNT||"; stat -c "size %s" $d/.ostree.cfs; cat $d.origin 2>/dev/null; done
} | tee $EV/fresh-deployment.txt
FC=$(ls $R/deploy/default/deploy/ | grep '\.0$' | head -1); FC=${FC%.0}; cp $R/deploy/default/deploy/$FC.0/.ostree.cfs $W/fresh.cfs
podman run --rm --network=none -v $R/repo:/repo:ro --entrypoint sh $IMG -c "ostree show --repo=/repo $FC; echo '## metadata keys:'; ostree show --repo=/repo --list-metadata-keys $FC; ostree show --repo=/repo --print-metadata-key=ostree.composefs.digest.v0 --print-hex $FC 2>&1" >$EV/fresh-commit.txt 2>&1; cat $EV/fresh-commit.txt | cut -c1-200
umount $MNT && echo "unmounted"

step "updated (VIRTUAL): tgos-dev from $SNAP, the booted e231 deployment's .ostree.cfs"
cd /srv/tgos-lab/work/dev-checkout && source lab/lib.sh && set +e
lab/vm-snapshot.sh "$VM" revert "$SNAP" 2>&1 | tail -1
lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
lab/vm-ssh.sh "$VM" 'timeout 300 systemctl is-system-running --wait; b=$(sudo ostree admin --print-current-dir); echo "## $(basename $b)"; sudo sha256sum $b/.ostree.cfs; sudo stat -c "size %s" $b/.ostree.cfs; sudo cat $b.origin; c=$(basename $b); c=${c%.0}; sudo ostree show $c; echo "## metadata keys:"; sudo ostree show --list-metadata-keys $c; sudo ostree show --print-metadata-key=ostree.composefs.digest.v0 --print-hex $c 2>&1' 2>&1 | tee $EV/updated-deployment.txt | cut -c1-200
UC=$(grep -m1 '^## ' $EV/updated-deployment.txt | cut -c4-); UC=${UC%.0}
lab/vm-ssh.sh "$VM" "sudo cat /ostree/deploy/default/deploy/$UC.0/.ostree.cfs" > $W/updated.cfs 2>/dev/null; echo "copied: $(sha256sum $W/updated.cfs)"
lab/vm-stop.sh "$VM" 2>&1 | tail -1

step "the comparison"
echo "commit: fresh $FC, updated $UC: $([[ $FC == $UC ]] && echo same || echo different)"
echo "cfs: fresh $(sha256sum < $W/fresh.cfs | cut -c1-64), updated $(sha256sum < $W/updated.cfs | cut -c1-64): $(cmp -s $W/fresh.cfs $W/updated.cfs && echo same || echo different)"
for x in fresh updated; do podman run --rm --network=none -v $W:/w:ro --entrypoint composefs-info $IMG dump /w/$x.cfs > $W/$x.dump 2>&1; echo "$x dump: $(wc -l < $W/$x.dump) entries"; done
diff $W/fresh.dump $W/updated.dump > $EV/dump-diff.txt; echo "dump diff: $(grep -c '^[<>]' $EV/dump-diff.txt) lines differ"; head -20 $EV/dump-diff.txt | cut -c1-240
python3 -I - $W/fresh.dump $W/updated.dump <<'PY' | tee $EV/dump-diff-summary.txt
import sys
def load(p):
    d = {}
    for l in open(p, errors="replace"):
        f = l.rstrip("\n").split(" ")
        if f and f[0]: d[f[0]] = f
    return d
a, b = load(sys.argv[1]), load(sys.argv[2])
print("paths only in the fresh image:", len(set(a) - set(b)), sorted(set(a) - set(b))[:10])
print("paths only in the updated image:", len(set(b) - set(a)), sorted(set(b) - set(a))[:10])
names = ["path", "size", "mode", "nlink", "uid", "gid", "rdev", "mtime", "payload", "content", "digest", "xattrs"]
kinds = {}
for p in set(a) & set(b):
    for i, (x, y) in enumerate(zip(a[p], b[p])):
        if x != y:
            k = names[i] if i < len(names) else "xattrs"; kinds.setdefault(k, []).append(p)
for k, ps in sorted(kinds.items()): print(f"field {k}: differs for {len(ps)} paths, e.g. {sorted(ps)[:5]}")
order_a = [p for p in a if p in b]; order_b = [p for p in b if p in a]
print("order of the common paths in the dumps: " + ("same" if order_a == order_b else "different"))
PY
trap - EXIT; cleanup
echo "##### e231-step6 done $(date -u +%T)"
