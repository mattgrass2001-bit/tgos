#!/usr/bin/env bash
# Start a lab VM headless (or with a window under WSLg) with switchable Secure Boot / TPM / IOMMU,
# so that both secure and deliberately insecure configurations can be booted for positive and negative tests.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need qemu-system-x86_64 swtpm socat

usage() {
  cat <<EOF
usage: vm-start.sh NAME [options]
  --sb on|off        Secure Boot variable store to use (default on)
  --tpm on|off       attach the vTPM (default on)
  --iommu on|off     emulated Intel VT-d IOMMU with interrupt remapping (default on)
  --gui              show the display in a window (WSLg) instead of headless
  --cdrom ISO        attach an ISO (installer media)
  --boot cdrom|disk  first boot device (default disk; cdrom when --cdrom is given and the disk is empty)
  --wait-ssh SECS    wait until SSH answers (default 0 = don't wait)
  --extra "ARGS"     extra QEMU arguments
EOF
}

NAME="${1:-}"; [[ -n "$NAME" && "$NAME" != -* ]] || { usage; exit 2; }; shift
SB=on; TPM=on; IOMMU=on; GUI=0; CDROM=""; BOOT=""; WAIT_SSH=0; EXTRA=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --sb) SB="$2"; shift 2 ;;
    --tpm) TPM="$2"; shift 2 ;;
    --iommu) IOMMU="$2"; shift 2 ;;
    --gui) GUI=1; shift ;;
    --cdrom) CDROM="$2"; shift 2 ;;
    --boot) BOOT="$2"; shift 2 ;;
    --wait-ssh) WAIT_SSH="$2"; shift 2 ;;
    --extra) EXTRA="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) die "unknown option $1" ;;
  esac
done

load_vm "$NAME"; ovmf_detect
vm_running && die "VM $NAME is already running (pid $(cat "$RUN_DIR/qemu.pid"))"
[[ -s "$LAB_ROOT/NOTICE" ]] && log "NOTICE: $(tr '\n' ' ' <"$LAB_ROOT/NOTICE")"

# --- memory budget ------------------------------------------------------------------------------------------------
# The lab shares the PC with its user. %USERPROFILE%\.wslconfig caps the whole WSL VM (memory=), and the lab VMs may use
# what is left after LAB_MEM_RESERVE_MB for the lab itself (tests, verifier, registry, image builds). A VM that does not
# fit waits for another one to stop, or starts with what is left if that is at least LAB_VM_MIN_MB. Without this the
# kernel's OOM killer would end a VM in the middle of a test. The lock covers check and start, so two starts cannot both
# take the last of the memory; swtpm and QEMU must not inherit it (9>&-), or it would stay locked while the VM runs.
budget=$(( $(awk '/^MemTotal:/ {print int($2 / 1024)}' /proc/meminfo) - ${LAB_MEM_RESERVE_MB:-1700} ))
min_mb="${LAB_VM_MIN_MB:-2048}"; max_wait="${LAB_VM_WAIT:-2400}"
# pgrep exits 1 when no VM runs; with set -e and pipefail that would end this script silently.
vm_list() { { pgrep -af '^qemu-system-x86_64 -name tgos-' || true; } | sed -nE 's/^[0-9]+ .* -name (tgos-)?([^ ,]+).* -m ([0-9]+).*/\2 \3/p'; }
vm_mem_used() { vm_list | awk '{s += $2} END {print s + 0}'; }
exec 9>"$LAB_ROOT/vm-start.lock"; flock 9
# On a PC that people use a VM also waits until enough of the PC's memory stays free beside it for them (LAB_KEEP_FREE_MB, a quarter of the PC's unless told otherwise). It does not
# shrink for that: a test's VM would else have another size each time.
keep=$(( LAB_PC ? ${LAB_KEEP_FREE_MB:-$(awk '/^MemTotal:/ {print int($2 / 4096)}' /proc/meminfo)} : 0 ))
waited=0; said=""
while :; do
  left=$(( budget - $(vm_mem_used) )); size=$(( MEM <= left ? MEM : left )); why=""
  if (( size < MEM && size < min_mb )); then why="another VM to stop (the lab's VMs may use $budget MiB together)"
  elif (( keep && $(awk '/^MemAvailable:/ {print int($2 / 1024)}' /proc/meminfo) - size < keep )); then why="this PC's people to need less ($keep MiB stay free for them, LAB_KEEP_FREE_MB)"; fi
  [[ -n "$why" ]] || break
  [[ "$why" == "$said" ]] || log "$NAME needs $MEM MiB: waiting up to ${max_wait}s for $why; running: $(vm_list | tr '\n' ';')"
  (( waited < max_wait )) || die "no memory for $NAME after ${max_wait}s of waiting for $why; running: $(vm_list | tr '\n' ';')"
  said=$why; sleep 10; waited=$((waited + 10))
