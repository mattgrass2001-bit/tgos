#!/usr/bin/bash
# 0.1.9's checks of HANDOFF-release-0.1.9.md step 6 that a VM next to the release run can make (VIRTUAL): the VM c019-checks, a copy of
# tgos-dev's snapshot m6-protected-0.1.8, updated to the release image that step 1 of the release run published (registry.tgos.lab:5000/tgos:0.1.9).
#   R0   0.1.8, before the update: 6.2's records
#   R1   the update's first start: 6.2/6.4 (bootupctl, SB-5, bootloader-update.service, /boot/efi, D-080), 6.12 (PCR 11's word: composefs,
#        unpinned), 6.10 (tgos-posture:v2, K-13); then up to 12 minutes for the mark (D-214): the .ostree.cfs's mode with `t`, the migrate
#        unit's journal, the path unit
#   R2   the next protected start, counted (6.1: grubenv, PCR 8's events, `tgos attest` K-10 and met_on_virtual_tpm; 6.12: composefs-verity)
#   R3   one more start: 6.2 again
#   R4   6.7: the deployment changed (0.1.8's .ostree.cfs in its place, with fs-verity and the D-214 mark, as E-273 step 2): the protected
#        start stops; then the way back (GRUB's fallback to 0.1.8)
# These records cover the update path only (a copy of tgos-dev); the installed VM's half of 6.12 is tgos-iso's, after the release run.
# The review before the run (2026-12-22) is applied: the mark on the swapped file, the attestation's verdict, the count's journals,
# lsinitrd, the mark's end state, KI-232 on the console, a time guard.
export HOME=/root; set +e; set -u
SRC=/srv/tgos-lab/work/rel019c2-lists-src; RUN=/srv/tgos-lab/run; VM=c019-checks; EV=/srv/tgos-lab/work/rel019c2-checks; ADDR=registry.tgos.lab:5000/tgos:0.1.9
cd $SRC && source lab/lib.sh && set +e && set -u; source $RUN/cb3-lib.sh; mkdir -p $EV
export LAB_MEM_RESERVE_MB=${LAB_MEM_RESERVE_MB:-17600}
trap 'echo; echo "STOPPED EARLY"; lab/vm-stop.sh "$VM" 2>&1 | tail -1' EXIT
late() { (( $(date -u +%s) < $(date -ud 'today 21:00' +%s) )) || { echo "!! 21:00 UTC: stopping"; exit 1; }; }
ki232() { grep -aq "dev-zram0" $EV/$1-console.txt 2>/dev/null && { echo "KI-232: dev-zram0 on the console of $1"; vssh 'sudo journalctl -b -o short-monotonic --no-pager' >$EV/$1-journal-ki232.txt 2>&1; }; }
step "waiting for $ADDR (the release run's step 1)"
for i in $(seq 1 240); do skopeo inspect --tls-verify=false docker://$ADDR >/dev/null 2>&1 && break; sleep 30; done
(( $(date -u +%s) < $(date -ud 'today 18:00' +%s) )) || { echo "!! after 18:00 UTC: the VM is not started"; trap - EXIT; exit 1; }
skopeo inspect --tls-verify=false docker://$ADDR | python3 -I -c 'import json,sys; d=json.load(sys.stdin); print("published:", d["Digest"], d["Labels"].get("org.opencontainers.image.version"))' | tee $EV/published.txt || exit 1
rec() {  # LABEL
  vssh 'sudo bash -s' >$EV/$1.txt 2>&1 <<'EOS'
echo "# $(date -u +%FT%TZ) boot $(tr -d - </proc/sys/kernel/random/boot_id) uptime $(cut -d' ' -f1 /proc/uptime) $(tr ' ' '\n' </proc/cmdline | grep -E '^tgos\.mode=')"
echo "## ostree admin status"; ostree admin status
echo "## rpm -q grub2-efi-x64 shim-x64"; rpm -q grub2-efi-x64 shim-x64
echo "## bootupctl status"; bootupctl status 2>&1
echo "## findmnt /boot/efi"; findmnt /boot/efi; echo "rc=$?"
echo "## journalctl -b -u bootloader-update.service"; journalctl -b -o short-monotonic --no-pager -u bootloader-update.service
echo "## grubenv (after greenboot's check)"; grub2-editenv list
echo "## tgos-count-next-starts: $(systemctl is-active tgos-count-next-starts.service); the start before:"; journalctl -b -1 -o short-monotonic --no-pager -u tgos-count-next-starts.service -u tgos-count-after-check.service | grep -v '^-- ' | tail -8
echo "## this start's count after the check"; journalctl -b 0 -o short-monotonic --no-pager -u tgos-count-after-check.service | grep -v '^-- ' | tail -6
echo "## greenboot (this start)"; journalctl -b 0 -o short-monotonic --no-pager -u greenboot-healthcheck.service | grep -vE '^-- |MAGICCLOSE|SETTIMEOUT|KEEPALIVE|Identity|Timeout:|Timeleft|FLAG' | tail -20
echo "## lsinitrd: amdgpu"; lsinitrd /usr/lib/modules/$(uname -r)/initramfs.img 2>&1 | grep -E 'amdgpu\.ko' | head -3; echo "lsinitrd rc=${PIPESTATUS[0]}"
echo "## tgos-measure-deployment"; journalctl -b -o short-monotonic --no-pager -u tgos-measure-deployment | grep -v '^-- '
echo "## PCR 11 in tpm2-measure.log"; python3 -I -c '
import json
for l in open("/run/log/systemd/tpm2-measure.log", errors="replace"):
    l = l.strip().lstrip("\x1e")
    if not l: continue
    try: r = json.loads(l)
    except ValueError: continue
    if r.get("pcr") == 11: print("pcr 11:", (r.get("content") or {}).get("string"))'
d=$(ostree admin status | sed -n "s/^\* [^ ]* \([0-9a-f]\{64\}\.[0-9]*\).*/\1/p" | head -1); echo "## ls -l the running deployment's .ostree.cfs ($d)"; ls -l /sysroot/ostree/deploy/default/deploy/$d/.ostree.cfs
echo "## journalctl -u tgos-verity-migrate (all starts)"; journalctl -o short-monotonic --no-pager -u tgos-verity-migrate.service -u tgos-verity-migrate.path -u tgos-verity-migrate.timer | grep -v '^-- ' | tail -30
echo "## systemctl status tgos-verity-migrate.path"; systemctl status --no-pager tgos-verity-migrate.path 2>&1 | head -6
echo "## tgos status"; tgos status; echo "exit $?"
echo "## K-10, K-11, K-13, SB-5 (tgos status --json)"; tgos status --json | python3 -I -c 'import json,sys
for c in json.load(sys.stdin)["checks"]:
    if c["id"] in ("K-10","K-11","K-13","SB-5"): print(c["id"], c["status"], "::", c["detail"])'
echo "## systemctl --failed"; systemctl --failed --no-legend
echo "## Job dev-zram0.device (KI-232)"; journalctl -b --no-pager | grep -c "Job dev-zram0.device/start running"
EOS
  grep -E "^# |measuring 'tgos-(posture|deployment)|^pcr 11: tgos|^K-1[013] |^SB-5 |\.ostree\.cfs$|^exit |grub2-efi|marked|counted|boot_counter|amdgpu" $EV/$1.txt | cut -c1-230; ki232 $1; }
