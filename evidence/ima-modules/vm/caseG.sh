#!/usr/bin/bash
# Case G, E-373 (audit; VIRTUAL, a lab VM only: modules are loaded in the VM, never on the PC). tgos-dev from SNAP (the build SHA, 7.3.6).
#   G-A. a normal protected start, as root: /proc/modules, IMA's ascii_runtime_measurements, IMA's policy (if it can be read); every
#        module in /proc/modules with no IMA entry
#   G-B. one protected start with ima_policy=critical_data: added to the entry's options line in /boot/loader/entries for that start (a lab
#        edit, the snapshot takes it back; not typed at GRUB's menu): the same files; `modprobe -v dummy`; one extra/*.ko.xz decompressed
#        into `insmod /dev/stdin`; IMA's list again (kernel_version and init_module entries)
export HOME=/root; set +e; set -u
SHA=${SHA:?}; S7=${SHA:0:7}; SRC=/srv/tgos-lab/work/dev-$S7-src; RUN=/srv/tgos-lab/run; VM=tgos-dev; SNAP=${SNAP:?}
EV=/srv/tgos-lab/work/dev-$S7-evidence/caseG
cd $SRC && source lab/lib.sh && set +e && set -u; source $RUN/cb3-lib.sh
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! a lab VM runs"; exit 1; }
mkdir -p $EV; trap 'echo; echo "STOPPED EARLY"; lab/vm-stop.sh "$VM" --force 2>&1 | tail -1' EXIT
three() {  # LABEL: the three files and the modules without an IMA entry
  vssh 'sudo bash -s' >$EV/$1.txt 2>&1 <<'EOS'
echo "# $(uname -r); $(tr ' ' '\n' </proc/cmdline | grep -E '^(tgos\.mode|ima_policy|ima_appraise|ima)=' | tr '\n' ' ')"
echo "## /proc/modules"; cat /proc/modules
echo "## ascii_runtime_measurements"; cat /sys/kernel/security/ima/ascii_runtime_measurements
echo "## policy"; cat /sys/kernel/security/ima/policy 2>&1
echo "## modules with no IMA entry (by name; IMA's entries name the file)"
python3 -I - <<'PY'
import re
mods = [l.split()[0] for l in open("/proc/modules")]
ima = open("/sys/kernel/security/ima/ascii_runtime_measurements").read()
named = {re.sub(r"\.ko(\.xz|\.zst|\.gz)?$", "", m.split("/")[-1]).replace("-", "_") for m in re.findall(r"\S+\.ko(?:\.xz|\.zst|\.gz)?\b", ima)}
missing = [m for m in mods if m.replace("-", "_") not in named]
print(f"{len(mods)} modules loaded; {len(named)} module files named in IMA's list; without an entry: {len(missing)}")
print(" ".join(sorted(missing)))
PY
EOS
  grep -A2 "## modules with no IMA entry" $EV/$1.txt | cut -c1-300
  vssh 'sudo tgos status --json; echo "exit $?" >&2' >$EV/$1-status.json 2>$EV/$1-status-exit.txt   # K-12 (E-374) when the build has it
  python3 -I -c 'import json,sys; d=json.load(open(sys.argv[1])); c=[x for x in (d.get("checks") or d.get("results") or []) if str(x.get("id","")).startswith("K-12")]; print("K-12:", json.dumps(c[0]) if c else "not in this build")' $EV/$1-status.json 2>&1 | cut -c1-600 | tee $EV/$1-k12.txt; }
