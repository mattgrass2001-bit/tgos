#!/usr/bin/env bash
# E-202 (KI-55, KI-116, D-036, D-061, D-089) in a VM: a PC with a package added by `rpm-ostree install`, so that the daily updater takes
# rpm-ostree's path, shuts down while that update has loaded a version that greenboot took back before. TGOS's "after" hook then removes
# the loaded version with `rpm-ostree cleanup --pending` (D-061). greenboot's own shutdown unit stops at the same time and may already
# have named that version as the next start in grubenv. Does greenboot then take the next start for GRUB's fallback and make the boot
# menu's other entry, the version it took back, the next start (as in E-170's case 7 on bootc's path, KI-116)? 0.1.8 has no fix for
# it; `dev` since ca69862 clears greenboot's trigger before its check (D-089), also on this path. Ran in the lab on 2026-12-15 (E-202, VIRTUAL:
# on 0.1.8 the failed version became the default again, dev passed; evidence/fixes/rpmostree-shutdown/README.md).
#
#   lab/rpmostree-shutdown-test.sh --from SNAPSHOT [--guide] [IMAGE] [PACKAGE]
#
# IMAGE (default localhost/tgos:0.1.8, the lab's build of 0.1.8) is the TGOS under test; localhost/tgos:dev (lab/image-build.sh) tests the
# fix. Two images are made from it, each with one label more: "older" keeps IMAGE's version and time; "failing" has the next TGOS number
# (a lab label) and a time one day LATER, because rpm-ostree refuses an image that is older than the running one (KI-09, E-145). Both are
# signed with the lab update key and served one after the other at registry.tgos.lab:5000/tgos:rpmostree-test. A lab-only health check in
# /etc/greenboot/check/required.d fails in the failing image (known by the image digest that rpm-ostree names) and passes otherwise.
# PACKAGE (default cowsay) is layered from Fedora's repositories. The VM tgos-dev is reverted to SNAPSHOT (for example m6-protected-0.1.8),
# with its daily timer off: the updater runs only when this test starts it. The steps:
#   1  the PC follows the address (older), the package is layered: bootc calls it incompatible, uupd takes rpm-ostree's path
#   2  the failing version is published; the daily update loads it; it fails its health check, greenboot goes back, TGOS notes it
#   3  control: the daily update loads it again and TGOS removes it at once (KI-55's fix on this path, no shutdown)
#   4  the case: the daily update loads it again and the PC shuts down while the updater still runs; then two starts are watched
#   5  with --guide, and only if 4 ends in the state where the failed version is the default and greenboot gave up (0.1.8): the way
#      out that docs/install-and-recovery.md section 6 gives for 0.1.8, word for word (E-203); then two more starts and a daily update
# Evidence: evidence/fixes/rpmostree-shutdown/<IMAGE tag>[-guide]/vm.txt, which always ends in RESULT: PASS or FAIL (with --guide also a RESULT of step 5).
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need podman skopeo python3 curl
FROM=""; IMAGE=localhost/tgos:0.1.8; PKG=cowsay; pos=0; GUIDE=0; GUIDED=0; STUCK=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --from) FROM="${2:?--from SNAPSHOT}"; shift 2 ;;
    --guide) GUIDE=1; shift ;;
    -h|--help) sed -n '2,/^# Evidence:/p' "$0"; exit 0 ;;
    -*) die "unknown option $1" ;;
    *) if (( pos == 0 )); then IMAGE="$1"; else PKG="$1"; fi; pos=$((pos + 1)); shift ;;
  esac