step "R0. c019-checks (0.1.8)"
lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1; vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
rec R0
step "the update: guest-trust, bootc switch to $ADDR"
VM=$VM timeout 300 lab/image-update-test.sh guest-trust >$EV/guest-trust.txt 2>&1; tail -2 $EV/guest-trust.txt
VT=1800 vssh "sudo bootc switch --enforce-container-sigpolicy $ADDR 2>&1 | tail -4" 2>&1 | tee $EV/switch.txt; grep -q "Queued for next boot" $EV/switch.txt || { echo "!! not queued"; exit 1; }
restart R1 || exit 1; rec R1
step "R1: up to 25 minutes for the mark (D-214): the end state, not a word"; late
mk=""; for i in $(seq 1 150); do vssh 'c=$(readlink -f /sysroot$(tr " " "\n" </proc/cmdline | sed -n "s/^ostree=//p"))/.ostree.cfs; [ -k "$c" ] && ! systemctl -q is-active tgos-verity-migrate.service && sudo journalctl -b -u tgos-verity-migrate -o cat | grep -q "has fs-verity: marked$"' 2>/dev/null && { mk=1; break; }; sleep 10; done
[[ -n $mk ]] && echo "R1: marked" || echo "!! R1: not marked within 25 minutes: R2 is not expected to be pinned"
rec R1-marked
step "R2. the next protected start (counted)"; late
restart R2 || exit 1; rec R2
vssh 'sudo tpm2_eventlog /sys/kernel/security/tpm0/binary_bios_measurements 2>/dev/null' >$EV/R2-eventlog.txt 2>&1
grep -n "boot_counter" $EV/R2-eventlog.txt | head -6 | tee $EV/R2-pcr8-boot_counter.txt
key=$(curl -fs http://127.0.0.1:8080/v1/verifier | python3 -c 'import json,sys; print(json.load(sys.stdin)["public_key"])')
vssh "sudo tgos attest --verifier http://10.0.2.2:8080 --verifier-key $key --allow-insecure-http --json" >$EV/R2-attest.json 2>$EV/R2-attest.err; echo "attest exit $?" | tee $EV/R2-attest-exit.txt
python3 -I -c 'import json,sys; t=open(sys.argv[1]).read(); d=json.JSONDecoder().raw_decode(t[t.index("{"):])[0]; r=d["result"]; v=r["verdicts"]; print("verdict:", v["eac_linux_v2_platform_requirements"]["state"], "| trust:", v.get("hardware_trust"), "| agent_check:", d.get("agent_check"), "| mode:", r.get("boot",{}).get("mode")); [print(c["id"], c["status"]) for c in r["checks"] if c["id"] in ("K-10","K-11","K-13")]' $EV/R2-attest.json 2>&1 | tee $EV/R2-attest-summary.txt
step "R3. one more start"; late
restart R3 || exit 1; rec R3
step "R4. 6.7: the deployment changed; a protected start stops; the way back"; late
NEWP=$(vssh 'tr " " "\n" </proc/cmdline | sed -n "s/^ostree=//p"'); vssh 'sudo tee /var/tmp/lab-enable-verity.py >/dev/null' <$RUN/enable-verity.py
vssh 'sudo bash -s' <<'EOS' 2>&1 | tee $EV/R4-swap.txt
B=$(readlink -f /sysroot$(tr " " "\n" </proc/cmdline | sed -n "s/^ostree=//p")); O=$(ls -d /sysroot/ostree/deploy/default/deploy/*.0 | grep -v "$(basename $B)" | head -1)
echo "booted: $B"; echo "other: $O"; sha256sum $B/.ostree.cfs $O/.ostree.cfs
unshare -m sh -c "mount -o remount,rw /sysroot && chattr -i $B && mv $B/.ostree.cfs $B/.ostree.cfs.lab-orig && cp $O/.ostree.cfs $B/.ostree.cfs && python3 -I /var/tmp/lab-enable-verity.py $B/.ostree.cfs && chmod +t $B/.ostree.cfs; chattr +i $B"
sha256sum $B/.ostree.cfs; stat -c '%A %n' $B/.ostree.cfs; lsattr $B/.ostree.cfs; [ -k $B/.ostree.cfs ] && echo 'mark: set'
EOS
grep -q "fs-verity switched on" $EV/R4-swap.txt && grep -q "mark: set" $EV/R4-swap.txt || { echo "!! R4: the swap or its mark failed"; exit 1; }
b0=$(bootid | tr -d -); m=$(mark); vssh 'sudo systemctl reboot' >/dev/null 2>&1; t=$SECONDS; fb=""; same=""
while (( SECONDS - t < 1500 )); do late; o=$(timeout 15 lab/vm-ssh.sh "$VM" 'echo "$(tr -d - </proc/sys/kernel/random/boot_id) $(tr " " "\n" </proc/cmdline | sed -n "s/^ostree=//p")"' 2>/dev/null)
  if [[ $o == *" /ostree/"* && ${o%% *} != "$b0" ]]; then echo "[$(date -u +%T)] a start answered: $o" >>$EV/R4-starts.txt
    if [[ ${o#* } != "$NEWP" ]]; then fb=${o%% *}; break; else same=${o%% *}; echo "!! R4: the changed deployment started (boot $same)" | tee -a $EV/R4-starts.txt
      vssh 'sudo journalctl -b -o short-monotonic --no-pager -u tgos-pin-config -u tgos-measure-deployment' >$EV/R4-changed-started.txt 2>&1; break; fi; fi; sleep 5; done
starts_after $m >>$EV/R4-starts.txt; console_since $m >$EV/R4-console.txt; cat $EV/R4-starts.txt | cut -c1-200
if [[ -n $fb ]]; then vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1; rec R4-way-back
elif [[ -z $same ]]; then echo "!! R4: no start of another deployment within 25 minutes"; fi
lab/vm-stop.sh "$VM" 2>&1 | tail -1; trap - EXIT; echo "##### c019-checks done $(date -u +%T)"
