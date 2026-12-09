#!/bin/bash
# Round 4b bootpath, DV-R02 support: which crypto/key initcalls does IMA's first PCR 10 extension depend on (besides IMA,
# the TPM drivers and the ones vm_genuine_boots.sh already showed: crypto_sha256_mod_init, ecdh_init, acpi_init)?
# Method: boot Fedora 45's kernel with initcall_blacklist=<name(s)> and read PCR 10 after boot (all zeros = IMA extended
# nothing). Single candidates first, then ALL other built-in crypto/lib-crypto initcalls at once: if IMA still extends
# PCR 10 there, none of that group is a dependency. VIRTUAL TPM; one throwaway VM (2048 MiB, 2 vCPUs), deleted at the end.
# (A first run with 4096 MiB, kept as vm_ima_closure-run1.log, was cut off by a WSL restart: the PC owner lowered WSL's memory
# limit to 8 GB. It had already shown drbg_init on its own not to be a dependency, and cryptomgr_init to stall the kernel.)
# usage (tgos-lab, root): bash vm_ima_closure.sh > vm_ima_closure.log 2>&1
set -u
cd /srv/tgos-lab/repo || exit 1
VM=fix4b-bp-imaclosure
VMDIR=/srv/tgos-lab/vms/$VM
S() { lab/vm-ssh.sh $VM "$@"; }
T() { timeout 8 lab/vm-ssh.sh $VM true 2>/dev/null; }
cleanup() {
  echo "== $(date -Is) stop and delete $VM"
  [ -d "$VMDIR" ] && { lab/vm-stop.sh $VM --force; rm -rf "$VMDIR"; }
  echo "qemu processes of $VM left: $(pgrep -f "tgos-$VM" | wc -l)"
}
trap cleanup EXIT
[ -d "$VMDIR" ] && { lab/vm-stop.sh $VM --force; rm -rf "$VMDIR"; }
lab/vm-create.sh $VM --base Fedora-Cloud-Base-Generic-45-1.4.x86_64.qcow2 --cloud-init --mem 2048 --cpus 2 || exit 1
lab/vm-start.sh $VM --wait-ssh 300 || exit 1
S 'sudo bash -c "command -v tpm2_pcrread >/dev/null || dnf -y -q install tpm2-tools >/dev/null; rpm -q tpm2-tools; uname -r"'
echo "== built-in crypto / lib-crypto / key initcalls of the guest kernel (modules.builtin path -> System.map initcall)"
S 'sudo bash -s' > /tmp/imaclosure.names <<'EOG'
d=/lib/modules/$(uname -r); m=$d/System.map; [ -f $m ] || m=/boot/System.map-$(uname -r)
grep -E '^kernel/(crypto|lib/crypto|arch/x86/crypto|security/keys|drivers/char/hw_random)/' $d/modules.builtin | sed -E 's|.*/||; s/\.ko$//; s/-/_/g' | sort -u | while read -r mod; do
  grep -o -E "__initcall__kmod_${mod}__[0-9]+_[0-9]+_[A-Za-z0-9_]+(early|rootfs|[0-7]s?)\$" $m | sed -E "s/__initcall__kmod_${mod}__[0-9]+_[0-9]+_//; s/(early|rootfs|[0-7]s?)\$//"
done | sort -u
EOG
echo "$(wc -l < /tmp/imaclosure.names) names: $(tr '\n' ' ' < /tmp/imaclosure.names)"
lab/vm-stop.sh $VM --timeout 60; qemu-img snapshot -c clean $VMDIR/disk.qcow2; lab/vm-start.sh $VM --wait-ssh 300 || exit 1
pcr10='TPM2TOOLS_TCTI=device:/dev/tpmrm0 tpm2_pcrread sha256:10 2>&1 | grep "10:"; dmesg | grep -E "ima: |tpm tpm0|TPM" | cut -c1-150 | sort -t] -k2 -u | head -6; echo "IMA list: $(wc -c < /sys/kernel/security/ima/binary_runtime_measurements 2>/dev/null || echo absent) bytes"'
variant() {  # LABEL NAMES(comma list) SECONDS
  echo; echo "== $1: initcall_blacklist=$2" | cut -c1-1500
  [ -n "$2" ] && S "sudo grubby --update-kernel=ALL --args='initcall_blacklist=$2' && sync"
  lab/vm-stop.sh $VM --timeout 60 >/dev/null 2>&1
  local off; off=$(stat -c %s $VMDIR/logs/serial.log)
  lab/vm-start.sh $VM >/dev/null 2>&1
  local up=no end=$((SECONDS + ${3:-90})); while [ $SECONDS -lt $end ]; do T && { up=yes; break; }; sleep 3; done
  if [ $up = yes ]; then
    S "sudo bash -c '$pcr10'"
    [ -n "$2" ] && S "sudo grubby --update-kernel=ALL --remove-args='initcall_blacklist=$2' && sync"
  else
    echo "no ssh within ${3:-90} s (kernel messages from the serial console):"
    tail -c +$((off+1)) $VMDIR/logs/serial.log | LC_ALL=C tr -cd '\11\12\40-\176' | grep -a -E 'ima: |tpm tpm0|TPM|X\.509|Loading of module|Kernel panic|WARNING: ' | cut -c1-150 | sort -t] -k2 -u | head -10
    lab/vm-stop.sh $VM --force >/dev/null 2>&1; qemu-img snapshot -a clean $VMDIR/disk.qcow2; lab/vm-start.sh $VM --wait-ssh 300 >/dev/null 2>&1
  fi
}
variant control ""
variant single crypto_sha1_mod_init
KEYS="asymmetric_key_init|x509_key_init|rsa_init|ecdsa_init|mldsa_init|crypto_sha512_mod_init|sha512_mod_init"
variant "group: every other crypto/key initcall that module signatures do not need" "$(grep -v -x -E "crypto_sha256_mod_init|crypto_sha1_mod_init|ecdh_init|cryptomgr_init|$KEYS" /tmp/imaclosure.names | paste -sd,)"
variant "group: signature verification (modules may fail to load)" "$(grep -x -E "$KEYS" /tmp/imaclosure.names | paste -sd,)"
variant single cryptomgr_init 60
rm -f /tmp/imaclosure.names
echo "== $(date -Is) done"
