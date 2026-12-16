#!/usr/bin/bash
# E-231 steps 2 to 4 (VIRTUAL): the lab VM tgos-dev (snapshot m6-protected-0.1.8, Secure Boot, software TPM) switched to the pinning
# prototype localhost/tgos:pin-d1476ef, served signed with the lab's update key at the lab registry (as lab/count-starts-test.sh does);
# collect-boot.sh (evidence/pinning/tools at d1476ef) before the restart and at the first start, which is the General entry of the new
# deployment (GRUB's next_entry). Step 4 needs the fsverity program; HANDOFF-pinning-prototype.md: if it is absent, stop there and report.
export HOME=/root; cd /srv/tgos-lab/work/dev-checkout; source lab/lib.sh; set +e; set -u
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144
VM=tgos-dev; FROM=m6-protected-0.1.8; REG=registry.tgos.lab:5000; ADDR=$REG/tgos:e231; KEYS="$LAB_KEYS/image-signing"
EV=/srv/tgos-lab/work/e231-evidence; CB=$EV/collect-boot.sh; IMAGE=localhost/tgos:pin-d1476ef
gssh() { lab/vm-ssh.sh "$VM" "$@"; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
wait_ssh() { for _ in $(seq 60); do gssh true >/dev/null 2>&1 && return 0; sleep 5; done; return 1; }
collect() { gssh 'sudo bash -s' <"$CB" >"$EV/$1.txt" 2>&1; echo "--- collect-boot.sh -> $1.txt:"; cat "$EV/$1.txt"; }
trap 'echo; echo "STOPPED EARLY"; lab/vm-stop.sh "$VM" 2>&1 | tail -1' EXIT
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! another lab VM runs: one VM at a time"; exit 1; }

step "the image and the VM"
echo "$IMAGE $(podman image inspect $IMAGE --format '{{.Id}} {{ index .Labels "org.opencontainers.image.revision" }}')"
lab/image-update-test.sh registry >/dev/null
lab/vm-stop.sh "$VM" >/dev/null 2>&1 || true
lab/vm-snapshot.sh "$VM" revert "$FROM" 2>&1 | tail -1
lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
VM=$VM lab/image-update-test.sh guest-trust
gssh 'sudo systemctl disable --now uupd.timer 2>&1 | tail -1; true'
gssh 'rpm-ostree status --booted | grep -E "Version|Digest"; cat /proc/cmdline' 2>&1

step "2: publish, switch (timed), and collect-boot.sh before the restart"
skopeo copy --quiet --dest-tls-verify=false --dest-compress-format zstd --dest-compress-level 3 \
  --sign-by-sigstore-private-key "$KEYS/tgos-lab-updates.private" --sign-passphrase-file "$KEYS/tgos-lab-updates.pass" \
  "containers-storage:$IMAGE" "docker://$ADDR" || { echo "!! publish failed"; exit 1; }
D=$(skopeo inspect --tls-verify=false "docker://$ADDR" | python3 -I -c 'import json, sys; print(json.load(sys.stdin)["Digest"])'); echo "$ADDR serves $IMAGE: $D"
gssh "s=\$(date +%s); sudo bootc switch --enforce-container-sigpolicy $ADDR 2>&1 | tail -4; echo \"bootc switch took \$(( \$(date +%s) - s )) s\"" 2>&1
collect before-restart
echo "--- the staged deployment's .ostree.cfs (if ostree wrote it already):"
gssh 'sudo sh -c "ls -la /ostree/deploy/default/deploy/*/.ostree.cfs 2>&1; ostree admin status 2>&1 | head -12"' 2>&1

step "3: restart into the new deployment's General entry (next_entry=tgos-general-0, written after finalization by tgos-bootentries-finalize)"
gssh 'sudo mount -o remount,rw /boot && sudo grub2-editenv - set next_entry=tgos-general-0 && sudo grub2-editenv list | grep -E "^(next_entry|boot_)"; sudo mount -o remount,ro /boot' 2>&1
t0=$(date +%s); gssh 'sudo systemctl reboot' >/dev/null 2>&1; sleep 15; wait_ssh || { echo "!! no ssh after the restart"; exit 1; }
gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1; echo "from the restart to a running system: $(( $(date +%s) - t0 )) s (with the shutdown's finalization)"
gssh 'cat /proc/cmdline; echo; sudo bootc status --format=json | python3 -I -c "import json, sys; b = json.load(sys.stdin)[\"status\"][\"booted\"][\"image\"]; print(\"booted:\", b[\"image\"][\"image\"], b[\"imageDigest\"])"; systemd-analyze 2>&1 | head -2; sudo journalctl -b -1 -o short-monotonic --no-pager -u ostree-finalize-staged.service -u tgos-bootentries-finalize.service | tail -8' 2>&1
collect general-first-boot
echo "--- the boot entries: does the new protected entry carry systemd.tpm2_measured_os=1?"
gssh 'sudo sh -c "for f in /boot/loader/entries/*.conf; do echo \"## \$f\"; grep -E \"^(title|options)\" \$f; done; grep -n \"menuentry\" /boot/grub2/custom.cfg | head -6; tgos bootentries status 2>&1 | head -8"' 2>&1

step "4: the migration needs the fsverity program"
o=$(gssh 'command -v fsverity || echo "absent: fsverity"; rpm -q fsverity-utils; cat /usr/share/tgos/build/initramfs-programs.txt | grep -E "absent|fsverity"; sudo grep -A3 -i ex-integrity /ostree/repo/config || echo "(no [ex-integrity] section)"' 2>&1); echo "$o"
echo "--- fs-verity on a sample of objects, read with the FS_IOC_MEASURE_VERITY ioctl (read-only; collect-boot.sh's count needs the program):"
gssh 'sudo python3 -I -' <<'PY' 2>&1
import fcntl, glob, os, struct, itertools
FS_IOC_MEASURE_VERITY = 0xc0046686
n = w = 0; errs = {}
for p in itertools.islice(glob.iglob("/sysroot/ostree/repo/objects/*/*.file"), 500):
    n += 1
    try:
        fd = os.open(p, os.O_RDONLY)
        try:
            buf = bytearray(struct.pack("HH", 0, 64) + bytes(64))
            fcntl.ioctl(fd, FS_IOC_MEASURE_VERITY, buf); w += 1
        finally: os.close(fd)
    except OSError as e: errs[e.errno] = errs.get(e.errno, 0) + 1
print(f"objects sampled: {n}, with fs-verity: {w}, errors by errno: {errs} (61 ENODATA = no fs-verity on the file)")
import subprocess; print(subprocess.run(["findmnt", "-no", "FSTYPE,OPTIONS", "/sysroot"], capture_output=True, text=True).stdout.strip())
PY
if grep -q "absent: fsverity" <<<"$o"; then
  echo; echo "STOP at step 4 (HANDOFF-pinning-prototype.md): the image has no fsverity program, so the migration (fsverity enable on every object) cannot run as written."
fi
trap - EXIT
lab/vm-stop.sh "$VM" 2>&1 | tail -1
echo "##### e231-vm done $(date -u +%T)"
