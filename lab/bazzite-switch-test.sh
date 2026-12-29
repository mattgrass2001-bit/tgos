#!/usr/bin/env bash
# The way to TGOS from an installed stock Bazzite (E-136, D-063; guide §2.1), in a VM: tools/switch-from-bazzite.py on a stock Bazzite,
# GitHub's real registry and TGOS's real keys. First run: 2026-12-15, RESULT: PASS, 32 checks (E-147, VIRTUAL;
# evidence/fixes/first-boot/bazzite-switch.txt).
#
#   lab/bazzite-switch-test.sh [STOCK-UNATTENDED-ISO]
#
# Without an ISO it builds one: the stock Bazzite that TGOS is built on (DESKTOP_BASE of lab/bases.sh, checked for Universal Blue's
# signature) as Bazzite's installer leaves it, plus the lab's login (lab/image-iso.sh --iso-unattended --stock). Differences from Bazzite's
# own ISO: bootc-image-builder installs it, its origin is the image by digest (ghcr.io/ublue-os/bazzite@sha256:...) instead of :stable, and
# uupd.timer is off. The MOK step is the one of TGOS's interactive.ks, which queues the same key with the same password.
#
# Uses the VM tgos-iso, which is deleted and installed again (like lab/github-update-test.sh). Needs internet access; the published TGOS
# (ghcr.io/mattgrass2001-bit/tgos:stable) is what the switch loads, not this checkout's image.
# Evidence: evidence/fixes/first-boot/bazzite-switch/ (the installation) and evidence/fixes/first-boot/bazzite-switch.txt, which always
# ends in RESULT: PASS or FAIL.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
source "$REPO/lab/bases.sh"
need python3 skopeo podman curl
VM=tgos-iso
EV="$REPO/evidence/fixes/first-boot"
SCRIPT="$REPO/tools/switch-from-bazzite.py"
NS=$(python3 -I -c 'import json, sys; print(json.load(open(sys.argv[1]))["namespace"])' "$REPO/data/update-source.json")
SRC=$(python3 -I -c 'import json, sys; s = json.load(open(sys.argv[1])); print(s["desktop"] + ":" + s["tag"])' "$REPO/data/update-source.json")
ISO="${1:-}"
if [[ -z "$ISO" ]]; then
  checked_base "$DESKTOP_BASE" || die "the stock Bazzite $DESKTOP_BASE could not be brought in with Universal Blue's signature"
  EVID="$EV/bazzite-switch" "$REPO/lab/image-iso.sh" --iso-unattended --stock --image "$DESKTOP_BASE"
  ISO=$(ls -t "$LAB_IMAGES"/stock-bazzite/stock-bazzite-*-x86_64-LAB-unattended.iso | head -1)