step "G-A. a normal protected start"
lab/vm-stop.sh "$VM" >/dev/null 2>&1; lab/vm-snapshot.sh "$VM" revert $SNAP 2>&1 | tail -1; [[ ${PIPESTATUS[0]} == 0 ]] || exit 1
lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1; vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
three GA
if grep -q 'ima_policy=critical_data' <(head -1 $EV/GA.txt); then   # E-375 (PR 215) in the build: the protected entry has it
step "G1. IMA's first three entries (E-375: boot_aggregate, then kernel_version as entry 1); G2 is GA's K-12"
vssh 'sudo head -3 /sys/kernel/security/ima/ascii_runtime_measurements' 2>&1 | cut -c1-300 | tee $EV/G1-head3.txt
PICK='pick() { for n in dummy nlmon ifb vcan; do grep -qw "^${n//-/_}" /proc/modules && continue; p=$(modinfo -n "$n" 2>/dev/null); [[ $p == *.ko* ]] && { echo "$n"; return; }; done; }'
step "G3. modprobe -v of one module of the release that is not loaded"
vssh 'sudo bash -s' >$EV/G3-load.txt 2>&1 <<EOS
$PICK
m=\$(pick); echo "## modprobe -v \$m"; modprobe -v "\$m"; echo "rc=\$?"; grep -w "^\$m" /proc/modules
EOS
cat $EV/G3-load.txt | cut -c1-200; three G3
step "G4a. one more module: its .ko.xz copied to /tmp, xz -dk, insmod of the .ko (finit_module; expected K-12 fail, D-133)"
vssh 'sudo bash -s' >$EV/G4a-load.txt 2>&1 <<EOS
$PICK
m=\$(pick); f=\$(modinfo -n "\$m"); echo "## \$m: \$f"; cp "\$f" /tmp/; k=/tmp/\$(basename "\$f"); xz -dk "\$k"; ko=\${k%.xz}
sha256sum "\$f" "\$ko"; echo "## insmod \$ko"; insmod "\$ko"; echo "rc=\$?"; grep -w "^\$m" /proc/modules
mkdir -p /var/lib/lab-g && cp "\$ko" /var/lib/lab-g/mod.ko && echo "\$m" >/var/lib/lab-g/name
EOS
cat $EV/G4a-load.txt | cut -c1-200; three G4a
step "G4b. a fresh protected start; the same bytes through the init_module syscall (expected: one more known buffer, K-12 pass)"
restart G4b || exit 1
vssh 'sudo bash -s' >$EV/G4b-load.txt 2>&1 <<'EOS'
m=$(cat /var/lib/lab-g/name); echo "## $m before"; grep -w "^$m" /proc/modules || echo "(not loaded)"
cp /var/lib/lab-g/mod.ko /tmp/mod.ko; sha256sum /tmp/mod.ko; echo "## init_module (syscall 175) of /tmp/mod.ko"
python3 -c 'import ctypes,sys; d=open(sys.argv[1],"rb").read(); print(ctypes.CDLL(None,use_errno=True).syscall(175, d, len(d), b""), ctypes.get_errno())' /tmp/mod.ko
grep -w "^$m" /proc/modules
EOS
cat $EV/G4b-load.txt | cut -c1-200; three G4b
else
step "G-B. one protected start with ima_policy=critical_data"
E=$(vssh 'p=$(tr " " "\n" </proc/cmdline | grep "^ostree="); grep -lF "$p" /boot/loader/entries/*.conf | head -1'); echo "the running entry: $E" | tee $EV/GB-entry.txt
[[ $E == /boot/loader/entries/*.conf ]] || { echo "!! G-B: no entry"; exit 1; }
vssh "sudo mount -o remount,rw /boot; sudo sed -i '/^options /s/\$/ ima_policy=critical_data/' $E; grep '^options' $E | grep -o 'ima_policy=critical_data'" 2>&1 | tee -a $EV/GB-entry.txt
grep -qx 'ima_policy=critical_data' <(tail -1 $EV/GB-entry.txt) || { echo "!! G-B: the entry was not changed"; exit 1; }
restart GB || exit 1; three GB-before; grep -q 'ima_policy=critical_data' <(head -1 $EV/GB-before.txt) || { echo "!! G-B: the start has no ima_policy=critical_data"; exit 1; }
vssh 'sudo bash -s' >$EV/GB-load.txt 2>&1 <<'EOS'
echo "## modprobe -v dummy"; lsmod | grep -w dummy || echo "(dummy not loaded before)"; modprobe -v dummy; echo "rc=$?"
f=$(ls /usr/lib/modules/$(uname -r)/extra/*/*.ko.xz /usr/lib/modules/$(uname -r)/extra/*.ko.xz 2>/dev/null | while read -r k; do n=$(basename "$k" .ko.xz); grep -qw "^${n//-/_}" /proc/modules || { echo "$k"; break; }; done)
echo "## xz -dc $f | insmod /dev/stdin"; [ -n "$f" ] && { xz -dc "$f" | insmod /dev/stdin; echo "rc=$?"; } || echo "(no extra module that is not loaded yet)"
echo "## the IMA list's critical-data and module entries"; grep -E "kernel_version|init_module|finit_module|critical|\.ko" /sys/kernel/security/ima/ascii_runtime_measurements | cut -c1-220 | tail -30
echo "## dmesg about IMA and modules"; dmesg | grep -iE "ima|module" | tail -15
EOS
cut -c1-200 $EV/GB-load.txt | head -30; three GB-after
fi
lab/vm-stop.sh "$VM" 2>&1 | tail -1; trap - EXIT; echo "##### caseG done $(date -u +%T)"