done
(( size == MEM )) || log "lab memory limit: $NAME starts with $size MiB instead of $MEM"
MEM=$size
rm -f "$RUN_DIR"/*.sock

VARS="$VM_DIR/vars-sb.$VARS_EXT"; [[ "$SB" == off ]] && VARS="$VM_DIR/vars-nosb.$VARS_EXT"

args=(-name "tgos-$NAME,process=tgos-$NAME")
# LAB_ACCEL=tcg: no /dev/kvm, as in a cloud container (lab/cloud): QEMU computes every instruction, about ten times slower.
if [[ "${LAB_ACCEL:-kvm}" == tcg ]]; then
  args+=(-machine q35,smm=on -accel tcg,thread=multi,tb-size=1024 -cpu max -smp "$CPUS" -m "$MEM")
else
  machine="q35,smm=on,accel=kvm"
  [[ "$IOMMU" == on ]] && machine+=",kernel-irqchip=split"
  # LAB_CPU: a kind of processor that more than one PC can give, for a VM that moves between them while it runs (lab/long-run.py).
  args+=(-machine "$machine" -cpu "${LAB_CPU:-host}" -smp "$CPUS" -m "$MEM")
fi
args+=(-global driver=cfi.pflash01,property=secure,value=on -global ICH9-LPC.disable_s3=1)
args+=(-drive "if=pflash,format=$OVMF_FMT,unit=0,file=$OVMF_CODE_SB,readonly=on")
args+=(-drive "if=pflash,format=$OVMF_FMT,unit=1,file=$VARS")
iop=""
if [[ "$IOMMU" == on ]]; then
  # The vIOMMU must be created before the devices it translates; virtio devices opt in via iommu_platform.
  args+=(-device intel-iommu,intremap=on,caching-mode=on)
  # VIRTIO_F_ACCESS_PLATFORM requires modern-only (non-transitional) virtio devices.
  iop=",disable-legacy=on,iommu_platform=on,ats=on"
fi
if [[ "$TPM" == on ]]; then
  swtpm socket --tpm2 --tpmstate "dir=$VM_DIR/tpm" \
    --ctrl "type=unixio,path=$RUN_DIR/swtpm.sock" \
    --log "file=$LOG_DIR/swtpm.log,level=1" --pid "file=$RUN_DIR/swtpm.pid" --daemon 9>&-
  for _ in $(seq 50); do [[ -S "$RUN_DIR/swtpm.sock" ]] && break; sleep 0.1; done
  [[ -S "$RUN_DIR/swtpm.sock" ]] || die "swtpm did not start (see $LOG_DIR/swtpm.log)"
  tpm_socket="$RUN_DIR/swtpm.sock"
  # LAB_TPM_LOG: a program between QEMU and the TPM writes there what goes into PCR 11. LAB_TPM_REFUSE=N: it refuses the N-th extend of each start.
  if [[ -n "${LAB_TPM_LOG:-}" ]]; then
    tpm_socket="$RUN_DIR/tpm-between.sock"
    setsid python3 -I "$REPO/lab/tpm-between.py" "$RUN_DIR/swtpm.sock" "$tpm_socket" "$LAB_TPM_LOG" "${LAB_TPM_REFUSE:-0}" </dev/null >"$LOG_DIR/tpm-between.log" 2>&1 9>&- &
    for _ in $(seq 50); do [[ -S "$tpm_socket" ]] && break; sleep 0.1; done
    [[ -S "$tpm_socket" ]] || die "lab/tpm-between.py did not start (see $LOG_DIR/tpm-between.log)"
  fi
  args+=(-chardev "socket,id=chrtpm,path=$tpm_socket" -tpmdev emulator,id=tpm0,chardev=chrtpm -device tpm-crb,tpmdev=tpm0)
fi
disk_boot=1; cd_boot=2
if [[ -n "$CDROM" ]]; then
  [[ "$BOOT" == cdrom ]] && { cd_boot=1; disk_boot=2; }
  [[ -z "$BOOT" && "$(qemu-img info --output=json "$VM_DIR/disk.qcow2" | jq '.["actual-size"]')" -lt 1048576 ]] && { cd_boot=1; disk_boot=2; }
fi
if [[ -n "${LAB_DISK_LOG:-}" ]]; then           # every write to the disk goes into this file too, for lab/cloud/cutpoints.py
  args+=(-drive "driver=blklogwrites,file.driver=qcow2,file.file.driver=file,file.file.filename=$VM_DIR/disk.qcow2,file.discard=unmap,log.driver=file,log.filename=$LAB_DISK_LOG,log-sector-size=512,if=none,id=disk0,discard=unmap,cache=writeback")
elif [[ -n "${LAB_DISK_ERRORS:-}" ]]; then      # QEMU's blkdebug rules: which reads or writes fail
  args+=(-drive "driver=blkdebug,config=$LAB_DISK_ERRORS,image.driver=qcow2,image.file.driver=file,image.file.filename=$VM_DIR/disk.qcow2,if=none,id=disk0,discard=unmap,cache=writeback")
else
  args+=(-drive "file=$VM_DIR/disk.qcow2,if=none,id=disk0,format=qcow2,discard=unmap,cache=writeback")
fi
# LAB_DISK_DEVICE and LAB_NIC: another kind of disk or network card than the lab's usual ones, as after an exchange, for example "nvme,serial=x" and "e1000e".
args+=(-device "${LAB_DISK_DEVICE:-virtio-blk-pci$iop},drive=disk0,bootindex=$disk_boot")
if [[ -n "$CDROM" ]]; then
  args+=(-drive "file=$CDROM,if=none,id=cd0,media=cdrom,readonly=on" -device "ide-cd,drive=cd0,bus=ide.0,bootindex=$cd_boot")
fi
if [[ -n "${SEED_ISO:-}" && -f "${SEED_ISO:-}" ]]; then
  args+=(-drive "file=$SEED_ISO,if=none,id=seed,media=cdrom,readonly=on" -device ide-cd,drive=seed,bus=ide.1)
fi
args+=(-netdev "user,id=n0,hostfwd=tcp:127.0.0.1:$SSH_PORT-:22" -device "${LAB_NIC:-virtio-net-pci$iop},netdev=n0")
args+=(-device "virtio-rng-pci$iop" -device virtio-vga)
if [[ "$GUI" == 1 ]]; then args+=(-display gtk); else args+=(-display none); fi
args+=(-chardev "socket,id=ser0,path=$RUN_DIR/serial.sock,server=on,wait=off,logfile=$LOG_DIR/serial.log,logappend=on" -serial chardev:ser0)
args+=(-qmp "unix:$RUN_DIR/qmp.sock,server=on,wait=off" -pidfile "$RUN_DIR/qemu.pid" -daemonize -D "$LOG_DIR/qemu.log")
# shellcheck disable=SC2206
[[ -n "$EXTRA" ]] && args+=($EXTRA)

printf '%s\n' "$(date -Is) start sb=$SB tpm=$TPM iommu=$IOMMU cdrom=${CDROM:-none} mem=$MEM" >>"$LOG_DIR/boots.log"
echo "SB=$SB TPM=$TPM IOMMU=$IOMMU" >"$RUN_DIR/mode"
: >"$LOG_DIR/qemu.log"
if ! qemu-system-x86_64 "${args[@]}" 9>&-; then
  cat "$LOG_DIR/qemu.log" >&2
  [[ -f "$RUN_DIR/swtpm.pid" ]] && kill "$(cat "$RUN_DIR/swtpm.pid")" 2>/dev/null
  rm -f "$RUN_DIR"/*.pid "$RUN_DIR"/*.sock
  die "qemu failed to start $NAME"
fi
exec 9>&-                                       # memory is accounted for now: let the next start proceed
vm_oom "$NAME"
log "started $NAME (pid $(cat "$RUN_DIR/qemu.pid"); $MEM MiB; sb=$SB tpm=$TPM iommu=$IOMMU; ssh 127.0.0.1:$SSH_PORT)"

if [[ "$WAIT_SSH" -gt 0 ]]; then
  # shellcheck disable=SC2046
  for ((i = 0; i < WAIT_SSH; i += 3)); do
    if ssh $(ssh_opts) "$VM_USER@127.0.0.1" true 2>/dev/null; then log "ssh is up after ~${i}s"; exit 0; fi
    vm_running || die "VM exited during boot (see $LOG_DIR/serial.log)"
    sleep 3
  done
  die "ssh did not come up within ${WAIT_SSH}s (see $LOG_DIR/serial.log)"
fi
