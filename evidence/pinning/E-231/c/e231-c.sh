#!/usr/bin/bash
# E-231 steps 5 and 7 (VIRTUAL), each from the offline snapshot e231-migrated (case B: every object has fs-verity, the default entry is
# e231's protected one). HANDOFF-pinning-prototype.md steps 5 and 7, and the audit thread's questions:
#   5   the protected start: / with verity=require; PCR 11's log enter-initrd, the word, leave-initrd, sysinit, ready; the replay equals
#       tpm2_pcrread; the word's digest equals sha256sum of the booted .ostree.cfs; K-10; then 7e in the same start: systemd-pcrextend of
#       the word by hand, after ready
#   5b  the same start without a TPM (vm-start --tpm off): does it come up, how long, what the measurement does (the prototype's units
#       use systemd-pcrextend --graceful and ConditionSecurity=measured-os)
#   7a  the object behind /usr/bin/true replaced by a changed copy: the running start, a protected start, a General start
#   7b  the rollback deployment's .ostree.cfs copied over the booted one; a protected start
#   7c  .ostree.cfs renamed away; a protected start: ostree-prepare-root's failure, the emergency shell on the serial console (is it
#       password-less?), what the PCR 11 log holds there, and what `exit` does
#   7d  rd.systemd.mask=tgos-measure-deployment.service on the protected entry (written into the entry, as one start from GRUB's editor
#       would give); a protected start: the PCR 11 log, K-6
#   layered  rpm-ostree install cowsay after the migration (E-200's case): does it work (objects with fs-verity are immutable), does
#       the layered deployment's .ostree.cfs have fs-verity, does its protected start mount / with verity=require, PCR 11's word, and
#       K-11's detail from dev's tgos status at d9236014 (the prototype has no K-11)
#   crash  from e231-switched: systemd.crash_action=reboot on the new protected entry; does the freeze become a reboot, what GRUB does
# A case whose start does not come up is recorded (console, picture) and the next case starts from the snapshot again.
export HOME=/root; cd /srv/tgos-lab/work/dev-checkout; source lab/lib.sh; set +e; set -u
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144
VM=tgos-dev; SNAP=e231-migrated; EV=/srv/tgos-lab/work/e231-evidence/c; CB=/srv/tgos-lab/work/e231-collect-boot.sh
SER=$LAB_VMS/$VM/logs/serial.log; SX="python3 -I /srv/tgos-lab/run/sx.py $LAB_VMS/$VM/run/serial.sock"
D0=sha256:018f39fa74cc2adad17288e428cfbd8a71ab1c000b43b80098882ac10c844f14
mkdir -p "$EV"; PASS=0; FAIL=0
ok() { echo "+++ ok: $*"; PASS=$((PASS+1)); }
bad() { echo "+++ FAILED: $*"; FAIL=$((FAIL+1)); }
note() { echo "+++ seen: $*"; }
gssh() { lab/vm-ssh.sh "$VM" "$@"; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
bootid() { gssh 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null; }
wait_new_boot() { local b; for _ in $(seq ${2:-120}); do b=$(bootid) && [[ -n $b && $b != "$1" ]] && return 0; sleep 5; done; return 1; }
booted_digest() { gssh 'sudo bootc status --format=json' 2>/dev/null | python3 -I -c 'import json, sys; print(json.load(sys.stdin)["status"]["booted"]["image"]["imageDigest"])' 2>/dev/null; }
console_since() { tail -n +$(( $1 + 1 )) "$SER" | sed 's/\x1b\[[0-9;?]*[A-Za-z]//g; s/\x1b\][^\x1b\x07]*\(\x07\|\x1b\\\)//g' | tr -d '\r'; }
fresh() {  # CASE [vm-start args]: the VM from SNAP, started; 0 if ssh came up within 10 minutes. Sets L0 (console line) and T0
  local c=$1; shift
  lab/vm-stop.sh "$VM" >/dev/null 2>&1 || true
  lab/vm-snapshot.sh "$VM" revert "$SNAP" 2>&1 | tail -1; [[ ${PIPESTATUS[0]} == 0 ]] || { echo "$c: the revert to $SNAP failed"; return 1; }
  L0=$(wc -l <"$SER"); T0=$(date +%s)
  if lab/vm-start.sh "$VM" --sb on --iommu on "$@" --wait-ssh 600 2>&1 | tail -1; then
    gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1; echo "$c: running $(( $(date +%s) - T0 )) s after the start"; return 0
  fi
  echo "$c: no ssh within 10 minutes"; return 1
}
restart() {  # CASE: restart the running VM and wait up to 10 minutes for a new boot. Sets L0 and T0
  local c=$1 b0; b0=$(bootid); L0=$(wc -l <"$SER"); T0=$(date +%s)
  gssh 'sudo systemctl reboot' >/dev/null 2>&1
  if wait_new_boot "$b0" 120; then gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1; echo "$c: up $(( $(date +%s) - T0 )) s after the restart"; return 0; fi
  echo "$c: no new start within 10 minutes"; return 1
}
stuck() {  # CASE: a start that did not come up: the console since L0, a picture
  echo "--- $1: the console of this start, last 60 lines:"; console_since "$L0" | tail -60
  console_since "$L0" >"$EV/$1-console.txt"; python3 lab/vm-display.py "$VM" shot "$EV/$1-screen.png" 2>&1 | tail -1
}
pcr11() {  # the PCR 11 log's strings in order, the replay and tpm2_pcrread (from collect-boot.sh's own code)
  gssh 'sudo bash -s' <"$CB" 2>&1 | sed -n '/^## PCR 11 log/,/^## initrd units/p' | head -30
}
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! another lab VM runs: one VM at a time"; exit 1; }
for s in e231-migrated e231-switched; do [[ -d "$LAB_VMS/$VM/snapshots/$s" ]] || { echo "!! no snapshot $s (run e231-b.sh first)"; exit 1; }; done
BASE_OK=1
trap 'echo; echo "RESULT: FAIL (the run stopped early)"; lab/vm-stop.sh "$VM" 2>&1 | tail -1' EXIT

step "5: the protected start after the migration"
if fresh 5 --tpm on; then
  o=$(gssh 'tr " " "\n" </proc/cmdline | grep -E "^(tgos.mode|systemd.tpm2_measured_os)="; findmnt -no FSTYPE,OPTIONS /; systemd-analyze 2>&1 | head -1' 2>&1); echo "$o"
  grep -q '^tgos.mode=protected$' <<<"$o" && grep -q '^systemd.tpm2_measured_os=1$' <<<"$o" && [[ "$(booted_digest)" == "$D0" ]] \
    && ok "5: a protected start of $D0 with systemd.tpm2_measured_os=1" || bad "5: not the protected start of $D0"
  grep -q 'verity=require' <<<"$o" && ok "5: / is mounted with verity=require" || bad "5: / without verity=require"
  gssh 'sudo bash -s' <"$CB" >"$EV/5-collect-boot.txt" 2>&1; cat "$EV/5-collect-boot.txt"
  python3 -I - "$EV/5-collect-boot.txt" <<'PY' && ok "5: the PCR 11 log is enter-initrd, the word, leave-initrd, sysinit, ready; replay = tpm2_pcrread; the word's digest = sha256sum of .ostree.cfs" || bad "5: the PCR 11 log, the replay or the digest is not as expected"
import hashlib, re, sys
t = open(sys.argv[1]).read()
pairs = re.findall(r"^  (\S+)  sha256=([0-9a-f]{64})", t, re.M); words = [w for w, _ in pairs]
bound = all(hashlib.sha256(w.encode()).hexdigest() == d for w, d in pairs); print("each digest is the SHA-256 of its string:", bound)
cfs = re.search(r"cfs-sha256 \(what the initrd measures\): ([0-9a-f]{64})", t)
rep = re.search(r"replayed PCR 11: ([0-9a-f]{64})", t); rd = re.search(r"tpm2_pcrread\s*:.*0x([0-9A-Fa-f]{64})", t)
print("words:", words); print("cfs:", cfs and cfs.group(1)); print("replay:", rep and rep.group(1)); print("pcrread:", rd and rd.group(1))
want = ["enter-initrd", f"tgos-deployment:composefs-verity:cfs-sha256:{cfs.group(1) if cfs else '?'}", "leave-initrd", "sysinit", "ready"]
sys.exit(0 if bound and words == want and rep and rd and rep.group(1).lower() == rd.group(1).lower() else 1)
PY
  note "5: the prototype at d1476ef has no K-11 check (git grep K-11 in its src/ finds nothing)"
  grep -E '^K-10 ' "$EV/5-collect-boot.txt" | head -1 | grep -q '^K-10 pass' && ok "5: K-10 passes" || note "5: K-10 does not pass: $(grep -E '^K-10 ' "$EV/5-collect-boot.txt" | head -1 | cut -c1-200)"
  gssh 'sudo python3 -I - measure /sysroot/ostree/repo/objects' <"$EV/../b/verity.py" 2>&1 | tee "$EV/5-objects.json"
  step "7e: the word extended by hand after ready, in the same start"
  W=$(grep -o 'tgos-deployment:composefs-verity:cfs-sha256:[0-9a-f]*' "$EV/5-collect-boot.txt" | head -1)
  gssh "sudo /usr/lib/systemd/systemd-pcrextend '$W'; echo \"systemd-pcrextend: exit \$?\"" 2>&1
  pcr11 | tee "$EV/7e-pcr11.txt"
  python3 -I - "$EV/7e-pcr11.txt" "$W" <<'PY' && ok "7e: the word again after ready; the replay still equals tpm2_pcrread" || bad "7e: not as expected"
import hashlib, re, sys
t = open(sys.argv[1]).read(); w = sys.argv[2]
pairs = re.findall(r"^  (\S+)  sha256=([0-9a-f]{64})", t, re.M); words = [x for x, _ in pairs]
bound = all(hashlib.sha256(x.encode()).hexdigest() == d for x, d in pairs); print("each digest is the SHA-256 of its string:", bound)
rep = re.search(r"replayed PCR 11: ([0-9a-f]{64})", t); rd = re.search(r"tpm2_pcrread\s*:.*0x([0-9A-Fa-f]{64})", t)
print("words:", words)
sys.exit(0 if bound and words[-2:] == ["ready", w] and words.count(w) == 2 and rep and rd and rep.group(1).lower() == rd.group(1).lower() else 1)
PY
else stuck 5; bad "5: the protected start after the migration did not come up"; BASE_OK=0; fi

step "5b: the same protected start without a TPM"
if fresh 5b --tpm off; then
  UP=$(( $(date +%s) - T0 ))
  gssh 'tr " " "\n" </proc/cmdline | grep -E "^(tgos.mode|systemd.tpm2_measured_os)="; findmnt -no FSTYPE,OPTIONS /; ls /dev/tpm* 2>&1; systemd-analyze 2>&1 | head -1
    echo "--- the measuring units:"; systemctl status tgos-measure-deployment.service tgos-pin-config.service systemd-pcrphase-initrd.service systemd-pcrphase.service --no-pager 2>&1 | grep -E "●|Active:|Condition|skipped|Process:"
    echo "--- this start, about the TPM, the measurement and verity:"; sudo journalctl -b -o short-monotonic --no-pager | grep -iE "tpm|pcr|measure|verity|composefs" | head -40
    echo "--- the slowest units:"; systemd-analyze blame 2>/dev/null | head -8
    echo "--- the verdict:"; sudo tgos status --json 2>/dev/null | python3 -I -c "import json,sys; d=json.load(sys.stdin); print(d[\"verdict\"][\"state\"] if isinstance(d.get(\"verdict\"),dict) else d.get(\"verdict\")); [print(c[\"id\"], c[\"status\"], c[\"detail\"][:150]) for c in d.get(\"checks\",[]) if c.get(\"id\") in (\"TPM-1\",\"K-6\",\"K-10\",\"PM-1\",\"PM-2\")]"' 2>&1 | tee "$EV/5b-no-tpm.txt"
  console_since "$L0" >"$EV/5b-console.txt"
  grep -q '^tgos.mode=protected$' "$EV/5b-no-tpm.txt" && ok "5b: the protected start came up without a TPM, $UP s after the start" || bad "5b: the start without a TPM was not the protected entry"
else stuck 5b; note "5b: without a TPM the protected start did not come up within 10 minutes"; fi

step "7a: the object behind /usr/bin/true replaced by a changed copy"
if [[ $BASE_OK == 0 ]]; then bad "7a: skipped, the protected start after the migration did not come up (step 5)"
elif fresh 7a --tpm on; then
  o=$(gssh 'c=$(rpm-ostree status --json | python3 -I -c "import json,sys; print([d for d in json.load(sys.stdin)[\"deployments\"] if d[\"booted\"]][0][\"checksum\"])")
    l=$(sudo ostree ls --repo=/sysroot/ostree/repo -C "$c" /usr/bin/true); echo "ostree ls: $l"; s=$(echo "$l" | awk "{print \$5}")
    f=/sysroot/ostree/repo/objects/${s:0:2}/${s:2}.file; echo "object: $f"; sudo sha256sum "$f" /usr/bin/true
    sudo mount -o remount,rw /sysroot && sudo cp -p "$f" /sysroot/e231-true && printf "\n# changed by E-231 7a\n" | sudo tee -a /sysroot/e231-true >/dev/null && sudo mv -f /sysroot/e231-true "$f"; echo "mv: exit $?"; sudo mount -o remount,bind,ro /sysroot
    sudo sha256sum "$f"; echo "--- reading /usr/bin/true in this start:"; cat /usr/bin/true >/dev/null; echo "cat: exit $?"; /usr/bin/true; echo "run: exit $?"' 2>&1); echo "$o" | tee "$EV/7a-attack.txt"
  grep -q 'mv: exit 0' <<<"$o" || bad "7a: the object was not replaced"
  if restart 7a-protected; then
    o=$(gssh 'grep -o "tgos.mode=[a-z]*" /proc/cmdline; cat /usr/bin/true >/dev/null; echo "cat /usr/bin/true: exit $?"; /usr/bin/true; echo "run: exit $?"; sudo dmesg | grep -iE "verity|overlayfs" | tail -5' 2>&1); echo "$o" | tee "$EV/7a-protected.txt"
    grep -q 'tgos.mode=protected' <<<"$o" && grep -q 'cat /usr/bin/true: exit 1' <<<"$o" && ok "7a: protected: reading /usr/bin/true fails" || bad "7a: protected: reading /usr/bin/true did not fail as expected"
    gssh 'sudo mount -o remount,rw /boot && sudo grub2-editenv - set next_entry=tgos-general-0; sudo mount -o remount,ro /boot' 2>&1
    if restart 7a-general; then
      o=$(gssh 'grep -o "tgos.mode=[a-z]*" /proc/cmdline; cat /usr/bin/true >/dev/null; echo "cat /usr/bin/true: exit $?"; /usr/bin/true; echo "run: exit $?"; sha256sum /usr/bin/true; tail -c 30 /usr/bin/true | od -c | head -3' 2>&1); echo "$o" | tee "$EV/7a-general.txt"
      gssh 'tail -c 22 /usr/bin/true' 2>/dev/null | grep -q 'changed by E-231 7a' && CH=1 || CH=0
      grep -q 'tgos.mode=general' <<<"$o" && grep -q 'cat /usr/bin/true: exit 0' <<<"$o" && [[ $CH == 1 ]] && ok "7a: General: /usr/bin/true is read, and it is the changed copy" || bad "7a: General: not as expected"
    else stuck 7a-general; bad "7a: the General start did not come up"; fi
  else stuck 7a-protected; note "7a: the protected start after the change did not come up"; fi
else stuck 7a; bad "7a: the protected start from the snapshot did not come up"; fi

step "7b: the rollback deployment's .ostree.cfs copied over the booted one"
if [[ $BASE_OK == 0 ]]; then bad "7b: skipped, the protected start after the migration did not come up (step 5)"
elif fresh 7b --tpm on; then
  o=$(gssh 'b=$(sudo ostree admin --print-current-dir); [ -d "$b" ] || { echo "no deployment folder"; exit 1; }; r=$(ls -d /sysroot/ostree/deploy/default/deploy/*.0 | grep -v "$(basename $b)" | head -1); echo "booted: $b"; echo "rollback: $r"
    sudo sha256sum $b/.ostree.cfs $r/.ostree.cfs
    sudo mount -o remount,rw /sysroot && sudo chattr -i $b && sudo cp --remove-destination $r/.ostree.cfs $b/.ostree.cfs; echo "cp: exit $?"; sudo chattr +i $b; sudo mount -o remount,bind,ro /sysroot
    sudo sha256sum $b/.ostree.cfs' 2>&1); echo "$o" | tee "$EV/7b-attack.txt"
  grep -q 'cp: exit 0' <<<"$o" || bad "7b: the copy failed"
  RB=$(grep -A2 '^rollback:' <<<"$o" | grep -o '^[0-9a-f]\{64\}  .*rollback\|^[0-9a-f]\{64\}' | head -1)
  if restart 7b-protected; then
    pcr11 | tee "$EV/7b-pcr11.txt"
    gssh 'grep -o "tgos.mode=[a-z]*" /proc/cmdline; grep -E "^(VERSION|OSTREE_VERSION)=" /usr/lib/os-release; ls -l /usr/libexec/tgos-measure-deployment 2>&1; sudo tgos status --json 2>/dev/null | python3 -I -c "import json,sys; d=json.load(sys.stdin); print(\"verdict:\", d[\"verdict\"][\"state\"] if isinstance(d.get(\"verdict\"),dict) else d.get(\"verdict\"))"' 2>&1 | tee "$EV/7b-protected.txt"
    note "7b: the start came up; the word's digest is in 7b-pcr11.txt, the copied file's digest in 7b-attack.txt"
  else stuck 7b-protected; note "7b: the protected start after the copy did not come up"; fi
else stuck 7b; bad "7b: the protected start from the snapshot did not come up"; fi

step "7c: .ostree.cfs renamed away; the protected start"
if [[ $BASE_OK == 0 ]]; then bad "7c: skipped, the protected start after the migration did not come up (step 5)"
elif fresh 7c --tpm on; then
  o=$(gssh 'b=$(sudo ostree admin --print-current-dir); [ -d "$b" ] || { echo "no deployment folder"; exit 1; }
    sudo mount -o remount,rw /sysroot && sudo chattr -i $b && sudo mv $b/.ostree.cfs $b/.ostree.cfs.away; echo "mv: exit $?"; sudo chattr +i $b; sudo mount -o remount,bind,ro /sysroot; ls -a $b | grep ostree.cfs' 2>&1); echo "$o" | tee "$EV/7c-attack.txt"
  if grep -q 'mv: exit 0' <<<"$o"; then
    L0=$(wc -l <"$SER"); gssh 'sudo systemctl reboot' >/dev/null 2>&1
    # One sx call for the whole dialogue: the prompt dracut-emergency gives (after its sosreport) decides whether the shell is
    # password-less; the PCR 11 log before `exit`; after `exit` the next prompt, and the PCR 11 log again.
    $SX 'wait:Press Enter for maintenance|Give root password|Cannot open access|Freezing execution|login\::420' 'sleep:2' 'send:\r' 'wait:[#$] ?$:60' \
      'send:echo ==pcr11-before-exit; cat /sys/class/tpm/tpm0/pcr-sha256/11; cat /run/log/systemd/tpm2-measure.log; echo\r' 'sleep:3' \
      'send:echo ==units; systemctl --failed --no-pager; journalctl -b --no-pager -o short-monotonic -u ostree-prepare-root.service -u tgos-emergency.service -u tgos-measure-deployment.service | tail -25\r' 'sleep:5' \
      'send:echo ==E""ND1\r' 'wait:\n==END1:90' 'mark' 'send:exit\r' \
      'wait:Press Enter for maintenance|Give root password|Cannot open access|Freezing execution|login\::300' 'sleep:2' 'send:\r' 'wait:[#$] ?$:60' \
      'send:echo ==pcr11-after-exit; cat /sys/class/tpm/tpm0/pcr-sha256/11; cat /run/log/systemd/tpm2-measure.log; echo\r' 'sleep:3' \
      'send:echo ==E""ND2\r' 'wait:\n==END2:90' >"$EV/7c-dialogue.txt" 2>&1; echo "sx: exit $?"
    tail -80 "$EV/7c-dialogue.txt"
    grep -q 'Press Enter for maintenance' "$EV/7c-dialogue.txt" && grep -q '^==pcr11-before-exit' "$EV/7c-dialogue.txt" \
      && note "7c: the emergency shell opened on the serial console with Enter, without a password" \
      || note "7c: no password-less shell seen (see 7c-dialogue.txt: $(grep -oE 'Give root password|Cannot open access|Freezing execution|login:' "$EV/7c-dialogue.txt" | head -1))"
    python3 -I - "$EV/7c-dialogue.txt" <<'PY'
import re, sys
t = open(sys.argv[1], errors="replace").read()
for part in ("before-exit", "after-exit"):
    i = t.find("==pcr11-" + part)
    if i < 0: print(f"7c, PCR 11 log {part}: not reached"); continue
    seg = t[i:i + 20000]; seg = seg[:seg.find("==E") if "==E" in seg else len(seg)]
    print(f"7c, PCR 11 log {part}:", re.findall(r'"string":"([^"]+)"', seg))
PY
  else bad "7c: .ostree.cfs was not renamed; no restart"; fi
  sleep 5; console_since "$L0" >"$EV/7c-console.txt"; python3 lab/vm-display.py "$VM" shot "$EV/7c-screen.png" 2>&1 | tail -1
else stuck 7c; bad "7c: the protected start from the snapshot did not come up"; fi

step "7d: rd.systemd.mask=tgos-measure-deployment.service on the protected entry"
if [[ $BASE_OK == 0 ]]; then bad "7d: skipped, the protected start after the migration did not come up (step 5)"
elif fresh 7d --tpm on; then
  o=$(gssh 'f=$(sudo grep -l "systemd.tpm2_measured_os=1" /boot/loader/entries/*.conf); [ $(echo "$f" | wc -w) = 1 ] || exit 1; sudo mount -o remount,rw /boot && sudo sed -i "/^options /s/\$/ rd.systemd.mask=tgos-measure-deployment.service/" "$f"; sudo mount -o remount,ro /boot; sudo grep -o "rd.systemd.mask=[^ ]*" "$f"' 2>&1); echo "$o"
  if grep -q 'rd.systemd.mask=tgos-measure-deployment.service' <<<"$o" && restart 7d-protected; then
    pcr11 | tee "$EV/7d-pcr11.txt"
    gssh 'grep -o "tgos.mode=[a-z]*\|rd.systemd.mask=[^ ]*" /proc/cmdline; sudo tgos status --json 2>/dev/null | python3 -I -c "import json,sys; d=json.load(sys.stdin); print(\"verdict:\", d[\"verdict\"][\"state\"] if isinstance(d.get(\"verdict\"),dict) else d.get(\"verdict\")); [print(c[\"id\"], c[\"status\"], c[\"detail\"][:220]) for c in d.get(\"checks\",[]) if c.get(\"id\") in (\"K-6\",\"K-10\",\"PM-1\")]"' 2>&1 | tee "$EV/7d-protected.txt"
    if grep -q 'tgos.mode=protected' "$EV/7d-protected.txt" && grep -q 'rd.systemd.mask=tgos-measure-deployment.service' "$EV/7d-protected.txt" \
       && grep -q '^  enter-initrd  sha256=' "$EV/7d-pcr11.txt" && grep -q '^  ready  sha256=' "$EV/7d-pcr11.txt"; then
      grep -q 'tgos-deployment:' "$EV/7d-pcr11.txt" && bad "7d: the word is in the log although the unit was masked" || ok "7d: a protected start with the mask: the PCR 11 log has its phases and no TGOS word"
    else bad "7d: not a protected start with the mask, or no complete PCR 11 log"; fi
    grep -q '^K-6 fail' "$EV/7d-protected.txt" && ok "7d: K-6 fails" || note "7d: K-6 does not fail: $(grep '^K-6' "$EV/7d-protected.txt" | cut -c1-200)"
  else stuck 7d-protected; bad "7d: the word was not written or the start did not come up"; fi
else stuck 7d; bad "7d: the protected start from the snapshot did not come up"; fi

step "layered: rpm-ostree install cowsay after the migration (as in E-200), then the protected start of the layered deployment"
DEV=/srv/tgos-lab/work/devrepo-d9236014     # dev's src and data at d9236014, for K-11's detail (the prototype has no K-11)
if [[ $BASE_OK == 0 ]]; then bad "layered: skipped, the protected start after the migration did not come up (step 5)"
elif fresh layered --tpm on; then
  o=$(gssh 'grep -o "tgos.mode=[a-z]*" /proc/cmdline; sudo ostree config --repo=/sysroot/ostree/repo get ex-integrity.fsverity
    s=$(date +%s); sudo rpm-ostree install -y cowsay 2>&1 | tail -6; echo "rpm-ostree install: exit ${PIPESTATUS[0]}, $(( $(date +%s) - s )) s"
    sudo journalctl -b --no-pager -o cat -u rpm-ostreed | grep -iE "EPERM|Operation not permitted|verity|error" | tail -8
    rpm-ostree status --json | python3 -I -c "import json,sys; [print(\"deployment:\", d.get(\"staged\"), d.get(\"booted\"), d[\"checksum\"][:16], d.get(\"base-checksum\",\"\")[:16], d.get(\"requested-packages\") or d.get(\"packages\")) for d in json.load(sys.stdin)[\"deployments\"]]"
    n=$(ls -dt /sysroot/ostree/deploy/default/deploy/*.0 | head -1); echo "the newest deployment: $(basename $n)"; echo "$n" > /tmp/layered-dir' 2>&1); echo "$o" | tee "$EV/layered-install.txt"
  if grep -q 'rpm-ostree install: exit 0' <<<"$o"; then
    ok "layered: rpm-ostree install cowsay worked after the migration"
    NEWD=$(gssh 'cat /tmp/layered-dir' 2>/dev/null)
    gssh "sudo python3 -I - files $NEWD/.ostree.cfs" <"$EV/../b/verity.py" 2>&1 | tee "$EV/layered-cfs.json"
    gssh "sudo python3 -I - measure /sysroot/ostree/repo/objects" <"$EV/../b/verity.py" 2>&1 | tee "$EV/layered-objects.json"
    if restart layered-protected; then
      o=$(gssh 'tr " " "\n" </proc/cmdline | grep -E "^(tgos.mode|systemd.tpm2_measured_os)="; findmnt -no FSTYPE,OPTIONS /; rpm -q cowsay; ostree admin --print-current-dir' 2>&1); echo "$o" | tee "$EV/layered-protected.txt"
      grep -q 'verity=require' <<<"$o" && grep -q '^cowsay-' <<<"$o" && grep -q 'tgos.mode=protected' <<<"$o" \
        && ok "layered: the layered deployment's protected start mounts / with verity=require, cowsay installed" || bad "layered: not as expected"
      gssh 'sudo bash -s' <"$CB" >"$EV/layered-collect-boot.txt" 2>&1; sed -n '/^## the booted/,/^## repository/p;/^## PCR 11 log/,/^## initrd units/p' "$EV/layered-collect-boot.txt"
      tar -C "$DEV" -c src data | gssh 'rm -rf /tmp/devrepo; mkdir -p /tmp/devrepo && tar -C /tmp/devrepo -x' 2>&1
      gssh 'cd /tmp/devrepo && sudo env PYTHONPATH=/tmp/devrepo/src python3 -m tgos status --json 2>/dev/null | python3 -I -c "import json,sys; d=json.load(sys.stdin); [print(c[\"id\"], c[\"status\"], c[\"detail\"]) for c in d.get(\"checks\",[]) if c.get(\"id\") in (\"K-10\",\"K-11\")]"' 2>&1 | tee "$EV/layered-k11-dev-d9236014.txt"
    else stuck layered-protected; bad "layered: the protected start of the layered deployment did not come up"; fi
  else bad "layered: rpm-ostree install cowsay failed after the migration (see layered-install.txt)"; fi
else stuck layered; bad "layered: the protected start from the snapshot did not come up"; fi

step "crash: systemd.crash_action=reboot on the new protected entry, from e231-switched (objects without fs-verity, as in case A)"
lab/vm-stop.sh "$VM" >/dev/null 2>&1 || true
lab/vm-snapshot.sh "$VM" revert e231-switched 2>&1 | tail -1
if [[ ${PIPESTATUS[0]} == 0 ]] && lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1; then
  o=$(gssh 'timeout 300 systemctl is-system-running --wait; grep -o "tgos.mode=[a-z]*" /proc/cmdline
    f=$(sudo grep -l "systemd.tpm2_measured_os=1" /boot/loader/entries/*.conf); [ $(echo "$f" | wc -w) = 1 ] || exit 1
    sudo mount -o remount,rw /boot && sudo sed -i "/^options /s/\$/ systemd.crash_action=reboot/" "$f"; sudo mount -o remount,ro /boot; sudo grep -o "systemd.crash_action=[a-z]*" "$f"' 2>&1); echo "$o"
  if grep -q 'tgos.mode=general' <<<"$o" && grep -q 'systemd.crash_action=reboot' <<<"$o"; then
    L0=$(wc -l <"$SER"); T=$(date +%s); gssh 'sudo systemctl reboot' >/dev/null 2>&1
    $SX 'wait:Failed to execute /sbin/init, giving up:300' 'mark' 'wait:Rebooting|BdsDxe: loading|GRUB version:60' 'sleep:150' >"$EV/crash-sx.txt" 2>&1; echo "sx: exit $?"
    W=$(( $(date +%s) - T ))
    console_since "$L0" >"$EV/crash-console.txt"; python3 lab/vm-display.py "$VM" shot "$EV/crash-screen.png" 2>&1 | tail -1
    grep -aE "Freezing|Rebooting|crash|giving up|BdsDxe: starting|GRUB version|Booting|ostree:[01]\)|Press enter" "$EV/crash-console.txt" | cut -c1-200 | head -40
    n=$(grep -ac "Failed to execute /sbin/init, giving up" "$EV/crash-console.txt"); r=$(grep -ac "BdsDxe: starting" "$EV/crash-console.txt")
    note "crash: in the $W s after the planned restart: $n starts gave up at /sbin/init; the firmware started the boot loader $r times, the first of them for the planned restart, so $(( r > 0 ? r - 1 : 0 )) after a failed start"
  else bad "crash: not the General start, or the word was not written"; fi
else bad "crash: the revert to e231-switched or the start failed"; fi

lab/vm-stop.sh "$VM" 2>&1 | tail -1
trap - EXIT
lab/vm-stop.sh "$VM" 2>&1 | tail -1
echo; echo "RESULT: $([[ $FAIL == 0 ]] && echo PASS || echo FAIL) ($PASS passed, $FAIL failed)"
echo "##### e231-c done $(date -u +%T)"
