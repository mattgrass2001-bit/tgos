#!/usr/bin/env bash
# E-204 (KI-10, D-112, E-224) in a VM: greenboot's count of an update's first starts. `tgos-failed-updates arm`, a second ExecStop= of
# greenboot-set-rollback-trigger.service, sets boot_counter, boot_success=0 and tgos_counted at the shutdown that writes an update into the
# boot menu, so that GRUB counts a first start that never reaches greenboot's check. Ran in the lab on 2026-12-15 (E-204, VIRTUAL: PASS,
# 31 checks; evidence/fixes/count-starts/vm-e204/README.md).
#
#   lab/count-starts-test.sh --from SNAPSHOT [IMAGE]
#
# IMAGE (default localhost/tgos:dev, which lab/image-build.sh builds from this checkout) must have `arm` (dev since 9054bc3, PR 113). Three
# images are made from it, each with one label more and served signed one after the other at registry.tgos.lab:5000/tgos:count-test (the
# PC follows that address): "older" keeps IMAGE's version and time; "hang" has the next TGOS number, a time one day later and, LAB ONLY,
# `systemd.unit=emergency.target` in /usr/lib/bootc/kargs.d, so that bootc puts it into that deployment's boot entry only and its every
# start stops in the emergency shell before multi-user.target and before greenboot's check; "failing" has the number after that, a time
# two days later and no such argument; a lab-only health check in /etc/greenboot/check/required.d fails in it (known by the digest bootc
# names) and passes otherwise, as in case 8 of lab/updates-back-test.sh. The VM tgos-dev is reverted to SNAPSHOT (for example
# m6-protected-0.1.8), with its daily timer off: the updater runs only when this test starts it. No package is layered (bootc's path).
#   1  the hang version: the daily update loads it, an ordinary restart writes it into the boot menu (arm counts), and every start that
#      stops in the emergency shell is reset from outside (QMP system_reset), as a person would press the reset button. Expected: four
#      starts of it, the previous version at the fifth, a list entry with "why": "count", and the note of kind count_ended for the login.
#   2  the failing version: four starts, greenboot's own way back, as before E-224.
#   3  the order at the shutdowns of 1 and 2: `arm` runs after greenboot's own ExecStop=, within the unit's stop timeout.
# Also recorded: greenboot's version, Fedora's grub-boot-success.timer (whether shipped and enabled for user logins), and whether
# /boot/grub2/grub.cfg holds the lines of greenboot's 08_greenboot fragment.
# Evidence: evidence/fixes/count-starts/lab-TAG/vm.txt (TAG: of IMAGE; E-204's output is in vm-e204/), which always ends in RESULT: PASS or FAIL.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need podman skopeo python3 curl
FROM=""; IMAGE=localhost/tgos:dev
while [[ $# -gt 0 ]]; do
  case "$1" in
    --from) FROM="${2:?--from SNAPSHOT}"; shift 2 ;;
    -h|--help) sed -n '2,/^# Evidence:/p' "$0"; exit 0 ;;
    -*) die "unknown option $1" ;;
    *) IMAGE="$1"; shift ;;
  esac
done
[[ -n "$FROM" ]] || die "usage: count-starts-test.sh --from SNAPSHOT [IMAGE]"
VM=tgos-dev
[[ -d "$LAB_VMS/$VM/snapshots/$FROM" ]] || die "no snapshot $FROM of $VM (lab/vm-snapshot.sh $VM list)"
REG=registry.tgos.lab:5000
ADDR="$REG/tgos:count-test"
KEYS="$LAB_KEYS/image-signing"
EV="$REPO/evidence/fixes/count-starts/lab-${IMAGE##*:}"
OUT="$EV/vm.txt"
P=/usr/libexec/tgos/tgos-failed-updates
DROPIN=/usr/lib/systemd/system/greenboot-set-rollback-trigger.service.d/20-tgos-count-starts.conf
SERIAL="$LAB_VMS/$VM/logs/serial.log"; QMP="$LAB_VMS/$VM/run/qmp.sock"
podman image exists "$IMAGE" || die "no image $IMAGE (lab/image-build.sh builds localhost/tgos:dev from this checkout)"
podman run --rm --network=none --entrypoint /usr/bin/sh "$IMAGE" -c "grep -q 'def arm' $P && grep -q 'tgos-failed-updates arm' $DROPIN" \
  || die "$IMAGE has no \`tgos-failed-updates arm\` or its drop-in (dev since 9054bc3): build this checkout with lab/image-build.sh"
