#!/usr/bin/bash
# Case H (VIRTUAL): E-273's counting case again on a build with D-176 (PR 216) and its follow-up (PR 219, KI-227). tgos-dev from SNAP
# (dev-base.sh: the build SHA first, 0.1.8 second, migrated, pinned). [UNTESTED] script. STEPS picks steps in order (default 51324):
#   5. NEW (PR 219): a single version whose required greenboot check always fails. 0.1.8 is removed (unpinned, undeployed). Restart and
#      watch until greenboot says "manual intervention required" (or 30 min). Then three restarts by hand. Expected [UNTESTED], per start:
#      S0's shutdown: "is the only deployment: its next starts are not counted", the count cleared. Start 1, before the check: no
#      boot_counter, no greenboot_next_deployment_id, no tgos_counted; greenboot "First health check failure, setting boot counter to 3",
#      then `rest` (ExecStopPost): "... it is the only version: GRUB stays with the running one (boot_counter=-2; D-176)"; one restart by
#      greenboot. Start 2: boot_counter=-3 (GRUB took one off -2), "manual intervention required", no restart. R1, R2, R3: -4, -5, -6, the
#      first entry (ostree:0), "manual" again, never the firmware's front page. A start 2 with boot_counter=2 before its check, or -2
#      after it, means `rest` did not write in start 1 and `unfinalized` did it before start 2's check (path B).
#   1. a counted start. Changed expectations (D-176 "Count early"): the "are counted" line comes once, in S1's own journal, from
#      tgos-count-after-check.service after greenboot's "health-check passed"; S1's grubenv after the check: boot_counter=4,
#      greenboot_next_deployment_id and tgos_counted=running:<digest>; S1's shutdown adds no line (count_next finds the values in place).
#      S2's grubenv before the check: boot_counter=3.
#   3. a check that fails: as E-273 (greenboot's rollback after the count, then 0.1.8), because 0.1.8 is not in tgos_left.
#   2. protected starts that stop: as E-273 for the count (four starts, then 0.1.8). D-176 limit (d): 0.1.8's old code settles nothing
#      there. Not D-176's: since E-372 the swapped .ostree.cfs makes each start restart from the initrd (the init check), so the
#      console may lack E-273's "Failed to execute /sbin/init".
#   4. a menu choice of 0.1.8 for one start: D-176 limit (d) says 0.1.8's choice becomes the default (D-135); E-273 recorded the same.
#   4b (both entries with D-176's code) is not run here: it needs a second build with D-176 and the time for a switch (about 11 min).
export HOME=/root; set +e; set -u
SHA=${SHA:?}; S7=${SHA:0:7}; SRC=/srv/tgos-lab/work/dev-$S7-src; RUN=/srv/tgos-lab/run; VM=tgos-dev; SNAP=${SNAP:?}; STEPS=${STEPS:-51324}
CX=$RUN/e231-collect10.sh; ST=$RUN/cb3-state.sh; EV=/srv/tgos-lab/work/dev-$S7-evidence/caseH
cd $SRC && source lab/lib.sh && set +e && set -u; source $RUN/cb3-lib.sh
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! a lab VM runs"; exit 1; }
mkdir -p $EV; trap 'echo; echo "STOPPED EARLY"; lab/vm-stop.sh "$VM" 2>&1 | tail -1' EXIT
state() { vssh 'sudo bash -s' <$ST >$EV/$1-state.txt 2>&1; }
env1() { vssh 'echo "boot $(tr -d - </proc/sys/kernel/random/boot_id) $(sudo ostree admin status | sed -n "s/^\* [^ ]* \([0-9a-f]\{12\}\).*/\1/p")"; sudo grub2-editenv list | tr "\n" " "; echo' 2>&1; }
fresh() { lab/vm-stop.sh "$VM" >/dev/null 2>&1; lab/vm-snapshot.sh "$VM" revert $SNAP 2>&1 | tail -1; [[ ${PIPESTATUS[0]} == 0 ]] || return 1
  local m; m=$(mark); lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
  vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1; console_since $m >$EV/$1-console.txt
  grep -qx 'tgos.mode=protected' <(vssh 'tr " " "\n" </proc/cmdline') || echo "!! $1: not the protected entry"; }
