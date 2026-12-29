#!/usr/bin/env bash
# TGOS VM lab — shared helpers.
# Runs inside the `tgos-lab` WSL2 distro (Fedora 45) or any Fedora/RHEL-like host with /dev/kvm.
#
# Layout (all large state lives on the Linux filesystem, never on /mnt/c):
#   $LAB_ROOT/images/            verified base images and ISOs
#   $LAB_ROOT/vms/<name>/        one VM: vm.conf, disk.qcow2, OVMF vars (per Secure Boot mode), tpm/, run/, logs/, snapshots/
#   $LAB_ROOT/keys/              lab SSH key + test-only signing keys used by negative tests
#   $LAB_ROOT/swtpm-ca/          lab-local CA that signs vTPM EK certificates (VIRTUAL trust only)
#
# Honesty rules baked into the lab:
#   * VMs are never disguised: KVM is visible to the guest (no kvm=off, no hypervisor-bit hiding).
#   * vTPM EK certificates chain to the lab CA, so verifiers can always tell virtual from physical TPMs.
set -euo pipefail

LAB_ROOT="${LAB_ROOT:-/srv/tgos-lab}"
LAB_IMAGES="$LAB_ROOT/images"
LAB_VMS="$LAB_ROOT/vms"
LAB_KEYS="$LAB_ROOT/keys"
LAB_CA="$LAB_ROOT/swtpm-ca"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OVMF_DIR="${OVMF_DIR:-/usr/share/edk2/ovmf}"

die() { echo "error: $*" >&2; exit 1; }
log() { echo "[lab $(date +%H:%M:%S)] $*" >&2; }

need() { for c in "$@"; do command -v "$c" >/dev/null 2>&1 || die "missing command: $c"; done; }

vm_dir() { echo "$LAB_VMS/$1"; }

# Which program the kernel ends when the PC's memory is used up (the VM's oom_score_adj). In the lab's container on a PC that people use: the lab's own programs (the container's
# 1000) and the VM before any program of theirs (KI-326: until E-560 a VM stood at -900 there). When only the lab is at its limit, the VM is the biggest and goes first.
# On a machine of our own: anything before the VM.
LAB_PC=0; [[ ! -e "${LAB_CONTAINER_MARK:-/run/.containerenv}" ]] || LAB_PC=1
vm_oom() { local p; for p in $(pgrep -f "process=tgos-$1"); do echo $(( LAB_PC ? 600 : -900 )) >"/proc/$p/oom_score_adj"; done 2>/dev/null || true; }

load_vm() {
  local name="$1"
  VM_DIR="$(vm_dir "$name")"
  [[ -f "$VM_DIR/vm.conf" ]] || die "no such VM: $name ($VM_DIR/vm.conf missing)"
  # shellcheck disable=SC1091
  source "$VM_DIR/vm.conf"
  RUN_DIR="$VM_DIR/run"; LOG_DIR="$VM_DIR/logs"
  mkdir -p "$RUN_DIR" "$LOG_DIR"
}

# What systemd says about a VM's start once it has ended: its word, the units that failed, and the last lines of each. lab/release_judge.py decides (D-485).
vm_state() {  # vm_state VM
  "$REPO/lab/vm-ssh.sh" "$1" 'echo "system state: $(timeout 300 systemctl is-system-running --wait 2>&1 | tail -1)"
    if units=$(systemctl --failed --no-legend --plain); then units=$(cut -s -d" " -f1 <<<"$units" | paste -sd" " -); echo "--- failed units: ${units:-none}"; else units=""; echo "--- failed units: NOT READ"; fi
    for u in $units; do echo "$u: $(sudo journalctl -b -u "$u" -o cat --no-pager 2>/dev/null | tail -2 | tr "\n" " " | cut -c1-300)"; done' 2>&1 || true
}
vm_up() {  # vm_up VM: the same, and false unless nothing failed (D-485)
  local said; said=$(vm_state "$1"); echo "$said"; [[ "$said" == "system state: running"$'\n'"--- failed units: none" ]]
}

