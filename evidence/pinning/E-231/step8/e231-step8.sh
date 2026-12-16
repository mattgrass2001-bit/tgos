#!/usr/bin/bash
# E-231 step 8 (VIRTUAL, the lab VM's software TPM only): does a protected start with systemd.tpm2_measured_os=1 create persistent TPM
# objects? systemd 262's systemd-tpm2-setup-early.service and systemd-tpm2-setup.service carry ConditionSecurity=measured-os.
#   1. tgos-dev from e231-migrated (its TPM state is restored with the disk), the General entry chosen in GRUB's menu: the TPM's
#      persistent handles and NV indexes, /var/lib/systemd/tpm2-srk-public-key.*
#   2. a restart into the default entry, e231's protected one: the same, the units' journal (initrd and after), their unit files
#   3. for comparison, a start of m6-protected-0.1.8 (0.1.8's protected entry, without the word): the same three
export HOME=/root; cd /srv/tgos-lab/work/dev-checkout; source lab/lib.sh; set +e; set -u
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144
VM=tgos-dev; EV=/srv/tgos-lab/work/e231-evidence/step8; SER=$LAB_VMS/$VM/logs/serial.log; D="python3 lab/vm-display.py $VM"
mkdir -p $EV
gssh() { lab/vm-ssh.sh "$VM" "$@"; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
bootid() { gssh 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null; }
wait_new_boot() { local b; for _ in $(seq ${2:-120}); do b=$(bootid) && [[ -n $b && $b != "$1" ]] && return 0; sleep 5; done; return 1; }
mark() { stat -c %s "$SER"; }
console_since() { tail -c +$(( $1 + 1 )) "$SER" | sed 's/\x1b\[[0-9;?]*[A-Za-z]//g; s/\x1b\][^\x1b\x07]*\(\x07\|\x1b\\\)//g' | tr -d '\r'; }
state() {  # LABEL: the TPM's persistent handles and NV indexes, the SRK public key files, the entry
  gssh 'echo "entry: $(grep -o "tgos.mode=[a-z]*" /proc/cmdline) $(tr " " "\n" </proc/cmdline | grep -E "^systemd.tpm2_measured_os=")"
    echo "## tpm2_getcap handles-persistent"; sudo tpm2_getcap handles-persistent 2>&1
    echo "## tpm2_getcap handles-nv-index"; sudo tpm2_getcap handles-nv-index 2>&1
    echo "## ls -l /var/lib/systemd/tpm2-srk-public-key.*"; ls -l /var/lib/systemd/tpm2-srk-public-key.* 2>&1
    echo "## /run/systemd/tpm2-srk-public-key.*"; ls -l /run/systemd/tpm2-srk-public-key.* 2>&1' 2>&1 | tee $EV/$1.txt
}
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! another lab VM runs"; exit 1; }
trap 'echo; echo "STOPPED EARLY"; lab/vm-stop.sh "$VM" 2>&1 | tail -1' EXIT

step "1. e231-migrated, the General entry chosen in GRUB's menu"
lab/vm-stop.sh "$VM" >/dev/null 2>&1 || true
lab/vm-snapshot.sh "$VM" revert e231-migrated 2>&1 | tail -1; [[ ${PIPESTATUS[0]} == 0 ]] || exit 1
M=$(mark); lab/vm-start.sh "$VM" --sb on --tpm on --iommu on 2>&1 | tail -1
for _ in $(seq 240); do console_since "$M" | sed -n '/BdsDxe: starting/,$p' | grep -q "Press enter to boot" && break; sleep 0.5; done
console_since "$M" | grep -q "Press enter to boot" || { echo "!! no GRUB menu"; exit 1; }
$D key down wait 0.3 key down wait 0.3 key down wait 0.5 shot $EV/1-menu-general-selected.png key ret | tail -2
for _ in $(seq 120); do gssh true >/dev/null 2>&1 && break; sleep 5; done
gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
state 1-general-e231
grep -q 'tgos.mode=general' $EV/1-general-e231.txt || { echo "!! not the General start (see the picture)"; exit 1; }

step "2. a restart into the default entry, e231's protected one"
b0=$(bootid); gssh 'sudo systemctl reboot' >/dev/null 2>&1
wait_new_boot "$b0" 120 || { echo "!! no new start"; exit 1; }
gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
state 2-protected-e231
grep -q 'tgos.mode=protected' $EV/2-protected-e231.txt || { echo "!! not the protected start"; exit 1; }
gssh 'echo "## journalctl -b -o short-monotonic -u systemd-tpm2-setup-early -u systemd-tpm2-setup -u systemd-pcrproduct (initrd and after)"
  sudo journalctl -b -o short-monotonic --no-pager -u systemd-tpm2-setup-early.service -u systemd-tpm2-setup.service -u systemd-pcrproduct.service 2>&1
  echo "## this start'"'"'s journal lines about SRK, EK, NvPCR, NV indexes"; sudo journalctl -b -o short-monotonic --no-pager | grep -iE "SRK|endorsement|EK |nvpcr|NV index|nv-index|0x8100|0x01[0-9a-f]{6}" | head -40
  echo "## the unit files"; systemctl cat systemd-tpm2-setup-early.service systemd-tpm2-setup.service systemd-pcrproduct.service 2>&1 | grep -vE "^#|^$" | head -60
  echo "## systemd-analyze security conditions: measured-os"; systemctl show -p ConditionResult systemd-tpm2-setup-early.service systemd-tpm2-setup.service 2>&1' 2>&1 | tee $EV/2-protected-units.txt | cut -c1-220
lab/vm-stop.sh "$VM" 2>&1 | tail -1

step "3. for comparison: m6-protected-0.1.8 (0.1.8's protected entry, without the word)"
lab/vm-snapshot.sh "$VM" revert m6-protected-0.1.8 2>&1 | tail -1; [[ ${PIPESTATUS[0]} == 0 ]] || exit 1
lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
state 3-protected-0.1.8
gssh 'sudo journalctl -b -o short-monotonic --no-pager -u systemd-tpm2-setup-early.service -u systemd-tpm2-setup.service 2>&1 | tail -6' 2>&1 | tee $EV/3-units.txt
trap - EXIT
lab/vm-stop.sh "$VM" 2>&1 | tail -1
echo "##### e231-step8 done $(date -u +%T)"
