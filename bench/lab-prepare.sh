#!/usr/bin/env bash
# Prepare a TGOS lab VM as a bench target (run as root inside the tgos-lab WSL distro).
#   1. create it from the Fedora 45 Cloud Generic image with cloud-init (if it does not exist; --recreate wipes it)
#   2. boot it with OVMF Secure Boot + swtpm vTPM + emulated VT-d (lab defaults)
#   3. copy bench/ into the guest (~/tgos-bench) and install the bench packages (bench/guest/provision.sh)
#   4. add the lab "Protected Gaming Mode" BLS entry (lab/guest/add-protected-entry-grubby.sh + data/protected-kargs.conf)
#      so both modes can be compared on the same kernel; deploy the tgos CLI (lab/deploy-tgos.sh)
#   5. optionally take a whole-machine snapshot (--snapshot TAG)
# usage: lab-prepare.sh VM [--recreate] [--mem MIB] [--cpus N] [--ssh-port PORT] [--base IMAGE] [--snapshot TAG]
# Everything a VM produces here is VIRTUAL-hardware data (OVMF, swtpm, emulated IOMMU, no GPU).
set -euo pipefail
BENCH="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$BENCH/../lab/lib.sh"

VM="${1:?usage: lab-prepare.sh VM [--recreate] [--mem MIB] [--cpus N] [--ssh-port PORT] [--base IMAGE] [--snapshot TAG]}"; shift
RECREATE=0; MEMV=4096; CPUSV=4; PORT=""; BASEV=Fedora-Cloud-Base-Generic-45-1.4.x86_64.qcow2; SNAP=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --recreate) RECREATE=1; shift ;;
    --mem) MEMV="$2"; shift 2 ;;
    --cpus) CPUSV="$2"; shift 2 ;;
    --ssh-port) PORT="$2"; shift 2 ;;
    --base) BASEV="$2"; shift 2 ;;
    --snapshot) SNAP="$2"; shift 2 ;;
    *) die "unknown option $1" ;;
  esac
done
[[ "$MEMV" -le 6144 && "$CPUSV" -le 4 ]] || die "lab policy: at most 6144 MiB and 4 vCPUs per VM"

if [[ -d "$LAB_VMS/$VM" && "$RECREATE" == 1 ]]; then
  log "recreating $VM: stopping and removing the old VM directory"
  "$REPO/lab/vm-stop.sh" "$VM" --timeout 60 || true
  rm -rf "${LAB_VMS:?}/$VM"
fi
if [[ ! -d "$LAB_VMS/$VM" ]]; then
  args=("$VM" --base "$BASEV" --cloud-init --mem "$MEMV" --cpus "$CPUSV")
  [[ -n "$PORT" ]] && args+=(--ssh-port "$PORT")
  "$REPO/lab/vm-create.sh" "${args[@]}"
fi
load_vm "$VM"
vm_running || "$REPO/lab/vm-start.sh" "$VM" --sb on --tpm on --iommu on --wait-ssh 240

vssh() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }
log "waiting for cloud-init to finish"
vssh "sudo cloud-init status --wait >/dev/null 2>&1 || true"
log "copying bench/ to the guest"
# Same tar stream as bench/run.py (LF-normalized: a CRLF checkout once broke bench/guest/mode.sh in the guest).
(cd "$BENCH" && python3 -c 'import sys; from tgosbench.targets import make_target
r = make_target("vm:" + sys.argv[1]).push_bench(); sys.exit(r["rc"])' "$VM") || die "could not copy the bench to $VM"
log "installing bench packages (dnf; kernel excluded)"
vssh "sudo bash ~/tgos-bench/bench/guest/provision.sh" | tail -n 1

if vssh "sudo sh -c 'ls /boot/loader/entries/*-tgos-protected.conf' >/dev/null 2>&1"; then
  log "protected BLS entry already present"
else
  log "adding the lab Protected Gaming Mode BLS entry"
  # add-protected-entry-grubby.sh reads the kargs on stdin, so copy the script first and pipe the kargs to it.
  vssh "cat > /tmp/add-protected-entry.sh" <"$REPO/lab/guest/add-protected-entry-grubby.sh"
  vssh "sudo bash /tmp/add-protected-entry.sh" <"$REPO/data/protected-kargs.conf"
fi
vssh "sudo grub2-editenv list; sudo sh -c 'grep -H ^title /boot/loader/entries/*.conf'"
"$REPO/lab/deploy-tgos.sh" "$VM"

if [[ -n "$SNAP" ]]; then
  "$REPO/lab/vm-stop.sh" "$VM"
  "$REPO/lab/vm-snapshot.sh" "$VM" create "$SNAP"
  "$REPO/lab/vm-start.sh" "$VM" --sb on --tpm on --iommu on --wait-ssh 240
fi
log "$VM ready for the bench"
