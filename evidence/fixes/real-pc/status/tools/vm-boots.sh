#!/usr/bin/env bash
# The boots recorded in this folder: 0.1.7 in a lab VM (VIRTUAL), with its own code or with the two changed files, and with a splash process that ends at
# once, ends late, or does not end. Runs inside the lab container (lab/host-container.sh). Needs the LAB disk image of 0.1.7 and Fedora's strace package.
#
#   vm-boots.sh create                 VM status-boot: Secure Boot on, vTPM, vIOMMU; kernel key enrolled; its db also holds a certificate with the serial number 0
#   vm-boots.sh files                  put the lab's units, strace and the changed files into the VM
#   vm-boots.sh boot CODE SPLASH OUT   CODE: old | new; SPLASH: normal | slow | stays | late; restarts, waits for the snapshot, writes what happened into OUT
source /work/tgos/lab/lib.sh
VM=status-boot
S=/srv/tgos-lab/work/status
G=/var/lib/status-lab                                   # in the VM
gssh() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }

create() {
  local qcow d vars
  qcow=$(ls "$LAB_IMAGES"/tgos/tgos-*-tgos.0.1.7-x86_64-LAB.qcow2)
  (cd "$LAB_IMAGES/tgos" && sha256sum -c "$(basename "$qcow").sha256")
  podman run --rm --pull=never --network=none localhost/tgos:0.1.7 cat /etc/pki/akmods/certs/akmods-ublue.der >"$S/akmods-ublue.der"
  python3 "$S/vm/serial-zero.py" "$S/serial-zero.der"
  "$REPO/lab/vm-create.sh" "$VM" --base "$qcow" --size 64G --mem 3072 --cpus 4
  d=$(vm_dir "$VM"); vars=$(ls "$d"/vars-sb.*); cp "$vars" "$vars.orig"
  # The MOK is the lab's usual shortcut for the blue screen (lab/image-validate.sh). The second certificate verifies nothing, like the vendor's one on the real PC.
  virt-fw-vars --input "$vars.orig" --output "$vars" --add-mok 605dab50-e046-4300-abb6-3dd810dd8b23 "$S/akmods-ublue.der" \
    --add-db 11111111-2222-3333-4444-123456789abc "$S/serial-zero.der"
  "$REPO/lab/vm-start.sh" "$VM" --sb on
  for _ in 1 2 3 4 5; do                                # the first start may restart by itself once; sshd is off in the image
    python3 "$REPO/lab/vm-console.py" "$VM" --timeout 900 -- 'sudo systemctl enable --now sshd.service' 'systemctl is-active sshd' 2>&1 | tail -2 || true
    for _ in $(seq 40); do gssh true 2>/dev/null && return 0; sleep 3; done
  done
  die "no ssh"
}

files() {
  gssh "sudo install -d -m 0755 $G $G/new && sudo tee $G/new/helper.py >/dev/null" <"$S/new/helper.py"
  gssh "sudo tee $G/new/measured.py >/dev/null" <"$S/new/measured.py"
  gssh "sudo tee /usr/local/bin/strace >/dev/null && sudo chmod 0755 /usr/local/bin/strace && sudo restorecon /usr/local/bin/strace" <"$S/strace-bin/usr/bin/strace"
  gssh "sudo bash -s" <<'EOF'
set -eu
cat >/etc/systemd/system/status-lab-slow.service <<'U'
[Unit]
Description=LAB: the splash process ends 1 s later (strace holds plymouthd at its last system call)
DefaultDependencies=no
After=tgos-protected-hardening.service plymouth-start.service
RequiresMountsFor=/var/usrlocal/bin
Before=plymouth-quit.service plymouth-quit-wait.service
[Service]
Type=exec
ExecStart=/bin/sh -c 'exec /usr/local/bin/strace -f -ttt -T -y -o /run/status-lab.strace -e trace=close,munmap,ioctl,shutdown,exit_group -e inject=exit_group:delay_enter=1000000 -p $$(pidof plymouthd)'
ExecStartPost=/bin/sh -c 'for i in $$(seq 100); do grep -q "^TracerPid:.*[1-9]" /proc/$$(pidof plymouthd)/status && exit 0; sleep 0.05; done; exit 1'
[Install]
WantedBy=sysinit.target
U
cat >/etc/systemd/system/status-lab-stays.service <<'U'
[Unit]
Description=LAB: a process from before the capability drop that does not end, and its child, which ends after 8 s and is never collected (a zombie)
DefaultDependencies=no
Before=tgos-protected-hardening.service
[Service]
Type=exec
ExecStart=/bin/sh -c '/usr/bin/sleep 8 & exec /usr/bin/sleep infinity'
[Install]
WantedBy=sysinit.target
U
cat >/etc/systemd/system/status-lab-late.service <<'U'
[Unit]
Description=LAB: 200 s pass before the capability drop (somebody types the passphrase of an encrypted disk late)
DefaultDependencies=no
Before=tgos-protected-hardening.service
[Service]
Type=oneshot
ExecStart=/usr/bin/sleep 200
[Install]
WantedBy=sysinit.target
U
systemctl daemon-reload
rpm -q strace plymouth systemd; /usr/local/bin/strace -V | head -1
EOF
}

