#!/usr/bin/bash
# HANDOFF 8 (a), part 1: VM tgos-mok installed from the release run's LAB-unattended ISO, as lab/image-install-test.sh does for tgos-iso
# (Secure Boot on, Microsoft keys only, no MOK, vTPM, vIOMMU), and left powered off before its first start from disk (the blue screen).
set -euo pipefail; cd /work/tgos; source lab/lib.sh
VM=tgos-mok
ISO=$(ls -t "$LAB_IMAGES"/tgos/*-tgos.0.1.8-x86_64-LAB-unattended.iso | head -1)
echo "ISO: $ISO, sha256 $(cut -d' ' -f1 "$ISO.sha256" 2>/dev/null || sha256sum "$ISO" | cut -d' ' -f1)"
if [[ -d "$(vm_dir $VM)" ]]; then lab/vm-stop.sh $VM --force >/dev/null 2>&1 || true; rm -rf "$(vm_dir $VM)"; fi
lab/vm-create.sh $VM --size 64G --mem 6144 --cpus 4
t0=$SECONDS
lab/vm-start.sh $VM --sb on --tpm on --iommu on --cdrom "$ISO"
while pgrep -f "process=tgos-$VM" >/dev/null && (( SECONDS - t0 < 3600 )); do sleep 10; done
pgrep -f "process=tgos-$VM" >/dev/null && { echo "installer still running after 60 min"; lab/vm-stop.sh $VM --force; exit 1; }
echo "installer powered the VM off after $((SECONDS - t0)) s"
sed 's/\x1b\[[0-9;?]*[A-Za-z]//g' "$(vm_dir $VM)/logs/serial.log" | tr -d '\r' | grep -a -E 'TGOS:' | tail -12 || true
