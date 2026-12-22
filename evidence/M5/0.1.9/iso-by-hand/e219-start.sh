#!/usr/bin/bash
# 0.1.9: one installation by hand from the release run's interactive installer ISO (VIRTUAL), as E-208 did for 0.1.8. First the ISO in four
# parts under 2 GiB (iso-parts.sh, /srv/tgos-lab/release/0.1.9), then the four parts joined into a copy of our own, whose SHA-256 must be the
# ISO's: the VM starts from that copy, so nothing of ours reads or writes the run's file again. A fresh VM `iso-hand-019`: one empty 64 GB disk,
# 4 GB of memory, Secure Boot on with Microsoft's keys only, a new software TPM, an emulated IOMMU, a USB tablet for lab/vm-display.py.
# A generated password for the installer's user page goes into $W/password (0600); it is typed with `vm-display.py typefile` and never printed.
set -euo pipefail; export HOME=/root
SRC=/srv/tgos-lab/work/rel019c4-run-src; cd $SRC; source lab/lib.sh; set +e; set -euo pipefail
VM=iso-hand-019; W=/srv/tgos-lab/work/iso-hand-019; IMG=/srv/tgos-lab/images/tgos; OUT=/srv/tgos-lab/release/0.1.9
ISO=$(ls -t $IMG/tgos-*-tgos.0.1.9-x86_64-installer.iso | head -1); N=$(basename $ISO)
[[ -s $ISO.sha256 ]] || { echo "!! no $ISO.sha256: step 3 has not finished the ISO"; exit 1; }
mkdir -p $W/pictures; chmod 700 $W
echo "##### $(date -u +%T) ISO $N: $(stat -c %s $ISO) bytes, made $(date -u -r $ISO +%FT%TZ); its own .sha256: $(cut -d' ' -f1 $ISO.sha256)"
grep -h "$N" $SRC/evidence/M4/0.1.9/iso/artifacts.txt $SRC/evidence/M4/artifacts.txt 2>/dev/null | tail -2
SRC=$IMG OUT=$OUT bash /srv/tgos-lab/run/iso-parts.sh
cat $OUT/$N.part1 $OUT/$N.part2 $OUT/$N.part3 $OUT/$N.part4 > $W/$N; chmod 444 $W/$N
j=$(sha256sum $W/$N | cut -d' ' -f1); echo "joined copy $W/$N: $(stat -c %s $W/$N) bytes, sha256 $j"
[[ "$j" == "$(cut -d' ' -f1 $ISO.sha256)" && "$j" == "$(grep " $N\$" $OUT/SHA256SUMS | cut -d' ' -f1)" ]] || { echo "!! the joined copy differs"; exit 1; }
echo "the joined copy is the ISO (sha256 equal to $N.sha256 and to SHA256SUMS)"
[[ ! -d "$(vm_dir $VM)" ]] || { echo "!! VM $VM exists already"; exit 1; }
[[ -s $W/password ]] || python3 -I -c 'import secrets, string; print("Tg" + "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(14)) + "7")' >$W/password
chmod 600 $W/password
lab/vm-create.sh $VM --size 64G --mem 4096 --cpus 4
lab/vm-start.sh $VM --sb on --tpm on --iommu on --cdrom "$W/$N" --extra "-device qemu-xhci -device usb-tablet"
echo "##### $(date -u +%T) started"
