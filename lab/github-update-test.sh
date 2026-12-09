#!/usr/bin/env bash
# The real way of updates, after a version was published on GitHub (VIRTUAL lab, but GitHub's real registry and the real key): a system installed from the previous version's ISO
# changes once to the published address, gets the new version from GitHub, and from then on accepts only images signed with one of TGOS's keys.
#
#   lab/github-update-test.sh OLD-UNATTENDED-ISO
#
# Uses the VM tgos-iso, which is deleted and installed again. Needs internet access and public packages on ghcr.io.
# Evidence: evidence/M5/VERSION/github-update/ (the installation of the old version) and evidence/M5/VERSION/github-update.txt.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need python3 curl skopeo
OLD_ISO="${1:?usage: github-update-test.sh OLD-UNATTENDED-ISO}"
[[ -f "$OLD_ISO" ]] || die "no ISO $OLD_ISO"
VER=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$REPO/src/tgos/__init__.py")
SRC=$(python3 -I -c 'import json, sys; s = json.load(open(sys.argv[1])); print(s["desktop"] + ":" + s["tag"])' "$REPO/data/update-source.json")
VM=tgos-iso
EV="$REPO/evidence/M5/$VER"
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
  gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
}

mkdir -p "$EV/github-update"
{
step "the published images, read without a login as a PC does"
for n in tgos tgos-nvidia; do
  r="${SRC%/*}/$n"
  echo "$r: stable $(skopeo inspect --no-creds --no-tags --format '{{.Digest}} {{index .Labels "io.tgos.version"}}' "docker://$r:stable" 2>&1 | tail -1)"
done
echo "tested: $(python3 -I "$REPO/tools/tested-images.py" show "$VER" tgos)"

step "installation of the previous version from its ISO"
EV="$EV/github-update" "$REPO/lab/image-install-test.sh" "$OLD_ISO" >/dev/null 2>&1 || die "the installation of the old version failed (see $EV/github-update)"
"$REPO/lab/vm-start.sh" "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
for p in $(pgrep -f "process=tgos-$VM"); do echo -900 >"/proc/$p/oom_score_adj"; done
state

step "once: bootc switch to the published address (the old version does not know TGOS's key yet: this download is protected by HTTPS only)"
gssh "sudo bootc switch --enforce-container-sigpolicy $SRC 2>&1 | tail -4; echo rc=\${PIPESTATUS[0]}"
state
step "restart into the new version"
reboot_wait
state

step "from now on: the helper sets the address again, an update finds nothing new"
gssh "yes | ujust tgos-updates 2>&1 | tail -3; sudo bootc upgrade 2>&1 | tail -3; echo rc=\${PIPESTATUS[0]}"
state

step "a signature by another key is refused"
gssh 'set -e; d=$(mktemp -d); cd $d; head -c 32 /dev/urandom | base64 > p; skopeo generate-sigstore-key --output-prefix other --passphrase-file p >/dev/null
  sudo cp /etc/pki/containers/tgos-updates.pub /etc/pki/containers/tgos-updates-backup.pub $d/
  sudo cp other.pub /etc/pki/containers/tgos-updates.pub; sudo cp other.pub /etc/pki/containers/tgos-updates-backup.pub
  sudo bootc switch --enforce-container-sigpolicy '"${SRC%:*}:$VER"' 2>&1 | tail -3; echo rc=${PIPESTATUS[0]}
  sudo cp $d/tgos-updates.pub $d/tgos-updates-backup.pub /etc/pki/containers/; rm -rf $d
  echo "staged after refusal: $(sudo bootc status --format=json | python3 -c "import json, sys; print(json.load(sys.stdin)[\"status\"].get(\"staged\"))")"' 2>&1

step "hold this version: the PC follows :$VER instead of :stable"
gssh "yes | ujust tgos-updates hold 2>&1 | tail -2"
state
gssh "yes | ujust tgos-updates 2>&1 | tail -1"

step "Bazzite's updater (uupd), started by hand"
gssh 'sudo systemctl start uupd-manual.service; sudo journalctl -b -u uupd-manual.service --no-pager -o cat | tail -8' 2>&1
state
"$REPO/lab/vm-stop.sh" "$VM" 2>&1 | tail -1
} 2>&1 | tee "$EV/github-update.txt"
