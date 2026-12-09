#!/usr/bin/env bash
# Leaving TGOS (VIRTUAL lab): `bootc switch` from an installed TGOS back to stock Bazzite - the exact Bazzite image TGOS
# is built on, published unchanged to the lab registry - then reboot and record what TGOS leaves behind: kernel
# parameters, the General-mode block in /boot/grub2/custom.cfg, GRUB menu entries, TGOS units/files, the MOK list.
#
#   lab/image-leave-test.sh publish-base          push the pinned Bazzite base of localhost/tgos:dev2 to the lab registry
#   lab/image-leave-test.sh leave [VM]            switch VM (default tgos-dev) to that Bazzite image, reboot, inspect; then
#                                                 `bootc rollback`, reboot and inspect again: TGOS must be back, protected
#
# The guest must already resolve registry.tgos.lab (lab/image-update-test.sh guest-trust). The switch is a real user
# action; the VM should be snapshotted first (lab/vm-snapshot.sh) and reverted afterwards.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need podman skopeo python3

REG=registry.tgos.lab:5000
SRC_IMAGE="${SRC_IMAGE:-localhost/tgos:dev2}"
label() { podman image inspect "$SRC_IMAGE" --format "{{ index .Labels \"$1\" }}"; }
BASE_REF=$(label io.tgos.base.image)               # ghcr.io/ublue-os/bazzite@sha256:...
BASE_VER=$(label io.tgos.base.bazzite-version)     # e.g. 45.20261125
DEST="$REG/bazzite:$BASE_VER"
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
reboot_vm() {  # reboot_vm VM: restart, wait for SSH and for the end of the start (TGOS writes its boot entries while it starts)
  "$REPO/lab/vm-ssh.sh" "$1" "sudo systemctl reboot" >/dev/null 2>&1 || true
  sleep 10
  local t0=$SECONDS
  until "$REPO/lab/vm-ssh.sh" "$1" true >/dev/null 2>&1; do
    (( SECONDS - t0 > 900 )) && { echo "ssh did not come back within 900s"; tail -60 "$(vm_dir "$1")/logs/serial.log"; exit 1; }
    sleep 5
  done
  echo "ssh back after $((SECONDS - t0))s; system state: $("$REPO/lab/vm-ssh.sh" "$1" 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1)"
}

