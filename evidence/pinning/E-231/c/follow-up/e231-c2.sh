#!/usr/bin/bash
# E-231, three follow-ups to e231-c.sh's first run (VIRTUAL), each from the offline snapshot e231-migrated:
#   7c again: e231-c.sh waited for "Press Enter for maintenance", but sulogin printed "Press Enter for system maintenance", so the
#       shell was never entered. Now: the prompt, Enter, the PCR 11 log in the emergency shell, `exit`, the next prompt, the log again.
#   7a's General start again, to see why `tail -c` missed the appended text although sha256sum named the changed object: the size
#       stat reports and the bytes read, for /usr/bin/true after the change.
#   7b: why the start with 0.1.8's .ostree.cfs froze: composefs-info dump of both images for /usr/lib/systemd/systemd and the object's
#       real fs-verity digest (FS_IOC_MEASURE_VERITY), in a protected start without any change.
export HOME=/root; cd /srv/tgos-lab/work/dev-checkout; source lab/lib.sh; set +e; set -u
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144
VM=tgos-dev; SNAP=e231-migrated; EV=/srv/tgos-lab/work/e231-evidence/c2; SER=$LAB_VMS/$VM/logs/serial.log
SX="python3 -I /srv/tgos-lab/run/sx.py $LAB_VMS/$VM/run/serial.sock"; mkdir -p "$EV"
gssh() { lab/vm-ssh.sh "$VM" "$@"; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
bootid() { gssh 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null; }
wait_new_boot() { local b; for _ in $(seq ${2:-120}); do b=$(bootid) && [[ -n $b && $b != "$1" ]] && return 0; sleep 5; done; return 1; }
console_since() { tail -n +$(( $1 + 1 )) "$SER" | sed 's/\x1b\[[0-9;?]*[A-Za-z]//g; s/\x1b\][^\x1b\x07]*\(\x07\|\x1b\\\)//g' | tr -d '\r'; }
fresh() {
  lab/vm-stop.sh "$VM" >/dev/null 2>&1 || true
  lab/vm-snapshot.sh "$VM" revert "$SNAP" 2>&1 | tail -1; [[ ${PIPESTATUS[0]} == 0 ]] || return 1
  lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1 && gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
}
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! another lab VM runs"; exit 1; }
trap 'echo; echo "STOPPED EARLY"; lab/vm-stop.sh "$VM" 2>&1 | tail -1' EXIT

step "7b: composefs-info of both deployments' images for /usr/lib/systemd/systemd, and the object's fs-verity digest (no change made)"
if fresh; then
  gssh 'sudo bash -s' <<'SH' 2>&1 | tee "$EV/7b-cfs-digests.txt"
b=$(sudo ostree admin --print-current-dir); r=$(ls -d /sysroot/ostree/deploy/default/deploy/*.0 | grep -v "$(basename $b)" | head -1)
for d in "$b" "$r"; do echo "## $d/.ostree.cfs (sha256 $(sha256sum $d/.ostree.cfs | cut -c1-16)...)"; composefs-info dump $d/.ostree.cfs | grep -E '^/usr/lib/systemd/systemd ' | cut -c1-400; done
for d in "$b" "$r"; do composefs-info dump $d/.ostree.cfs | awk '$1=="/usr/lib/systemd/systemd"{print $(NF)}'; done | sort -u | while read -r p; do
  f=/sysroot/ostree/repo/objects/$p; [ -f "$f" ] || f=/sysroot/ostree/repo/objects/${p:0:2}/${p:2}
  echo "## object named by an image: $p"; ls -l "$f" 2>&1 | cut -c1-200
  python3 -I - "$f" <<'PY'
import fcntl, os, struct, sys
fd = os.open(sys.argv[1], os.O_RDONLY); buf = bytearray(struct.pack("<HH", 0, 64) + bytes(64))
try:
    fcntl.ioctl(fd, 0xC0046686, buf, True); alg, n = struct.unpack("<HH", buf[:4]); print("FS_IOC_MEASURE_VERITY:", alg, buf[4:4 + n].hex())
except OSError as e: print("FS_IOC_MEASURE_VERITY:", e)
PY
done
echo "## composefs-info measure-file of the booted systemd binary (the digest the image should name)"; composefs-info measure-file /usr/lib/systemd/systemd 2>&1 | head -2
SH
else echo "7b: the start did not come up"; fi

step "7a: the changed /usr/bin/true in a General start: stat's size and the bytes read"
if fresh; then
  gssh 'c=$(rpm-ostree status --json | python3 -I -c "import json,sys; print([d for d in json.load(sys.stdin)[\"deployments\"] if d[\"booted\"]][0][\"checksum\"])")
    s=$(sudo ostree ls --repo=/sysroot/ostree/repo -C "$c" /usr/bin/true | awk "{print \$5}"); f=/sysroot/ostree/repo/objects/${s:0:2}/${s:2}.file
    sudo mount -o remount,rw /sysroot && sudo cp -p "$f" /sysroot/e231-true && printf "\n# changed by E-231 7a\n" | sudo tee -a /sysroot/e231-true >/dev/null && sudo mv -f /sysroot/e231-true "$f"; echo "mv: exit $?"; sudo mount -o remount,bind,ro /sysroot
    echo "object size now: $(sudo stat -c %s "$f")"; sudo mount -o remount,rw /boot && sudo grub2-editenv - set next_entry=tgos-general-0; sudo mount -o remount,ro /boot' 2>&1 | tee "$EV/7a-attack.txt"
  b0=$(bootid); gssh 'sudo systemctl reboot' >/dev/null 2>&1
  if wait_new_boot "$b0" 120; then
    gssh 'grep -o "tgos.mode=[a-z]*" /proc/cmdline; echo "stat size: $(stat -c %s /usr/bin/true)"; echo "bytes read: $(cat /usr/bin/true | wc -c)"; echo "sha256 of what is read: $(sha256sum < /usr/bin/true | cut -c1-16)"
      echo "the last 22 bytes read (by a stream, not a seek):"; cat /usr/bin/true | tail -c 22 | od -c | head -3; echo "tail -c 22 on the file:"; tail -c 22 /usr/bin/true | od -c | head -2' 2>&1 | tee "$EV/7a-general-size.txt"
  else echo "7a: the General start did not come up"; fi
else echo "7a: the start did not come up"; fi

step "7c again: .ostree.cfs renamed away; the emergency shell on the serial console"
if fresh; then
  gssh 'b=$(sudo ostree admin --print-current-dir); sudo mount -o remount,rw /sysroot && sudo chattr -i $b && sudo mv $b/.ostree.cfs $b/.ostree.cfs.away; echo "mv: exit $?"; sudo chattr +i $b; sudo mount -o remount,bind,ro /sysroot' 2>&1 | tee "$EV/7c-attack.txt"
  if grep -q 'mv: exit 0' "$EV/7c-attack.txt"; then
    L0=$(wc -l <"$SER"); gssh 'sudo systemctl reboot' >/dev/null 2>&1
    $SX 'wait:Press Enter for (system )?maintenance|Give root password|Cannot open access|Freezing execution|login\::420' 'sleep:2' 'send:\r' 'wait:[#$] ?$:60' \
      'send:echo ==pcr11-before-exit; cat /sys/class/tpm/tpm0/pcr-sha256/11; cat /run/log/systemd/tpm2-measure.log; echo\r' 'sleep:3' \
      'send:echo ==units; systemctl --failed --no-pager; journalctl -b --no-pager -o short-monotonic -u ostree-prepare-root.service -u tgos-emergency.service | tail -20\r' 'sleep:5' \
      'send:echo ==E""ND1\r' 'wait:\n==END1:90' 'mark' 'send:exit\r' \
      'wait:Press Enter for (system )?maintenance|Give root password|Cannot open access|Freezing execution|login\::300' 'sleep:2' 'send:\r' 'wait:[#$] ?$:60' \
      'send:echo ==pcr11-after-exit; cat /sys/class/tpm/tpm0/pcr-sha256/11; cat /run/log/systemd/tpm2-measure.log; echo\r' 'sleep:3' \
      'send:echo ==E""ND2\r' 'wait:\n==END2:90' >"$EV/7c-dialogue.txt" 2>&1; echo "sx: exit $?"
    python3 -I - "$EV/7c-dialogue.txt" <<'PY'
import hashlib, re, sys
t = open(sys.argv[1], errors="replace").read()
print("prompt seen:", re.findall(r"Press Enter for system maintenance|Give root password[^\n]*|Cannot open access[^\n]*", t)[:2])
for part in ("before-exit", "after-exit"):
    i = t.find("==pcr11-" + part + "\n")
    if i < 0: print(f"PCR 11 {part}: not reached"); continue
    seg = t[i:]; seg = seg[:seg.find("\n==E") if "\n==E" in seg else len(seg)]
    pcr = re.search(r"^([0-9A-F]{64})\s*$", seg, re.M)
    recs = re.findall(r'"sha256","digest":"([0-9a-f]{64})"\}\],"content_type":"systemd","content":\{"string":"([^"]+)"', seg)
    v = bytes(32)
    for d, s in recs: v = hashlib.sha256(v + bytes.fromhex(d)).digest()
    print(f"PCR 11 {part}: words {[s for _, s in recs]}; each digest = SHA-256 of its string: {all(hashlib.sha256(s.encode()).hexdigest() == d for d, s in recs)}; replay {v.hex().upper()[:16]}..., sysfs {pcr.group(1)[:16] if pcr else None}...; equal: {bool(pcr) and v.hex().upper() == pcr.group(1)}")
PY
    sleep 5; console_since "$L0" >"$EV/7c-console.txt"; python3 lab/vm-display.py "$VM" shot "$EV/7c-screen.png" 2>&1 | tail -1
    grep -aE "tgos-emergency|Entering emergency|Press Enter|enter-initrd|Failed|Freezing|login:" "$EV/7c-console.txt" | cut -c1-160 | head -30
  fi
else echo "7c: the start did not come up"; fi
trap - EXIT
lab/vm-stop.sh "$VM" 2>&1 | tail -1
echo "##### e231-c2 done $(date -u +%T)"
