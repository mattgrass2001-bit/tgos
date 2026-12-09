#!/bin/bash
# Round 4b bootpath: genuine boots for M1 (shim's MokPolicy in PCR 14) and DV-R02 support (what a blacklisted initcall
# really switches off). VIRTUAL: OVMF Secure Boot + swtpm, QEMU intel-iommu. One throwaway VM, fix4b-bp-mokpolicy (overlay
# on the verified Fedora 45 cloud base, 4096 MiB, 2 vCPUs), deleted at the end.
#
# Part M: shim's MOK state variables are boot-services-only (mok.c: yes_attr NV|BS, no_attr RT), so neither mokutil nor the
# OS can create MokPolicy. They are written into THIS VM's own OVMF variable store while it is off (virt-fw-vars), never
# into any host firmware. shim-x64 16.1-7, GRUB and the kernel are Fedora's signed originals.
# Part I: initcall_blacklist= variants of the guest's own boot entry (grubby). The guest kernel is Fedora's 7.2.11, not the
# TGOS kernel: the names are checked in its System.map first, the TGOS kernel's in initcall_classification.py.
# usage (tgos-lab, root): bash vm_genuine_boots.sh > vm_genuine_boots.log 2>&1
set -u
cd /srv/tgos-lab/repo || exit 1
VM=fix4b-bp-mokpolicy
VMDIR=/srv/tgos-lab/vms/$VM
OUT=/srv/tgos-lab/r4b-bootpath/vm2
GUID=605dab50-e046-4300-abb6-3dd810dd8b23
rm -rf "$OUT"; mkdir -p "$OUT"
S() { lab/vm-ssh.sh $VM "$@"; }
T() { timeout 8 lab/vm-ssh.sh $VM true 2>/dev/null; }
cleanup() {
  echo "== $(date -Is) stop and delete $VM"
  [ -d "$VMDIR" ] && { lab/vm-stop.sh $VM --timeout 30; rm -rf "$VMDIR"; }
  echo "VM directories left: $(ls /srv/tgos-lab/vms/ | tr '\n' ' ')"
  echo "qemu processes of $VM left: $(pgrep -f "tgos-$VM" | wc -l)"
}
trap cleanup EXIT
echo "== $(date -Is) other VMs running: $(pgrep -a qemu-system | grep -o 'name tgos-[a-z0-9-]*' | tr '\n' ' ')"
[ -d "$VMDIR" ] && { lab/vm-stop.sh $VM --force; rm -rf "$VMDIR"; }
lab/vm-create.sh $VM --base Fedora-Cloud-Base-Generic-45-1.4.x86_64.qcow2 --cloud-init --mem 4096 --cpus 2 || exit 1
lab/vm-start.sh $VM --wait-ssh 300 || exit 1
VARS=$(ls $VMDIR/vars-sb.* | head -1)
echo "== guest facts (first boot, none of the variables set)"
S 'sudo bash -c "rpm -q shim-x64 grub2-efi-x64 kernel-core mokutil; mokutil --sb-state; sha256sum /boot/efi/EFI/fedora/shimx64.efi; cat /proc/cmdline; echo mokutil mentions MokPolicy: \$(grep -c MokPolicy /usr/bin/mokutil); ls /sys/firmware/efi/mok-variables | tr \"\\n\" \" \""'; echo