inspect() {  # inspect VM LABEL
  "$REPO/lab/vm-ssh.sh" "$1" 'set +e
    echo "--- os-release: $(grep -E "^(NAME|VERSION|IMAGE_VERSION|BUILD_ID)=" /etc/os-release | tr "\n" " ")"
    echo "--- bootc status"; sudo bootc status --format=json | python3 -c "import json,sys; d=json.load(sys.stdin)[\"status\"]
for k in (\"booted\",\"staged\",\"rollback\"):
    e=d.get(k) or {}; i=(e.get(\"image\") or {})
    print(f\"{k:9}\", (i.get(\"image\") or {}).get(\"image\"), i.get(\"version\"), (i.get(\"imageDigest\") or \"\")[:19])"
    echo "--- /proc/cmdline: $(cat /proc/cmdline)"
    echo "--- rpm-ostree kargs (deployment): $(rpm-ostree kargs 2>/dev/null)"
    echo "--- image kargs.d: $(ls /usr/lib/bootc/kargs.d/ 2>/dev/null | tr "\n" " ")"
    echo "--- state that /var keeps across systems: $(sudo find /var/lib/tgos 2>/dev/null | tr "\n" " ")"
    echo "--- lockdown: $(cat /sys/kernel/security/lockdown 2>/dev/null) kexec_load_disabled=$(cat /proc/sys/kernel/kexec_load_disabled) ptrace_scope=$(cat /proc/sys/kernel/yama/ptrace_scope) iommu group types: $(cat /sys/kernel/iommu_groups/*/type 2>/dev/null | sort | uniq -c | tr "\n" " ")"
    echo "--- module signatures: sig_enforce=$(cat /sys/module/module/parameters/sig_enforce)"; sudo python3 -I - <<"EOF"
# does this kernel load a module without a signature? (dummy.ko of the running kernel with its signature cut off)
import glob, os, subprocess, sys
src = sorted(glob.glob(f"/usr/lib/modules/{os.uname().release}/kernel/drivers/net/dummy.ko*"))
if not src:
    sys.exit("unsigned module: not tested, no dummy.ko")
tool = {"zst": ["zstd", "-dcq"], ".xz": ["xz", "-dc"], ".gz": ["gzip", "-dc"]}.get(src[0][-3:])
data = subprocess.run(tool + [src[0]], capture_output=True, check=True).stdout if tool else open(src[0], "rb").read()
magic = b"~Module signature appended~\n"
if not data.endswith(magic):
    sys.exit("unsigned module: not tested, dummy.ko has no appended signature")
end = len(data) - len(magic)
open("/run/unsigned-dummy.ko", "wb").write(data[:end - 12 - int.from_bytes(data[end - 4:end], "big")])
r = subprocess.run(["insmod", "/run/unsigned-dummy.ko"], capture_output=True, text=True)
print("unsigned module:", "LOADED" if r.returncode == 0 else "refused: " + r.stderr.strip().split(": ")[-1])
if r.returncode == 0:
    subprocess.run(["rmmod", "dummy"])
os.unlink("/run/unsigned-dummy.ko")
EOF
    echo "--- BLS entries"; sudo sh -c "grep -H -E \"^(title|version|options)\" /boot/loader/entries/*.conf" | sed "s|/boot/loader/entries/||" | cut -c1-230
    echo "--- /boot/grub2/custom.cfg"; sudo sh -c "test -f /boot/grub2/custom.cfg && grep -n -E \"BEGIN TGOS|END TGOS|^menuentry|linux |tgos.mode\" /boot/grub2/custom.cfg | cut -c1-2000 || echo \"(no custom.cfg)\""
    echo "--- GRUB kernels referenced by custom.cfg that no longer exist"; sudo python3 - <<"EOF"
import re, os
p = "/boot/grub2/custom.cfg"
if os.path.exists(p):
    for m in re.finditer(r"^\s*linux\s+(\S+)", open(p).read(), re.M):
        raw = m.group(1)
        path = re.sub(r"^\([^)]*\)", "", raw)     # GRUB device prefix: ($root), (hd0,gpt3), ...
        path = path if path.startswith("/boot/") else "/boot" + path
        print(("exists " if os.path.exists(path) else "MISSING"), raw)
EOF
    echo "--- TGOS software: tgos=$(command -v tgos || echo absent); units: $(systemctl list-unit-files "tgos*" --no-legend 2>/dev/null | cut -d" " -f1 | tr "\n" " ")"
    echo "--- /etc/tgos: $(sudo ls /etc/tgos 2>/dev/null | tr "\n" " ")"
    echo "--- verdict: $(sudo tgos status 2>/dev/null | grep -m1 "platform requirements:")"
    echo "--- MOK enrolled: $(mokutil --list-enrolled 2>/dev/null | grep -E "Subject:" | sed "s/^ *Subject: //" | tr "\n" ";")"
    echo "--- Bazzite ujust check-anticheat (if present)"; ujust --summary 2>/dev/null | tr " " "\n" | grep -qx check-anticheat && (ujust check-anticheat 2>&1 | sed "s/\x1b\[[0-9;]*m//g" | tail -25) || echo "(recipe absent)"' 2>&1
}

case "${1:-}" in
  publish-base)
    [[ "$BASE_REF" == *@sha256:* ]] || die "cannot read the pinned base from $SRC_IMAGE labels ($BASE_REF)"
    step "publish the unchanged Bazzite base $BASE_REF as $DEST"
    t0=$SECONDS
    skopeo copy --quiet --dest-tls-verify=false --dest-compress-format zstd --dest-compress-level 3 \
      "containers-storage:$BASE_REF" "docker://$DEST" && echo "pushed in $((SECONDS - t0))s"
    skopeo inspect --tls-verify=false "docker://$DEST" | python3 -c 'import json,sys; d=json.load(sys.stdin); print("digest", d["Digest"], "| version", d["Labels"].get("org.opencontainers.image.version"))'
    echo "source image id: $(podman image inspect "$BASE_REF" --format '{{.Id}}')" ;;
  leave)
    VM="${2:-tgos-dev}"
    step "before: $VM"; inspect "$VM"
    step "guest policy for $REG/bazzite (Bazzite's own /etc/containers/policy.json applies; the image is unsigned in the lab registry)"
    "$REPO/lab/vm-ssh.sh" "$VM" "python3 -c 'import json; d=json.load(open(\"/etc/containers/policy.json\")); t=d[\"transports\"][\"docker\"]; print(\"default:\", d.get(\"default\")); print(\"docker catch-all:\", t.get(\"\")); print(\"registry.tgos.lab:5000/bazzite:\", t.get(\"$REG/bazzite\"))'"
    step "bootc switch $DEST"
    "$REPO/lab/vm-ssh.sh" "$VM" "sudo bootc switch $DEST 2>&1 | tail -6; echo rc=\${PIPESTATUS[0]}"
    "$REPO/lab/vm-ssh.sh" "$VM" "sudo bootc status 2>&1 | head -14"
    step "reboot into stock Bazzite"; reboot_vm "$VM"
    step "after: $VM"; inspect "$VM"
    step "bootc rollback on stock Bazzite"
    "$REPO/lab/vm-ssh.sh" "$VM" "sudo bootc rollback 2>&1 | tail -4; echo rc=\${PIPESTATUS[0]}"
    reboot_vm "$VM"
    step "back: $VM"; inspect "$VM" ;;
  *) sed -n '2,11p' "$0"; exit 2 ;;
esac