T=$(podman image inspect "$IMAGE" --format '{{ .Created.Unix }}')
VA=$(podman image inspect "$IMAGE" --format '{{ index .Labels "org.opencontainers.image.version" }}')
[[ "$VA" =~ ^(.+-tgos\.[0-9]+\.[0-9]+\.)([0-9]+)$ ]] || die "the version of $IMAGE, '$VA', is not BASE-tgos.X.Y.Z"
VB="${BASH_REMATCH[1]}$(( BASH_REMATCH[2] + 1 ))"; VC="${BASH_REMATCH[1]}$(( BASH_REMATCH[2] + 2 ))"
SA=${VA##*-tgos.}; SB=${VB##*-tgos.}; SC=${VC##*-tgos.}
CHK=/etc/greenboot/check/required.d/50-tgos-lab-count-test.sh; LOGF=/var/lib/tgos-lab-count-test.log
gssh() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
ok() { echo "+++ ok: $*"; }
bad() { echo "+++ FAILED: $*"; }
note() { echo "+++ seen: $*"; }
says() { if grep -qF -- "$2" <<<"$1"; then ok "$3"; else bad "$3 (no '$2' above)"; fi; }
has() { if grep -qE -- "$2" <<<"$1"; then ok "$3"; else bad "$3 (no match for '$2' above)"; fi; }
lacks() { if grep -qF -- "$2" <<<"$1"; then bad "$3 ('$2' above)"; else ok "$3"; fi; }
variant() {  # NAME TIME VERSION [KARG]: IMAGE with one label more, the creation time TIME, another version and, LAB ONLY, a kernel argument
             # in /usr/lib/bootc/kargs.d, as localhost/tgos-count-test:NAME
  local ctx rc=0; ctx=$(mktemp -d)
  { printf 'FROM %s\nLABEL io.tgos.lab.count-test=%s org.opencontainers.image.version=%s\n' "$IMAGE" "$1" "$3"
    [[ -z "${4:-}" ]] || printf 'RUN printf %s > /usr/lib/bootc/kargs.d/99-tgos-lab-count-test.toml\n' "'kargs = [\"$4\"]\\n'"
  } >"$ctx/Containerfile"
  podman build -q --network=none --pull=never --timestamp "$2" -t "localhost/tgos-count-test:$1" "$ctx" >/dev/null || rc=$?
  rm -f "$ctx/Containerfile"; rmdir "$ctx"
  return "$rc"
}
publish() {  # NAME: serve localhost/tgos-count-test:NAME at ADDR, signed with the lab update key; prints the digest
  skopeo copy --quiet --dest-tls-verify=false --dest-compress-format zstd --dest-compress-level 3 \
    --sign-by-sigstore-private-key "$KEYS/tgos-lab-updates.private" --sign-passphrase-file "$KEYS/tgos-lab-updates.pass" \
    "containers-storage:localhost/tgos-count-test:$1" "docker://$ADDR" >&2 || return 1
  skopeo inspect --tls-verify=false "docker://$ADDR" | python3 -I -c 'import json, sys; print(json.load(sys.stdin)["Digest"])' || return 1
}
state() {  # the entries in boot order (first = next start): VERSION#DIGEST, "*" = running, "+" = loaded for the next start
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
listed() {  # the list of versions that updates skip: VERSION#DIGEST/BY[/WHY]
  gssh 'sudo python3 -I -' <<'EOF' 2>&1 || true
import json
try:
    e = json.load(open("/var/lib/tgos/failed-updates.json"))["entries"]
except FileNotFoundError:
    e = []
print("--- skipped:", " ".join(x["version"].split("-tgos.")[-1] + "#" + x["digest"][7:19] + "/" + x.get("by", "greenboot")
                           + ("/" + x["why"] if x.get("why") else "") for x in e) or "none")
EOF
}
boot_id() { gssh 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null || true; }
wait_ssh() {  # until the VM answers over ssh again and its start has ended (a start that never comes: give up after 600 s)
  local t0=$SECONDS
  until gssh true >/dev/null 2>&1; do (( SECONDS - t0 < 600 )) || { echo "--- no ssh within 600 s"; return 1; }; sleep 5; done
  echo "--- the start has ended: $(gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1)"
}
uupd_now() { gssh 'sudo timeout 1800 systemctl start uupd.service; echo "uupd.service: exit $?"' 2>&1 || true; }
# The VM's console. A start that stops in the emergency shell writes "You are in emergency mode"; an ordinary start writes the login
# prompt ("login: "). The reader starts at the end of the log when it is opened, and again after each reset (what the start before
# wrote later would match again; provoke_restarts.py's Serial.skip, E-175).
console() {  # MAX-STARTS: from now on, reset every start that stops in the emergency shell; stop at the first ordinary start.
             # Prints one line for each start, "hang N" or "login", and nothing else on stdout.
  python3 -I - "$SERIAL" "$QMP" "$1" <<'EOF'
import json, re, socket, sys, time
serial, qmp, most = sys.argv[1], sys.argv[2], int(sys.argv[3])
f = open(serial, errors="replace"); f.seek(0, 2); buf = ""
def reset():
    s = socket.socket(socket.AF_UNIX); s.connect(qmp); g = s.makefile("rw"); g.readline()
    for c in ("qmp_capabilities", "system_reset"):
        g.write(json.dumps({"execute": c}) + "\n"); g.flush(); g.readline()
    s.close()
hangs = 0
while hangs <= most:
    end = time.time() + 600; m = None
    while time.time() < end and m is None:
        buf += f.read(); m = re.search(r"You are in emergency mode|login: ", buf)
        if m is None:
            time.sleep(0.5)
    if m is None:
        print("timeout"); sys.exit(1)
    if m.group(0).startswith("login"):
        print("login"); sys.exit(0)
    hangs += 1; print(f"hang {hangs}", flush=True)
    time.sleep(3); reset(); time.sleep(0.5); buf = ""; f.seek(0, 2)
print("too many"); sys.exit(1)
EOF
}
shutdown_journal() {  # BOOT: what greenboot's trigger unit (greenboot's ExecStop= and arm's, both in that unit) and ostree did at the end of that start
  gssh "sudo journalctl -b $1 -u greenboot-set-rollback-trigger.service -u ostree-finalize-staged.service -o short-iso-precise --no-pager 2>&1 | cut -c1-400; true" 2>&1 || true
}
order() {  # BOOT DIGEST WHAT: at that shutdown greenboot set its trigger for DIGEST, then arm started the count, with no stop timeout
  local o gt at
  o=$(shutdown_journal "$1"); echo "--- the shutdown that wrote $3 into the boot menu (start $1):"; echo "$o"
  has "$o" "Setting rollback trigger for deployment: $2" "greenboot's unit set its trigger for $3"
  has "$o" "greenboot counts its starts \\(boot_counter=4\\)" "arm started the count for $3: boot_counter=4"
  gt=$(grep -m1 -E "Rollback trigger set successfully" <<<"$o" | cut -c1-32); at=$(grep -m1 -E "greenboot counts its starts" <<<"$o" | cut -c1-32)
  if [[ -n "$gt" && -n "$at" && "$at" > "$gt" ]]; then ok "arm ran after greenboot's own ExecStop= ($gt, then $at)"; else bad "arm did not run after greenboot's own ExecStop= ('$gt', '$at')"; fi
  lacks "$o" "timed out" "within the unit's stop timeout"
}

mkdir -p "$EV"
{
step "three versions from $IMAGE: older $VA, hang $VB (LAB ONLY: systemd.unit=emergency.target in kargs.d), failing $VC; lab labels"
echo "--- this checkout: $(git -C "$REPO" rev-parse HEAD 2>/dev/null || echo unknown); $IMAGE: $(podman image inspect "$IMAGE" --format '{{ .Id }} {{ index .Labels "org.opencontainers.image.revision" }} {{ .Created }}')"
echo "--- the program and the drop-in in $IMAGE: $(podman run --rm --network=none --entrypoint /usr/bin/sh "$IMAGE" -c "sha256sum $P | cut -c1-16; cat $DROPIN | grep -v '^#'; rpm -q greenboot" 2>&1 | tr '\n' ' ')"
"$REPO/lab/image-update-test.sh" registry >/dev/null
variant older "$T" "$VA" || { bad "the older image cannot be made"; exit 1; }
variant hang "$(( T + 86400 ))" "$VB" "systemd.unit=emergency.target" || { bad "the hang image cannot be made"; exit 1; }
variant failing "$(( T + 2 * 86400 ))" "$VC" || { bad "the failing image cannot be made"; exit 1; }
podman image inspect localhost/tgos-count-test:older localhost/tgos-count-test:hang localhost/tgos-count-test:failing \
  --format '--- {{ index .Labels "io.tgos.lab.count-test" }}: {{ index .Labels "org.opencontainers.image.version" }}, made {{ .Created }}'
echo "--- kargs.d of the hang image: $(podman run --rm --network=none --entrypoint /usr/bin/sh localhost/tgos-count-test:hang -c 'ls /usr/lib/bootc/kargs.d/; cat /usr/lib/bootc/kargs.d/99-tgos-lab-count-test.toml' 2>&1 | tr '\n' ' ')"
DA=$(publish older) && [[ "$DA" == sha256:* ]] || { bad "the older version cannot be published at $ADDR"; exit 1; }
echo "--- $ADDR serves the older version: $DA"
A="$SA#${DA:7:12}"

step "tgos-dev from the snapshot $FROM, with the lab's rule for $REG/tgos and without its daily timer; then following $ADDR"
"$REPO/lab/vm-stop.sh" "$VM" >/dev/null 2>&1 || true
"$REPO/lab/vm-snapshot.sh" "$VM" revert "$FROM" 2>&1 | tail -1
"$REPO/lab/vm-start.sh" "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
for p in $(pgrep -f "process=tgos-$VM"); do echo -900 >"/proc/$p/oom_score_adj"; done
echo "--- system state: $(gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1)"
VM=$VM "$REPO/lab/image-update-test.sh" guest-trust
gssh 'sudo systemctl disable --now uupd.timer 2>&1 | tail -1; true'
gssh "sudo bootc switch --enforce-container-sigpolicy $ADDR 2>&1 | tail -3" 2>&1 || true
gssh 'sudo systemctl reboot' >/dev/null 2>&1 || true; sleep 20; wait_ssh || true
expect_state "*$A" "the older version $SA runs and follows $ADDR"
o=$(gssh "grep -c 'def arm' $P; cat $DROPIN | grep '^ExecStop'; rpm -q greenboot; systemctl show -p TimeoutStopUSec -p ExecStop greenboot-set-rollback-trigger.service | cut -c1-300" 2>&1 || true); echo "$o"
has "$o" "^ExecStop=-/usr/libexec/tgos/tgos-failed-updates arm" "the running version has arm's drop-in"
echo "--- Fedora's grub-boot-success timer (two minutes into a user's login it writes boot_success=1, which ends a count):"
gssh 'systemctl list-unit-files "grub-boot-success*" --no-legend 2>&1; systemctl --global is-enabled grub-boot-success.timer 2>&1; ls -l /usr/lib/systemd/user/grub-boot-success* /usr/lib/systemd/user/timers.target.wants/ 2>&1 | head -8' 2>&1 || true
echo "--- greenboot's fragment in /boot/grub2/grub.cfg:"
gssh "sudo grep -nE 'boot_counter|boot_success|greenboot' /boot/grub2/grub.cfg | head -20; sudo grep -c 'decrement boot_counter' /boot/grub2/grub.cfg" 2>&1 || true

step "1: the hang version $SB: the daily update loads it; an ordinary restart writes it into the boot menu (arm counts its starts)"
DB=$(publish hang) && [[ "$DB" == sha256:* && "$DB" != "$DA" ]] || { bad "the hang version cannot be published at $ADDR (digest '$DB')"; exit 1; }
echo "--- $ADDR serves the hang version: $DB"
B="$SB#${DB:7:12}"
o=$(uupd_now); echo "$o"
expect_state "+$B | *$A" "the daily update loaded the hang version $SB"
o=$(gssh 'sudo journalctl -b -u uupd.service -o cat --no-pager | grep -E "kernel parameters of its kargs.d|as bootc would have done" | cut -c1-300; sudo bootc status --format=json | python3 -I -c "import json, sys; s = json.load(sys.stdin)[\"status\"][\"staged\"] or {}; print(\"bootc names the loaded one:\", (s.get(\"image\") or {}).get(\"imageDigest\"))"' 2>&1 || true); echo "$o"
BOOT1=$(boot_id | tr -d -); echo "--- this start: $BOOT1"
gssh 'sudo systemctl reboot' >/dev/null 2>&1 || true
starts=$(console 6 || true); echo "$starts" | sed 's/^/--- the console: /'
n=$(grep -c '^hang' <<<"$starts" || true)
if [[ "$n" == 4 ]]; then ok "four starts of the hang version stopped in the emergency shell, each was reset"; else bad "four starts of the hang version were expected to stop in the emergency shell, not $n"; fi
says "$starts" "login" "the start after them reached the login prompt"
if [[ "$(tail -1 <<<"$starts")" != login ]] || ! wait_ssh; then
  bad "the VM did not come back to an ordinary start after case 1 (console: $(tail -1 <<<"$starts")); case 2 not run"
  "$REPO/lab/vm-stop.sh" "$VM" 2>&1 | tail -1; exit 1
fi
expect_state "*$A | $B" "the older version $SA runs and starts next; the hang version is the second entry"
o=$(gssh 'for f in $(sudo grep -l systemd.unit=emergency.target /boot/loader/entries/ostree-*.conf); do sudo grep -h "^title" "$f"; done; echo "entries: $(sudo grep -l systemd.unit=emergency.target /boot/loader/entries/ostree-*.conf | wc -l)"; echo "cmdline: $(grep -c systemd.unit=emergency.target /proc/cmdline)"' 2>&1 || true); echo "$o"
says "$o" "entries: 1" "one boot entry has systemd.unit=emergency.target"
says "$o" "(ostree:1)" "and it is the second entry, the hang version's"
says "$o" "cmdline: 0" "the running older version started without it"
o=$(gssh 'sudo journalctl -b -u greenboot-healthcheck.service -o cat --no-pager | grep -E "tgos-failed-updates|GRUB kernel fallback|FALLBACK|rollback|Rollback|did not finish" | cut -c1-400; sudo grub2-editenv - list | tr "\n" " "' 2>&1 || true)
echo "--- greenboot at this start, and grubenv:"; echo "$o"
has "$o" "GRUB kernel fallback detected" "greenboot saw that GRUB started another version than the loaded one"
says "$o" "did not finish starting on this PC" "TGOS noted that the hang version did not finish starting"
s=$(listed); echo "$s"; says "$s" "$B/greenboot/count" "the hang version is on the list, with \"why\": \"count\""
o=$(gssh 'sudo cat /run/tgos/update-notice.json' 2>&1 || true); echo "--- the note for the login: $o"
has "$o" '"kind": *"count_ended"' "the note for the login is of kind count_ended"
echo "--- the starts the journal kept:"; gssh 'sudo journalctl --list-boots --no-pager | tail -8' 2>&1 || true
order "$BOOT1" "$DB" "the hang version"

step "2: the failing version $SC: its health check fails; four starts, then greenboot's own way back, as before E-224"
DC=$(publish failing) && [[ "$DC" == sha256:* && "$DC" != "$DA" && "$DC" != "$DB" ]] || { bad "the failing version cannot be published at $ADDR (digest '$DC')"; exit 1; }
echo "--- $ADDR serves the failing version: $DC"
C="$SC#${DC:7:12}"
gssh "sudo tee $CHK >/dev/null && sudo chmod 0755 $CHK && sudo rm -f $LOGF" <<EOF
#!/usr/bin/bash
# LAB ONLY (lab/count-starts-test.sh, case 2): the image $DC never passes its health check.
d=\$(bootc status --format=json 2>/dev/null | python3 -I -c 'import json, sys; b = json.load(sys.stdin)["status"]["booted"] or {}; print((b.get("image") or {}).get("imageDigest", ""))' 2>/dev/null)
if [[ "\$d" == "$DC" ]]; then r=fail; else r=pass; fi
echo "\$(date -u +%FT%TZ) \${d:-no-digest} \$r \$(cat /proc/sys/kernel/random/boot_id)" >>$LOGF
sync
[[ \$r == pass ]]
EOF
o=$(uupd_now); echo "$o"
expect_state "+$C | *$A" "the daily update loaded the failing version $SC"
BOOT2=$(boot_id | tr -d -); echo "--- this start: $BOOT2"
gssh 'sudo systemctl reboot' >/dev/null 2>&1 || true
t0=$SECONDS
until gssh "grep -q ' fail ' $LOGF && tail -1 $LOGF | grep -q ' pass '" >/dev/null 2>&1; do
  (( SECONDS - t0 < 1500 )) || { echo "--- no healthy start within 1500 s"; break; }
  sleep 5
done
wait_ssh || true
echo "--- greenboot-healthcheck.service: $(gssh 'for _ in $(seq 1 150); do s=$(systemctl show -p ActiveState --value greenboot-healthcheck.service); [ "$s" = activating ] || break; sleep 2; done; echo "$s"' 2>&1 || true)"
o=$(gssh "cat $LOGF" 2>&1 || true); echo "--- the lab's health check at each start:"; echo "$o"
n=$(grep -c " ${DC} fail " <<<"$o" || true)
if [[ "$n" == 4 ]]; then ok "four starts of the failing version, each failed its check"; else bad "four starts of the failing version were expected, not $n"; fi
has "$(tail -1 <<<"$o")" " ${DA} pass " "the last start was the older version, healthy"
expect_state "*$A | $C" "greenboot went back to the older version by itself, and it starts next"
s=$(listed); echo "$s"; says "$s" "$C/greenboot" "the failing version is on the list, noted by greenboot's way back"
lacks "$s" "$C/greenboot/count" "and not as a count"
o=$(gssh 'sudo cat /run/tgos/update-notice.json' 2>&1 || true); echo "--- the note for the login: $o"
has "$o" '"kind": *"went_back"' "the note for the login is of kind went_back"
order "$BOOT2" "$DC" "the failing version"
o=$(gssh "sudo rm -f $CHK $LOGF; ls $CHK 2>&1" 2>&1 || true)
has "$o" "No such file" "the lab's health check is removed"
o=$(gssh 'set +e; tgos mode status 2>&1 | head -1; sudo tgos status >/dev/null 2>&1; echo "tgos status: exit $?"' 2>&1 || true); echo "$o"
has "$o" "^Current boot: protected" "the start is Protected Gaming Mode"
says "$o" "tgos status: exit 3" "the verdict: met on a virtual TPM"
"$REPO/lab/vm-stop.sh" "$VM" 2>&1 | tail -1
} 2>&1 | tee "$OUT" || echo "+++ FAILED: the test stopped early (see above)" | tee -a "$OUT"
if grep -q "^+++ FAILED" "$OUT"; then echo "RESULT: FAIL" | tee -a "$OUT"; exit 1; fi
echo "RESULT: PASS ($(grep -c '^+++ ok' "$OUT") checks)" | tee -a "$OUT"
