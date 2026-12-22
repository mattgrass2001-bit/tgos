#!/usr/bin/bash
# E-242 (VIRTUAL; KI-146, D-122, E-241): system credentials on the protected and the General entry, in the lab VM tgos-dev (snapshot
# m6-protected-0.1.8, Secure Boot, software TPM), on localhost/tgos:dev built from dev 750f390 or later (systemd.import_credentials=no in
# data/protected-kargs.conf). Steps of evidence/fixes/import-credentials/README.md, "Lab case E-242":
#   5  the image: which units use system credentials
#   4a 0.1.8 -> the dev image on bootc's path (bootc switch to the lab registry, signed with the lab's update key); the entries after it
#   2  the protected entry with a credential that carries an extra unit (qemu -smbios type=11): not imported
#   3  the General entry of the same deployment with the same credential: imported, the unit ran
#   4b 0.1.8 -> the dev image on rpm-ostree's path (cowsay layered; the daily update, uupd, and TGOS's kargs step); the entries after it
export HOME=/root; cd /srv/tgos-lab/work/dev-checkout; source lab/lib.sh; set +e; set -u
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144
VM=tgos-dev; FROM=m6-protected-0.1.8; REG=registry.tgos.lab:5000; ADDR=$REG/tgos:e242; KEYS="$LAB_KEYS/image-signing"
NEW=localhost/tgos:dev; OLD=localhost/tgos:0.1.8; PROBE=tgos-cred-probe.service
UNIT=$'[Unit]\nDescription=TGOS credential probe\n[Service]\nType=oneshot\nExecStart=/usr/bin/true\n[Install]\nWantedBy=multi-user.target\n'
B64=$(printf '%s' "$UNIT" | base64 -w0)
DROPIN=$(printf '[Unit]\nWants=%s\n' "$PROBE" | base64 -w0)   # an extra unit's [Install] is not applied: a drop-in pulls it in (review F0)
CRED="-smbios type=11,value=io.systemd.credential.binary:systemd.extra-unit.$PROBE=$B64 -smbios type=11,value=io.systemd.credential.binary:systemd.unit-dropin.multi-user.target=$DROPIN"
gssh() { lab/vm-ssh.sh "$VM" "$@"; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
pass=0; fail=0; ok() { echo "+++ ok: $*"; pass=$((pass+1)); }; bad() { echo "+++ FAILED: $*"; fail=$((fail+1)); }
wait_ssh() { for _ in $(seq 60); do gssh true >/dev/null 2>&1 && return 0; sleep 5; done; return 1; }
publish() {  # IMAGE: serve it at ADDR, signed; prints the digest
  skopeo copy --quiet --dest-tls-verify=false --dest-compress-format zstd --dest-compress-level 3 \
    --sign-by-sigstore-private-key "$KEYS/tgos-lab-updates.private" --sign-passphrase-file "$KEYS/tgos-lab-updates.pass" \
    "containers-storage:$1" "docker://$ADDR" >&2 || return 1
  skopeo inspect --tls-verify=false "docker://$ADDR" | python3 -I -c 'import json, sys; print(json.load(sys.stdin)["Digest"])'
}
fresh() {  # EXTRA-QEMU-ARGS: tgos-dev from the snapshot, trusting the lab registry, without its daily timer
  lab/vm-stop.sh "$VM" >/dev/null 2>&1 || true
  lab/vm-snapshot.sh "$VM" revert "$FROM" 2>&1 | tail -1
  lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 ${1:+--extra "$1"} 2>&1 | tail -1
  gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
  VM=$VM lab/image-update-test.sh guest-trust >/dev/null 2>&1
  gssh 'sudo systemctl disable --now uupd.timer 2>&1 | tail -1; true'
}
entries() {  # one line per BLS entry and one per General entry of custom.cfg: title, ostree= path, the credentials word, tgos.mode
  gssh 'sudo python3 -I -' <<'PY' 2>&1
import glob, os, re
def g(r, s):
    m = re.search(r, s)
    return m.group(0) if m else "none"
for f in sorted(glob.glob("/boot/loader/entries/*.conf")):
    t = open(f).read()
    title = re.search(r"^title (.*)$", t, re.M).group(1)
    o = re.search(r"^options (.*)$", t, re.M)
    o = o.group(1) if o else ""
    print(f"## {os.path.basename(f)}: {title} | {g(r'ostree=[^ ]*', o)[:60]} | credentials: {g(r'systemd.import_credentials=[a-z]*', o)} | {g(r'tgos.mode=[a-z]*', o)}")
c = open("/boot/grub2/custom.cfg").read()
for m in re.finditer(r"menuentry '([^']*)'.*?\n\s*linux\s+(.*?)\n", c, re.S):
    w = m.group(2)
    print(f"GENERAL: {m.group(1)} | {g(r'ostree=[^ ]*', w)[:60]} | credentials: {g(r'systemd.import_credentials=[a-z]*', w)} | {g(r'tgos.mode=[a-z]*', w)}")
PY
}
booted_digest() { gssh 'sudo bootc status --format=json' 2>/dev/null | python3 -I -c 'import json, sys; print(json.load(sys.stdin)["status"]["booted"]["image"]["imageDigest"])' 2>/dev/null; }
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! another lab VM runs: one VM at a time"; exit 1; }
trap 'echo; echo "RESULT: FAIL (the run stopped early)"; lab/vm-stop.sh "$VM" 2>&1 | tail -1' EXIT

step "5: the image $NEW ($(podman image inspect $NEW --format '{{.Id}}' | cut -c1-12), dev $(git rev-parse --short HEAD)): units that use system credentials"
podman run --rm --network=none --entrypoint /usr/bin/sh $NEW -c 'grep -n "systemd.import_credentials" /usr/lib/bootc/kargs.d/*.toml; echo "--- files with ImportCredential, LoadCredential or SetCredential:"; grep -rlE "ImportCredential|LoadCredential|SetCredential" /usr/lib/systemd/system /usr/lib/systemd/user 2>/dev/null | sort' 2>&1 | tee /tmp/e242-units.txt
echo "--- the credential: $PROBE, base64 of $(printf '%s' "$UNIT" | wc -c) bytes: $B64"

step "4a: bootc's path: 0.1.8 -> $NEW"
fresh
lab/image-update-test.sh registry >/dev/null
D=$(publish $NEW) || { bad "cannot publish"; exit 1; }; echo "$ADDR serves $NEW: $D"
gssh "sudo bootc switch --enforce-container-sigpolicy $ADDR 2>&1 | tail -3" 2>&1
echo "--- after the switch, before the restart:"; entries
echo "--- the VM is shut down (the shutdown finalizes the switch) and started again with the credential:"
lab/vm-stop.sh "$VM" 2>&1 | tail -1

step "2: the protected entry of the new deployment, with the credential"
lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 --extra "$CRED" 2>&1 | tail -1
gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
[[ "$(booted_digest)" == "$D" ]] && ok "the VM runs $NEW ($D)" || bad "the VM does not run $NEW"
entries | tee /tmp/e242-entries-a.txt
o=$(gssh "cat /proc/cmdline; echo; echo \"notices: \$(sudo journalctl -b -o cat --no-pager | grep -ci 'skipping importing of credentials')\"; sudo journalctl -b -o short-monotonic --no-pager | grep -i 'credential' | head -8
  echo \"--- systemctl status $PROBE:\"; systemctl status $PROBE --no-pager 2>&1 | head -4
  echo \"--- generator.early: \$(ls /run/systemd/generator.early/ 2>&1 | tr \"\\n\" \" \")\"
  echo \"--- /run/credentials/@system:\"; sudo ls -la /run/credentials/@system/ 2>&1
  sudo tgos status --json 2>/dev/null | python3 -I -c 'import json,sys; d=json.load(sys.stdin); [print(\"check\", c[\"id\"], c[\"status\"], c[\"detail\"][:200]) for c in d[\"checks\"] if c[\"id\"] in (\"K-6\",\"PM-1\",\"PM-2\")]; print(\"verdict\", d[\"verdict\"][\"state\"])'" 2>&1); echo "$o"
grep -q "systemd.import_credentials=no" <<<"$(head -1 <<<"$o")" && ok "2: /proc/cmdline has systemd.import_credentials=no" || bad "2: no systemd.import_credentials=no on the command line"
grep -q "tgos.mode=protected" <<<"$(head -1 <<<"$o")" && ok "2: a protected boot" || bad "2: not a protected boot"
n=$(sed -n 's/^notices: \([0-9]*\)$/\1/p' <<<"$o"); [[ "${n:-0}" -ge 1 ]] && ok "2: systemd's notice 'skipping importing of credentials' ($n times)" || bad "2: no notice"
grep -q "could not be found" <<<"$o" && ok "2: $PROBE is not found" || bad "2: $PROBE exists"
grep -qE "systemd.extra-unit|systemd.unit-dropin" <<<"$(sed -n '/^--- \/run\/credentials/,/^check/p' <<<"$o")" && bad "2: an extra-unit or unit-dropin credential in /run/credentials/@system" || ok "2: no systemd.extra-unit.* or systemd.unit-dropin.* in /run/credentials/@system"
grep -q "^check K-6 pass" <<<"$o" && ok "2: K-6 passes" || bad "2: K-6 does not pass"

step "3: the General entry of the same deployment, with the same credential (GRUB's next_entry=tgos-general-0; the qemu process keeps -smbios)"
gssh 'sudo mount -o remount,rw /boot && sudo grub2-editenv - set next_entry=tgos-general-0; sudo mount -o remount,ro /boot; sudo systemctl reboot' >/dev/null 2>&1; sleep 15; wait_ssh || { bad "no ssh after the restart"; exit 1; }
gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
o=$(gssh "cat /proc/cmdline; echo; echo \"notices: \$(sudo journalctl -b -o cat --no-pager | grep -ci 'skipping importing of credentials')\"
  echo \"--- systemctl status $PROBE:\"; systemctl status $PROBE --no-pager 2>&1 | head -6; sudo journalctl -b -u $PROBE -o short-monotonic --no-pager | tail -3
  echo \"--- /run/credentials/@system:\"; sudo ls -la /run/credentials/@system/ 2>&1" 2>&1); echo "$o"
grep -q "tgos.mode=general" <<<"$(head -1 <<<"$o")" && ok "3: a General boot" || bad "3: not a General boot"
grep -q "systemd.import_credentials" <<<"$(head -1 <<<"$o")" && bad "3: systemd.import_credentials on the General command line" || ok "3: no systemd.import_credentials on the command line"
n=$(sed -n 's/^notices: \([0-9]*\)$/\1/p' <<<"$o"); [[ "${n:-1}" == 0 ]] && ok "3: no 'skipping importing' notice" || bad "3: the notice is there ($n)"
grep -qE "Loaded: loaded" <<<"$o" && grep -qE "Finished $PROBE|status=0/SUCCESS" <<<"$o" && ok "3: $PROBE exists and ran" || bad "3: $PROBE did not run"
grep -q "systemd.extra-unit.$PROBE" <<<"$(sed -n '/^--- \/run\/credentials/,$p' <<<"$o")" && ok "3: /run/credentials/@system/systemd.extra-unit.$PROBE exists" || bad "3: no such credential file"
lab/vm-stop.sh "$VM" 2>&1 | tail -1

step "4b: rpm-ostree's path: 0.1.8 follows $ADDR, cowsay layered; the daily update loads $NEW"
fresh
DO=$(publish $OLD) || { bad "cannot publish $OLD"; exit 1; }; echo "$ADDR serves $OLD: $DO"
gssh "sudo bootc switch --enforce-container-sigpolicy $ADDR 2>&1 | tail -2" 2>&1
gssh 'sudo systemctl reboot' >/dev/null 2>&1; sleep 15; wait_ssh || { bad "no ssh"; exit 1; }
gssh 'timeout 300 systemctl is-system-running --wait; sudo rpm-ostree install cowsay 2>&1 | tail -2' 2>&1
gssh 'sudo systemctl reboot' >/dev/null 2>&1; sleep 15; wait_ssh || { bad "no ssh"; exit 1; }
o=$(gssh 'timeout 300 systemctl is-system-running --wait; rpm -q cowsay; rpm-ostree status --booted | grep -E "LayeredPackages|Digest"' 2>&1); echo "$o"
grep -q "^cowsay-" <<<"$o" && grep -q "LayeredPackages:.*cowsay" <<<"$o" && grep -qF "${DO#sha256:}" <<<"$o" && ok "4b: 0.1.8 from $ADDR runs with cowsay layered" || bad "4b: cowsay is not layered on 0.1.8 from $ADDR"
D2=$(publish $NEW) || { bad "cannot publish"; exit 1; }; echo "$ADDR serves $NEW: $D2"
o=$(gssh 'sudo timeout 1800 systemctl start uupd.service; echo "uupd.service: exit $?"; sudo journalctl -b -u uupd.service -o cat --no-pager | grep -E "rpm-ostree fallback|kernel parameters" | cut -c1-300 | tail -6; rpm-ostree status | grep -E "staged|Version|LayeredPackages" | head -8' 2>&1); echo "$o"
grep -q "Using rpm-ostree fallback as system driver" <<<"$o" && ok "4b: uupd took rpm-ostree's path" || bad "4b: no 'Using rpm-ostree fallback as system driver'"
grep -q "kernel parameters.*systemd.import_credentials=no" <<<"$o" && ok "4b: tgos-update-kargs named +systemd.import_credentials=no" || bad "4b: tgos-update-kargs did not name the word"
gssh 'sudo systemctl reboot' >/dev/null 2>&1; sleep 15; wait_ssh || { bad "no ssh"; exit 1; }
o=$(gssh 'timeout 300 systemctl is-system-running --wait; rpm-ostree status --booted | grep -E "LayeredPackages|Digest|Version"; cat /proc/cmdline' 2>&1); echo "$o"
grep -qF "${D2#sha256:}" <<<"$o" && grep -q "LayeredPackages:.*cowsay" <<<"$o" && ok "4b: the dev image runs, cowsay still layered" || bad "4b: not the dev image with cowsay"
grep -q "systemd.import_credentials=no" <<<"$o" && ok "4b: the protected boot's command line has systemd.import_credentials=no" || bad "4b: no word on the command line"
entries | tee /tmp/e242-entries-b.txt
for f in /tmp/e242-entries-a.txt:4a /tmp/e242-entries-b.txt:4b; do
  e=${f%%:*}; w=${f##*:}
  grep -q "(ostree:0).*credentials: systemd.import_credentials=no.*tgos.mode=protected" "$e" && ok "$w: the new protected entry (ostree:0) has systemd.import_credentials=no" || bad "$w: the new protected entry lacks it"
  b=$(grep "(ostree:0) |" "$e" | grep -o "ostree=[^ |]*" | head -1); g=$(grep "^GENERAL: .*(ostree:0) - General" "$e")
  echo "--- $w: protected (ostree:0) $b; its General line: $g"
  [[ -n "$g" && -n "$b" ]] && grep -qF "$b" <<<"$g" && grep -q "credentials: none" <<<"$g" && grep -q "tgos.mode=general" <<<"$g" \
    && ok "$w: the new deployment's General entry (same ostree= path) has no systemd.import_credentials" || bad "$w: the new deployment's General entry is missing, stale, or has the word"
done
trap - EXIT
echo; echo "RESULT: $( ((fail == 0)) && echo PASS || echo FAIL) ($pass passed, $fail failed)"
cp /tmp/e242-units.txt /tmp/e242-entries-a.txt /tmp/e242-entries-b.txt /srv/tgos-lab/work/ 2>/dev/null
lab/vm-stop.sh "$VM" 2>&1 | tail -1
echo "##### e242 done $(date -u +%T)"