boot() {
  local code=$1 splash=$2 out=$3 before
  gssh "sudo bash -s $code $splash" <<'EOF'
set -eu
D=/etc/systemd/system/tgos-status.service.d
rm -rf $D /etc/systemd/system.conf.d/90-status-lab.conf
systemctl disable -q status-lab-slow status-lab-stays status-lab-late
if [[ $1 == new ]]; then
  mkdir -p $D
  printf '[Service]\nBindReadOnlyPaths=%s\nBindReadOnlyPaths=%s\n' /var/lib/status-lab/new/helper.py:/usr/lib/tgos/src/tgos/dashboard/helper.py \
    /var/lib/status-lab/new/measured.py:/usr/lib/tgos/src/tgos/policy/measured.py >$D/90-status-lab.conf
fi
case $2 in
  slow) systemctl enable -q status-lab-slow ;;
  stays) systemctl enable -q status-lab-stays ;;
  late) systemctl enable -q status-lab-slow status-lab-late; mkdir -p /etc/systemd/system.conf.d; printf '[Manager]\nDefaultDeviceTimeoutSec=600\n' >/etc/systemd/system.conf.d/90-status-lab.conf ;;
esac
EOF
  before=$(gssh cat /proc/sys/kernel/random/boot_id)
  gssh 'sudo systemctl reboot' 2>/dev/null || true
  for _ in $(seq 300); do
    sleep 3
    [[ "$(gssh 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null)" =~ ^[0-9a-f-]{36}$ ]] || continue
    [[ "$(gssh 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null)" != "$before" ]] && break
  done
  gssh 'timeout 600 systemctl is-system-running --wait' >/dev/null 2>&1 || true
  {
    echo "# VIRTUAL (lab VM, vTPM). Code of tgos-status.service: $code. Splash process: $splash."
    gssh "sudo bash -s $code" <<'EOF'
echo "# $(. /etc/os-release; echo "$IMAGE_VERSION"), kernel $(uname -r), $(mokutil --sb-state | head -1), boot of $(date -u -d "$(uptime -s)" +%FT%TZ)"
if [[ $1 == new ]]; then echo "# the service sees these two changed files:"; (cd /var/lib/status-lab/new && sha256sum helper.py measured.py)
else echo "# the installed files:"; (cd /usr/lib/tgos/src/tgos && sha256sum dashboard/helper.py policy/measured.py); fi
echo; echo "## recorded at the capability drop (/run/tgos/protected-hardening.json), and the same start?"
python3 -I - <<'P'
import json
d = json.load(open("/run/tgos/protected-hardening.json"))
print("result", d["result"], "| this start:", d["boot_id"] == open("/proc/sys/kernel/random/boot_id").read().strip(), "| rawio_holders", json.dumps(d["rawio_holders"]))
P
echo; echo "## journal (seconds since the start of the kernel)"
journalctl -b -o short-monotonic --no-hostname --no-pager -u plymouth-start -u plymouth-quit -u plymouth-quit-wait -u tgos-protected-hardening -u tgos-status -u 'status-lab-*' | grep -vE 'raw SCSI|Expected|iommu' | cut -c1-420
echo; echo "## when plymouthd was gone (systemctl show plymouth-start.service, microseconds since the start of the kernel)"
systemctl show plymouth-start.service -p ExecMainPID -p ExecMainExitTimestampMonotonic
if [[ -s /run/status-lab.strace ]]; then
  echo; echo "## the last system calls of plymouthd (strace: pid, time of day, call, <duration>)"
  tail -n 25 /run/status-lab.strace | cut -c1-200
fi
echo; echo "## the recorded processes now"
python3 -I - <<'P'
import json
for h in json.load(open("/run/tgos/protected-hardening.json"))["rawio_holders"]:
    try:
        st = dict(l.split(":", 1) for l in open(f"/proc/{h['pid']}/status").read().splitlines())
        print(h["pid"], h["comm"], "|", "; ".join(f"{k} {st[k].strip()}" for k in ("Name", "State", "CapBnd")))
    except FileNotFoundError:
        print(h["pid"], h["comm"], "| gone")
P
echo; echo "## active since (microseconds since the start of the kernel)"
systemctl show -p Id -p ActiveEnterTimestampMonotonic plymouth-quit-wait.service plasmalogin.service multi-user.target graphical.target | paste -sd' ' | sed 's/  */ /g; s/ Id=/\nId=/g'
echo; echo "## the snapshot that the dashboard shows"
python3 -I - <<'P'
import json
d = json.load(open("/run/tgos/status.json"))
print("verdict:", d["verdict"]["state"], "| not passed:", [c["id"] + " " + c["status"] for c in d["checks"] if c["status"] not in ("pass", "n/a")])
c = next(c for c in d["checks"] if c["id"] == "PM-2")
print("PM-2", c["status"] + ":", c["detail"][:900])
P
echo; echo "## the dashboard of the user, without its window (tgos-dashboard --dump-model)"
sudo -u tgos tgos-dashboard --dump-model 2>/dev/null | python3 -I -c 'import json, sys; v = json.load(sys.stdin)["verdict"]; print({k: v[k] for k in ("state", "label") if k in v})'
EOF
  } >"$out" 2>&1
  cat "$out"
}
"$@"
