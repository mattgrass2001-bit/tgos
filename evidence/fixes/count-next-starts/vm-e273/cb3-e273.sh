#!/usr/bin/bash
# E-273's lab case (evidence/fixes/count-next-starts/README.md on dev, "Lab case for the release thread", steps 1 to 4; VIRTUAL) on
# dev's head cb3eb86, which also has E-262 (#178: the initramfs restarts instead of freezing) and E-265 (#180: kernel.panic=30 until
# greenboot's check passes). tgos-dev from the snapshot cb3-ready (cb3-base.sh): two deployments, cb3eb86 first and 0.1.8 second,
# migrated, the protected entry the default, the lab probe in the new deployment's /etc; the snapshot was taken after a clean shutdown,
# at which E-273 armed a count, so the first start from it is counted. Each step starts from that snapshot, which also restores what
# the step changed (the .ostree.cfs, the failing check). STEPS=1234 picks the steps (4b: step 4 again with E-273's code in both
# entries: the e921e7f build, which has E-273 (#174), switched to first, so that cb3eb86 is the second entry; the base's second entry
# is 0.1.8, which has no E-273 code). Step 5 (rpm-ostree) is not done here.
export HOME=/root; set +e; set -u
SHA=cb3eb86bd1486941a28932ae2764c8dabb6aca62; S7=${SHA:0:7}; SRC=/srv/tgos-lab/work/dev-$S7-src; RUN=/srv/tgos-lab/run
CX=$RUN/e231-collect10.sh; ST=$RUN/cb3-state.sh; EV=/srv/tgos-lab/work/dev-$S7-evidence/e273; VM=tgos-dev; STEPS=${STEPS:-1234b}
cd $SRC && source lab/lib.sh && set +e && set -u; source $RUN/cb3-lib.sh
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! a lab VM runs"; exit 1; }
mkdir -p $EV; trap 'echo; echo "STOPPED EARLY"; lab/vm-stop.sh "$VM" 2>&1 | tail -1' EXIT
state() { vssh 'sudo bash -s' <$ST >$EV/$1-state.txt 2>&1; }
fresh() {  # LABEL: the VM from cb3-ready, started (the snapshot's armed count makes this start counted)
  lab/vm-stop.sh "$VM" >/dev/null 2>&1; lab/vm-snapshot.sh "$VM" revert cb3-ready 2>&1 | tail -1; [[ ${PIPESTATUS[0]} == 0 ]] || return 1
  local m; m=$(mark); lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
  vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1; console_since $m >$EV/$1-console.txt
  grep -qx 'tgos.mode=protected' <(vssh 'tr " " "\n" </proc/cmdline') || echo "!! $1: not the protected entry"; }
