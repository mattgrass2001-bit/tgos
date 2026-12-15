#!/usr/bin/env bash
# Creates the VM base-uhid from the 0.1.7 LAB disk image, as lab/image-validate.sh does for tgos-dev: the kernel's key goes into the VM's MokList while it is off, sshd is switched on
# at the first start over the serial console.
cd /work/tgos; export LAB_ROOT=/srv/tgos-lab; source lab/lib.sh
VM=base-uhid; GUID=605dab50-e046-4300-abb6-3dd810dd8b23
set -x
lab/vm-create.sh $VM --base tgos/tgos-45.20261125-tgos.0.1.7-x86_64-LAB.qcow2 --size 64G --mem 3072 --cpus 4 || exit 1
d=$(vm_dir $VM); vars=$(ls "$d"/vars-sb.* | head -1); cp "$vars" "$vars.orig"
virt-fw-vars --input "$vars.orig" --output "$vars" --add-mok $GUID "$LAB_ROOT/keys/akmods-ublue.der" || exit 1
lab/vm-start.sh $VM --sb on --tpm on --iommu on || exit 1
for i in 1 2 3; do
  python3 lab/vm-console.py $VM --timeout 1200 -- 'sudo systemctl enable --now sshd.service' 'systemctl is-active sshd' 2>&1 | tail -4
  for j in $(seq 40); do lab/vm-ssh.sh $VM true >/dev/null 2>&1 && { echo "SSH IS UP $(date -u +%T)"; exit 0; }; sleep 5; done
done
echo "NO SSH"
