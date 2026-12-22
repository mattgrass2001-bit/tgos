#!/usr/bin/bash
# The base for the lab cases on dev's head cb3eb86 (VIRTUAL): tgos-dev from m6-protected-0.1.8, switched to the build served signed
# by the lab registry; its first start (protected); the lab probe (lab-early-a/b, in the new deployment's /etc); the migration to its
# end; a protected start (pinned?); a clean shutdown; the snapshot cb3-ready. Every case starts from that snapshot.
export HOME=/root; set +e; set -u
SHA=cb3eb86bd1486941a28932ae2764c8dabb6aca62; S7=${SHA:0:7}; SRC=/srv/tgos-lab/work/dev-$S7-src; TAG=localhost/tgos:pin-$S7
RUN=/srv/tgos-lab/run; CX=$RUN/e231-collect10.sh; VC=$RUN/e231-verity-count.py; EV=/srv/tgos-lab/work/dev-$S7-evidence/base
REG=registry.tgos.lab:5000; ADDR=$REG/tgos:dev$S7; VM=tgos-dev
cd $SRC && source lab/lib.sh && set +e && set -u; source $RUN/cb3-lib.sh
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144; KEYS="$LAB_KEYS/image-signing"
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! a lab VM runs"; exit 1; }
pgrep -f "bootc-image-builder|osbuild" >/dev/null && { echo "!! an image build runs"; exit 1; }
[[ "$(git rev-parse HEAD)" == "$SHA" && -z "$(git status --porcelain)" ]] || { echo "!! $SRC is not a clean $SHA"; exit 1; }
podman image exists $TAG || { echo "!! no $TAG"; exit 1; }
lab/vm-snapshot.sh "$VM" list 2>&1 | grep -q cb3-ready && { echo "!! the snapshot cb3-ready exists"; exit 1; }
mkdir -p $EV; trap 'echo; echo "STOPPED EARLY"; lab/vm-stop.sh "$VM" 2>&1 | tail -1' EXIT

step "1. $TAG served as $ADDR (signed with the lab's test key); tgos-dev from m6-protected-0.1.8 switched to it"
lab/image-update-test.sh registry >/dev/null 2>&1
skopeo copy --quiet --dest-tls-verify=false --dest-compress-format zstd --dest-compress-level 3 \
  --sign-by-sigstore-private-key "$KEYS/tgos-lab-updates.private" --sign-passphrase-file "$KEYS/tgos-lab-updates.pass" "containers-storage:$TAG" "docker://$ADDR" || { echo "!! publish failed"; exit 1; }
Dg=$(skopeo inspect --tls-verify=false "docker://$ADDR" | python3 -I -c 'import json, sys; print(json.load(sys.stdin)["Digest"])'); echo "$ADDR serves $Dg" | tee $EV/served.txt
lab/vm-stop.sh "$VM" >/dev/null 2>&1 || true
lab/vm-snapshot.sh "$VM" revert m6-protected-0.1.8 2>&1 | tail -1; [[ ${PIPESTATUS[0]} == 0 ]] || exit 1
lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
VM=$VM lab/image-update-test.sh guest-trust >/dev/null 2>&1
vssh 'sudo systemctl disable --now uupd.timer 2>&1 | tail -1; true'
o=$(VT=1800 vssh "s=\$(date +%s); sudo bootc switch --enforce-container-sigpolicy $ADDR 2>&1 | tail -3; echo \"bootc switch took \$(( \$(date +%s) - s )) s\"" 2>&1); echo "$o" | tee -a $EV/served.txt
grep -q 'Queued for next boot' <<<"$o" || { echo "!! the switch was not queued"; exit 1; }

step "2. the first start of the new deployment (protected); the lab probe into its /etc"
restart 2-first || exit 1
b=$(vssh 'sudo bootc status --format=json' | python3 -I -c 'import json,sys; print(json.load(sys.stdin)["status"]["booted"]["image"]["imageDigest"])'); echo "booted: $b" | tee -a $EV/served.txt
[[ $b == "$Dg" ]] || { echo "!! 2: booted $b, not $Dg"; exit 1; }
for f in lab-early-a.sh lab-early-b.sh; do vssh "sudo install -d -m 0755 /etc/lab-early && sudo tee /etc/lab-early/$f >/dev/null" <$RUN/$f; done
for f in lab-early-a.service lab-early-b.service; do vssh "sudo tee /etc/systemd/system/$f >/dev/null" <$RUN/$f; done
vssh 'sudo systemctl daemon-reload && sudo systemctl enable lab-early-a.service lab-early-b.service 2>&1; ls -Z /etc/lab-early /etc/systemd/system/lab-early-*.service' 2>&1 | tee $EV/2-probe-installed.txt
collect 2-first

step "3. the migration to its end (the timer, two minutes in; up to 30 minutes)"
st=""; for _ in $(seq 360); do st=$(vssh 'systemctl show -p ActiveState,ExecMainStartTimestampMonotonic --value tgos-verity-migrate.service | tr "\n" " "' 2>/dev/null)
  [[ $st == inactive\ [1-9]* || $st == failed* ]] && break; sleep 5; done
vssh 'systemctl show -p ActiveState,Result tgos-verity-migrate.service; sudo journalctl -b -o short-monotonic --no-pager -u tgos-verity-migrate | grep -v "^-- "' 2>&1 | tee $EV/3-migration.txt
[[ $st == inactive\ [1-9]* ]] || { echo "!! 3: the migration did not end ($st)"; exit 1; }

step "4. a protected start: pinned?"
restart 4-protected || exit 1
collect 4-protected; early 4-protected
grep -E "^tgos.mode|verity=require|tgos-deployment:" $EV/4-protected.txt | cut -c1-160
grep -q 'tgos-deployment:composefs-verity:' $EV/4-protected.txt && grep -q 'verity=require' $EV/4-protected.txt || { echo "!! 4: not pinned"; exit 1; }
grep -q "^## kernel.panic" $EV/4-protected-early.txt || echo "!! 4: no record of the lab probe"
vssh 'sudo grub2-editenv list; cat /boot/loader/entries/*.conf | grep -E "^(title|options)" ; sudo grep -E "menuentry|^### BEGIN" /boot/grub2/grub.cfg /boot/grub2/custom.cfg 2>/dev/null | cut -c1-160' >$EV/4-boot-menu.txt 2>&1

step "5. a clean shutdown (E-273 arms a count), the snapshot cb3-ready"
lab/vm-stop.sh "$VM" 2>&1 | tail -1; lab/vm-snapshot.sh "$VM" create cb3-ready 2>&1 | tail -1; [[ ${PIPESTATUS[0]} == 0 ]] || { echo "!! the snapshot failed"; exit 1; }
trap - EXIT; echo "##### cb3-base done $(date -u +%T)"