failcheck() { vssh 'sudo install -d -m 0755 /etc/greenboot/check/required.d && printf "#!/bin/bash\n# lab (case H): a required check that fails\nexit 1\n" | sudo tee /etc/greenboot/check/required.d/99-lab-fail.sh >/dev/null && sudo chmod 0755 /etc/greenboot/check/required.d/99-lab-fail.sh && sync && echo installed'; }
key() { sed 's|.*/default/\([0-9a-f]*\)/.*|\1|' <<<"$1"; }
watch_fallback() { local m=$2 t=$SECONDS o seen=""
  while (( SECONDS - t < $4 )); do
    o=$(timeout 15 lab/vm-ssh.sh "$VM" 'echo "$(tr -d - </proc/sys/kernel/random/boot_id) $(tr " " "\n" </proc/cmdline | sed -n "s/^ostree=//p")"' 2>/dev/null)
    if [[ $o == *" /ostree/"* ]]; then [[ " $seen " == *" ${o%% *} "* ]] || { seen="$seen ${o%% *}"; echo "[$(date -u +%T)] a start answered: $o" >>$EV/$1-starts.txt; }
      [[ $(key "${o#* }") != "$(key "$3")" ]] && { starts_after $m >>$EV/$1-starts.txt; console_since $m >$EV/$1-console.txt; echo "${o%% *}"; return 0; }; fi
    sleep 5; done
  starts_after $m >>$EV/$1-starts.txt; console_since $m >$EV/$1-console.txt; shot $EV/$1-screen.png; return 1; }
[[ $STEPS =~ ^[51324]+$ ]] || { echo "!! STEPS: only 5, 1, 3, 2 and 4"; exit 1; }
early_all() {  # LABEL MARKBOOT: the lab probe's grubenv (before and after greenboot's check) for every start after boot MARKBOOT
  vssh "sudo bash -s" >$EV/$1.txt 2>&1 <<EOS
for b in \$(journalctl --list-boots --no-pager | awk -v m=$2 'f{print \$2} \$2==m{f=1}'); do echo "######## start \$b"
  sed -n '/## grubenv/,/## capability/p' /var/lib/lab-early/\$b/a.txt 2>&1 | grep -v '^## capab'; echo "## after the check (b.txt)"; sed -n '/grubenv/,/^## [^g]/p' /var/lib/lab-early/\$b/b.txt 2>&1 | head -8
  journalctl -b \$b -o short-monotonic --no-pager -u greenboot-healthcheck | grep -E "greenboot\[[0-9]+\]: +(INFO|WARN|ERROR)|Error: " | cut -c1-240
  journalctl -b \$b -o short-monotonic --no-pager -t tgos-failed-updates | cut -c1-260; done
EOS
}
fwpage() {  # LABEL: the firmware's own front page (not GRUB's menu entry "UEFI Firmware Settings"), and whether a kernel followed
  local c=$EV/$1-console.txt; echo "$1: firmware front page: $(grep -acE 'BdsDxe: (loading|starting) Boot[0-9A-F]{4} "UiApp"|Boot Maintenance Manager' $c); kernel after the last firmware line: $(sed -n '/BdsDxe: starting/h; /BdsDxe: starting/!H; ${x;p}' $c | grep -acE 'Linux version|tgos login|Welcome to')"; }
