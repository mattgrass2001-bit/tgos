#!/usr/bin/env bash
# Whole-machine snapshots for a stopped lab VM: disk (qcow2 internal snapshot) + both UEFI variable
# stores + vTPM state. All three must roll back together, otherwise firmware variables (dbx, MokList,
# boot entries) and TPM NV/counters drift away from the disk contents and measured-boot results lie.
#
# usage: vm-snapshot.sh NAME create|revert|delete TAG
#        vm-snapshot.sh NAME list
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need qemu-img tar
NAME="${1:?usage: vm-snapshot.sh NAME create|revert|delete|list [TAG]}"; ACTION="${2:?action required}"; TAG="${3:-}"
load_vm "$NAME"
SNAP="$VM_DIR/snapshots"
case "$ACTION" in
  list)
    qemu-img snapshot -l "$VM_DIR/disk.qcow2"
    echo "firmware/TPM state captured for:"; ls -1 "$SNAP" 2>/dev/null | sed 's/^/  /'
    exit 0 ;;
esac
[[ -n "$TAG" ]] || die "TAG required"
vm_running && die "stop the VM first (snapshots are taken offline so disk, NVRAM and TPM state are consistent)"
case "$ACTION" in
  create)
    [[ ! -e "$SNAP/$TAG" ]] || die "snapshot $TAG exists"
    mkdir -p "$SNAP/$TAG"
    qemu-img snapshot -c "$TAG" "$VM_DIR/disk.qcow2"
    cp "$VM_DIR"/vars-*."$VARS_EXT" "$SNAP/$TAG/"
    tar -C "$VM_DIR" -cf "$SNAP/$TAG/tpm.tar" tpm
    date -Is >"$SNAP/$TAG/created"
    log "snapshot $TAG created" ;;
  revert)
    [[ -d "$SNAP/$TAG" ]] || die "no snapshot $TAG"
    qemu-img snapshot -a "$TAG" "$VM_DIR/disk.qcow2"
    cp "$SNAP/$TAG"/vars-*."$VARS_EXT" "$VM_DIR/"
    rm -rf "$VM_DIR/tpm"; tar -C "$VM_DIR" -xf "$SNAP/$TAG/tpm.tar"
    printf '%s\n' "$(date -Is) revert $TAG" >>"$LOG_DIR/boots.log"
    log "reverted $NAME to $TAG" ;;
  delete)
    qemu-img snapshot -d "$TAG" "$VM_DIR/disk.qcow2" || true
    rm -rf "${SNAP:?}/$TAG"
    log "snapshot $TAG deleted" ;;
  *) die "unknown action $ACTION" ;;
esac
