#!/usr/bin/env bash
# `ujust tgos-updates back` (E-170, D-085; guide §6) in a VM: two TGOS versions at one address, the real rpm-ostree, ostree, GRUB, greenboot
# and daily updater (uupd with TGOS's drop-ins). Written in a cloud container without KVM; ran twice in the lab on 2026-12-15, VIRTUAL:
# E-170 (81 checks ok, 3 failed: case 1's line order, and KI-116 in cases 7 and 8; evidence/fixes/updates-back/README.md), then E-201 on
# dev ca69862 with both fixed (E-178): 88 checks, all ok (evidence/fixes/updates-back/e201/README.md).
#
#   lab/updates-back-test.sh --from SNAPSHOT [IMAGE]
#
# IMAGE (default localhost/tgos:dev, which lab/image-build.sh builds from this checkout) must have `back`, which came to dev in 26f2253:
# 0.1.8's candidate 4 (ec446e5) and every version before it have none. Another source of such an image is GitHub's developer build
# (podman pull ghcr.io/mattgrass2001-bit/tgos-dev:latest). Two images are made from it, each with one label more, so that each has a digest of
# its own: "older" keeps IMAGE's version and time, "newer" has the same files, the next TGOS number (a lab label: no version of that number is
# meant) and a time one day EARLIER, as a later TGOS version on an older Bazzite base has: back must go by the number (D-085, review R-2),
# and a back that went by the time would fail here. Both are signed with the lab update key and
# served one after the other at one address, registry.tgos.lab:5000/tgos:back-test, as a published version replaces the one before it at
# :stable (lab/image-update-test.sh registry and guest-trust set up the registry and the VM's rule for it).
#
# Uses the VM tgos-dev, reverted to SNAPSHOT first (for example m6-protected-0.1.8, which the release run takes; the snapshot is kept), with
# its daily timer off so that the updater runs only when this test starts it. Over ssh pkexec has no agent and no terminal to ask in, so
# `back` runs as root (sudo ujust), as in lab/github-update-test.sh, after one run as the person that shows the refusal. The cases:
#   1  the newer version runs: back, the answer no, the refusal of pkexec, yes, again (already done), restart
#   2  the daily update after back loads the newer version again and removes it; while it runs, back refuses
#   3  the older version runs and starts next: back says it is done
#   4  the newer version started once from the boot menu while it is skipped: still skipped; back says restart
#   5  "to try it once more" as back's last line says (sudo bootc upgrade, restart): the newer version runs and comes off the list
#   6  the older version started from the boot menu: back makes it the next start, without a restart
#   7  a shutdown while the daily update still runs, after bootc has loaded the skipped newer version and rpm-ostree's service has
#      ended: TGOS asks bootc and has ostree keep the version out of the boot menu (E-173, D-086); at the next start TGOS clears
#      greenboot's trigger for it, so that greenboot does not start the skipped version again (KI-116, D-089, E-178)
#   8  a third version, which fails a lab-only health check: greenboot goes back to the older version by itself, TGOS notes it, and
#      the next daily update loads it again and removes it (E-087, D-036; KI-55's way back in a VM)
# A choice in the boot menu is made as grub2-reboot makes it: GRUB's next_entry names the entry for one start (TGOS's block in custom.cfg
# reads it; `tgos mode general` uses the same), the entry of ostree:1 by its id, the name of its file in /boot/loader/entries.
# Evidence: evidence/fixes/updates-back/lab-TAG/vm.txt (TAG: of IMAGE; E-170's output is beside the README, E-201's in e201/), which always ends in RESULT: PASS or FAIL.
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
[[ -n "$FROM" ]] || die "usage: updates-back-test.sh --from SNAPSHOT [IMAGE] (a snapshot of tgos-dev, e.g. m6-protected-0.1.8)"
VM=tgos-dev
[[ -d "$LAB_VMS/$VM/snapshots/$FROM" ]] || die "no snapshot $FROM of $VM (lab/vm-snapshot.sh $VM list)"
REG=registry.tgos.lab:5000
ADDR="$REG/tgos:back-test"
KEYS="$LAB_KEYS/image-signing"
EV="$REPO/evidence/fixes/updates-back/lab-${IMAGE##*:}"
OUT="$EV/vm.txt"
P=/usr/libexec/tgos/tgos-failed-updates
podman image exists "$IMAGE" || die "no image $IMAGE (lab/image-build.sh builds localhost/tgos:dev from this checkout)"
podman run --rm --network=none --entrypoint /usr/bin/grep "$IMAGE" -q back-now "$P" \
  || die "$IMAGE has no \`ujust tgos-updates back\` (it came to dev after 0.1.8's candidate 4): build this checkout with lab/image-build.sh"