# ---- part M ---------------------------------------------------------------------------------------------------------
boot_vars() {  # LABEL NAME=HEX ... : exactly these shim state variables, then a boot and a full capture
  local label=$1; shift
  echo; echo "== M/$label: boot with ${*:-no variable} (attributes NV|BS)"
  lab/vm-stop.sh $VM --timeout 60 || return 1
  local v; for v in MokPolicy MokSBState MokListTrusted; do virt-fw-vars -l ERROR --inplace "$VARS" -d $v >/dev/null 2>&1; done
  if [ $# -gt 0 ]; then
    python3 - "$GUID" "$@" > "$OUT/$label.json" <<'PY'
import json, sys
guid = sys.argv[1]
print(json.dumps({"version": 2, "variables": [{"name": a.split("=")[0], "guid": guid, "attr": 3, "data": a.split("=")[1]}
                                              for a in sys.argv[2:]]}))
PY
    virt-fw-vars -l ERROR --inplace "$VARS" --set-json "$OUT/$label.json" || return 1
  fi
  echo "variable store: $(virt-fw-vars -l ERROR -i "$VARS" -p 2>/dev/null | grep -E '^Mok' | tr -s ' ' | tr '\n' ';')"
  local off; off=$(stat -c %s $VMDIR/logs/serial.log)
  lab/vm-start.sh $VM --wait-ssh 300 || { echo "no ssh"; tail -c +$((off+1)) $VMDIR/logs/serial.log | LC_ALL=C tr -cd '\12\40-\176' | tail -15; return 1; }
  tail -c +$((off+1)) $VMDIR/logs/serial.log | LC_ALL=C sed 's/\x1b\[[0-9;?]*[A-Za-z]//g' | LC_ALL=C tr -cd '\11\12\15\40-\176' > "$OUT/$label.serial.txt"
  echo "serial: $(grep -a -i -o -E 'Booting in insecure mode|Section [0-9]+ is writable and executable' "$OUT/$label.serial.txt" | sort | uniq -c | tr '\n' ';')"
  lab/vm-ssh.sh $VM 'sudo bash -s' < lab/guest/capture-vectors.sh > "$OUT/$label.capture.log" 2>&1 || { tail -5 "$OUT/$label.capture.log"; return 1; }
  mkdir -p "$OUT/$label"; lab/vm-ssh.sh $VM 'sudo tar -C /tmp/tgos-vectors -cf - .' | tar -C "$OUT/$label" -xf -
  echo "captured: $(ls "$OUT/$label" | wc -l) files, tpm2_checkquote $(cat "$OUT/$label/checkquote.result"); shim's mirrors: $(cd "$OUT/$label/mok" && for f in MokPolicyRT MokSBStateRT MokListTrustedRT; do [ -f $f ] && echo -n "$f=$(od -An -tx1 $f | tr -d ' ') "; done)"
  PYTHONPATH=src python3 -B - "$OUT/$label" <<'PY'
import hashlib, sys
from pathlib import Path
from tgos.eventlog import tcg, uefi
from tgos.policy import measured
d = Path(sys.argv[1])
log = tcg.parse((d / "eventlog.bin").read_bytes())
names = {hashlib.sha256(bytes([v])).digest(): f"= SHA-256(0x{v:02x})" for v in range(256)}
for e in log.events:
    if e.pcr == 14 or (e.pcr == 7 and isinstance(e.decoded, uefi.VariableData) and e.decoded.name.startswith("Mok")):
        sha = e.digests.get("sha256", b"")
        what = e.decoded.name if isinstance(e.decoded, uefi.VariableData) else e.text()
        print(f"  #{e.index} PCR {e.pcr} {e.type_name} '{what}' {sha.hex()[:16]}... {names.get(sha, '')}")
pcr = {p: v.hex() for p, v in log.replay("sha256").items()}
import re
text = (d / "pcrs.yaml").read_text()
got = re.findall(r"^\s+(\d+)\s*:\s*0x([0-9A-Fa-f]{64})$", text, re.M)
tpm = {int(p): v.lower() for p, v in got}
print("  event log replay equals the TPM's PCR 7 and 14:", pcr[7] == tpm[7] and pcr[14] == tpm[14])
mb = measured.interpret(log)
print("  measured.interpret: anomalies", mb.anomalies, "mok_policy", mb.mok_policy)
PY
}
boot_vars mokpolicy01 MokPolicy=01 || exit 1
boot_vars mokpolicy00 MokPolicy=00
boot_vars untrusted MokListTrusted=01 MokPolicy=01
boot_vars insecure MokSBState=01 MokPolicy=01

# ---- part I ---------------------------------------------------------------------------------------------------------
echo; echo "== I: remove the variables, power off, snapshot the disk"
lab/vm-stop.sh $VM --timeout 60
for v in MokPolicy MokSBState MokListTrusted; do virt-fw-vars -l ERROR --inplace "$VARS" -d $v >/dev/null 2>&1; done
qemu-img snapshot -c clean $VMDIR/disk.qcow2 && lab/vm-start.sh $VM --wait-ssh 300 || exit 1
echo "== names in the guest kernel's System.map (the function and, if it is one, its initcall entry)"
S 'sudo bash -s' <<'EOF'
m=/lib/modules/$(uname -r)/System.map; [ -f $m ] || m=/boot/System.map-$(uname -r)
for f in kexec_core_sysctl_init printk_late_init bpf_syscall_sysctl_init init_events_core_sysctls yama_init pci_iommu_init crypto_sha256_mod_init crypto_sha1_mod_init ecdh_init acpi_init init_ima security_initcall_late; do
  echo "$f: $(grep -c -E " $f\$" $m) function(s); initcall: $(grep -o -E "__initcall__kmod_[A-Za-z0-9_]*_${f}(early|rootfs|[0-7]s?)\$" $m | tr '\n' ' ')"
done
EOF
FACTS='echo "cmdline: $(cat /proc/cmdline)"; echo "dmesg: "; dmesg | grep -E "blacklisting initcall|initcall .* blacklisted|Failed to set sysctl|ima: |IMA|DMAR: Intel|tpm" | cut -c1-200 | head -30
for k in kexec_load_disabled kptr_restrict dmesg_restrict unprivileged_bpf_disabled perf_event_paranoid yama/ptrace_scope; do echo "  /proc/sys/kernel/$k: $(cat /proc/sys/kernel/$k 2>/dev/null || echo ABSENT)"; done
echo "  IOMMU groups: $(ls /sys/kernel/iommu_groups 2>/dev/null | wc -l); /sys/kernel/security/ima: $([ -d /sys/kernel/security/ima ] && wc -c < /sys/kernel/security/ima/binary_runtime_measurements || echo ABSENT); /dev/tpm0: $([ -e /dev/tpm0 ] && echo present || echo ABSENT)"
[ -e /dev/tpm0 ] && { TPM2TOOLS_TCTI=device:/dev/tpmrm0 tpm2_pcrread sha256:8,10 2>&1 | grep -E ":"; }'
variant() {  # LABEL SECONDS ARGS
  local label=$1 wait=$2 args=$3
  echo; echo "== I/$label: $args"
  S "sudo grubby --update-kernel=ALL --args='$args' && sync" || { echo "grubby failed"; return 1; }
  lab/vm-stop.sh $VM --timeout 60
  local off; off=$(stat -c %s $VMDIR/logs/serial.log)
  lab/vm-start.sh $VM || return 1
  local i up=no; for ((i = 0; i < wait; i += 3)); do T && { up=yes; break; }; sleep 3; done
  tail -c +$((off+1)) $VMDIR/logs/serial.log | LC_ALL=C sed 's/\x1b\[[0-9;?]*[A-Za-z]//g' | LC_ALL=C tr -cd '\11\12\15\40-\176' > "$OUT/I-$label.serial.txt"
  if [ $up = yes ]; then
    S "sudo bash -c '$FACTS'"
    S "sudo grubby --update-kernel=ALL --remove-args='$args' && sync"
  else
    echo "no ssh within ${wait}s; kernel messages on the serial console:"
    grep -a -E "blacklisting initcall|initcall .* blacklisted|Failed to set sysctl|ima: |tpm|TPM|Kernel panic|emergency|X\.509|Loading of" "$OUT/I-$label.serial.txt" | cut -c1-180 | head -20
    lab/vm-stop.sh $VM --force; qemu-img snapshot -a clean $VMDIR/disk.qcow2 && lab/vm-start.sh $VM --wait-ssh 300
  fi
}
M6="sysctl.kernel.kexec_load_disabled=1 sysctl.kernel.kptr_restrict=2 sysctl.kernel.dmesg_restrict=1 sysctl.kernel.unprivileged_bpf_disabled=1 sysctl.kernel.perf_event_paranoid=2 sysctl.kernel.yama.ptrace_scope=1"
variant control 120 "$M6 intel_iommu=on"
variant sysctls 120 "initcall_blacklist=kexec_core_sysctl_init,printk_late_init,bpf_syscall_sysctl_init,init_events_core_sysctls,yama_init,yama_init_sysctl $M6 intel_iommu=on"
variant iommu 120 "initcall_blacklist=pci_iommu_init intel_iommu=on"
variant ecdh 120 "initcall_blacklist=ecdh_init"
variant sha256 75 "initcall_blacklist=crypto_sha256_mod_init"
variant acpi 75 "initcall_blacklist=acpi_init"
echo "== $(date -Is) done"
