#!/usr/bin/bash
# Case E, keep-version (PR 207, KI-181/KI-192; VIRTUAL): the steps at the end of evidence/fixes/keep-version/README.md, on tgos-dev from
# SNAP (the build SHA first, 0.1.8 second, migrated; the lab probe in /etc).
#   E1. `rpm-ostree install hello`, restart: `ostree admin status` (three entries, the third the older version, pinned?),
#       /var/lib/tgos/kept-version.json
#   E2. an update (rpm-ostree rebase to the e921e7f build, served signed as tgos:e263), restart: two entries, no pin, no note?
#   E3. from SNAP again: `rpm-ostree install hello` together with a lab-only unit (in /etc) that restarts the PC before greenboot's check
#       when it runs in a deployment that has `hello`; after four starts GRUB starts the version without it: greenboot's "is the boot
#       menu's first entry now", SELinux denials naming ostree, and the next restart starts that version again
export HOME=/root; set +e; set -u
SHA=${SHA:?}; S7=${SHA:0:7}; SRC=/srv/tgos-lab/work/dev-$S7-src; RUN=/srv/tgos-lab/run; VM=tgos-dev; SNAP=${SNAP:?}
EV=/srv/tgos-lab/work/dev-$S7-evidence/caseE; A2=registry.tgos.lab:5000/tgos:e263
cd $SRC && source lab/lib.sh && set +e && set -u; source $RUN/cb3-lib.sh
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144; KEYS="$LAB_KEYS/image-signing"
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! a lab VM runs"; exit 1; }
mkdir -p $EV; trap 'echo; echo "STOPPED EARLY"; lab/vm-stop.sh "$VM" --force 2>&1 | tail -1' EXIT
fresh() { lab/vm-stop.sh "$VM" >/dev/null 2>&1; lab/vm-snapshot.sh "$VM" revert $SNAP 2>&1 | tail -1; [[ ${PIPESTATUS[0]} == 0 ]] || return 1
  lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1; [[ ${PIPESTATUS[0]} == 0 ]] || return 1
  vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
  vssh 'test -x /usr/libexec/tgos/tgos-keep-version && systemctl is-active tgos-keep-version.service' >/dev/null 2>&1 || { echo "!! the build has no active tgos-keep-version"; return 1; }; }
entries() { vssh 'echo "## sudo ostree admin status"; sudo ostree admin status; echo "## /var/lib/tgos/kept-version.json"; sudo cat /var/lib/tgos/kept-version.json 2>&1; echo
  echo "## the boot entries"; sudo grep -h "^title" /boot/loader/entries/*.conf; echo "## tgos-keep-version and arm in this start and the shutdown before"
  sudo journalctl -b -o short-monotonic --no-pager | grep -iE "keep-version|kept|tgos-failed-updates" | head -20; sudo journalctl -b -1 -o short-monotonic --no-pager | grep -iE "keep-version|kept|arm|tgos-failed-updates" | tail -12' >$EV/$1.txt 2>&1
  grep -cE "^\*? *default [0-9a-f]{64}" $EV/$1.txt | sed "s/^/$1: deployments listed: /"; }
dep() { timeout 20 lab/vm-ssh.sh "$VM" 'echo "$(tr -d - </proc/sys/kernel/random/boot_id) $(sudo ostree admin status 2>/dev/null | sed -n "s/^\* [^ ]* \([0-9a-f]\{64\}\)\.[0-9]*.*/\1/p" | head -1)"' 2>/dev/null; }   # boot id and the booted deployment: the `*` line of ostree admin status (run 1: the ostree= link names the other deployment after greenboot's set-default)

step "E1. one layered package; three entries, the third the older version, pinned?"
fresh || exit 1; entries E1-before
VT=1800 vssh 'sudo rpm-ostree install hello 2>&1 | tail -6' 2>&1 | tee $EV/E1-install.txt
grep -qiE "systemctl reboot|Changes queued|staged" $EV/E1-install.txt || { echo "!! E1: the package was not queued"; exit 1; }
restart E1-layered || exit 1; entries E1-layered; vssh 'rpm -q hello' 2>&1 | tee -a $EV/E1-layered.txt
step "E2. an update (the e921e7f build), restart: two entries, no pin, no note?"
lab/image-update-test.sh registry >/dev/null 2>&1
skopeo copy --quiet --dest-tls-verify=false --dest-compress-format zstd --dest-compress-level 3 --sign-by-sigstore-private-key "$KEYS/tgos-lab-updates.private" \
  --sign-passphrase-file "$KEYS/tgos-lab-updates.pass" containers-storage:localhost/tgos:pin-e921e7f "docker://$A2" || { echo "!! E2: publish failed"; exit 1; }