pcr8() {  # LABEL: the firmware event log's PCR 8 events that name boot_counter (GRUB's commands)
  vssh 'sudo tpm2_eventlog /sys/kernel/security/tpm0/binary_bios_measurements 2>/dev/null' | python3 -I -c '
import re, sys
t = sys.stdin.read(); ev = re.split(r"\n- EventNum:", t)
hits = [e for e in ev if re.search(r"PCRIndex: 8\b", e) and "boot_counter" in e]
print(f"PCR 8 events naming boot_counter: {len(hits)}")
open("/dev/stderr", "w").write("\n- EventNum:".join(hits))
for e in hits:
    s = re.search(r"String: \|?-?\s*\n?\s*(.*)", e) or re.search(r"Event: (.*)", e)
    print("  ", " ".join(re.findall(r"String:\s*\|?-?\s*\n?\s*([^\n]+)", e)) or e.strip().splitlines()[0])' >$EV/$1-pcr8.txt 2>$EV/$1-pcr8-events.txt; cat $EV/$1-pcr8.txt; }
# watch_fallback LABEL MARK NEWPATH SECONDS: after a reboot, record every start that answers ssh until a start of another deployment
# answers (its ostree= word's boot checksum, the part after default/, differs from NEWPATH's); prints its boot id
key() { sed 's|.*/default/\([0-9a-f]*\)/.*|\1|' <<<"$1"; }
watch_fallback() { local m=$2 t=$SECONDS o seen=""
  while (( SECONDS - t < $4 )); do
    o=$(timeout 15 lab/vm-ssh.sh "$VM" 'echo "$(tr -d - </proc/sys/kernel/random/boot_id) $(tr " " "\n" </proc/cmdline | sed -n "s/^ostree=//p")"' 2>/dev/null)
    if [[ $o == *" /ostree/"* ]]; then [[ " $seen " == *" ${o%% *} "* ]] || { seen="$seen ${o%% *}"; echo "[$(date -u +%T)] a start answered: $o" >>$EV/$1-starts.txt; }
      [[ $(key "${o#* }") != "$(key "$3")" ]] && { starts_after $m >>$EV/$1-starts.txt; console_since $m >$EV/$1-console.txt; echo "${o%% *}"; return 0; }; fi
    sleep 5; done
  starts_after $m >>$EV/$1-starts.txt; console_since $m >$EV/$1-console.txt; shot $EV/$1-screen.png; return 1; }

if [[ $STEPS == *1* ]]; then
step "1. a counted start: the count's arming, grubenv, PCR 8, K-10 and the verdict"
fresh 1-S1 || exit 1; state 1-S1; early 1-S1
restart 1-S2 || exit 1; state 1-S2; early 1-S2; pcr8 1-S2; collect 1-S2
grep -E "are counted|K-10|^verdict" $EV/1-S2-state.txt | cut -c1-260
fi

if [[ $STEPS == *2* ]]; then
step "2. a counted version whose protected starts stop: 0.1.8's .ostree.cfs in the new deployment's place, with fs-verity"
fresh 2-S1 || exit 1; state 2-S1
NEWP=$(vssh 'tr " " "\n" </proc/cmdline | sed -n "s/^ostree=//p"'); echo "the new deployment's entry: $NEWP"
vssh 'sudo tee /var/tmp/lab-enable-verity.py >/dev/null' <$RUN/enable-verity.py
vssh 'sudo bash -s' <<'EOS' 2>&1 | tee $EV/2-swap.txt
B=$(readlink -f /sysroot$(tr " " "\n" </proc/cmdline | sed -n "s/^ostree=//p")); O=$(ls -d /sysroot/ostree/deploy/default/deploy/*.0 | grep -v "$(basename $B)" | head -1)
echo "booted: $B"; echo "other: $O"; sha256sum $B/.ostree.cfs $O/.ostree.cfs; lsattr $B/.ostree.cfs $O/.ostree.cfs
unshare -m sh -c "mount -o remount,rw /sysroot && chattr -i $B && mv $B/.ostree.cfs $B/.ostree.cfs.lab-orig && cp $O/.ostree.cfs $B/.ostree.cfs && python3 -I /var/tmp/lab-enable-verity.py $B/.ostree.cfs; chattr +i $B"
echo "after:"; sha256sum $B/.ostree.cfs; lsattr $B/.ostree.cfs; ls -l $B/.ostree.cfs.lab-orig
EOS
grep -q "fs-verity switched on" $EV/2-swap.txt || { echo "!! 2: the swap failed"; exit 1; }
m=$(mark); vssh 'sudo systemctl reboot' >/dev/null 2>&1
if b=$(watch_fallback 2-restarts $m "$NEWP" 1500); then echo "2: another deployment's start answered (boot $b)"; vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
  state 2-fallback; collect 2-fallback; vssh 'sudo journalctl -b -o short-monotonic --no-pager | grep -iE "fallback|boot_counter|rollback|greenboot" | head -40' >$EV/2-fallback-greenboot.txt 2>&1
else echo "!! 2: no start of another deployment answered within 25 minutes"; fi
cat $EV/2-restarts-starts.txt | cut -c1-200
fi

if [[ $STEPS == *3* ]]; then
step "3. a counted version whose check fails: a required greenboot check that fails"
fresh 3-S1 || exit 1; state 3-S1
NEWP=$(vssh 'tr " " "\n" </proc/cmdline | sed -n "s/^ostree=//p"')
vssh 'sudo install -d -m 0755 /etc/greenboot/check/required.d && printf "#!/bin/bash\n# lab (E-273 step 3): a required check that fails\nexit 1\n" | sudo tee /etc/greenboot/check/required.d/99-lab-fail.sh >/dev/null && sudo chmod 0755 /etc/greenboot/check/required.d/99-lab-fail.sh && ls -lZ /etc/greenboot/check/required.d/' 2>&1 | tee $EV/3-check.txt
m=$(mark); vssh 'sudo systemctl reboot' >/dev/null 2>&1
if b=$(watch_fallback 3-restarts $m "$NEWP" 1800); then echo "3: another deployment's start answered (boot $b)"; vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
  state 3-fallback
  vssh 'for n in -5 -4 -3 -2 -1; do echo "######## journalctl -b $n"; sudo journalctl -b $n -o short-monotonic --no-pager -u greenboot-healthcheck 2>&1 | grep -iE "fail|exhausted|rollback|reboot|counter|passed|FALLBACK" | head -12; done
    echo "######## this start"; sudo journalctl -b -o short-monotonic --no-pager | grep -iE "FALLBACK|boot_counter|rollback" | head -10
    echo "######## the lab probe in the failing starts (b.txt)"; for f in $(ls -t /var/lib/lab-early/*/b.txt | head -6); do echo "--- $f"; sudo cat $f; done' >$EV/3-failing-starts.txt 2>&1
else echo "!! 3: no start of another deployment answered within 30 minutes"; fi
cat $EV/3-restarts-starts.txt | cut -c1-200
fi

if [[ $STEPS == *4* ]]; then   # the second entry is the 0.1.8 deployment here (no E-273 code): see 4b
step "4. a menu choice during a count: the second entry once (grub2-reboot 1), then the first again"
fresh 4-S1 || exit 1; state 4-S1
vssh 'sudo grep -E "^(title|options)" /boot/loader/entries/*.conf; sudo grep -E "menuentry " /boot/grub2/grub.cfg /boot/grub2/custom.cfg 2>/dev/null | cut -c1-160' >$EV/4-menu.txt 2>&1
restart 4-S2-second-entry 1 || exit 1; state 4-S2; early 4-S2
restart 4-S3 || exit 1; state 4-S3; early 4-S3
grep -E "entry:|chosen|counted" $EV/4-S2-state.txt $EV/4-S3-state.txt | cut -c1-240
fi
if [[ $STEPS == *b* ]]; then
step "4b. step 4 with E-273's code in both entries: the e921e7f build first, cb3eb86 second"
fresh 4b-S0 || exit 1
lab/image-update-test.sh registry >/dev/null 2>&1; KEYS="$LAB_KEYS/image-signing"; A2=registry.tgos.lab:5000/tgos:e263
skopeo copy --quiet --dest-tls-verify=false --dest-compress-format zstd --dest-compress-level 3 --sign-by-sigstore-private-key "$KEYS/tgos-lab-updates.private" \
  --sign-passphrase-file "$KEYS/tgos-lab-updates.pass" containers-storage:localhost/tgos:pin-e921e7f "docker://$A2" || { echo "!! 4b: publish failed"; exit 1; }
o=$(VT=1800 vssh "sudo bootc switch --enforce-container-sigpolicy $A2 2>&1 | tail -3" 2>&1); echo "$o" | tee $EV/4b-switch.txt
grep -q 'Queued for next boot' <<<"$o" || { echo "!! 4b: the switch was not queued"; exit 1; }
restart 4b-S1 || exit 1; state 4b-S1
vssh 'sudo grep -E "^(title|options)" /boot/loader/entries/*.conf; sudo grep -E "menuentry " /boot/grub2/grub.cfg /boot/grub2/custom.cfg 2>/dev/null | cut -c1-160' >$EV/4b-menu.txt 2>&1
restart 4b-S2-second-entry 1 || exit 1; state 4b-S2
restart 4b-S3 || exit 1; state 4b-S3
grep -E "entry:|chosen|counted|E-273's code" $EV/4b-S2-state.txt $EV/4b-S3-state.txt | cut -c1-240
fi
lab/vm-stop.sh "$VM" 2>&1 | tail -1; trap - EXIT; echo "##### cb3-e273 done $(date -u +%T)"