T=$(podman image inspect "$IMAGE" --format '{{ .Created.Unix }}')
VA=$(podman image inspect "$IMAGE" --format '{{ index .Labels "org.opencontainers.image.version" }}')
[[ "$VA" =~ ^(.+-tgos\.[0-9]+\.[0-9]+\.)([0-9]+)$ ]] || die "the version of $IMAGE, '$VA', is not BASE-tgos.X.Y.Z"
VB="${BASH_REMATCH[1]}$(( BASH_REMATCH[2] + 1 ))"
SA=${VA##*-tgos.}; SB=${VB##*-tgos.}
gssh() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
ok() { echo "+++ ok: $*"; }
bad() { echo "+++ FAILED: $*"; }
says() {  # TEXT FIXED WHAT: FIXED (no pattern) is in TEXT
  if grep -qF -- "$2" <<<"$1"; then ok "$3"; else bad "$3 (no '$2' above)"; fi
}
prog() {  # TEXT FIXED WHAT: the same, for words of tgos-failed-updates. tests/test_failed_updates.py runs each case of this file with its
          # stand-in for rpm-ostree and checks that the program prints them there (its section "lab/updates-back-test.sh").
  says "$@"
}
has() {  # TEXT PATTERN WHAT
  if grep -qE -- "$2" <<<"$1"; then ok "$3"; else bad "$3 (no match for '$2' above)"; fi
}
lacks() {  # TEXT FIXED WHAT
  if grep -qF -- "$2" <<<"$1"; then bad "$3 ('$2' above)"; else ok "$3"; fi
}
variant() {  # NAME TIME [VERSION]: IMAGE with one label more, the creation time TIME (which ostree takes as the commit's time) and another
             # version, as localhost/tgos-back-test:NAME
  local ctx rc=0; ctx=$(mktemp -d)
  printf 'FROM %s\nLABEL io.tgos.lab.back-test=%s%s\n' "$IMAGE" "$1" "${3:+ org.opencontainers.image.version=$3}" >"$ctx/Containerfile"
  podman build -q --network=none --pull=never --timestamp "$2" -t "localhost/tgos-back-test:$1" "$ctx" >/dev/null || rc=$?
  rm -f "$ctx/Containerfile"; rmdir "$ctx"
  return "$rc"
}
publish() {  # NAME: serve localhost/tgos-back-test:NAME at ADDR, signed with the lab update key; prints the digest. In $(...) bash does not
             # stop at a failed command, so each one returns by hand: a failed push must not print the digest of what ADDR served before.
  skopeo copy --quiet --dest-tls-verify=false --dest-compress-format zstd --dest-compress-level 3 \
    --sign-by-sigstore-private-key "$KEYS/tgos-lab-updates.private" --sign-passphrase-file "$KEYS/tgos-lab-updates.pass" \
    "containers-storage:localhost/tgos-back-test:$1" "docker://$ADDR" >&2 || return 1
  skopeo inspect --tls-verify=false "docker://$ADDR" | python3 -I -c 'import json, sys; print(json.load(sys.stdin)["Digest"])' || return 1
}
# The entries in boot order (first = next start), from rpm-ostree as `back` reads it: VERSION#DIGEST, "*" = running, "+" = loaded for the
# next start, "@ADDRESS" only when the entry follows another address than ADDR.
state() {
  gssh 'rpm-ostree status --json' 2>&1 | python3 -I -c 'import json, re, sys
try:
    deps = json.load(sys.stdin)["deployments"]
except Exception as exc:
    print("rpm-ostree status cannot be read:", exc); sys.exit(0)
out = []
for d in deps:
    ref = re.sub(r"^ostree-[a-z-]+:(docker://)?", "", str(d.get("container-image-reference") or "none"))   # as `back` reads it
    out.append(("*" if d.get("booted") else "") + ("+" if d.get("staged") else "") + str(d.get("version") or "?").split("-tgos.")[-1]
               + "#" + str(d.get("container-image-reference-digest") or "sha256:?")[7:19] + ("" if ref == sys.argv[1] else "@" + ref))
print(" | ".join(out))' "$ADDR" || echo "rpm-ostree status cannot be read"
}
expect_state() {  # FIRST-ENTRIES WHAT: the boot menu begins with FIRST-ENTRIES (an entry after them, if any, is not judged)
  local s; s=$(state); echo "--- boot menu: $s"
  if [[ "$s" == "$1" || "$s" == "$1 | "* ]]; then ok "$2"; else bad "$2 (expected it to begin with '$1')"; fi
}
listed() {  # the list of versions that updates skip, as root reads it
  gssh 'sudo python3 -I -' <<'EOF' 2>&1 || true
import json
try:
    e = json.load(open("/var/lib/tgos/failed-updates.json"))["entries"]
except FileNotFoundError:
    e = []
print("--- skipped:", " ".join(x["version"].split("-tgos.")[-1] + "#" + x["digest"][7:19] + "/" + x.get("by", "greenboot") for x in e) or "none")
EOF
}
back() {  # ANSWER [sudo]: ujust tgos-updates back, answered with ANSWER, as the lab user or as root. A time limit in case pkexec ever finds a
          # way to ask for the password over ssh, which nobody would answer (timeout ends with 124 then).
  gssh "printf '%s\n' '$1' | ${2:-} timeout 300 ujust tgos-updates back 2>&1; echo rc=\$?" 2>&1 || true
}
reboot_wait() {  # [BOOT_ID]: restart the VM and wait for its next start; with the boot id of a start that was told to restart already
                  # (case 7, in the same ssh command as its last step), only wait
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
menu_once() {  # choose the entry of ostree:1 for the next start only, as grub2-reboot does
  gssh 'sudo python3 -I -' <<'EOF' 2>&1 || true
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
print(f"--- GRUB's next_entry={ids[0]}: the entry of ostree:1, for the next start only")
EOF
}
menu_done() {  # after that start: GRUB clears next_entry itself; if it could not, clear it here, so that it does not choose the next starts too
  gssh 'sudo python3 -I -' <<'EOF' 2>&1 || true
import sys
sys.path.insert(0, "/usr/lib/tgos/src")
from tgos import mode as m
p = m.grubenv_path(); e = m.read_grubenv(p)
if "next_entry" in e:
    print(f"--- GRUB left next_entry={e.pop('next_entry')}; cleared here (not judged: not what back does)"); m.write_grubenv(p, e)
else:
    print("--- GRUB cleared next_entry after the start")
EOF
}
journal_before() {  # the journal of the start before this one: TGOS's program and ostree's finalization at its shutdown (case 7)
  gssh "sudo journalctl -b -1 -n 1 -q --no-pager >/dev/null 2>&1 || echo '--- no journal of the start before this one: nothing below is about the program'
    sudo journalctl -b -1 -o cat --no-pager 2>&1 | grep -E 'tgos-failed-updates|the update loaded|could not be kept out|cannot tell either|inaliz' | cut -c1-600; true" 2>&1 || true
}
journal() {  # [UNIT]: this start's journal, as text
  gssh "sudo journalctl -b ${1:+-u $1} -o cat --no-pager 2>&1 | grep -E 'tgos-failed-updates|version .* (started|was started|failed|could not)|names version|the update loaded|Updates (Completed|finished)|\"module\":\"system\"' | cut -c1-600; true" 2>&1 || true
}
protected() {  # Protected Gaming Mode, and the verdict
  local o; o=$(gssh 'set +e; tgos mode status 2>&1 | head -1; sudo tgos status >/dev/null 2>&1; echo "tgos status: exit $?"' 2>&1 || true); echo "$o"
  has "$o" "^Current boot: protected" "the start is Protected Gaming Mode"
  says "$o" "tgos status: exit 3" "the verdict: met on a virtual TPM"
}

mkdir -p "$EV"
{
step "two versions from $IMAGE: older $VA, newer $VB (the same files under the next TGOS number, made a day older; lab labels)"
echo "--- this checkout: $(git -C "$REPO" rev-parse HEAD 2>/dev/null || echo unknown); $IMAGE: $(podman image inspect "$IMAGE" --format '{{ .Id }} {{ index .Labels "org.opencontainers.image.revision" }} {{ .Created }}')"
"$REPO/lab/image-update-test.sh" registry >/dev/null
variant older "$T" || { bad "the older image cannot be made"; exit 1; }
variant newer "$(( T - 86400 ))" "$VB" || { bad "the newer image cannot be made"; exit 1; }
podman image inspect localhost/tgos-back-test:older localhost/tgos-back-test:newer \
  --format '--- {{ index .Labels "io.tgos.lab.back-test" }}: {{ index .Labels "org.opencontainers.image.version" }}, made {{ .Created }}'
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

step "the PC follows $ADDR: bootc switch to the older version, restart"
gssh "sudo bootc switch --enforce-container-sigpolicy $ADDR 2>&1 | tail -3; echo rc=\${PIPESTATUS[0]}" 2>&1 || true
reboot_wait
expect_state "*$A" "the older version $SA runs and follows $ADDR"
o=$(gssh "grep -c back-now $P 2>&1; true" 2>&1 || true)
has "$o" "^[1-9]" "it has the program under test (back-now in $P)"

step "the newer version $SB is published at the same address; the daily update (uupd.service, started at once) loads it; restart"
DB=$(publish newer) && [[ "$DB" == sha256:* && "$DB" != "$DA" ]] || { bad "the newer version cannot be published at $ADDR (digest '$DB')"; exit 1; }
echo "--- $ADDR serves the newer version: $DB"
B="$SB#${DB:7:12}"
# uupd.service is a oneshot unit: `systemctl start` returns when it has ended, after TGOS's ExecStopPost. Upstream's unit restarts it 60 s
# after a failure (Restart=on-failure), so a failed run may show up twice in its journal.
o=$(gssh 'sudo timeout 1800 systemctl start uupd.service; echo "uupd.service: exit $?"' 2>&1 || true); echo "$o"
expect_state "+$B | *$A" "the daily update loaded the newer version for the next start"
reboot_wait
expect_state "*$B | $A" "the newer version runs; the older one is the previous entry in the boot menu"
o=$(gssh "rpm-ostree status --json | python3 -I -c 'import json, sys
d = json.load(sys.stdin)[\"deployments\"]
for x in d: print(\"   \", x.get(\"version\"), x.get(\"timestamp\"), x.get(\"checksum\", \"\")[:12])
if len(d) > 1: print(\"--- times: the running one is\", \"earlier\" if d[0][\"timestamp\"] < d[1][\"timestamp\"] else \"not earlier\")'; true" 2>&1 || true)
echo "--- what rpm-ostree says of the two: version, commit time, checksum"; echo "$o"
says "$o" "times: the running one is earlier" "the newer version has the earlier commit time, so going by the time would go the wrong way (D-085)"
gssh 'echo "written while the newer version ran" | sudo tee /etc/tgos-back-test-marker >/dev/null; true'
listed

step "case 1: the newer version $SB runs and causes trouble. back, answered no"
o=$(back n sudo); echo "$o"
prog "$o" "You run version $VB" "back names the running, newer version"
prog "$o" "The older version $VA" "and the older one in the boot menu"
prog "$o" "Keep $SA and skip $SB? [y/N] n" "the question, and the answer no"
prog "$o" "Nothing changed." "the answer no changes nothing"
has "$o" "^rc=1$" "and ends with 1"
expect_state "*$B | $A" "the boot menu is as before"

step "case 1: as the person over ssh, answered yes: pkexec has no way to ask for the password"
o=$(back y); echo "$o"
prog "$o" "Keep $SA and skip $SB? [y/N] y" "the question, and the answer yes"
prog "$o" "The system didn't allow it, so nothing was changed." "pkexec refuses, and back says that nothing changed"
has "$o" "^rc=127$" "and ends with pkexec's status (127: not authorized)"
lacks "$o" "Done." "back does not say done"
expect_state "*$B | $A" "the boot menu is as before"
listed

step "case 1: as root, answered yes"
o=$(back y sudo); echo "$o"
prog "$o" "Done. Restart the computer now: $VA" "back is done and asks for a restart into the older version"
prog "$o" "To try it once more later, run in $SA: sudo bootc upgrade" "and says how to try the newer one again"
has "$o" "^rc=0$" "and ends with 0"
expect_state "$A | *$B" "the older version starts next; the newer one still runs"
s=$(listed); echo "$s"; says "$s" "$B/user" "the newer version is on the list, left by the person"
o=$(back y sudo); echo "$o"
prog "$o" "Already done: $VA" "back again: already done"
prog "$o" "Restart the computer now." "and the restart is still to come"
expect_state "$A | *$B" "the boot menu did not change"

step "case 1: restart"
reboot_wait
expect_state "*$A | $B" "the older version runs, and the newer one is still in the boot menu"
o=$(gssh 'test -e /etc/tgos-back-test-marker && echo "marker: present" || echo "marker: absent"' 2>&1 || true); echo "--- $o"
says "$o" "marker: absent" "the system settings are the older version's, as back said (a file written in /etc while the newer one ran is not there)"
s=$(listed); echo "$s"; says "$s" "$B/user" "the newer version is still on the list"
protected

step "case 2: the daily update runs; while it runs, back refuses"
# The lab holds the update for 60 s at its start, so that back surely asks while it runs: a drop-in in /run (gone at the next restart, and
# removed below), read after TGOS's own 20-tgos-failed-updates.conf, which notes first what is loaded. A unit that runs is in one of the
# states below (as tgos-failed-updates' updating() counts them); uupd.service is a oneshot unit.
o=$(gssh 'sudo mkdir -p /run/systemd/system/uupd.service.d
  printf "[Service]\nExecStartPre=/usr/bin/sleep 60\n" | sudo tee /run/systemd/system/uupd.service.d/99-lab-hold.conf >/dev/null
  sudo systemctl daemon-reload; sudo systemctl start --no-block uupd.service
  for i in $(seq 1 60); do case "$(systemctl show -p ActiveState --value uupd.service)" in active|activating|deactivating) break ;; esac; sleep 0.5; done
  echo "uupd.service: $(systemctl show -p ActiveState --value uupd.service)"' 2>&1 || true); echo "$o"
o=$(back y sudo); echo "$o"
u=$(gssh 'systemctl show -p ActiveState --value uupd.service' 2>&1 || true)
echo "--- uupd.service right after back: $u"
if [[ "$u" =~ ^(active|activating|deactivating|reloading)$ ]]; then   # it ran before back started and still runs: it ran while back asked
  prog "$o" "An update is running right now. Nothing changed." "back refuses while the daily update runs"
  has "$o" "^rc=1$" "and ends with 1"
else
  bad "back did not ask while the daily update ran (uupd.service: $u): the refusal is not shown"
fi
gssh 'sudo rm -f /run/systemd/system/uupd.service.d/99-lab-hold.conf; sudo systemctl daemon-reload; true' 2>&1 || true
o=$(gssh 'for i in $(seq 1 360); do case "$(systemctl show -p ActiveState --value uupd.service)" in active|activating|deactivating|reloading) sleep 5 ;; *) break ;; esac; done
  echo "uupd.service: $(systemctl show -p ActiveState,Result --value uupd.service | tr "\n" " ")"' 2>&1 || true); echo "$o"
o=$(journal uupd.service); echo "$o"
has "$o" "It was (removed again|not loaded)" "the daily update offered the newer version again, and TGOS removed it, or did not load it (D-305)"
prog "$o" "which was left with \`ujust tgos-updates back\`" "and the journal says why"
expect_state "*$A | $B" "nothing is loaded for the next start; the boot menu is as before"

step "case 3: the older version runs and starts next: back"
o=$(back y sudo); echo "$o"
prog "$o" "Already done: $VA" "back says that it is done"
lacks "$o" "Restart the computer" "and asks for no restart"
has "$o" "^rc=0$" "and ends with 0"
expect_state "*$A | $B" "the boot menu did not change"

step "case 4: the newer version, still skipped, is started once from the boot menu"
menu_once
reboot_wait
menu_done
expect_state "$A | *$B" "the newer version runs from the boot menu; the older one still starts next"
o=$(journal); echo "$o"
prog "$o" "was started from the boot menu; updates still skip it" "the start from the boot menu is noted as such"
s=$(listed); echo "$s"; says "$s" "$B/user" "the newer version is still on the list"
o=$(back y sudo); echo "$o"
prog "$o" "Already done: $VA" "back says that it is done"
prog "$o" "Restart the computer now." "and asks for the restart into the older version"
reboot_wait
expect_state "*$A | $B" "after the restart the older version runs"

step "case 5: try the newer version once more, as back's last line says: sudo bootc upgrade, restart"
gssh 'sudo bootc upgrade 2>&1 | tail -2; echo rc=${PIPESTATUS[0]}' 2>&1 || true
expect_state "+$B | *$A" "the newer version is loaded by hand"
reboot_wait
expect_state "*$B | $A" "the newer version runs and starts next"
o=$(journal); echo "$o"
prog "$o" "started healthy now; updates load it again" "it comes off the list at its healthy start"
s=$(listed); echo "$s"; says "$s" "skipped: none" "the list is empty"

step "case 6: the older version is started from the boot menu; back"
menu_once
reboot_wait
menu_done
expect_state "$B | *$A" "the older version runs from the boot menu; the newer one starts next"
o=$(back y sudo); echo "$o"
prog "$o" "You run version $VA" "back names the running, older version"
prog "$o" "The newer version $VB" "and the newer one in the boot menu"
prog "$o" "No restart is needed." "no restart is needed"
prog "$o" "Done. $VA" "back is done"
has "$o" "^rc=0$" "and ends with 0"
expect_state "*$A | $B" "the running older version starts next"
s=$(listed); echo "$s"; says "$s" "$B/user" "the newer version is on the list again"
reboot_wait
expect_state "*$A | $B" "after a restart the older version runs"

step "case 7: a shutdown while the daily update still runs, after bootc has loaded the skipped newer version (E-173, D-086)"
# On a PC without local rpm-ostree changes uupd updates with bootc, inside its own process; rpm-ostree's service, which TGOS's "before"
# started, ends 60 s after its last use, and systemd refuses to start it while the PC shuts down (D-086, inferred from its source: this
# case is where it is seen). The lab holds the updater after its update (a drop-in in /run, gone at the restart), stops the service as
# its own end would, and restarts the VM while the updater still runs, in the same ssh command, so that nothing (rpm-ostree-countme,
# Discover) can start the service again in between. Nothing here may ask rpm-ostree (that starts the service again) until the restart:
# bootc says what is loaded. The hold is a shell after uupd's own command (upstream's unit, read in its source), not ExecStartPost=:
# that runs only after a successful update, and uupd may end with an error in the lab (case 2). The shutdown is read after the restart
# in the journal of the start before, so the VM must keep its journal on disk.
o=$(gssh 'sudo bootc status --format=json | python3 -I -c "import json, sys; b = json.load(sys.stdin)[\"status\"][\"booted\"] or {}; print(\"bootc: incompatible\" if b.get(\"incompatible\") else \"bootc: compatible\")"' 2>&1 || true); echo "$o"
says "$o" "bootc: compatible" "the VM has no local rpm-ostree changes, so uupd updates with bootc"
o=$(gssh 'systemctl cat uupd.service 2>&1 | grep "^ExecStart="; sudo journalctl -b -1 -n 1 -q --no-pager >/dev/null 2>&1 && echo "journal of the start before: kept" || echo "journal of the start before: none"' 2>&1 || true); echo "$o"
has "$o" "^ExecStart=/usr/bin/uupd --log-level=debug --json$" "uupd's command is the one that the hold below runs"
says "$o" "journal of the start before: kept" "the VM keeps the journal of a start after it ends (the shutdown is read from it)"
o=$(gssh 'sudo mkdir -p /run/systemd/system/uupd.service.d
  printf "[Service]\nExecStart=\nExecStart=/bin/sh -c \"/usr/bin/uupd --log-level=debug --json; exec /usr/bin/sleep 900\"\nUnsetEnvironment=UUPD_BOOTC_BINARY UUPD_RPMOSTREE_BINARY\n" \
    | sudo tee /run/systemd/system/uupd.service.d/99-lab-hold-after.conf >/dev/null
  sudo systemctl daemon-reload; sudo systemctl start --no-block uupd.service
  for i in $(seq 1 360); do
    d=$(sudo bootc status --format=json 2>/dev/null | python3 -I -c "import json, sys; s = json.load(sys.stdin)[\"status\"][\"staged\"]; print((s or {}).get(\"image\", {}).get(\"imageDigest\", \"\"))" 2>/dev/null)
    [ -n "$d" ] && break; sleep 5
  done
  echo "loaded for the next start (bootc): ${d:-nothing}"
  echo "uupd.service: $(systemctl show -p ActiveState --value uupd.service)"
  sudo systemctl stop rpm-ostreed.service; echo "rpm-ostreed.service: $(systemctl is-active rpm-ostreed.service)"
  echo "boot: $(cat /proc/sys/kernel/random/boot_id)"; sudo systemctl reboot --no-block' 2>&1 || true); echo "$o"
says "$o" "loaded for the next start (bootc): $DB" "bootc loaded the newer, skipped version"
says "$o" "uupd.service: activating" "and the updater still runs"
says "$o" "rpm-ostreed.service: inactive" "and rpm-ostree's service has ended"
reboot_wait "$(sed -n 's/^boot: //p' <<<"$o")"
expect_state "*$A | $B" "the newer version did not start: the older one runs, the boot menu is as before"
o=$(journal_before); echo "$o"
prog "$o" "It does not start: the PC shuts down, and ostree was told not to write it into the boot menu" "TGOS checked the update with bootc and locked it"
says "$o" "Not finalizing; deployment is locked for finalization" "ostree wrote nothing into the boot menu at the shutdown"
lacks "$o" "Finalizing staged deployment" "and did not start to write it"
s=$(listed); echo "$s"; says "$s" "$B/user" "the newer version is still on the list"
o=$(gssh 'sudo test -e /var/lib/tgos/failed-updates.unchecked && echo "the note: still there" || echo "the note: gone"' 2>&1 || true)
says "$o" "the note: gone" "the note of the shutdown (D-085) was used at this start and removed"
# greenboot's trigger named the locked version as the next start all the same; before greenboot's check TGOS cleared it, because the
# running version is the default one (KI-116, D-089). Without that greenboot takes this start for GRUB's fallback and swaps the first two
# entries (E-170's first lab run): the boot menu above would begin with the newer version, the start after this one would run it, and
# that start would take it off the list.
o=$(gssh 'sudo journalctl -b -u greenboot-healthcheck.service -o cat --no-pager 2>&1 | grep -E "tgos-failed-updates|greenboot.s trigger|was not written into the boot menu|GRUB kernel fallback|FALLBACK BOOT|rollback" | cut -c1-600' 2>&1 || true); echo "$o"
# Since D-135 the running version's own next starts are counted too. If the lock was there first, `arm` gave the trigger back to that count at the shutdown,
# and this start had nothing to clear.
o+=$'\n'$(gssh 'sudo journalctl -b -1 -u greenboot-set-rollback-trigger.service -o cat --no-pager 2>&1 | grep -F "is locked and will not be written into the boot menu" | cut -c1-600' 2>&1 || true); echo "$o"
has "$o" "was not written into the boot menu at the last shutdown|is locked and will not be written into the boot menu" "TGOS took greenboot's trigger back, at the shutdown or before greenboot's check (KI-116, D-089, D-135)"
lacks "$o" "GRUB kernel fallback detected" "greenboot did not take this start for GRUB's fallback"
reboot_wait
expect_state "*$A | $B" "after one more restart the older version still runs: greenboot did not start the version that was left"
s=$(listed); echo "$s"; says "$s" "$B/user" "and the newer version is still on the list"

step "case 8: a newer version that fails its start-up health check: greenboot goes back by itself, and the daily update does not load it again (E-087, D-036; KI-55)"
# A third image, the next TGOS number after the newer one, with a lab-only check in /etc/greenboot/check/required.d that fails in it and
# passes in any other version, as lab/image-update-test.sh fallback does (its run on 0.1.7: evidence/M5/0.1.7/fallback.txt, four failed
# starts, then the older version, about three minutes). /etc goes into the new deployment and /var is shared, so every start leaves one
# line in the check's log. The images have the same files, so the check knows the failing one by the digest that bootc names, not by
# os-release. Removed at the end of the case; if the script stops before that, the next run reverts the VM to its snapshot anyway.
VC="${VB%.*}.$(( ${VB##*.} + 1 ))"; SC=${VC##*-tgos.}
CHK=/etc/greenboot/check/required.d/50-tgos-lab-back-test.sh; LOGF=/var/lib/tgos-lab-back-test.log
variant failing "$(( T - 2 * 86400 ))" "$VC" || { bad "the failing image cannot be made"; exit 1; }
DC=$(publish failing) && [[ "$DC" == sha256:* && "$DC" != "$DA" && "$DC" != "$DB" ]] || { bad "the failing version cannot be published at $ADDR (digest '$DC')"; exit 1; }
echo "--- $ADDR serves the failing version $SC: $DC"
C="$SC#${DC:7:12}"
gssh "sudo tee $CHK >/dev/null && sudo chmod 0755 $CHK && sudo rm -f $LOGF" <<EOF
#!/usr/bin/bash
# LAB ONLY (lab/updates-back-test.sh, case 8): the image $DC never passes its health check.
d=\$(bootc status --format=json 2>/dev/null | python3 -I -c 'import json, sys; b = json.load(sys.stdin)["status"]["booted"] or {}; print((b.get("image") or {}).get("imageDigest", ""))' 2>/dev/null)
if [[ "\$d" == "$DC" ]]; then r=fail; else r=pass; fi
echo "\$(date -u +%FT%TZ) \${d:-no-digest} \$r \$(cat /proc/sys/kernel/random/boot_id)" >>$LOGF
sync
[[ \$r == pass ]]
EOF
o=$(gssh "ls -l $CHK; grep -E '^GREENBOOT_MAX' /etc/greenboot/greenboot.conf; rpm -q greenboot" 2>&1 || true); echo "$o"
has "$o" "^-rwxr-xr-x.* $CHK" "the lab's health check is in place"
o=$(gssh 'sudo timeout 1800 systemctl start uupd.service; echo "uupd.service: exit $?"' 2>&1 || true); echo "$o"
expect_state "+$C | *$A" "the daily update loaded the failing version $SC, which is on no list"
gssh 'sudo systemctl reboot' >/dev/null 2>&1 || true
t0=$SECONDS
until gssh "grep -q ' fail ' $LOGF && tail -1 $LOGF | grep -q ' pass '" >/dev/null 2>&1; do
  (( SECONDS - t0 < 1500 )) || { echo "--- no healthy start within 1500 s"; break; }
  sleep 5
done
echo "--- after $((SECONDS - t0)) s: $(gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1)"
# The check logs "pass" before greenboot has run its green.d hooks (TGOS's record among them): wait until its unit has ended.
echo "--- greenboot-healthcheck.service: $(gssh 'for _ in $(seq 1 150); do s=$(systemctl show -p ActiveState --value greenboot-healthcheck.service); [ "$s" = activating ] || break; sleep 2; done; echo "$s"' 2>&1 || true)"
o=$(gssh "cat $LOGF" 2>&1 || true); echo "--- the lab's health check at each start (time, digest, result, boot id):"; echo "$o"
has "$o" " ${DC} fail " "the failing version started and failed its health check"
has "$(tail -1 <<<"$o")" " ${DA} pass " "the last start was the older version, healthy"
echo "--- grubenv: $(gssh 'sudo grub2-editenv - list' 2>&1 | tr '\n' ' ')"
expect_state "*$A | $C" "greenboot went back to the older version by itself, and it starts next"
o=$(journal); echo "$o"
prog "$o" "failed its start-up health check on this PC, and greenboot went back to $VA (" "TGOS noted that greenboot took the version back"
s=$(listed); echo "$s"; says "$s" "$C/greenboot" "the failing version is on the list, noted by greenboot's way back"
says "$s" "$B/user" "and the version the person left is still on it"
# As in case 2, bootc is expected to load the version again although it is the second entry of the boot menu ([UNTESTED]; the stand-in
# assumes it). If it does not, the state below still passes and the program's words are missing: read uupd's lines in the journal first.
o=$(gssh 'sudo timeout 1800 systemctl start uupd.service; echo "uupd.service: exit $?"' 2>&1 || true); echo "$o"
expect_state "*$A | $C" "the next daily update did not leave the failing version loaded"
o=$(journal uupd.service); echo "$o"
has "$o" "It was (removed again|not loaded)" "the daily update offered it again, and TGOS removed it, or did not load it (D-305)"
prog "$o" "which failed its start-up health check on this PC on" "and the journal says why"
reboot_wait
expect_state "*$A | $C" "after a restart the older version runs"
o=$(gssh "sudo rm -f $CHK $LOGF; ls $CHK 2>&1" 2>&1 || true)
has "$o" "No such file" "the lab's health check is removed"
protected
"$REPO/lab/vm-stop.sh" "$VM" 2>&1 | tail -1
} 2>&1 | tee "$OUT" || echo "+++ FAILED: the test stopped early (see above)" | tee -a "$OUT"
if grep -q "^+++ FAILED" "$OUT"; then echo "RESULT: FAIL" | tee -a "$OUT"; exit 1; fi
echo "RESULT: PASS ($(grep -c '^+++ ok' "$OUT") checks)" | tee -a "$OUT"
