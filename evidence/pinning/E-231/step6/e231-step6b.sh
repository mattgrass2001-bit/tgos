#!/usr/bin/bash
# E-231 step 6, follow-up on the same fresh install (read-only): what bootc's install did about fs-verity. The raw image of e231-step6.sh,
# kept by a hard link before that script's cleanup, mounted read-only (ro,rescue=nologreplay, a loop with an offset). Recorded:
# the bib build log's lines about bootc's install and fs-verity; the root filesystem's type; the repository config's [ex-integrity];
# FS_IOC_MEASURE_VERITY (read-only) on the config file, on 200 objects and on the deployment's .ostree.cfs. The image is deleted at the end.
export HOME=/root; set +e; set -u
K=/srv/tgos-lab/work/e231-step6-keep; RAW=$K/fresh.raw; MNT=$K/mnt; EV=/srv/tgos-lab/work/e231-evidence/step6
[[ -f $RAW ]] || { echo "!! no $RAW"; exit 1; }
mkdir -p $MNT; trap 'mountpoint -q $MNT && umount $MNT; rm -rf $K; echo "cleanup: $K removed"' EXIT
echo "## 1. the bootc-image-builder log of the qcow2 build: bootc's install and fs-verity"
L=$(grep -o '/srv/tgos-lab/build/logs/bib-qcow2-lab-[0-9TZ]*\.log' $EV/image-iso.log | tail -1); echo "log: ${L:-not named in image-iso.log}"
[[ -n $L && -f $L ]] && { grep -nE "bootc install|to-filesystem|verity|fsverity|composefs" "$L" | cut -c1-240 | head -40; } || ls -t /srv/tgos-lab/build/logs/ | head -3
echo; echo "## 4. the root filesystem"
read -r start size < <(sfdisk -J $RAW | python3 -I -c 'import json,sys; p=max(json.load(sys.stdin)["partitiontable"]["partitions"], key=lambda p: p["size"]); print(p["start"]*512, p["size"]*512)')
blkid -p -O $start -o export $RAW 2>/dev/null | grep -E "^TYPE=" || echo "(blkid could not read the type at offset $start)"
mount -o ro,rescue=nologreplay,loop,offset=$start,sizelimit=$size $RAW $MNT && findmnt -no FSTYPE,OPTIONS $MNT
R=$(ls -d $MNT/*/ostree 2>/dev/null | head -1); R=${R:-$MNT/ostree}; echo "ostree at: ${R#$MNT}"
echo; echo "## 2. the repository config"
cat $R/repo/config
echo; echo "## 3. FS_IOC_MEASURE_VERITY (read-only): the config file, 200 objects, the deployment's .ostree.cfs"
python3 -I - $R <<'PY'
import fcntl, os, random, stat, struct, sys
R = sys.argv[1]
def measure(p):
    try:
        fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError as e: return f"open: {e.strerror}"
    try:
        buf = bytearray(struct.pack("<HH", 0, 64) + bytes(64)); fcntl.ioctl(fd, 0xC0046686, buf, True)
        alg, n = struct.unpack("<HH", buf[:4]); return f"fs-verity (alg {alg}) {buf[4:4+n].hex()[:16]}..."
    except OSError as e: return "ENODATA (no fs-verity)" if e.errno == 61 else f"error {e.errno} {e.strerror}"
    finally: os.close(fd)
print("repo/config:", measure(f"{R}/repo/config"))
objs = []
for d, _, names in os.walk(f"{R}/repo/objects"):
    for n in names:
        p = os.path.join(d, n)
        if stat.S_ISREG(os.lstat(p).st_mode): objs.append(p)
random.seed(231); sample = random.sample(objs, min(200, len(objs)))
res = {}
for p in sample: r = measure(p).split(" ")[0]; res[r] = res.get(r, 0) + 1
print(f"objects: {len(objs)} regular; a sample of {len(sample)}: {res}")
for dep in sorted(os.listdir(f"{R}/deploy/default/deploy")):
    if dep.endswith(".0"): print(f"deploy/{dep}/.ostree.cfs:", measure(f"{R}/deploy/default/deploy/{dep}/.ostree.cfs"))
PY
umount $MNT && echo "unmounted"
echo "##### e231-step6b done $(date -u +%T)"