# Whether the rule that updates must be signed is in force: the one that the running image brings, in the policy that the PC uses (tgos-update-rule.service).
vm_update_rule() {  # vm_update_rule VM
  "$REPO/lab/vm-ssh.sh" "$1" 'echo "--- update rule: $(sudo python3 -I -c "import json, os
r = \"/usr/share/tgos/update-rules.json\"
if not os.path.exists(r):
    print(\"none in this version\")
else:
    want, have = json.load(open(r)), json.load(open(\"/etc/containers/policy.json\"))[\"transports\"][\"docker\"]
    print(\"in force\" if all(have.get(k) == v for k, v in want.items()) else \"MISSING\")" 2>&1)"' 2>&1 || true
}

# Pick firmware images. Fedora's edk2-ovmf ships Secure Boot capable builds (SMM required) plus
# variable-store templates with Microsoft + distribution keys pre-enrolled and Secure Boot enabled.
ovmf_detect() {
  OVMF_CODE_SB=""; OVMF_VARS_SB=""; OVMF_VARS_BLANK=""; OVMF_FMT=""
  local c v b
  for c in OVMF_CODE_4M.secboot.qcow2 OVMF_CODE.secboot.fd OVMF_CODE_4M.secboot.fd; do
    if [[ -f "$OVMF_DIR/$c" ]]; then OVMF_CODE_SB="$OVMF_DIR/$c"; break; fi
  done
  [[ -n "$OVMF_CODE_SB" ]] || die "no Secure Boot OVMF code image in $OVMF_DIR (install edk2-ovmf)"
  case "$OVMF_CODE_SB" in *.qcow2) OVMF_FMT=qcow2 ;; *) OVMF_FMT=raw ;; esac
  for v in OVMF_VARS_4M.secboot.qcow2 OVMF_VARS.secboot.fd OVMF_VARS_4M.secboot.fd; do
    if [[ -f "$OVMF_DIR/$v" ]]; then OVMF_VARS_SB="$OVMF_DIR/$v"; break; fi
  done
  for b in OVMF_VARS_4M.qcow2 OVMF_VARS.fd OVMF_VARS_4M.fd; do
    if [[ -f "$OVMF_DIR/$b" ]]; then OVMF_VARS_BLANK="$OVMF_DIR/$b"; break; fi
  done
  [[ -n "$OVMF_VARS_SB" && -n "$OVMF_VARS_BLANK" ]] || die "OVMF variable templates not found in $OVMF_DIR"
}

ensure_lab_key() {
  mkdir -p "$LAB_KEYS"; chmod 700 "$LAB_KEYS"
  [[ -f "$LAB_KEYS/lab_ed25519" ]] || ssh-keygen -q -t ed25519 -N '' -C tgos-lab -f "$LAB_KEYS/lab_ed25519"
}

# Lab-local CA for swtpm EK/platform certificates (separate from any system-wide swtpm-localca state).
ensure_swtpm_ca() {
  mkdir -p "$LAB_CA"
  if [[ ! -f "$LAB_CA/swtpm-localca.conf" ]]; then
    cat >"$LAB_CA/swtpm-localca.conf" <<EOF
statedir = $LAB_CA/state
signingkey = $LAB_CA/state/signkey.pem
issuercert = $LAB_CA/state/issuercert.pem
certserial = $LAB_CA/state/certserial
EOF
    cat >"$LAB_CA/swtpm_setup.conf" <<EOF
create_certs_tool = /usr/bin/swtpm_localca
create_certs_tool_config = $LAB_CA/swtpm-localca.conf
create_certs_tool_options = /etc/swtpm-localca.options
active_pcr_banks = sha256
EOF
    mkdir -p "$LAB_CA/state"
  fi
}

ssh_opts() {
  echo "-i $LAB_KEYS/lab_ed25519 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR -o ConnectTimeout=5 -p $SSH_PORT"
}

vm_running() { [[ -f "$RUN_DIR/qemu.pid" ]] && kill -0 "$(cat "$RUN_DIR/qemu.pid")" 2>/dev/null; }

qmp() {
  # qmp '<json command>' — sends one QMP command and prints the reply line.
  local cmd="$1"
  printf '{"execute":"qmp_capabilities"}\n%s\n' "$cmd" | socat -t 5 - "UNIX-CONNECT:$RUN_DIR/qmp.sock" | tail -n +3 | head -1
}
