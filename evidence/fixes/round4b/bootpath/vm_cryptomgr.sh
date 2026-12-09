#!/bin/bash
# Round 4b bootpath, addendum to vm_ima_closure.sh: initcall_blacklist=cryptomgr_init only stalls the boot (every crypto API
# lookup waits 60 s for a self-test that nobody runs). Given time, does the guest come up, and with which PCR 10?
# VIRTUAL TPM; throwaway VM (2048 MiB, 2 vCPUs), deleted at the end. usage: bash vm_cryptomgr.sh > vm_cryptomgr.log 2>&1
set -u
cd /srv/tgos-lab/repo || exit 1
VM=fix4b-bp-cryptomgr; VMDIR=/srv/tgos-lab/vms/$VM
trap 'lab/vm-stop.sh $VM --force; rm -rf "$VMDIR"; echo "deleted; qemu processes left: $(pgrep -f "tgos-$VM" | wc -l)"' EXIT
[ -d "$VMDIR" ] && { lab/vm-stop.sh $VM --force; rm -rf "$VMDIR"; }
lab/vm-create.sh $VM --base Fedora-Cloud-Base-Generic-45-1.4.x86_64.qcow2 --cloud-init --mem 2048 --cpus 2 || exit 1
lab/vm-start.sh $VM --wait-ssh 300 || exit 1
lab/vm-ssh.sh $VM 'sudo bash -c "dnf -y -q install tpm2-tools >/dev/null; rpm -q tpm2-tools kernel-core; grubby --update-kernel=ALL --args=initcall_blacklist=cryptomgr_init && sync"'
lab/vm-stop.sh $VM --timeout 60
off=$(stat -c %s $VMDIR/logs/serial.log); lab/vm-start.sh $VM
start=$SECONDS up=no
while [ $((SECONDS - start)) -lt 840 ]; do timeout 8 lab/vm-ssh.sh $VM true 2>/dev/null && { up=yes; break; }; sleep 10; done
echo "== after $((SECONDS - start)) s: ssh $up; serial console:"
tail -c +$((off+1)) $VMDIR/logs/serial.log | LC_ALL=C tr -cd '\11\12\40-\176' | grep -a -E 'initcall cryptomgr|crypto_larval_wait|ima: |tpm tpm0|Can not allocate|reason: ' | cut -c1-170 | head -15
[ $up = yes ] && lab/vm-ssh.sh $VM 'sudo bash -c "uptime -p; TPM2TOOLS_TCTI=device:/dev/tpmrm0 tpm2_pcrread sha256:10 | grep 10:; dmesg | grep -E \"ima: |tpm tpm0\" | sort -t] -k2 -u | head -5; ls /sys/kernel/security/ima 2>&1 | head -2"'
echo "== $(date -Is) done"