for s in $(grep -o . <<<"$STEPS"); do case $s in
5) step "5. (PR 219) a single version whose check always fails: it stays, never the firmware's settings"
  fresh 5-S0 || exit 1; vssh 'sudo ostree admin status; sudo ostree admin pin --unpin 1 2>&1; sudo ostree admin undeploy 1 2>&1; sudo ostree admin status' 2>&1 | tee $EV/5-single.txt
  [[ $(vssh 'sudo ostree admin status | grep -c "^. default\|^  default"') == 1 ]] || { echo "!! 5: not a single version"; cat $EV/5-single.txt; continue; }
  failcheck | tee -a $EV/5-single.txt; env1 | tee $EV/5-grubenv.txt
  b0=$(bootid | tr -d -); m=$(mark); vssh 'sudo systemctl reboot' >/dev/null 2>&1; t=$SECONDS; seen=" $b0"; manual=""
  while (( SECONDS - t < 1800 )); do
    o=$(timeout 20 lab/vm-ssh.sh "$VM" 'echo "$(tr -d - </proc/sys/kernel/random/boot_id) $(sudo journalctl -b -u greenboot-healthcheck -o cat --no-pager | grep -ci "manual intervention required") $(systemctl show -P ActiveState greenboot-healthcheck)"' 2>/dev/null)
    id=${o%% *}
    if [[ ${#id} == 32 && " $seen " != *" $id "* ]]; then seen="$seen $id"; echo "[$(date -u +%T)] start $id (greenboot-healthcheck ${o##* }): $(env1 | tr '\n' ' ')" | tee -a $EV/5-grubenv.txt; fi
    [[ ${#id} == 32 && $(cut -d' ' -f2 <<<"$o") =~ ^[1-9] ]] && { manual=$id; break; }
    sleep 5; done
  starts_after $m >$EV/5-starts.txt; console_since $m >$EV/5-console.txt
  [[ -n $manual ]] && echo "5: greenboot said \"manual intervention required\" in start $manual" | tee -a $EV/5-grubenv.txt || { echo "!! 5: no \"manual intervention required\" within 30 min" | tee -a $EV/5-grubenv.txt; shot $EV/5-screen.png; }
  early_all 5-starts-early $b0; vssh "sudo journalctl -b $b0 -o short-monotonic --no-pager -t tgos-failed-updates" >$EV/5-S0-shutdown.txt 2>&1
  echo "restarts on the console since the reboot: $(grep -ac 'reboot: Restarting system' $EV/5-console.txt)" | tee -a $EV/5-grubenv.txt
  for i in 1 2 3; do restart 5-R$i; r=$?; fwpage 5-R$i | tee -a $EV/5-grubenv.txt; (( r == 0 )) || break
    echo "R$i: $(env1 | tr '\n' ' '); restarts on its console: $(grep -ac 'reboot: Restarting system' $EV/5-R$i-console.txt)" | tee -a $EV/5-grubenv.txt; state 5-R$i; early 5-R$i; done ;;
1) step "1. a counted start (D-176: counted right after greenboot's check)"
  fresh 1-S1 || exit 1; state 1-S1; early 1-S1; vssh 'sudo journalctl -b -o short-monotonic --no-pager -u tgos-count-after-check -u tgos-count-next-starts -t tgos-failed-updates' >$EV/1-S1-count.txt 2>&1
  env1 | tee $EV/1-S1-grubenv.txt; restart 1-S2 || exit 1; state 1-S2; early 1-S2; collect 1-S2; env1 | tee $EV/1-S2-grubenv.txt
  grep -E "are counted|counted" $EV/1-S1-count.txt | cut -c1-240 ;;
3) step "3. a counted version whose check fails"
  fresh 3-S1 || exit 1; state 3-S1; NEWP=$(vssh 'tr " " "\n" </proc/cmdline | sed -n "s/^ostree=//p"'); failcheck
  m=$(mark); vssh 'sudo systemctl reboot' >/dev/null 2>&1
  if b=$(watch_fallback 3-restarts $m "$NEWP" 1800); then echo "3: another deployment's start answered (boot $b)"; vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
    state 3-fallback; vssh 'for n in -5 -4 -3 -2 -1; do echo "######## journalctl -b $n"; sudo journalctl -b $n -o short-monotonic --no-pager 2>&1 | grep -E "greenboot\[[0-9]+\]: +(INFO|WARN|ERROR)|tgos-failed-updates\[" | head -16; done' >$EV/3-failing-starts.txt 2>&1
  else echo "!! 3: no start of another deployment answered within 30 minutes"; fi; cut -c1-200 $EV/3-restarts-starts.txt ;;
2) step "2. a counted version whose protected starts stop: 0.1.8's .ostree.cfs in the new deployment's place, with fs-verity"
  fresh 2-S1 || exit 1; state 2-S1; NEWP=$(vssh 'tr " " "\n" </proc/cmdline | sed -n "s/^ostree=//p"')
  vssh 'sudo tee /var/tmp/lab-enable-verity.py >/dev/null' <$RUN/enable-verity.py
  vssh 'sudo bash -s' <<'EOS' 2>&1 | tee $EV/2-swap.txt
B=$(readlink -f /sysroot$(tr " " "\n" </proc/cmdline | sed -n "s/^ostree=//p")); O=$(ls -d /sysroot/ostree/deploy/default/deploy/*.0 | grep -v "$(basename $B)" | head -1)
echo "booted: $B"; echo "other: $O"; unshare -m sh -c "mount -o remount,rw /sysroot && chattr -i $B && mv $B/.ostree.cfs $B/.ostree.cfs.lab-orig && cp $O/.ostree.cfs $B/.ostree.cfs && python3 -I /var/tmp/lab-enable-verity.py $B/.ostree.cfs; chattr +i $B"
EOS
  grep -q "fs-verity switched on" $EV/2-swap.txt || { echo "!! 2: the swap failed"; continue; }
  m=$(mark); vssh 'sudo systemctl reboot' >/dev/null 2>&1
  if b=$(watch_fallback 2-restarts $m "$NEWP" 1500); then echo "2: another deployment's start answered (boot $b)"; vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1; state 2-fallback
  else echo "!! 2: no start of another deployment answered within 25 minutes"; fi; cut -c1-200 $EV/2-restarts-starts.txt ;;
4) step "4. a menu choice of 0.1.8 for one start, then the first entry again"
  fresh 4-S1 || exit 1; state 4-S1; restart 4-S2-second-entry 1 || exit 1; state 4-S2; early 4-S2; restart 4-S3 || exit 1; state 4-S3; early 4-S3
  grep -E "entry:|chosen|counted" $EV/4-S2-state.txt $EV/4-S3-state.txt | cut -c1-240 ;;
esac; done
lab/vm-stop.sh "$VM" 2>&1 | tail -1; trap - EXIT; echo "##### caseH done $(date -u +%T)"
