#!/usr/bin/bash
# Case D, the updates page (updates thread, PR 189; VIRTUAL). A lab-only build of SHA with src/tgos/__init__.py saying 0.1.9, made in a
# scratch worktree (never committed or pushed), tagged localhost/tgos:pin-<sha7>-lab019, served signed as tgos:dev<sha7>-lab019; tgos-dev
# from the snapshot SNAP (the build SHA first, 0.1.8 second) updated to it with bootc upgrade (the same address). Then:
#   D1. the first start: /run/tgos/update-notice.json (kind "updated", both versions); `tgos-failed-updates status --json` as the user;
#       `tgos-dashboard --screenshot DIR --pages updates` in cage (two pictures expected); `pkexec ... back-now DIGEST CHECKSUM` from a
#       terminal, cancelled at its password question (the question's text: org.tgos.updates.back's); a snapshot d-after-update
#   D2. the next start: the notice again (expected not "updated")
#   D3. "Go back": from d-after-update, the page's privileged step run directly as root (`tgos-failed-updates back-now DIGEST CHECKSUM`:
#       the button runs it through pkexec, which needs a password the lab does not type); then from d-after-update again what `ujust
#       tgos-updates back` runs (`tgos-failed-updates back`), as root and answered "y" (as a person it would ask pkexec for the password);
#       the state after each (bootc and rpm-ostree order, grubenv, failed-updates.json, the next start's entry)
export HOME=/root; set +e; set -u
SHA=${SHA:?}; S7=${SHA:0:7}; SRC=/srv/tgos-lab/work/dev-$S7-src; RUN=/srv/tgos-lab/run; VM=tgos-dev; SNAP=${SNAP:?}
LSRC=/srv/tgos-lab/work/dev-$S7-lab019-src; TAG=localhost/tgos:pin-$S7-lab019; ADDR=registry.tgos.lab:5000/tgos:dev$S7
# The lab-only build is served at the address SNAP's deployment follows (tgos:dev<sha7>): `back` refuses two versions that follow
# different addresses. The address gets the real build back at the end (and when the script stops early).
EV=/srv/tgos-lab/work/dev-$S7-evidence/caseD
cd $SRC && source lab/lib.sh && set +e && set -u; source $RUN/cb3-lib.sh
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144; KEYS="$LAB_KEYS/image-signing"
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! a lab VM runs"; exit 1; }
mkdir -p $EV/build
serve() { skopeo copy --quiet --dest-tls-verify=false --dest-compress-format zstd --dest-compress-level 3 --sign-by-sigstore-private-key "$KEYS/tgos-lab-updates.private" \
  --sign-passphrase-file "$KEYS/tgos-lab-updates.pass" "containers-storage:$1" "docker://$ADDR"; }
trap 'echo; echo "STOPPED EARLY"; lab/vm-stop.sh "$VM" --force 2>&1 | tail -1; serve localhost/tgos:pin-$S7 && echo "$ADDR serves the real build again"' EXIT
lab/vm-snapshot.sh "$VM" list 2>&1 | grep -q d-after-update && { lab/vm-snapshot.sh "$VM" delete d-after-update 2>&1 | tail -1; }
state() { vssh 'sudo bash -s' <$RUN/cb3-state.sh >$EV/$1-state.txt 2>&1; }
load_vm "$VM"; vtty() { timeout ${VT:-120} ssh -tt $(ssh_opts) "$VM_USER@127.0.0.1" "$@"; }   # a terminal, as pkexec and ujust want
step "D0. the lab-only 0.1.9 build"
if ! podman image exists $TAG; then
  cd /srv/tgos-lab/work/dev-checkout && { [[ -e $LSRC ]] || git worktree add --detach $LSRC $SHA; } && cd $LSRC && [[ "$(git rev-parse HEAD)" == "$SHA" ]] || { echo "!! no clean worktree"; exit 1; }
  sed -i 's/^__version__ = "0.1.8"$/__version__ = "0.1.9"/' src/tgos/__init__.py; git diff --stat | tee $EV/build/lab019-diff.txt; git diff src/tgos/__init__.py >>$EV/build/lab019-diff.txt
  grep -q '^__version__ = "0.1.9"$' src/tgos/__init__.py || { echo "!! the version was not changed"; exit 1; }
  s=$(date +%s); bash lab/image-build.sh --tag $TAG --evidence $EV/build >$EV/build/build.log 2>&1; rc=$?; echo "image-build exit $rc after $(( $(date +%s) - s )) s"
  tail -5 $EV/build/build.log | cut -c1-200; [[ $rc == 0 ]] || { echo "!! D0: the lab-only build was refused (see build.log)"; exit 1; }
  cd $SRC
