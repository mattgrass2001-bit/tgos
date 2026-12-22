#!/usr/bin/bash
# Case A, E-370 (audit, PR 201; VIRTUAL): 20 protected starts of tgos-dev on dev's build (SHA=), from the snapshot SNAP (dev-base.sh:
# updated from 0.1.8, migrated, pinned). For each start: the PCR 11 word (journalctl -b -u tgos-measure-deployment; expected
# composefs-verity: every time, never rawio-holder) and tgos-rawio-lock's line from the initrd's journal ("left PID 1's bounding set").
# The starts follow one another with `systemctl reboot` (each counted by E-273, each passing greenboot's check).
export HOME=/root; set +e; set -u
SHA=${SHA:?}; S7=${SHA:0:7}; SRC=/srv/tgos-lab/work/dev-$S7-src; RUN=/srv/tgos-lab/run; SNAP=${SNAP:?}; N=${N:-20}
EV=/srv/tgos-lab/work/dev-$S7-evidence/caseA; VM=tgos-dev
cd $SRC && source lab/lib.sh && set +e && set -u; source $RUN/cb3-lib.sh
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! a lab VM runs"; exit 1; }
mkdir -p $EV; trap 'echo; echo "STOPPED EARLY"; lab/vm-stop.sh "$VM" 2>&1 | tail -1' EXIT
lab/vm-stop.sh "$VM" >/dev/null 2>&1; lab/vm-snapshot.sh "$VM" revert $SNAP 2>&1 | tail -1; [[ ${PIPESTATUS[0]} == 0 ]] || exit 1
lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1; vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
rec() {  # I: one start's record
  vssh 'sudo bash -s' >$EV/start-$1.txt 2>&1 <<'EOS'
echo "boot $(tr -d - </proc/sys/kernel/random/boot_id) uptime $(cut -d' ' -f1 /proc/uptime) $(tr ' ' '\n' </proc/cmdline | grep -E '^tgos\.mode=')"
echo "## tgos-measure-deployment"; journalctl -b -o short-monotonic --no-pager -u tgos-measure-deployment | grep -v '^-- '
echo "## tgos-rawio-lock"; journalctl -b -o short-monotonic --no-pager -u tgos-rawio-lock | grep -v '^-- '
echo "## PID 1: $(grep -E '^CapBnd' /proc/1/status)"
EOS
  local w l; w=$(grep -o "measuring 'tgos-deployment:[^']*'" $EV/start-$1.txt | sed "s/measuring 'tgos-deployment://; s/'$//" | cut -c1-40)
  l=$(grep -o "CAP_SYS_RAWIO left PID 1's bounding set ([^)]*)\|PID 1 has no CAP_SYS_RAWIO[^(]*\|still has CAP_SYS_RAWIO[^(]*" $EV/start-$1.txt | head -1)
  local h; h=$(grep -o "held by pid [0-9]*, thread [0-9]* ([^)]*)" $EV/start-$1.txt | head -1)
  printf '| %s | %s | %s | %s | %s |\n' "$1" "$(sed -n '1s/^boot \([0-9a-f]\{8\}\).*/\1/p' $EV/start-$1.txt)" "${w:-(none)}" "${l:-(none)}" "${h:--}" | tee -a $EV/table.md; }
echo "| start | boot | PCR 11 word | tgos-rawio-lock | holder named |" >$EV/table.md; echo "|---|---|---|---|---|" >>$EV/table.md
rec 1
for i in $(seq 2 $N); do restart start-$i >/dev/null 2>&1 || { echo "!! start $i did not come up"; break; }; rec $i; done
echo; echo "composefs-verity: $(grep -c '| composefs-verity:' $EV/table.md) of $N; rawio-holder: $(grep -c 'rawio-holder' $EV/table.md)" | tee -a $EV/table.md
lab/vm-stop.sh "$VM" 2>&1 | tail -1; trap - EXIT; echo "##### caseA done $(date -u +%T)"
