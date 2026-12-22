#!/usr/bin/bash
# Case B, E-269 pacing (audit, PR 203; VIRTUAL): E-231 step 11's run B again. The LAB unattended ISO of the build (this checkout's
# lab/image-iso.sh, --out a new folder; never published; deleted after use), installed into a new VM; its first start (after MokManager):
# the walk runs to its end. RUNS picks the runs: P (the probes: three timed power-profile switches via busctl during the walk, every mount
# and bootc process timed, D-state stacks and Dirty/Writeback every 2 s: e269-watch.sh P), QN (quiet, this build, a second new VM: walk
# time and peak Dirty only), QO (quiet, the build before the change, OLD=cb3eb86: its own ISO and a new VM). Each run keeps the service's
# journal (the walk's line "synced its filesystem N times in S s", where the build has it).
export HOME=/root; set +e; set -u
SHA=${SHA:?}; S7=${SHA:0:7}; SRC=/srv/tgos-lab/work/dev-$S7-src; RUN=/srv/tgos-lab/run; RUNS=${RUNS:-P QN QO}; OLD=${OLD:-cb3eb86}
CX=$RUN/e231-collect10.sh; WT=$RUN/e269-watch.sh; EV=/srv/tgos-lab/work/dev-$S7-evidence/caseB; W=/srv/tgos-lab/work/caseB-tmp
cd $SRC && source lab/lib.sh && set +e && set -u; source $RUN/cb3-lib.sh
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! a lab VM runs"; exit 1; }
pgrep -f "bootc-image-builder|osbuild" >/dev/null && { echo "!! an image build runs"; exit 1; }
NEWOUT=$LAB_IMAGES/caseB-$S7; OLDOUT=$LAB_IMAGES/caseB-$OLD
mkdir -p $EV; trap 'echo; echo "STOPPED EARLY"; lab/vm-stop.sh "${VM:-x}" --force 2>&1 | tail -1; rm -rf $W "$NEWOUT" "$OLDOUT"' EXIT
iso() {  # TAG OUTDIR LABEL: the LAB unattended ISO
  local f; f=$(df -BG --output=avail /srv | tail -1 | tr -dc 0-9); [[ $f -ge 100 ]] || { echo "!! less than 100 GB free"; return 1; }
  rm -rf $2; mkdir -p $2; cp $LAB_IMAGES/tgos/lab-console-password $2/ && chmod 600 $2/lab-console-password
  local s=$(date +%s); EVID=$EV/$3-iso-evidence bash lab/image-iso.sh --iso-unattended --image $1 --out $2 >$EV/$3-image-iso.log 2>&1 || return 1
  ISO=$(ls $2/*-LAB-unattended.iso | head -1); echo "$3: ISO $(basename $ISO), $(stat -c %s $ISO) bytes, $(( $(date +%s) - s )) s" | tee -a $EV/runs.txt; }
install_and_start() {  # VMNAME LABEL MODE: a new VM from $ISO; its first start with the watcher; to the migration's end
  VM=$1; [[ -d "$(vm_dir $VM)" ]] && { echo "!! the VM $VM exists"; return 1; }
  lab/vm-create.sh "$VM" --size 64G --mem 6144 --cpus 4 2>&1 | tail -1; grep "Successfully created" "$(vm_dir $VM)/logs/swtpm_setup.log" >$EV/$2-swtpm-setup-created.txt
  local t0=$SECONDS; lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --cdrom "$ISO" 2>&1 | tail -1
  while pgrep -f "process=tgos-$VM" >/dev/null && (( SECONDS - t0 < 3600 )); do sleep 10; done
  pgrep -f "process=tgos-$VM" >/dev/null && { echo "!! $2: the installer still runs"; lab/vm-stop.sh "$VM" --force; return 1; }
  echo "$2: installed in $(( SECONDS - t0 )) s" | tee -a $EV/runs.txt
  local m; m=$(mark); lab/vm-start.sh "$VM" --sb on --tpm on --iommu on 2>&1 | tail -1
  python3 lab/mokmanager-enroll.py "$VM" --timeout 600 --transcript $EV/$2-mokmanager.serial 2>&1 | tail -1
  local n; n=$(new_boot none 900) || { echo "!! $2: no ssh"; return 1; }; echo "$2: the first ssh login at ${n#* } s" | tee -a $EV/runs.txt
  vssh 'sudo install -d -m 0755 /var/lib/e231-11 && sudo tee /var/lib/e231-11/e269-watch.sh >/dev/null' <$WT
  vssh "sudo systemd-run --unit e269-watch --collect -p StandardOutput=journal bash /var/lib/e231-11/e269-watch.sh $3" 2>&1 | tail -1
  local L="" t=$SECONDS; while (( SECONDS - t < 1800 )); do L=$(console_since $m | grep -a "E231WATCH" | grep -E "has ended|30 minutes" | tail -1); [[ -n $L ]] && break; sleep 2; done
  echo "$2: $L" | tee -a $EV/runs.txt; console_since $m >$EV/$2-console.txt
  vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
  vssh 'sudo tar -C /var/lib/e231-11 -cf - .' | { mkdir -p $EV/$2-watch && tar -C $EV/$2-watch -xf -; }
  vssh 'sudo bash -s' <$CX >$EV/$2-collect.txt 2>&1
  vssh 'sudo journalctl -b -o short-monotonic --no-pager -u tgos-verity-migrate -u tgos-verity-migrate.timer' >$EV/$2-migrate-journal.txt 2>&1
  grep -E "synced its filesystem|switched on for|Consumed" $EV/$2-migrate-journal.txt | cut -c1-240 | tee -a $EV/runs.txt
  python3 -I - $EV/$2-watch/*/timeline.log <<'PY' | tee -a $EV/runs.txt   # the same definition for every run: from the walk to post-copy
import re, sys
t = open(sys.argv[1]).read(); u = lambda pat: [float(m) for m in re.findall(r"uptime ([0-9.]+): [^\n]*" + pat, t)]
prog, cfg, pc, none = u("phase program"), u("phase ostree-config"), u("phase post-copy"), u("phase none; system")
w0 = next((x for x in prog if not cfg or x > cfg[-1]), None); p0 = pc[0] if pc else None; e = next((x for x in none if p0 and x > p0), None)
print(f"{sys.argv[1].split('/')[-3]}: the walk from {w0} to {p0} s ({round(p0 - w0, 1) if w0 and p0 else '?'} s); post-copy to {e} s; the timer's start {prog[0] if prog else '?'} s")
PY
  echo "$2: peak Dirty $(grep -o 'Dirty: [0-9]* kB' $EV/$2-watch/*/writeback.log 2>/dev/null | awk '{print $2}' | sort -n | tail -1) kB" | tee -a $EV/runs.txt
  vssh 'sudo rm -rf /var/lib/e231-11' >/dev/null 2>&1; lab/vm-stop.sh "$VM" 2>&1 | tail -1; }
if [[ " $RUNS " == *" P "* || " $RUNS " == *" QN "* ]]; then
  step "the LAB ISO of localhost/tgos:pin-$S7"; iso localhost/tgos:pin-$S7 $NEWOUT new || { echo "!! the ISO failed"; exit 1; }
  [[ " $RUNS " == *" P "* ]] && { step "run P: e269-pace, the probes"; install_and_start e269-pace P P || exit 1; }
  [[ " $RUNS " == *" QN "* ]] && { step "run QN: e269-new-q, quiet"; install_and_start e269-new-q QN Q || exit 1; }
  rm -rf $NEWOUT
fi
if [[ " $RUNS " == *" QO "* ]]; then
  step "run QO: the LAB ISO of localhost/tgos:pin-$OLD; e269-old-q, quiet"; iso localhost/tgos:pin-$OLD $OLDOUT old || { echo "!! the ISO failed"; exit 1; }
  install_and_start e269-old-q QO Q || exit 1; rm -rf $OLDOUT
fi
trap - EXIT; echo "##### caseB done $(date -u +%T)"
