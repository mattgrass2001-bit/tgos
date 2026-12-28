#!/usr/bin/env bash
# Create a lab VM: OVMF UEFI (Secure Boot capable, SMM) + swtpm TPM 2.0 with EK certificate + qcow2 disk.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need qemu-img swtpm_setup xorriso ssh-keygen

usage() {
  cat <<EOF
usage: vm-create.sh NAME [options]
  --base IMAGE      qcow2 base image, or a raw one named *.raw (path, or file name in $LAB_IMAGES). Omit for an empty disk (installer VMs).
  --size SIZE       disk size (default 40G)
  --mem MIB         memory in MiB (default 6144)
  --cpus N          vCPUs (default 4)
  --ssh-port PORT   host port forwarded to guest port 22 (default: first free from 2222)
  --user NAME       guest login user for SSH (default tgos)
  --cloud-init      attach a NoCloud seed ISO that creates the user with the lab SSH key
  --vars FILE       Secure Boot variable-store template (default: distro OVMF template with Microsoft keys, SB on)
  --pcr-banks LIST  vTPM PCR banks to allocate (default sha1,sha256, like most physical TPMs)
EOF
}

NAME="${1:-}"; [[ -n "$NAME" && "$NAME" != -* ]] || { usage; exit 2; }; shift
BASE=""; SIZE=40G; MEM=6144; CPUS=4; SSH_PORT=""; VM_USER=tgos; CLOUD_INIT=0; VARS_TEMPLATE=""; PCR_BANKS=sha1,sha256
while [[ $# -gt 0 ]]; do
  case "$1" in
    --base) BASE="$2"; shift 2 ;;
    --size) SIZE="$2"; shift 2 ;;
    --mem) MEM="$2"; shift 2 ;;
    --cpus) CPUS="$2"; shift 2 ;;
    --ssh-port) SSH_PORT="$2"; shift 2 ;;
    --user) VM_USER="$2"; shift 2 ;;
    --cloud-init) CLOUD_INIT=1; shift ;;
    --vars) VARS_TEMPLATE="$2"; shift 2 ;;
    --pcr-banks) PCR_BANKS="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) die "unknown option $1" ;;
  esac
done

VM_DIR="$(vm_dir "$NAME")"
[[ ! -e "$VM_DIR" ]] || die "VM $NAME already exists at $VM_DIR"
ovmf_detect; ensure_lab_key; ensure_swtpm_ca
mkdir -p "$VM_DIR"/{run,logs,snapshots,tpm}

if [[ -z "$SSH_PORT" ]]; then
  SSH_PORT=2222
  while grep -qs "^SSH_PORT=$SSH_PORT\$" "$LAB_VMS"/*/vm.conf; do SSH_PORT=$((SSH_PORT + 1)); done
fi

# Disk: thin overlay on a verified base image (the base is never modified), or an empty disk.
if [[ -n "$BASE" ]]; then
  [[ -f "$BASE" ]] || BASE="$LAB_IMAGES/$BASE"
  [[ -f "$BASE" ]] || die "base image not found: $BASE"
  BASE="$(readlink -f "$BASE")"
  fmt=qcow2; [[ "$BASE" == *.raw ]] && fmt=raw          # lab/cloud/install-disk.sh makes raw disks
  qemu-img create -q -f qcow2 -F "$fmt" -b "$BASE" "$VM_DIR/disk.qcow2" "$SIZE"
else
  qemu-img create -q -f qcow2 "$VM_DIR/disk.qcow2" "$SIZE"
fi

# UEFI variable stores. vars-sb: Secure Boot enabled with the template's keys (Microsoft UEFI CA etc.).
# vars-nosb: blank store (no PK => Setup Mode, Secure Boot off) used by negative tests.
ext="${OVMF_VARS_SB##*.}"
cp "${VARS_TEMPLATE:-$OVMF_VARS_SB}" "$VM_DIR/vars-sb.$ext"
cp "$OVMF_VARS_BLANK" "$VM_DIR/vars-nosb.$ext"

# vTPM 2.0 with EK + platform certificates issued by the lab CA (clearly virtual), NVRAM locked like a real TPM.
swtpm_setup --tpm2 --tpmstate "$VM_DIR/tpm" --config "$LAB_CA/swtpm_setup.conf" \
  --create-ek-cert --create-platform-cert --lock-nvram --pcr-banks "$PCR_BANKS" \
  --overwrite --logfile "$VM_DIR/logs/swtpm_setup.log" >/dev/null
log "vTPM provisioned (EK certificate issuer: lab CA in $LAB_CA)"

SEED=""
if [[ "$CLOUD_INIT" == 1 ]]; then
  ci="$VM_DIR/cloud-init"; mkdir -p "$ci"
  pw="$(head -c 12 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 16)"
  echo "$pw" >"$VM_DIR/console-password"; chmod 600 "$VM_DIR/console-password"
  cat >"$ci/user-data" <<EOF
#cloud-config
hostname: $NAME
users:
  - name: $VM_USER
    groups: [wheel]
    sudo: "ALL=(ALL) NOPASSWD:ALL"
    shell: /bin/bash
    lock_passwd: false
    ssh_authorized_keys:
      - $(cat "$LAB_KEYS/lab_ed25519.pub")
chpasswd:
  expire: false
  users:
    - {name: $VM_USER, password: "$pw", type: text}
ssh_pwauth: false
runcmd:
  - runuser -l $VM_USER -c 'mkdir -p ~/.local/state/tgos && echo done >~/.local/state/tgos/welcome'
EOF
  printf 'instance-id: %s\nlocal-hostname: %s\n' "$NAME-$(date +%s)" "$NAME" >"$ci/meta-data"
  xorriso -as genisoimage -quiet -output "$VM_DIR/seed.iso" -volid cidata -joliet -rock "$ci/user-data" "$ci/meta-data"
  SEED="$VM_DIR/seed.iso"
fi

cat >"$VM_DIR/vm.conf" <<EOF
# TGOS lab VM definition (sourced by lab scripts)
NAME=$NAME
MEM=$MEM
CPUS=$CPUS
SSH_PORT=$SSH_PORT
VM_USER=$VM_USER
BASE_IMAGE=${BASE}
SEED_ISO=${SEED}
VARS_EXT=$ext
PCR_BANKS=$PCR_BANKS
CREATED=$(date -Is)
EOF
log "created VM $NAME at $VM_DIR (ssh port $SSH_PORT)"
