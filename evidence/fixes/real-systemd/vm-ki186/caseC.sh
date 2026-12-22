#!/usr/bin/bash
# Case C, KI-186 (stability thread, PR 195; VIRTUAL). tgos-dev from cb3-ready (the older build cb3eb86 first, 0.1.8 second; the lab
# probe in /etc records grubenv before greenboot's check at every start). Steps:
#   1. one layered package: `rpm-ostree install hello` (from Fedora's repositories), restart; `rpm -q hello`
#   2. the new build (SHA=, served signed by the lab registry as tgos:dev<sha7>) loaded as an update with `rpm-ostree rebase` (bootc
#      refuses a system with layered packages); bootc's and rpm-ostree's staged checksum recorded; a required greenboot check that fails
#      only in the new deployment (it compares the running deployment with that checksum) put into /etc (ostree carries it into the
#      new deployment at the shutdown); 2 minutes; `systemctl poweroff`
#   3. the update's first start: grubenv before greenboot's check (the probe): greenboot_next_deployment_id, fallback, boot_counter;
#      then greenboot fails the check and restarts, until its own rollback; the previous version's start: the journals of the
#      shutdown and of every start since (the first start's whole), "GRUB kernel fallback detected" looked for in the first start
export HOME=/root; set +e; set -u
SHA=${SHA:?}; S7=${SHA:0:7}; SRC=/srv/tgos-lab/work/dev-$S7-src; RUN=/srv/tgos-lab/run; VM=tgos-dev
FROM=${FROM:-cb3-ready}; EV=/srv/tgos-lab/work/dev-$S7-evidence/caseC${RUNL:+-$RUNL}; ADDR=registry.tgos.lab:5000/tgos:dev$S7
cd $SRC && source lab/lib.sh && set +e && set -u; source $RUN/cb3-lib.sh
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144; KEYS="$LAB_KEYS/image-signing"
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! a lab VM runs"; exit 1; }
mkdir -p $EV; trap 'echo; echo "STOPPED EARLY"; lab/vm-stop.sh "$VM" --force 2>&1 | tail -1' EXIT
dep() { timeout 15 lab/vm-ssh.sh "$VM" 'd=$(readlink -f /sysroot$(tr " " "\n" </proc/cmdline | sed -n "s/^ostree=//p")); echo "$(tr -d - </proc/sys/kernel/random/boot_id) $(basename "$d" | cut -d. -f1)"' 2>/dev/null; }   # boot id, the running deployment's commit
step "C1. tgos-dev from $FROM; one layered package"
lab/vm-stop.sh "$VM" >/dev/null 2>&1; lab/vm-snapshot.sh "$VM" revert $FROM 2>&1 | tail -1; [[ ${PIPESTATUS[0]} == 0 ]] || exit 1
lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1; vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
VT=1800 vssh 'sudo rpm-ostree install hello 2>&1 | tail -6' 2>&1 | tee $EV/C1-install.txt
grep -qiE "Run \"systemctl reboot\"|Changes queued|staged" $EV/C1-install.txt || { echo "!! C1: the package was not queued"; exit 1; }
restart C1-layered || exit 1
vssh 'rpm -q hello; rpm-ostree status | head -20' 2>&1 | tee $EV/C1-layered.txt; grep -q "^hello-" $EV/C1-layered.txt || { echo "!! C1: no hello"; exit 1; }
OLDC=$(dep | cut -d' ' -f2); echo "the older deployment (with the package): $OLDC" | tee -a $EV/C1-layered.txt; [[ ${#OLDC} == 64 ]] || { echo "!! C1: no commit"; exit 1; }
step "C2. the new build loaded as an update (rpm-ostree rebase); the failing check for its starts; 2 minutes; poweroff"
lab/image-update-test.sh registry >/dev/null 2>&1
skopeo inspect --tls-verify=false "docker://$ADDR" >/dev/null 2>&1 || skopeo copy --quiet --dest-tls-verify=false --dest-compress-format zstd --dest-compress-level 3 \
  --sign-by-sigstore-private-key "$KEYS/tgos-lab-updates.private" --sign-passphrase-file "$KEYS/tgos-lab-updates.pass" "containers-storage:localhost/tgos:pin-$S7" "docker://$ADDR"
VT=1800 vssh "sudo rpm-ostree rebase ostree-image-signed:docker://$ADDR 2>&1 | tail -8" 2>&1 | tee $EV/C2-rebase.txt
vssh 'sudo bootc status --format=json' >$EV/C2-bootc-status.json 2>$EV/C2-bootc-status.err; vssh 'rpm-ostree status --json' >$EV/C2-rpm-ostree-status.json 2>$EV/C2-rpm-ostree-status.err
STAGED=$(python3 -I -c 'import json,sys; s=json.load(open(sys.argv[1]))["status"]; print(((s.get("staged") or {}).get("ostree") or {}).get("checksum",""))' $EV/C2-bootc-status.json)
RPMS=$(python3 -I -c 'import json,sys; d=[x for x in json.load(open(sys.argv[1]))["deployments"] if x.get("staged")]; print(d[0]["checksum"] if d else "")' $EV/C2-rpm-ostree-status.json)
echo "staged: bootc $STAGED, rpm-ostree $RPMS$([[ -n $STAGED && $STAGED != "$RPMS" ]] && echo ' (they differ)')" | tee $EV/C2-staged.txt; STAGED=${STAGED:-$RPMS}
[[ -n $STAGED ]] || { echo "!! C2: nothing staged"; exit 1; }
vssh "sudo install -d -m 0755 /etc/greenboot/check/required.d && printf '#!/bin/bash\n# lab (KI-186 case): fails only in the new deployment ($STAGED)\ncase \"\$(ostree admin --print-current-dir 2>/dev/null)\" in *$STAGED*) echo \"lab: the new deployment: fail\"; exit 1 ;; esac\nexit 0\n' | sudo tee /etc/greenboot/check/required.d/99-lab-fail.sh >/dev/null && sudo chmod 0755 /etc/greenboot/check/required.d/99-lab-fail.sh && echo \"current: \$(sudo ostree admin --print-current-dir)\"; sudo /etc/greenboot/check/required.d/99-lab-fail.sh; echo \"in this deployment: rc=\$?\"; cat /etc/greenboot/check/required.d/99-lab-fail.sh" 2>&1 | tee $EV/C2-check.txt
B2=$(bootid); sleep 120; m=$(mark); vssh 'sudo systemctl poweroff' >/dev/null 2>&1
for _ in $(seq 360); do pgrep -f "process=tgos-$VM" >/dev/null || break; sleep 1; done
console_since $m >$EV/C2-poweroff-console.txt; pgrep -f "process=tgos-$VM" >/dev/null && { echo "!! C2: the VM did not power off"; exit 1; }
step "C3. the update's first start and the starts after it, until the previous version"
m=$(mark); lab/vm-start.sh "$VM" --sb on --tpm on --iommu on 2>&1 | tail -1
t=$SECONDS; seen=""; fb=""
while (( SECONDS - t < 1800 )); do
  o=$(dep)
  if [[ ${#o} -gt 60 ]]; then [[ " $seen " == *" ${o%% *} "* ]] || { seen="$seen ${o%% *}"; echo "[$(date -u +%T)] a start answered: $o" | tee -a $EV/C3-starts.txt; }
    [[ ${o#* } == "$OLDC" ]] && { fb=${o%% *}; break; }
    [[ $(vssh 'sudo journalctl -b -u greenboot-healthcheck --no-pager -o cat 2>/dev/null | grep -c "Manual intervention required"' 2>/dev/null) =~ ^[1-9] ]] && { echo "[$(date -u +%T)] greenboot: manual intervention required" | tee -a $EV/C3-starts.txt; break; }; fi
  sleep 5; done
console_since $m >$EV/C3-console.txt; grep -aE "reboot: Restarting system|Boot counter|FALLBACK" $EV/C3-console.txt | cut -c1-160 >>$EV/C3-starts.txt
[[ -n $fb ]] || echo "!! C3: no start of the previous version (see above); the records are kept all the same"
vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
vssh 'sudo bash -s' >$EV/C3-journals.txt 2>&1 <<'EOS'
journalctl --list-boots --no-pager | tail -9
for b in $(journalctl --list-boots --no-pager | tail -8 | awk '{print $2}'); do echo "## ostree= $(journalctl -b $b -k --no-pager -o cat | grep -m1 -o 'ostree=[^ ]*')"
  echo; echo "######## start $b: $(journalctl -b $b -o short-monotonic --no-pager | sed -n 1p | cut -c1-60)"
  echo "## the lab probe before greenboot's check (grubenv)"; sed -n '/## grubenv/,/## capability/p' /var/lib/lab-early/$b/a.txt 2>&1
  echo "## greenboot, tgos-failed-updates, tgos-count-next-starts, the lab check"
  journalctl -b $b -o short-monotonic --no-pager | grep -E "greenboot\[[0-9]+\]: +(INFO|WARN|ERROR) +greenboot( |::grub|::handler)|Error: (greenboot|Manual)|tgos-failed-updates\[|lab: the new|GRUB kernel fallback|Boot counter" | grep -vE "^ +(Module|#)|watchdog|Device:|Identity:|Timeout:|Timeleft:|FLAG|KEEPALIVE|MAGICCLOSE|SETTIMEOUT" | head -40
done
EOS
FIRST=$(vssh "sudo journalctl --list-boots --no-pager | awk -v b=${B2//-/} 'f{print \$2; exit} \$2==b{f=1}'"); echo "the update's first start (the boot after the poweroff's): $FIRST" | tee -a $EV/C3-starts.txt
[[ -n $FIRST ]] && vssh "sudo journalctl -b $FIRST -o short-monotonic --no-pager" >$EV/C3-first-start-journal.txt 2>&1
vssh "sudo journalctl -b ${B2//-/} -o short-monotonic --no-pager" >$EV/C2-shutdown-journal.txt 2>&1
vssh "sudo journalctl -b ${B2//-/} -o short-monotonic --no-pager -t tgos-failed-updates; sudo journalctl -b ${B2//-/} -o short-monotonic --no-pager -u tgos-count-next-starts -u greenboot-rpm-ostree-grub2-check-fallback" >$EV/C2-shutdown-tgos.txt 2>&1
echo "GRUB kernel fallback detected in the first start: $(grep -c 'GRUB kernel fallback detected' $EV/C3-first-start-journal.txt 2>/dev/null)" | tee -a $EV/C3-starts.txt
grep -E "trigger|KI-186|arm|names none" $EV/C2-shutdown-journal.txt | cut -c1-240 | tee $EV/C2-arm.txt
vssh 'sudo bash -s' <$RUN/cb3-state.sh >$EV/C3-fallback-state.txt 2>&1
lab/vm-stop.sh "$VM" 2>&1 | tail -1; trap - EXIT; echo "##### caseC done $(date -u +%T)"