fi
[[ -f "$ISO" ]] || die "no ISO $ISO"
# lab/image-install-test.sh ends with an attestation to the lab verifier on port 8080, as in lab/github-update-test.sh
VER=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$REPO/src/tgos/__init__.py")
SNAP="$LAB_ROOT/snap/release-$VER"
curl -fs http://127.0.0.1:8080/v1/verifier >/dev/null || { [[ -f "$SNAP/lab/verifier-start.sh" ]] && bash "$SNAP/lab/verifier-start.sh" 8080 >/dev/null 2>&1; } || true
curl -fs http://127.0.0.1:8080/v1/verifier >/dev/null || die "no lab verifier on port 8080: run lab/verifier-start.sh 8080"
gssh() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
expect() {  # TEXT PATTERN WHAT: one judged line
  if grep -qE -- "$2" <<<"$1"; then echo "+++ ok: $3"; else echo "+++ FAILED: $3"; fi
}
state() {  # what runs, what waits, where updates come from, TGOS's rule in /etc, and the verdict
  gssh "set +e
    sudo bootc status --format=json | python3 -c 'import json, sys
d = json.load(sys.stdin); i = d[\"spec\"][\"image\"] or {}; b = (d[\"status\"][\"booted\"] or {}).get(\"image\") or {}; s = (d[\"status\"].get(\"staged\") or {}).get(\"image\") or {}
print(\"--- running:\", b.get(\"version\"), \"| origin:\", i.get(\"image\"), i.get(\"signature\"), \"| staged:\", s.get(\"version\"), (s.get(\"image\") or {}).get(\"image\"))'
    echo \"--- rule for $NS: \$(sudo python3 -I -c 'import json, sys; print(json.dumps(json.load(open(\"/etc/containers/policy.json\"))[\"transports\"][\"docker\"].get(sys.argv[1])))' $NS)\"
    echo \"--- keys: \$(ls /etc/pki/containers/ | grep -c '^tgos-updates') of TGOS's in /etc/pki/containers\"
    if command -v tgos >/dev/null; then sudo tgos status >/dev/null 2>&1; echo \"--- tgos status: exit \$? (3 = met on a virtual TPM)\"; else echo '--- tgos status: no tgos'; fi" 2>&1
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
run_script() {  # ARGS: the program as the guide says, from a folder of the lab user's, with sudo python3 -I
  gssh "cd ~/Downloads && sudo python3 -I switch-from-bazzite.py $*; echo rc=\$?" 2>&1
}
mkdir -p "$EV/bazzite-switch"
{
step "installation of a stock Bazzite: $ISO"
EV="$EV/bazzite-switch" "$REPO/lab/image-install-test.sh" "$ISO" >/dev/null 2>&1 \
  || { "$REPO/lab/vm-stop.sh" "$VM" --force >/dev/null 2>&1; die "the installation of the stock Bazzite failed (see $EV/bazzite-switch)"; }
"$REPO/lab/vm-start.sh" "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
vm_oom "$VM"
s=$(state); echo "$s"
expect "$s" "running: 45\.[0-9]+ \| origin: ghcr\.io/ublue-os/bazzite[@:]" "a stock Bazzite runs"
expect "$s" "rule for $NS: null" "Bazzite has no rule for TGOS's address (its \"\" scope accepts any image of a registry without a rule)"
expect "$s" "keys: 0 " "none of TGOS's keys"
o=$(gssh 'mokutil --sb-state; mokutil --test-key /etc/pki/akmods/certs/akmods-ublue.der; true' 2>&1); echo "$o"   # --test-key ends with 1 for an enrolled key
expect "$o" "SecureBoot enabled" "Secure Boot is on"
expect "$o" "already enrolled" "the kernel key is enrolled, as after Bazzite's own installer"

step "the file, as guide §2.1 step 1 gets it (this checkout's copy; the guide downloads it from the dev branch)"
gssh 'mkdir -p ~/Downloads && cat > ~/Downloads/switch-from-bazzite.py' <"$SCRIPT"
o=$(gssh 'sha256sum ~/Downloads/switch-from-bazzite.py' 2>&1); echo "$o"
expect "$o" "^$(sha256sum <"$SCRIPT" | cut -d' ' -f1) " "the file arrived unchanged"

step "guide §2.1 step 2: let it look first"
o=$(run_script --dry-run); echo "$o"
s=$(state); echo "$s"
expect "$o" "This PC can switch to TGOS: $SRC" "it says that this PC can switch, to $SRC"
expect "$o" "^rc=0$" "the dry run ends with 0"
expect "$s" "rule for $NS: null" "the dry run wrote no rule"
expect "$s" "keys: 0 " "the dry run wrote no key"
o=$(gssh 'test -e /etc/containers/registries.d/tgos.yaml && echo "signature store: written" || echo "signature store: absent"' 2>&1); echo "$o"
expect "$o" "signature store: absent" "the dry run wrote no signature store"
expect "$s" "staged: None" "nothing waits for the next start"

step "guide §2.1 step 3: switch, answered with y"
o=$(gssh "cd ~/Downloads && printf 'y\n' | sudo python3 -I switch-from-bazzite.py >/tmp/switch.log 2>&1; echo rc=\$?
  grep -E '(Note|Stop|Written|This PC|Downloading|Done)' /tmp/switch.log; echo '--- last lines:'; tail -4 /tmp/switch.log" 2>&1); echo "$o"
s=$(state); echo "$s"
expect "$o" "^rc=0$" "the switch succeeds"
expect "$o" "Written: /etc/containers/policy.json" "it wrote TGOS's rule"
expect "$s" "origin: $SRC containerPolicy" "the PC now follows $SRC, and its images must pass the policy"
expect "$s" "staged: [^ ]*tgos\.[0-9.]+ $SRC" "TGOS waits for the next start"
expect "$s" "rule for $NS: \[\{\"type\": \"sigstoreSigned\"" "TGOS's rule is in /etc"
expect "$s" "keys: 2 " "both of TGOS's keys are in /etc"

step "the first download is checked: with other keys in place of TGOS's, the same switch is refused"
o=$(gssh 'set -e; sudo rpm-ostree cleanup -p >/dev/null; d=$(mktemp -d); cd $d; head -c 32 /dev/urandom | base64 > p
  skopeo generate-sigstore-key --output-prefix other --passphrase-file p >/dev/null
  sudo cp /etc/pki/containers/tgos-updates.pub /etc/pki/containers/tgos-updates-backup.pub $d/
  sudo cp other.pub /etc/pki/containers/tgos-updates.pub; sudo cp other.pub /etc/pki/containers/tgos-updates-backup.pub
  rc=0; sudo env CONTAINERS_POLICY_JSON=/etc/containers/policy.json bootc switch --enforce-container-sigpolicy '"$SRC"' >$d/out 2>&1 || rc=$?
  echo rc=$rc; grep -iE "signature|rejected|denied" $d/out | head -5; tail -3 $d/out
  sudo cp $d/tgos-updates.pub $d/tgos-updates-backup.pub /etc/pki/containers/; rm -rf $d' 2>&1); echo "$o"
s=$(state); echo "$s"
expect "$o" "^rc=[1-9]" "the image is refused"
expect "$o" "[Ss]ignature|rejected" "refused because of its signature, not for another reason (the lines above)"
expect "$s" "staged: None" "nothing waits for the next start"
o=$(run_script --yes); echo "$o"
s=$(state); echo "$s"
expect "$o" "^rc=0$" "with TGOS's keys back, the program switches again"
expect "$s" "staged: [^ ]*tgos\.[0-9.]+ $SRC" "TGOS waits for the next start"

step "guide §2.1 step 4: restart"
reboot_wait
s=$(state); echo "$s"
expect "$s" "running: [^ ]*tgos\.[0-9.]+ \| origin: $SRC containerPolicy" "TGOS runs and follows $SRC under the policy"
expect "$s" "tgos status: exit 3" "the verdict: met on a virtual TPM"
o=$(gssh 'set +e; tgos mode status 2>&1 | head -1; sudo test -f /boot/efi/TGOS-KERNEL-KEY.cer && echo "key file: present" || echo "key file: absent"
  sudo journalctl -b -u tgos-update-rule.service --no-pager -o cat | tail -3
  r=/usr/share/tgos/update-rules.json; sudo python3 -I -c "import json; w = json.load(open(\"$r\")); h = json.load(open(\"/etc/containers/policy.json\"))[\"transports\"][\"docker\"]; print(\"update rule:\", \"in force\" if all(h.get(k) == v for k, v in w.items()) else \"MISSING\")"; true' 2>&1); echo "$o"
expect "$o" "^Current boot: protected" "the start is Protected Gaming Mode"
# The key file is written at the start from 0.1.8 on (sync_key_file); 0.1.7 has only the installer's copy, and this PC had no TGOS installer.
case "$s" in *tgos.0.1.[0-7]\ *) echo "(the key file is not judged: the published TGOS is older than 0.1.8)" ;;
  *) expect "$o" "^key file: present" "TGOS wrote the kernel key's file at its first start" ;; esac
# The program writes the rule for tested versions only. A version whose developer builds have a key of their own (D-360) adds the two rules for those at its first start, and changes nothing else.
expect "$o" "updates are accepted only with TGOS's signature|missing or different for $NS/tgos-dev, $NS/tgos-nvidia-dev\)" "TGOS's own unit found the program's rule right"
expect "$o" "update rule: in force" "the rule is in force after the restart"
o=$(run_script --dry-run); echo "$o"
expect "$o" "already follows TGOS" "a second run says that this PC follows TGOS already"
expect "$o" "^rc=1$" "and stops"

step "back to Bazzite, as the program's last line says: bootc rollback, restart"
gssh 'sudo bootc rollback 2>&1 | tail -1' 2>&1
reboot_wait
s=$(state); echo "$s"
expect "$s" "running: 45\.[0-9]+ \| origin: ghcr\.io/ublue-os/bazzite[@:]" "the stock Bazzite runs again"
"$REPO/lab/vm-stop.sh" "$VM" 2>&1 | tail -1
} 2>&1 | tee "$EV/bazzite-switch.txt" || echo "+++ FAILED: the test stopped early (see above)" | tee -a "$EV/bazzite-switch.txt"
if grep -q "^+++ FAILED" "$EV/bazzite-switch.txt"; then echo "RESULT: FAIL" | tee -a "$EV/bazzite-switch.txt"; exit 1; fi
echo "RESULT: PASS ($(grep -c '^+++ ok' "$EV/bazzite-switch.txt") checks)" | tee -a "$EV/bazzite-switch.txt"
