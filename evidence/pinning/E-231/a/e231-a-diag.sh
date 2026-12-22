#!/usr/bin/bash
# E-231 A, diagnosis (VIRTUAL): what the initrd of the failing protected start has done before it switches root. From the offline snapshot
# e231-switched (the switch to tgos:e231 done, next_entry=tgos-general-0): the General start; there, rd.systemd.break=pre-switch-root is added
# to the new protected entry's options (lab only, this one VM); the restart takes that entry and systemd's breakpoint gives a root shell on
# the serial console after initrd.target (after tgos-measure-deployment) and before initrd-cleanup (before the leave-initrd phase).
# There: /proc/cmdline, PCR 8, 9 and 11 from sysfs, systemd's PCR log, the units' journal, the mounts, a read of /sysroot's systemd, dmesg.
# Then the shell is left, the start goes on, and the console shows how it ends.
export HOME=/root; cd /srv/tgos-lab/work/dev-checkout; source lab/lib.sh; set +e; set -u
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144
VM=tgos-dev; SNAP=e231-switched; EV=/srv/tgos-lab/work/e231-evidence/a; SER=$LAB_VMS/$VM/logs/serial.log; SOCK=$LAB_VMS/$VM/run/serial.sock
D=sha256:018f39fa74cc2adad17288e428cfbd8a71ab1c000b43b80098882ac10c844f14
gssh() { lab/vm-ssh.sh "$VM" "$@"; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
trap 'echo; echo "STOPPED EARLY"; lab/vm-stop.sh "$VM" 2>&1 | tail -1' EXIT

step "the VM from $SNAP: the General start"
lab/vm-stop.sh "$VM" 2>&1 | tail -1
lab/vm-snapshot.sh "$VM" revert "$SNAP" 2>&1 | tail -1
lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
o=$(gssh 'timeout 300 systemctl is-system-running --wait; grep -o "tgos.mode=[a-z]*" /proc/cmdline; sudo bootc status --format=json | python3 -I -c "import json,sys; print(\"booted image:\", json.load(sys.stdin)[\"status\"][\"booted\"][\"image\"][\"imageDigest\"])"' 2>&1); echo "$o"
grep -q 'tgos.mode=general' <<<"$o" && grep -q "booted image: $D" <<<"$o" || { echo "!! not the General start of $D"; exit 1; }

step "rd.systemd.break=pre-switch-root on the new protected entry (the one with systemd.tpm2_measured_os=1)"
o=$(gssh 'f=$(sudo grep -l "systemd.tpm2_measured_os=1" /boot/loader/entries/*.conf); echo "entry: $f"; [ $(echo "$f" | wc -w) = 1 ] || exit 1
  sudo mount -o remount,rw /boot && sudo sed -i "/^options /s/\$/ rd.systemd.break=pre-switch-root/" "$f"; sudo mount -o remount,ro /boot
  sudo grep -o "systemd.tpm2_measured_os=1\|rd.systemd.break=[a-z-]*" "$f" | tr "\n" " "; echo; sudo grub2-editenv list | grep -E "^(next_entry|saved_entry|boot_)"' 2>&1); echo "$o"
grep -q "rd.systemd.break=pre-switch-root" <<<"$o" || { echo "!! the word is not on the entry"; exit 1; }

step "the restart into the default entry; the shell at the breakpoint on the serial console"
L0=$(wc -l <"$SER")
gssh 'sudo systemctl reboot' >/dev/null 2>&1
python3 -I - "$SOCK" "$EV/initrd-at-pre-switch-root.txt" <<'PY'
import re, socket, sys, time
ANSI = re.compile(rb"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07\x1b]*(\x07|\x1b\\)|\x1bP[^\x1b]*\x1b\\")
s = socket.socket(socket.AF_UNIX); s.connect(sys.argv[1]); s.settimeout(0.5)
buf = b""
def wait(pat, secs, poke=None):
    global buf
    end = time.time() + secs; last = 0
    while time.time() < end:
        try: buf += s.recv(65536)
        except socket.timeout: pass
        clean = ANSI.sub(b"", buf)
        if re.search(pat, clean): return clean
        if poke and time.time() - last > 5: s.sendall(poke); last = time.time()
    raise SystemExit(f"!! no {pat!r} within {secs}s; tail: {ANSI.sub(b'', buf)[-600:]!r}")
t0 = time.time()
wait(rb"Breakpoint Before Switching Root|breakpoint-pre-switch-roo", 600)  # systemd cuts the unit name on an 80-column console
time.sleep(3); buf = b""
s.sendall(b"\r"); wait(rb"[#$] ?$", 60)
print(f"the breakpoint's shell after {time.time()-t0:.0f} s of this start", flush=True)
cmds = r"""
echo ==cmdline; cat /proc/cmdline
echo ==pcrs; for i in 8 9 11; do echo "PCR $i: $(cat /sys/class/tpm/tpm0/pcr-sha256/$i)"; done
echo ==measure-log; cat /run/log/systemd/tpm2-measure.log; echo
echo ==units; systemctl status tgos-measure-deployment.service systemd-pcrphase-initrd.service ostree-prepare-root.service --no-pager -l 2>&1 | grep -vE '^\s*$'
echo ==journal; journalctl -b --no-pager -o short-monotonic -u tgos-measure-deployment.service -u ostree-prepare-root.service -u systemd-pcrphase-initrd.service 2>&1 | tail -40
echo ==mounts; grep -E ' /sysroot' /proc/self/mountinfo
echo ==read; ls -l /sysroot/usr/lib/systemd/systemd /sysroot/sbin/init 2>&1; cat /sysroot/usr/lib/systemd/systemd >/dev/null; echo "read of /sysroot/usr/lib/systemd/systemd: exit $?"; cat /sysroot/usr/lib/os-release 2>&1
echo ==dmesg; dmesg | grep -iE 'verity|overlay|composefs|erofs|EIO|Input/output' | tail -30
echo ==prepare-root.conf; cat /usr/lib/ostree/prepare-root.conf /etc/ostree/prepare-root.conf 2>&1
echo ==E""ND
"""
for line in cmds.strip().splitlines():
    s.sendall(line.encode() + b"\r"); time.sleep(0.4)
out = wait(rb"\n==END", 180)
text = out.decode(errors="replace").replace("\r", "")
open(sys.argv[2], "w").write(text)
print(text)
buf = b""
s.sendall(b"exit\r")
print("--- the shell left; how the start ends:", flush=True)
try:
    out = wait(rb"Freezing execution|login:|Reached target.*Graphical|emergency", 180)
    print("\n".join(l for l in out.decode(errors="replace").replace("\r", "").splitlines() if re.search(r"Failed|Freezing|init|login|emergency|verity", l))[-3000:])
except SystemExit as e:
    print(e)
PY
echo "--- the console of this start: $(tail -n +$((L0+1)) "$SER" | wc -l) lines"
tail -n +$((L0+1)) "$SER" | sed 's/\x1b\[[0-9;?]*[A-Za-z]//g' | tr -d '\r' >"$EV/serial-of-the-diagnosis-start.txt"
python3 lab/vm-display.py "$VM" shot "$EV/screen-after-the-diagnosis.png" 2>&1 | tail -1
trap - EXIT
lab/vm-stop.sh "$VM" 2>&1 | tail -1
echo "##### e231-a-diag done $(date -u +%T)"