VT=1800 vssh "sudo rpm-ostree rebase ostree-image-signed:docker://$A2 2>&1 | tail -6" 2>&1 | tee $EV/E2-rebase.txt
grep -qiE "systemctl reboot|Changes queued|staged" $EV/E2-rebase.txt || { echo "!! E2: the update was not queued"; exit 1; }
restart E2-updated || exit 1; entries E2-updated
step "E3. from $SNAP again: the package with a lab-only unit that restarts the PC before greenboot's check in the deployment with it"
fresh || exit 1; OLDC=$(dep | cut -d' ' -f2); echo "the version without the package: $OLDC" | tee $EV/E3-setup.txt
[[ ${#OLDC} == 64 ]] || { echo "!! E3: no commit"; exit 1; }
vssh 'sudo bash -s' <<'EOS' 2>&1 | tee -a $EV/E3-setup.txt
cat >/etc/systemd/system/lab-stop-start.service <<'U'
[Unit]
Description=Lab (keep-version case): restart before greenboot's check in a deployment that has the package hello (lab VM only)
DefaultDependencies=no
After=local-fs.target
Before=greenboot-healthcheck.service sysinit.target

[Service]
Type=oneshot
ExecStart=/usr/bin/bash -c 'if rpm -q hello >/dev/null 2>&1; then echo "lab-stop-start: hello is here: restart"; systemctl reboot --force; fi'

[Install]
WantedBy=sysinit.target
U
systemctl daemon-reload; systemctl enable lab-stop-start.service 2>&1; ls -lZ /etc/systemd/system/lab-stop-start.service
EOS
grep -q "lab-stop-start.service" $EV/E3-setup.txt || { echo "!! E3: the lab unit is not in place"; exit 1; }
VT=1800 vssh 'sudo rpm-ostree install hello 2>&1 | tail -6' 2>&1 | tee $EV/E3-install.txt
grep -qiE "systemctl reboot|Changes queued|staged" $EV/E3-install.txt || { echo "!! E3: the package was not queued"; exit 1; }
b0=$(bootid); [[ -n $b0 ]] || { echo "!! E3: no boot id"; exit 1; }; b0=${b0//-/}
m=$(mark); vssh 'sudo systemctl reboot' >/dev/null 2>&1
t=$SECONDS; fb=""; seen=""
while (( SECONDS - t < 1500 )); do o=$(dep)   # the fall back: a start other than b0, of the version without the package, after >= 4 restarts
  if [[ ${#o} -gt 60 && ${o%% *} != "$b0" ]]; then [[ " $seen " == *" ${o%% *} "* ]] || { seen="$seen ${o%% *}"; echo "[$(date -u +%T)] a start answered: $o" | tee -a $EV/E3-starts.txt; }
    [[ ${o#* } == "$OLDC" ]] && (( $(console_since $m | grep -ac "reboot: Restarting system") >= 4 )) && { fb=${o%% *}; break; }; fi; sleep 5; done
console_since $m >$EV/E3-console.txt; grep -acE "reboot: Restarting system" $EV/E3-console.txt | sed 's/^/restarts on the console: /' | tee -a $EV/E3-starts.txt
[[ -n $fb ]] || { echo "!! E3: the version without the package did not start within 25 minutes"; exit 1; }
vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
vssh 'sudo journalctl -b -o short-monotonic --no-pager -u greenboot-healthcheck | grep -vE "Device:|Identity:|Timeout:|Timeleft:|FLAG|KEEPALIVE|MAGICCLOSE|SETTIMEOUT"; echo "## AVC denials naming ostree"; sudo ausearch -m avc -ts boot 2>&1 | grep -i ostree | head; sudo journalctl -b --no-pager | grep "avc:  denied" | grep -i ostree | head; echo "## all denials: $(sudo journalctl -b --no-pager | grep -c "avc:  denied")"' >$EV/E3-fallback-greenboot.txt 2>&1
grep -E "first entry now|could not be made" $EV/E3-fallback-greenboot.txt | cut -c1-240
entries E3-fallback
restart E3-next || exit 1; o=$(dep); echo "the next start runs: ${o#* } (the version without the package: $OLDC)" | tee $EV/E3-next.txt; entries E3-next-entries
lab/vm-stop.sh "$VM" 2>&1 | tail -1; trap - EXIT; echo "##### caseE done $(date -u +%T)"