fi
podman run --rm --network=none --entrypoint /usr/bin/sh $TAG -c 'python3 -c "import tgos; print(\"tgos\", tgos.__version__)"; grep -E "^(VERSION|IMAGE_VERSION)=" /usr/lib/os-release' 2>&1 | tee $EV/build/lab019-facts.txt
lab/image-update-test.sh registry >/dev/null 2>&1
serve $TAG || { echo "!! D0: publish failed"; exit 1; }; echo "$ADDR serves the lab-only build: $(skopeo inspect --tls-verify=false docker://$ADDR | python3 -I -c 'import json,sys; print(json.load(sys.stdin)["Digest"])')" | tee $EV/build/served.txt
step "D1. tgos-dev from $SNAP, updated to the 0.1.9 lab build; its first start"
lab/vm-stop.sh "$VM" >/dev/null 2>&1; lab/vm-snapshot.sh "$VM" revert $SNAP 2>&1 | tail -1; [[ ${PIPESTATUS[0]} == 0 ]] || exit 1
lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1; vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
state D0-before
o=$(VT=1800 vssh "sudo bootc status --format=json | python3 -I -c 'import json,sys; print(\"before:\", json.load(sys.stdin)[\"status\"][\"booted\"][\"image\"][\"imageDigest\"])'; sudo bootc upgrade 2>&1 | tail -12; sudo bootc status --format=json | python3 -I -c 'import json,sys; s=json.load(sys.stdin)[\"status\"]; print(\"staged:\", ((s.get(\"staged\") or {}).get(\"image\") or {}).get(\"imageDigest\"))'" 2>&1); echo "$o" | tee $EV/D1-switch.txt   # the same address: upgrade, not switch
want=$(sed -n 's/.*serves the lab-only build: //p' $EV/build/served.txt)   # run 1: bootc upgrade printed "Queued" before its last 3 lines
grep -q "^staged: $want" <<<"$o" || { echo "!! D1: not queued (staged is not $want)"; exit 1; }
restart D1-first || exit 1; state D1-first
vssh 'echo "## sudo cat /run/tgos/update-notice.json"; sudo cat /run/tgos/update-notice.json; echo; echo "## tgos --version: $(tgos --version 2>&1 | tail -1)"
  echo "## tgos-failed-updates status --json (as the user)"; /usr/libexec/tgos/tgos-failed-updates status --json; echo "rc=$?"' >$EV/D1-notice-and-status.txt 2>&1; cut -c1-300 $EV/D1-notice-and-status.txt
vssh 'rm -rf ~/shots; mkdir -p ~/shots; export XDG_RUNTIME_DIR=/run/user/$(id -u) WLR_BACKENDS=headless WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1 GSK_RENDERER=cairo
  timeout 180 dbus-run-session cage -- tgos-dashboard --screenshot ~/shots --pages updates --size 1280x1000 2>&1 | tail -5; find ~/shots -name "*.png"' >$EV/D1-screenshot.txt 2>&1; cat $EV/D1-screenshot.txt
mkdir -p $EV/D1-shots; vssh 'tar -C ~/shots -cf - .' | tar -C $EV/D1-shots -xf -; ls -la $EV/D1-shots
# back-now's arguments, as `back` makes them: the digest of the version to skip (the running one) and the checksum of the one to keep
RB=$(vssh 'sudo bootc status --format=json' | python3 -I -c 'import json,sys; s=json.load(sys.stdin)["status"]; print(s["booted"]["image"]["imageDigest"], s["rollback"]["ostree"]["checksum"])'); echo "back-now DIGEST CHECKSUM: $RB" | tee $EV/D1-rollback.txt
vtty "timeout 20 pkexec /usr/libexec/tgos/tgos-failed-updates back-now $RB </dev/null; echo \"rc=\$?\"" >$EV/D1-pkexec.txt 2>&1; cut -c1-200 $EV/D1-pkexec.txt
lab/vm-stop.sh "$VM" 2>&1 | tail -1; lab/vm-snapshot.sh "$VM" create d-after-update 2>&1 | tail -1; [[ ${PIPESTATUS[0]} == 0 ]] || { echo "!! D1: the snapshot failed"; exit 1; }
step "D2. the next start: the notice again"
lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1; vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
vssh 'sudo cat /run/tgos/update-notice.json' >$EV/D2-notice.txt 2>&1; cat $EV/D2-notice.txt; state D2-next
step "D3. 'Go back' (the button's privileged step, run as root) against 'ujust tgos-updates back', each from d-after-update"
for way in button ujust; do
  lab/vm-stop.sh "$VM" >/dev/null 2>&1; lab/vm-snapshot.sh "$VM" revert d-after-update 2>&1 | tail -1
  lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1; vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
  if [[ $way == button ]]; then vssh "sudo /usr/libexec/tgos/tgos-failed-updates back-now $RB; echo rc=\$?" >$EV/D3-$way-run.txt 2>&1
  else vtty 'printf "y\n" | sudo /usr/libexec/tgos/tgos-failed-updates back; echo rc=$?' >$EV/D3-$way-run.txt 2>&1; fi   # `ujust tgos-updates back` execs this; as root it runs back-now itself (no pkexec)
  cut -c1-200 $EV/D3-$way-run.txt | tail -8; state D3-$way-after
  restart D3-$way-next >/dev/null 2>&1; state D3-$way-next
done
for f in after next; do echo "== $f"; diff <(grep -vE "^# |uptime|boot |\[ *[0-9.]+\]|boot_id" $EV/D3-button-$f-state.txt) <(grep -vE "^# |uptime|boot |\[ *[0-9.]+\]|boot_id" $EV/D3-ujust-$f-state.txt) | head -30; done | tee $EV/D3-compare.txt
lab/vm-stop.sh "$VM" 2>&1 | tail -1; serve localhost/tgos:pin-$S7 && echo "$ADDR serves the real build again" || echo "!! the registry still serves the lab-only build at $ADDR"; trap - EXIT
echo "the snapshot d-after-update stays (lab/vm-snapshot.sh $VM delete d-after-update removes it)"; echo "##### caseD done $(date -u +%T)"
