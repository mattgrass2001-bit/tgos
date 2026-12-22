#!/usr/bin/env bash
# The real way of updates, after a version was published on GitHub (VIRTUAL lab, but GitHub's real registry and the real key): a system installed from the previous version's ISO
# changes once to the published address, gets the new version from GitHub, and from then on accepts only images signed with one of TGOS's keys.
#
#   lab/github-update-test.sh OLD-UNATTENDED-ISO [--by-itself]
#   lab/github-update-test.sh --installed VM [--by-itself]
#
#   --installed   VM has the previous version already and is off: there is no installation from an ISO. For GitHub's machines (lab/github/run.sh, "published-0.1.8"),
#                 whose PC is made by lab/cloud/install-disk.sh.
#   --by-itself   for an old version that already follows the published address (0.1.6 and later): there is no switch. The new version must come from the daily
#                 update, uupd.service, which uupd.timer starts every day at 04:00; here it is started at once instead of at that time. (The image switches
#                 the timer on, /etc/systemd/system/timers.target.wants/uupd.timer, and the installer ISO keeps it; only the lab's unattended ISO turns it off.)
#
# Uses the VM tgos-iso, which is deleted and installed again (without --installed). Needs internet access and public packages on ghcr.io, and the lab verifier on port 8080
# (started here from the code that step 1 of lab/release-all.sh froze, if none runs).
# Evidence: evidence/M5/VERSION/github-update/ (the installation of the old version) and evidence/M5/VERSION/github-update.txt, which always ends in RESULT: PASS or FAIL.
# The helper runs as root (sudo ujust): over ssh, pkexec has no agent and no terminal to ask in. As root it asks nobody, and the rest of the recipe is the same.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need python3 curl skopeo
usage="usage: github-update-test.sh OLD-UNATTENDED-ISO|--installed VM [--by-itself]"
OLD_ISO="${1:?$usage}" VM=tgos-iso
if [[ $OLD_ISO == --installed ]]; then OLD_ISO="" VM="${2:?$usage}"; shift; fi
BY_ITSELF=0
case "${2:-}" in --by-itself) BY_ITSELF=1 ;; "") ;; *) die "unknown option $2" ;; esac
[[ -z "$OLD_ISO" || -f "$OLD_ISO" ]] || die "no ISO $OLD_ISO"
VER=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$REPO/src/tgos/__init__.py")
SRC=$(python3 -I -c 'import json, sys; s = json.load(open(sys.argv[1])); print(s["desktop"] + ":" + s["tag"])' "$REPO/data/update-source.json")
EV="$REPO/evidence/M5/$VER"
SNAP="$LAB_ROOT/snap/release-$VER"
curl -fs http://127.0.0.1:8080/v1/verifier >/dev/null || { [[ -f "$SNAP/lab/verifier-start.sh" ]] && bash "$SNAP/lab/verifier-start.sh" 8080 >/dev/null 2>&1; } || true
curl -fs http://127.0.0.1:8080/v1/verifier >/dev/null || die "no lab verifier on port 8080: run $SNAP/lab/verifier-start.sh 8080 (step 1 of lab/release-all.sh freezes that code)"
gssh() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
state() {  # what runs, where its updates come from, whether the rule is in force, and the verdict
  gssh 'set +e
    sudo bootc status --format=json | python3 -c "import json, sys
d = json.load(sys.stdin); i = d[\"spec\"][\"image\"]; b = d[\"status\"][\"booted\"][\"image\"]; s = (d[\"status\"].get(\"staged\") or {}).get(\"image\")
print(\"--- running:\", b[\"version\"], b[\"imageDigest\"][:19], \"| origin:\", i[\"image\"], i.get(\"signature\"), \"| staged:\", s and s[\"version\"])"
    echo "--- update rule: $(sudo python3 -I -c "import json, os
r = \"/usr/share/tgos/update-rules.json\"
if not os.path.exists(r):
    print(\"none in this version\")
else:
    want, have = json.load(open(r)), json.load(open(\"/etc/containers/policy.json\"))[\"transports\"][\"docker\"]
    print(\"in force\" if all(have.get(k) == v for k, v in want.items()) else \"MISSING\")" 2>&1)"
    sudo tgos status >/dev/null 2>&1; echo "--- tgos status: exit $? (3 = met on a virtual TPM)"' 2>&1
}
reboot_wait() {
  local old; old=$(gssh 'cat /proc/sys/kernel/random/boot_id')
  gssh 'sudo systemctl reboot' >/dev/null 2>&1 || true
  for _ in $(seq 1 120); do
    sleep 5
    local new; new=$(gssh 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null || true)
    [[ -n "$new" && "$new" != "$old" ]] && break
  done
  gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1 || true
}
first_booted() { gssh "echo \"first entry booted: \$(rpm-ostree status --json | jq -r '.deployments[0].booted')\""; }

expect() {  # TEXT PATTERN WHAT: one judged line
  if grep -qE -- "$2" <<<"$1"; then echo "+++ ok: $3"; else echo "+++ FAILED: $3"; fi
}
HOLD="${SRC%:*}:$VER"
mkdir -p "$EV"
{
step "the published images, read without a login as a PC does"
published=yes
for n in tgos tgos-nvidia; do
  r="${SRC%/*}/$n"
  pub=$(skopeo inspect --no-creds --no-tags --format '{{.Digest}}' "docker://$r:stable" 2>&1 | tail -1)
  tested=$(python3 -I "$REPO/tools/tested-images.py" show "$VER" "$n")
  echo "$r:stable $pub, tested $tested"
  expect "$pub" "^${tested:-none}\$" "$r:stable is the image that passed the release test"
  [[ -n "$tested" && "$pub" == "$tested" ]] || published=no
done
[[ $published == yes ]] || die "GitHub does not serve the tested images at :stable: the steps below would test another image, or none"

if [[ -n "$OLD_ISO" ]]; then
  step "installation of the previous version from its ISO"
  mkdir -p "$EV/github-update"
  EV="$EV/github-update" "$REPO/lab/image-install-test.sh" "$OLD_ISO" >/dev/null 2>&1 \
    || { "$REPO/lab/vm-stop.sh" "$VM" --force >/dev/null 2>&1; die "the installation of the old version failed (see $EV/github-update)"; }
else
  step "the previous version is installed already in the VM $VM"
fi
"$REPO/lab/vm-start.sh" "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
for p in $(pgrep -f "process=tgos-$VM"); do echo -900 >"/proc/$p/oom_score_adj"; done
gssh 'sudo systemctl disable --now uupd.timer' >/dev/null 2>&1   # the unattended ISO of 0.1.5 leaves Bazzite's daily updater on (0.1.6's turns it off): it would hold uupd's lock when a later step starts the updater
s=$(state); echo "$s"
expect "$s" "running: [^ ]*tgos\.[0-9.]+ " "the previous version runs"

if (( BY_ITSELF )); then
  expect "$s" "origin: $SRC containerPolicy" "the previous version already follows $SRC, and its updates must be signed"
  expect "$s" "update rule: in force" "the previous version's rule for TGOS's namespace is in force"
  step "the daily update: uupd.service, which uupd.timer starts every day at 04:00, started at once instead of at 04:00 (no switch, no helper)"
  o=$(gssh 'sudo systemctl start uupd.service; echo "uupd.service: exit $?"
    sudo journalctl -b -u uupd.service --no-pager -o cat | grep -E "\"module\":\"system\"|Updates (Completed|finished)|already in progress|[Hh]ardware" | cut -c1-600' 2>&1); echo "$o"
  s=$(state); echo "$s"
  expect "$o" "uupd.service: exit 0" "the daily update ends without an error"
  expect "$o" "System module has completed" "the daily update's bootc upgrade loaded the new version under the rule"
  expect "$s" "staged: [^ ]*tgos\.$VER\$" "version $VER waits for the next start"
else
  step "once: bootc switch to the published address (the old version does not know TGOS's key yet: this download is protected by HTTPS only)"
  o=$(gssh "sudo bootc switch --enforce-container-sigpolicy $SRC 2>&1 | tail -4; echo rc=\${PIPESTATUS[0]}"); echo "$o"
  s=$(state); echo "$s"
  expect "$o" "^rc=0$" "the switch is accepted"
  expect "$s" "staged: [^ ]*tgos\.$VER\$" "version $VER waits for the next start"
fi
step "restart into the new version"
reboot_wait
s=$(state); echo "$s"
expect "$s" "running: [^ ]*tgos\.$VER .*origin: $SRC containerPolicy" "version $VER runs, and its updates must be signed"
expect "$s" "update rule: in force" "the rule for TGOS's namespace is in force"
expect "$s" "tgos status: exit 3" "the verdict: met on a virtual TPM"
grep -qE "running: [^ ]*tgos\.$VER .*origin: $SRC containerPolicy" <<<"$s" || { "$REPO/lab/vm-stop.sh" "$VM" --force >/dev/null 2>&1; die "version $VER from $SRC does not run: the steps below would test nothing"; }

step "hold asks when the next start would run another version (bootc rollback queues the previous one); the answer is no"
o=$(gssh "sudo bootc rollback 2>&1 | tail -2; printf 'n\n' | sudo ujust tgos-updates hold 2>&1; echo rc=\${PIPESTATUS[1]}"); echo "$o"
s=$(state); echo "$s"
expect "$o" "Without hold, the next start would run version" "hold names both versions and asks"
expect "$o" "^Nothing changed" "after the answer no, nothing changes"
expect "$o" "^rc=1$" "hold ends with an error status"
expect "$s" "origin: $SRC containerPolicy \| staged: None" "the PC still follows $SRC, and nothing waits for the next start"
o=$(gssh "sudo bootc rollback 2>&1 | tail -1"; first_booted); echo "$o"
expect "$o" "^first entry booted: true" "a second bootc rollback restores the order"

step "from now on: the helper sets the address again, an update finds nothing new"
o=$(gssh "yes | sudo ujust tgos-updates 2>&1 | tail -3; echo helper=\${PIPESTATUS[1]}; sudo bootc upgrade 2>&1 | tail -3; echo rc=\${PIPESTATUS[0]}"); echo "$o"
s=$(state); echo "$s"
expect "$o" "^helper=0$" "the helper succeeds on a PC that already follows $SRC"
expect "$o" "^rc=0$" "bootc upgrade works"
expect "$s" "origin: $SRC containerPolicy" "the PC follows $SRC"

step "a signature by another key is refused"
o=$(gssh 'set -e; d=$(mktemp -d); cd $d; head -c 32 /dev/urandom | base64 > p; skopeo generate-sigstore-key --output-prefix other --passphrase-file p >/dev/null
  sudo cp /etc/pki/containers/tgos-updates.pub /etc/pki/containers/tgos-updates-backup.pub $d/
  sudo cp other.pub /etc/pki/containers/tgos-updates.pub; sudo cp other.pub /etc/pki/containers/tgos-updates-backup.pub
  sudo bootc switch --enforce-container-sigpolicy '"$HOLD"' 2>&1 | tail -3; echo rc=${PIPESTATUS[0]}
  sudo cp $d/tgos-updates.pub $d/tgos-updates-backup.pub /etc/pki/containers/; rm -rf $d
  echo "staged after refusal: $(sudo bootc status --format=json | python3 -c "import json, sys; print(json.load(sys.stdin)[\"status\"].get(\"staged\"))")"' 2>&1); echo "$o"
expect "$o" "^rc=[1-9]" "the image is refused"
expect "$o" "cryptographic signature verification failed|invalid signature" "refused because of its signature, not for another reason"
expect "$o" "staged after refusal: None" "nothing waits for the next start"

step "hold this version: the PC follows :$VER instead of :stable"
o=$(gssh "yes | sudo ujust tgos-updates hold 2>&1 | tail -2; sudo bootc upgrade 2>&1 | tail -2"); echo "$o"
s=$(state); echo "$s"
expect "$s" "origin: $HOLD containerPolicy" "held: the PC follows $HOLD"
step "restart into the held version, queue the other entry with bootc rollback, and hold again in the held version: bootc switch would change nothing, so the helper makes the running version the next start (third review, HOLD-NOOP)"
reboot_wait
o=$(gssh "sudo bootc rollback 2>&1 | tail -1; printf 'y\n' | sudo ujust tgos-updates hold 2>&1; echo rc=\${PIPESTATUS[1]}"; first_booted); echo "$o"
s=$(state); echo "$s"
expect "$o" "already follows $HOLD" "hold sees that the running version already follows $HOLD"
expect "$o" "stays as the previous version" "the other version stays as the previous one"
expect "$o" "^rc=0$" "hold succeeds"
expect "$o" "^first entry booted: true" "the running, held version starts next"
expect "$s" "running: [^ ]*tgos\.$VER .*origin: $HOLD containerPolicy" "held version $VER runs and follows $HOLD"
gssh "yes | sudo ujust tgos-updates 2>&1 | tail -1"
s=$(state); echo "$s"
expect "$s" "origin: $SRC containerPolicy" "the hold is ended: the PC follows $SRC again"

step "Bazzite's updater (uupd), started by hand"
o=$(gssh 'sudo systemctl start uupd-manual.service; echo "uupd-manual.service: exit $?"
  sudo journalctl -b -u uupd-manual.service --no-pager -o cat | grep -E "\"module\":\"system\"|Updates (Completed|finished)|already in progress" | cut -c1-600' 2>&1); echo "$o"
s=$(state); echo "$s"
expect "$o" "No changes in: [^\"]*$SRC" "the updater's own check asked $SRC and found nothing new"
expect "$o" "System module has completed" "the updater's own bootc upgrade accepted the image under the rule"
expect "$s" "running: [^ ]*tgos\.$VER .*origin: $SRC containerPolicy" "after the updater: still version $VER, following $SRC"
expect "$s" "update rule: in force" "the rule is still in force"
"$REPO/lab/vm-stop.sh" "$VM" 2>&1 | tail -1
} 2>&1 | tee "$EV/github-update.txt" || echo "+++ FAILED: the test stopped early (see above)" | tee -a "$EV/github-update.txt"
if grep -q "^+++ FAILED" "$EV/github-update.txt"; then echo "RESULT: FAIL" | tee -a "$EV/github-update.txt"; exit 1; fi
echo "RESULT: PASS ($(grep -c '^+++ ok' "$EV/github-update.txt") checks)" | tee -a "$EV/github-update.txt"