done
[[ -n "$FROM" ]] || die "usage: rpmostree-shutdown-test.sh --from SNAPSHOT [--guide] [IMAGE] [PACKAGE]"
VM=tgos-dev
[[ -d "$LAB_VMS/$VM/snapshots/$FROM" ]] || die "no snapshot $FROM of $VM (lab/vm-snapshot.sh $VM list)"
REG=registry.tgos.lab:5000
ADDR="$REG/tgos:rpmostree-test"
KEYS="$LAB_KEYS/image-signing"
EV="$REPO/evidence/fixes/rpmostree-shutdown/${IMAGE##*:}"; (( GUIDE == 0 )) || EV="$EV-guide"
OUT="$EV/vm.txt"
podman image exists "$IMAGE" || die "no image $IMAGE"
T=$(podman image inspect "$IMAGE" --format '{{ .Created.Unix }}')
VA=$(podman image inspect "$IMAGE" --format '{{ index .Labels "org.opencontainers.image.version" }}')
[[ "$VA" =~ ^(.+-tgos\.[0-9]+\.[0-9]+\.)([0-9]+)$ ]] || die "the version of $IMAGE, '$VA', is not BASE-tgos.X.Y.Z"
VC="${BASH_REMATCH[1]}$(( BASH_REMATCH[2] + 1 ))"
SA=${VA##*-tgos.}; SC=${VC##*-tgos.}
CHK=/etc/greenboot/check/required.d/50-tgos-lab-rpmostree-test.sh; LOGF=/var/lib/tgos-lab-rpmostree-test.log
HOLD=/run/systemd/system/uupd.service.d/99-lab-hold-after.conf
gssh() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
ok() { echo "+++ ok: $*"; }
bad() { echo "+++ FAILED: $*"; }
note() { echo "+++ seen: $*"; }          # an observation this test records without judging it
says() { if grep -qF -- "$2" <<<"$1"; then ok "$3"; else bad "$3 (no '$2' above)"; fi; }
has() { if grep -qE -- "$2" <<<"$1"; then ok "$3"; else bad "$3 (no match for '$2' above)"; fi; }
lacks() { if grep -qF -- "$2" <<<"$1"; then bad "$3 ('$2' above)"; else ok "$3"; fi; }
variant() {  # NAME TIME [VERSION]: IMAGE with one label more, the creation time TIME and another version, as localhost/tgos-rpmostree-test:NAME
  local ctx rc=0; ctx=$(mktemp -d)
  printf 'FROM %s\nLABEL io.tgos.lab.rpmostree-test=%s%s\n' "$IMAGE" "$1" "${3:+ org.opencontainers.image.version=$3}" >"$ctx/Containerfile"
  podman build -q --network=none --pull=never --timestamp "$2" -t "localhost/tgos-rpmostree-test:$1" "$ctx" >/dev/null || rc=$?
  rm -f "$ctx/Containerfile"; rmdir "$ctx"
  return "$rc"
}
publish() {  # NAME: serve localhost/tgos-rpmostree-test:NAME at ADDR, signed with the lab update key; prints the digest
  skopeo copy --quiet --dest-tls-verify=false --dest-compress-format zstd --dest-compress-level 3 \
    --sign-by-sigstore-private-key "$KEYS/tgos-lab-updates.private" --sign-passphrase-file "$KEYS/tgos-lab-updates.pass" \
    "containers-storage:localhost/tgos-rpmostree-test:$1" "docker://$ADDR" >&2 || return 1
  skopeo inspect --tls-verify=false "docker://$ADDR" | python3 -I -c 'import json, sys; print(json.load(sys.stdin)["Digest"])' || return 1
}
# The entries in boot order (first = next start), from rpm-ostree: VERSION#DIGEST, "*" = running, "+" = loaded for the next start,
# "@ADDRESS" when it follows another address than ADDR. With a layered package the digest is that of the image under it.
state() {
  gssh 'rpm-ostree status --json' 2>&1 | python3 -I -c 'import json, re, sys
try:
    deps = json.load(sys.stdin)["deployments"]
except Exception as exc:
    print("rpm-ostree status cannot be read:", exc); sys.exit(0)
out = []
for d in deps:
    ref = re.sub(r"^ostree-[a-z-]+:(docker://)?", "", str(d.get("container-image-reference") or "none"))
    out.append(("*" if d.get("booted") else "") + ("+" if d.get("staged") else "") + str(d.get("version") or "?").split("-tgos.")[-1]
               + "#" + str(d.get("container-image-reference-digest") or "sha256:?")[7:19] + ("" if ref == sys.argv[1] else "@" + ref))
print(" | ".join(out))' "$ADDR" || echo "rpm-ostree status cannot be read"
}
expect_state() {  # FIRST-ENTRIES WHAT
  local s; s=$(state); echo "--- boot menu: $s"
  if [[ "$s" == "$1" || "$s" == "$1 | "* ]]; then ok "$2"; else bad "$2 (expected it to begin with '$1')"; fi
}
listed() {
  gssh 'sudo python3 -I -' <<'EOF' 2>&1 || true
import json
try:
    e = json.load(open("/var/lib/tgos/failed-updates.json"))["entries"]
except FileNotFoundError:
    e = []
print("--- skipped:", " ".join(x["version"].split("-tgos.")[-1] + "#" + x["digest"][7:19] + "/" + x.get("by", "greenboot") for x in e) or "none")
EOF
}
reboot_wait() {  # [BOOT_ID]: restart the VM and wait for its next start; with the boot id of a start that was told to restart already, only wait
  local old new
  if [[ -n "${1:-}" ]]; then old=$1; else
    old=$(gssh 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null || true)
    gssh 'sudo systemctl reboot' >/dev/null 2>&1 || true
  fi
  for _ in $(seq 1 120); do
    sleep 5
    new=$(gssh 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null || true)
    [[ -n "$new" && "$new" != "$old" ]] && break
  done
  echo "--- after the restart: $(gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1)"
}
uupd_now() {  # the daily update, started at once and waited for (a oneshot unit: start returns when it has ended, after TGOS's ExecStopPost)
  gssh 'sudo timeout 1800 systemctl start uupd.service; echo "uupd.service: exit $?"' 2>&1 || true
}
healthy_again() {  # after a restart into a failing version: wait until the lab check logged a failure and then a pass, and greenboot ended
  local t0=$SECONDS
  until gssh "grep -q ' fail ' $LOGF && tail -1 $LOGF | grep -q ' pass '" >/dev/null 2>&1; do
    (( SECONDS - t0 < 1500 )) || { echo "--- no healthy start within 1500 s"; break; }
    sleep 5
  done
  echo "--- after $((SECONDS - t0)) s: $(gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1)"
  echo "--- greenboot-healthcheck.service: $(gssh 'for _ in $(seq 1 150); do s=$(systemctl show -p ActiveState --value greenboot-healthcheck.service); [ "$s" = activating ] || break; sleep 2; done; echo "$s"' 2>&1 || true)"
}
checklog() { gssh "cat $LOGF" 2>&1 || true; }

mkdir -p "$EV"
{
step "two versions from $IMAGE: older $VA and failing $VC (the same files, the next TGOS number, made a day later; lab labels)"
echo "--- this checkout: $(git -C "$REPO" rev-parse HEAD 2>/dev/null || echo unknown); $IMAGE: $(podman image inspect "$IMAGE" --format '{{ .Id }} {{ index .Labels "org.opencontainers.image.revision" }} {{ .Created }}')"
echo "--- the program under test in $IMAGE: $(podman run --rm --network=none --entrypoint /usr/bin/sh "$IMAGE" -c 'sha256sum /usr/libexec/tgos/tgos-failed-updates | cut -c1-16; grep -c unfinalized /usr/libexec/tgos/tgos-failed-updates; ls /usr/lib/systemd/system/greenboot-healthcheck.service.d/ 2>&1; rpm -q greenboot' 2>&1 | tr '\n' ' ')"
"$REPO/lab/image-update-test.sh" registry >/dev/null
variant older "$T" || { bad "the older image cannot be made"; exit 1; }
variant failing "$(( T + 86400 ))" "$VC" || { bad "the failing image cannot be made"; exit 1; }
podman image inspect localhost/tgos-rpmostree-test:older localhost/tgos-rpmostree-test:failing \
  --format '--- {{ index .Labels "io.tgos.lab.rpmostree-test" }}: {{ index .Labels "org.opencontainers.image.version" }}, made {{ .Created }}'
DA=$(publish older) && [[ "$DA" == sha256:* ]] || { bad "the older version cannot be published at $ADDR"; exit 1; }
echo "--- $ADDR serves the older version: $DA"
A="$SA#${DA:7:12}"

step "tgos-dev from the snapshot $FROM, with the lab's rule for $REG/tgos and without its daily timer"
"$REPO/lab/vm-stop.sh" "$VM" >/dev/null 2>&1 || true
"$REPO/lab/vm-snapshot.sh" "$VM" revert "$FROM" 2>&1 | tail -1
"$REPO/lab/vm-start.sh" "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
vm_oom "$VM"
echo "--- system state: $(gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1)"
VM=$VM "$REPO/lab/image-update-test.sh" guest-trust
gssh 'sudo systemctl disable --now uupd.timer 2>&1 | tail -1; true'
echo "--- boot menu: $(state)"

step "1: the PC follows $ADDR (older), then $PKG is layered with rpm-ostree install; restarts"
gssh "sudo bootc switch --enforce-container-sigpolicy $ADDR 2>&1 | tail -3; echo rc=\${PIPESTATUS[0]}" 2>&1 || true
reboot_wait
expect_state "*$A" "the older version $SA runs and follows $ADDR"
gssh "rpm -q $PKG; sudo rpm-ostree install $PKG 2>&1 | tail -4" 2>&1 || true
reboot_wait
o=$(gssh "rpm-ostree status --booted 2>&1 | grep -E 'LayeredPackages'; rpm -q $PKG; sudo bootc upgrade --check 2>&1 | tail -1; rpm -q greenboot; true" 2>&1 || true); echo "$o"
has "$o" "LayeredPackages: .*$PKG" "$PKG is layered"
has "$o" "local rpm-ostree modifications|incompatible|cannot upgrade" "bootc refuses the system, so uupd takes rpm-ostree's path"
expect_state "*$A" "the older version still runs"

step "2: the failing version $SC is published; the daily update loads it; it fails its health check; greenboot goes back; TGOS notes it"
DC=$(publish failing) && [[ "$DC" == sha256:* && "$DC" != "$DA" ]] || { bad "the failing version cannot be published at $ADDR (digest '$DC')"; exit 1; }
echo "--- $ADDR serves the failing version: $DC"
C="$SC#${DC:7:12}"
gssh "sudo tee $CHK >/dev/null && sudo chmod 0755 $CHK && sudo rm -f $LOGF" <<EOF
#!/usr/bin/bash
# LAB ONLY (lab/rpmostree-shutdown-test.sh): the image $DC never passes its health check. rpm-ostree names the image under a layered package.
d=\$(rpm-ostree status --json --booted 2>/dev/null | python3 -I -c 'import json, sys; print(json.load(sys.stdin)["deployments"][0].get("container-image-reference-digest") or "")' 2>/dev/null)
if [[ "\$d" == "$DC" ]]; then r=fail; else r=pass; fi
echo "\$(date -u +%FT%TZ) \${d:-no-digest} \$r \$(cat /proc/sys/kernel/random/boot_id)" >>$LOGF
sync
[[ \$r == pass ]]
EOF
o=$(gssh "ls -l $CHK; grep -E '^GREENBOOT_MAX' /etc/greenboot/greenboot.conf" 2>&1 || true); echo "$o"
has "$o" "^-rwxr-xr-x.* $CHK" "the lab's health check is in place"
o=$(uupd_now); echo "$o"
o=$(gssh 'sudo journalctl -b -u uupd.service -o cat --no-pager | grep -E "rpm-ostree fallback|bootc|Updates (Completed|finished)" | cut -c1-200 | tail -4' 2>&1 || true); echo "$o"
says "$o" "Using rpm-ostree fallback as system driver" "uupd took rpm-ostree's path"
expect_state "+$C | *$A" "the daily update loaded the failing version $SC"
gssh 'sudo systemctl reboot' >/dev/null 2>&1 || true
healthy_again
o=$(checklog); echo "--- the lab's health check at each start (time, digest, result, boot id):"; echo "$o"
has "$o" " ${DC} fail " "the failing version started and failed its health check"
has "$(tail -1 <<<"$o")" " ${DA} pass " "the last start was the older version, healthy"
expect_state "*$A | $C" "greenboot went back to the older version by itself, and it starts next"
s=$(listed); echo "$s"; says "$s" "$C/greenboot" "the failing version is on the list, noted by greenboot's way back"

step "3 (control): the daily update loads the failing version again and TGOS removes it at once, without a shutdown"
o=$(uupd_now); echo "$o"
expect_state "*$A | $C" "nothing is loaded for the next start"
o=$(gssh 'sudo journalctl -b -u uupd.service -o cat --no-pager | grep -E "tgos-failed-updates|It was (removed again|not loaded)|failed on this PC" | cut -c1-400 | tail -4' 2>&1 || true); echo "$o"
has "$o" "It was (removed again|not loaded)" "TGOS removed it, or did not load it (D-305), as KI-55's fix does on this path"

step "4: the daily update loads it again, and the PC shuts down while the updater still runs (rpm-ostree's service still runs too)"
# The lab holds the updater after its own command (a drop-in in /run, gone at the restart), so that TGOS's "after" (ExecStopPost) runs
# only at the shutdown, as when a PC is switched off while uupd still works on its other modules. rpm-ostree's service is left running:
# on this path it is the one that loaded the update, and the updater's drop-in orders it to stop after "after" (D-061). With a layered
# package bootc names no image for the running deployment, so greenboot 0.16.6 works as on rpm-ostree and stores rpm-ostree's checksum
# of the loaded deployment as its trigger (handler.rs); the loop below therefore prints that checksum too.
# Which of the two reads rpm-ostree's deployments first at the shutdown, greenboot's unit or TGOS's cleanup, is a race (they are not
# ordered); the first run in the lab (dev, 2026-12-15) saw greenboot read 30 ms before the cleanup began. So the case is tried up to
# TRIES times, until greenboot's unit names the loaded version; each try that it does not is recorded, and the case answers nothing then.
# On 0.1.10's base the cleanup was first in four of four tries (E-505), so from the third try on the lab holds it back until greenboot has said which version it names, and no longer:
# when the update is still loaded as greenboot's unit ends, `arm` counts its starts, and the next start takes another way (D-112, E-224) than the one this test is about (D-089).
TRIES=4; RACE=0; LATE=/run/tgos-lab-after-greenboot.sh
for try in $(seq 1 $TRIES); do
  echo "--- try $try of $TRIES"
  late=""; (( try < 3 )) || { late=$LATE; note "in this try TGOS's cleanup waits until greenboot has named a version (lab only)"; }
  o=$(gssh 'sudo bash -s' <<EOF 2>&1 || true
mkdir -p ${HOLD%/*}
after=\$(systemctl cat uupd.service | grep '^ExecStopPost=')
printf '[Service]\nExecStart=\nExecStart=/bin/sh -c "/usr/bin/uupd --log-level=debug --json; exec /usr/bin/sleep 900"\nUnsetEnvironment=UUPD_BOOTC_BINARY UUPD_RPMOSTREE_BINARY\n' >$HOLD
if [ -n "$late" ]; then
  echo 'grep -qm1 "Setting rollback trigger" < <(exec timeout 60 journalctl -b -u greenboot-set-rollback-trigger.service -o cat -n all -f 2>/dev/null)' >$LATE
  printf 'ExecStopPost=\nExecStopPost=-/usr/bin/bash %s\n%s\n' "$late" "\$after" >>$HOLD
fi
systemctl daemon-reload; systemctl cat uupd.service | grep '^ExecStart=' | tail -1; systemctl start --no-block uupd.service
for i in \$(seq 1 360); do
  s=\$(rpm-ostree status --json 2>/dev/null | python3 -I -c 'import json, sys
d = json.load(sys.stdin); x = d["deployments"][0]
print("busy" if d.get("transaction") else (x.get("container-image-reference-digest") or "") if x.get("staged") else "")' 2>/dev/null)
  [ -n "\$s" ] && [ "\$s" != busy ] && break; sleep 5
done
echo "loaded for the next start (rpm-ostree): \${s:-nothing}"
echo "loaded checksum: \$(rpm-ostree status --json 2>/dev/null | python3 -I -c 'import json, sys; print(next((d.get("checksum") or "" for d in json.load(sys.stdin)["deployments"] if d.get("staged")), ""))')"
echo "uupd.service: \$(systemctl show -p ActiveState --value uupd.service)"
echo "rpm-ostreed.service: \$(systemctl is-active rpm-ostreed.service)"
echo "since: \$(date -u '+%Y-%m-%d %H:%M:%S')"
echo "boot: \$(cat /proc/sys/kernel/random/boot_id)"; systemctl reboot --no-block
EOF
  ); echo "$o"
  says "$o" "loaded for the next start (rpm-ostree): $DC" "the daily update loaded the failing version again"
  says "$o" "uupd.service: activating" "and the updater still runs"
  CK=$(sed -n 's/^loaded checksum: //p' <<<"$o"); SINCE=$(sed -n 's/^since: //p' <<<"$o"); echo "--- the loaded deployment's checksum: ${CK:-none}"
  reboot_wait "$(sed -n 's/^boot: //p' <<<"$o")"
  # Only what happened at the shutdown: the journal of the start before this one from the moment of the restart on. (A stop of the
  # updater while it is still activating logs no "Stopping uupd.service" line, so that cannot mark it.)
  o=$(gssh "sudo journalctl -b -1 -S '$SINCE UTC' -o short-iso-precise --no-pager 2>&1 | grep -iE 'tgos-failed-updates|greenboot|rollback trigger|next_deployment|fallback=|No staged deployment|System detected as|txn cleanup|Initiated txn|inaliz|uupd.service' | grep -v 'audit\[' | cut -c1-400; true" 2>&1 || true)
  echo "--- the shutdown (the journal of the start before this one, from $SINCE UTC on):"; echo "$o"
  says "$o" "It was removed again" "TGOS removed the loaded version at the shutdown"
  if grep -qF "greenboot counts its starts (boot_counter=" <<<"$o"; then
    note "try $try: the update was still loaded when greenboot's unit ended, so its starts were counted: another case than this test's (D-112)"
  elif [[ -n "$CK" ]] && grep -qE "Setting rollback trigger for deployment: ($DC|$CK)|greenboot_next_deployment_id=($DC|$CK)" <<<"$o"; then
    ok "greenboot's shutdown unit named the loaded version as the next start: the race this test is about happened (try $try)"
    RACE=1; break
  else
    note "try $try: greenboot's shutdown unit did not name the loaded version (it read the deployments after the cleanup, or not at all)"
  fi
  expect_state "*$A | $C" "the older version runs, the failing version is not loaded"
done
(( RACE )) || bad "the race was not reproduced in $TRIES tries: no answer for this image from this run"
o=$(gssh "sudo journalctl -b -u greenboot-healthcheck.service -o cat --no-pager 2>&1 | grep -E 'tgos-failed-updates|was not written into the boot menu|GRUB kernel fallback|FALLBACK|rollback|Rollback|System detected as' | cut -c1-400; sudo grub2-editenv - list | tr '\n' ' '; true" 2>&1 || true)
echo "--- greenboot at this start, and grubenv:"; echo "$o"
(( RACE )) && says "$o" "was not written into the boot menu at the last shutdown" "TGOS cleared greenboot's trigger before greenboot's check (D-089)"
lacks "$o" "GRUB kernel fallback detected" "greenboot did not take this start for GRUB's fallback"
o=$(checklog); echo "--- the lab's health check:"; echo "$o"
has "$(tail -1 <<<"$o")" " ${DA} pass " "this start runs the older version"
expect_state "*$A | $C" "the older version runs and starts next; the failing version is not the next start"
s=$(listed); echo "$s"; says "$s" "$C/greenboot" "the failing version is still on the list"
c0=$(gssh "wc -l <$LOGF" 2>/dev/null || echo 0)
reboot_wait
first=""
for _ in $(seq 1 120); do                     # each start adds one line to the check's log; that start's own line decides
  c=$(gssh "wc -l <$LOGF" 2>/dev/null || echo "")
  if [[ "$c" =~ ^[0-9]+$ ]] && (( c > c0 )); then first=$(gssh "sed -n $((c0 + 1))p $LOGF" 2>/dev/null || true); break; fi
  sleep 5
done
echo "--- the lab's health check, the start after one more restart: ${first:-no new line}"
if [[ "$first" == *" ${DA} pass "* ]]; then
  ok "the start after it ran the older version, not the failing one"
elif [[ "$first" == *" ${DC} fail "* ]]; then
  bad "the start after it ran the failing version $SC again: greenboot's forced way back at the start before swapped the boot menu (KI-116 on rpm-ostree's path)"
  # greenboot cleared its trigger after that way back, so it cannot go back from the failing version by itself: wait until it gives up
  t0=$SECONDS
  until gssh "systemctl is-failed -q greenboot-healthcheck.service && sudo grub2-editenv - list | grep -qE '^boot_counter=(0|-[0-9]+)$'" >/dev/null 2>&1; do
    (( SECONDS - t0 < 1500 )) || { echo "--- greenboot did not give up within 1500 s"; break; }
    sleep 10
  done
  o=$(gssh "sudo journalctl -b -u greenboot-healthcheck.service -o cat --no-pager | grep -E 'Boot counter|rollback trigger|Manual intervention|Rollback|FALLBACK|GRUB kernel fallback' | cut -c1-300; sudo grub2-editenv - list | tr '\n' ' '" 2>&1 || true)
  echo "--- greenboot in the failing version's starts, and grubenv:"; echo "$o"; echo "--- boot menu: $(state)"
  echo "--- the lab's health check at every start so far:"; checklog
  if grep -q "Manual intervention" <<<"$o"; then note "greenboot gave up (no trigger left): the failing version $SC runs and is the default"; STUCK=1; fi
  if (( GUIDE && STUCK )); then
    GUIDED=1
    step "5 (E-203): the guide's way out for 0.1.8 (docs/install-and-recovery.md section 6), from this stuck state"
    # The guide, word for word: "In 0.1.8 and older, which do not have `back`, do this instead, in this order: start the previous version
    # from the boot menu (the entries with `ostree:1`), run `ujust tgos-updates hold` in a terminal, and restart."
    # The choice in the boot menu is made as grub2-reboot makes it (GRUB's next_entry names the entry of ostree:1 for one start), because
    # nobody sits at the VM's screen; `hold` runs as root (sudo ujust) because pkexec has no agent over ssh, and its questions are answered
    # from a pipe, which the recipe echoes (HARN-11).
    o=$(gssh 'sudo grub2-editenv - list | tr "\n" " "; echo; ls /boot/loader/entries/; grep -h "^title" /boot/loader/entries/*.conf' 2>&1 || true)
    echo "--- grubenv, and the boot menu's entries (the BLS files; TGOS adds a General mode entry for each in custom.cfg):"; echo "$o"
    has "$o" "boot_counter=0" "greenboot's counter is used up (boot_counter=0)"
    expect_state "*$C | $A" "the stuck state: the failed version $SC runs and is the default; the older version is the boot menu's second entry"
    o=$(gssh 'sudo python3 -I -' <<'EOF' 2>&1 || true
import glob, os, sys
sys.path.insert(0, "/usr/lib/tgos/src")
from tgos import mode as m
ids = [os.path.basename(f)[:-5] for f in sorted(glob.glob("/boot/loader/entries/*.conf"))
       if any(ln.startswith("title ") and ln.rstrip().endswith("(ostree:1)") for ln in open(f))]
if len(ids) != 1:
    sys.exit(f"--- no single entry of ostree:1 in /boot/loader/entries: {ids}")
p = m.grubenv_path(); e = m.read_grubenv(p); e["next_entry"] = ids[0]
for note in m.write_grubenv(p, e):
    print("   ", note)
print(f"--- GRUB's next_entry={ids[0]}: the entry of ostree:1, chosen for the next start only")
EOF
)
    echo "$o"
    says "$o" "GRUB's next_entry=" "the previous version (ostree:1) is chosen in the boot menu for the next start"
    reboot_wait
    expect_state "$C | *$A" "the older version $SA runs, started from the boot menu; the failed version is still the default"
    o=$(gssh "sudo journalctl -b -u greenboot-healthcheck.service -o cat --no-pager | grep -E 'health-check passed|Boot counter|boot_success|boot_counter|FALLBACK|fallback|Rollback|rollback|required script /etc' | cut -c1-300; sudo grub2-editenv - list | tr '\n' ' '; echo; tail -1 $LOGF" 2>&1 || true)
    echo "--- greenboot in this start, grubenv, and the lab's check:"; echo "$o"
    has "$o" " ${DA} pass " "the lab's health check passes in it"
    o=$(gssh 'printf "y\ny\ny\n" | sudo timeout 900 ujust tgos-updates hold 2>&1; echo "rc=$?"' 2>&1 || true)
    echo "--- ujust tgos-updates hold (as root, the answers from a pipe):"; echo "$o"
    says "$o" "rc=0" "hold ended without an error"
    says "$o" "This PC stays on version $SA until you run: ujust tgos-updates" "hold says that the PC stays on $SA"
    if grep -q "local changes made with rpm-ostree" <<<"$o"; then note "hold names the layered package and does not take it along (bootc switch writes a new origin)"; fi
    echo "--- boot menu after hold, before the restart: $(state)"
    reboot_wait
    o=$(gssh "rpm-ostree status --booted 2>&1 | grep -E '●|Digest|Version|LayeredPackages'; rpm -q $PKG; grep -E '^IMAGE_VERSION=' /etc/os-release; true" 2>&1 || true); echo "$o"
    has "$o" "IMAGE_VERSION=\".*-tgos\.$SA\"" "after the restart $SA runs"
    has "$o" "ostree-image-signed:docker://.*:$SA" "and it follows the address of that version, as hold set it"
    s=$(state); H=${s%% | *}; echo "--- boot menu: $s"
    if [[ "$H" == "*$SA#"*"@"*":$SA" ]]; then ok "the held entry runs: $H"; else bad "the first entry is not the held version that runs ($H)"; fi
    o=$(gssh "systemctl is-active greenboot-success.target; sudo grub2-editenv - list | tr '\n' ' '" 2>&1 || true); echo "$o"
    has "$o" "^active$" "greenboot's check passed in it"
    has "$o" "boot_success=1|tgos_counted=running:" "and it ended the count (boot_success=1; since D-176 the next starts are counted at once)"
    for n in 1 2; do
      reboot_wait
      s=$(state); echo "--- boot menu: $s"
      if [[ "${s%% | *}" == "$H" ]]; then ok "restart $n after the hold: the held $SA runs"; else bad "restart $n after the hold: another entry runs or comes first (${s%% | *})"; fi
      o=$(gssh "grep -E '^IMAGE_VERSION=' /etc/os-release; systemctl is-active greenboot-success.target; sudo grub2-editenv - list | tr '\n' ' '" 2>&1 || true); echo "$o"
      has "$o" "^active$" "and greenboot's check passed"
      has "$o" "boot_success=1|tgos_counted=running:" "and it ended the count (boot_success=1; since D-176 the next starts are counted at once)"
    done
    o=$(uupd_now); echo "$o"
    o=$(gssh 'rpm-ostree status --json | python3 -I -c "import json, sys; d = json.load(sys.stdin)[\"deployments\"]; print(\"loaded for the next start:\", next((x.get(\"version\") for x in d if x.get(\"staged\")), \"nothing\"))"; sudo journalctl -b -u uupd.service -o cat --no-pager | grep -E "No updates|update_available|Updates (Completed|finished)|rpm-ostree fallback|bootc" | cut -c1-200 | tail -5' 2>&1 || true); echo "$o"
    says "$o" "loaded for the next start: nothing" "the daily update loads nothing: not the failed version"
    echo "--- boot menu: $(state)"
  fi
else
  bad "no line of the lab's health check for the start after one more restart"
fi
(( GUIDED )) || expect_state "*$A" "the older version runs"
o=$(gssh "sudo rm -f $CHK $LOGF; ls $CHK 2>&1" 2>&1 || true)
has "$o" "No such file" "the lab's health check is removed"
o=$(gssh 'set +e; tgos mode status 2>&1 | head -1; sudo tgos status >/dev/null 2>&1; echo "tgos status: exit $?"' 2>&1 || true); echo "$o"
"$REPO/lab/vm-stop.sh" "$VM" 2>&1 | tail -1
} 2>&1 | tee "$OUT" || echo "+++ FAILED: the test stopped early (see above)" | tee -a "$OUT"
if (( GUIDE )); then   # E-203 is judged by step 5 alone; steps 1 to 4 reproduce E-202 (on 0.1.8 its KI-116 checks fail by design)
  s5=$(sed -n '/^=================== .*5 (E-203)/,$p' "$OUT")
  if [[ -z "$s5" ]]; then echo "RESULT of step 5 (E-203): not reached (step 4 did not end in the stuck state)" | tee -a "$OUT"
  elif grep -q "^+++ FAILED" <<<"$s5"; then echo "RESULT of step 5 (E-203): FAIL" | tee -a "$OUT"
  else echo "RESULT of step 5 (E-203): PASS ($(grep -c '^+++ ok' <<<"$s5") checks)" | tee -a "$OUT"; fi
fi
if grep -q "^+++ FAILED" "$OUT"; then echo "RESULT: FAIL" | tee -a "$OUT"; exit 1; fi
echo "RESULT: PASS ($(grep -c '^+++ ok' "$OUT") checks)" | tee -a "$OUT"
