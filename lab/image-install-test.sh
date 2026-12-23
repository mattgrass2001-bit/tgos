#!/usr/bin/env bash
# M5 installer test (VIRTUAL lab): unattended installation of the LAB ISO onto an empty disk with Secure Boot on,
# then the REAL first-boot flow a user goes through: shim's MokManager asks to enroll the Universal Blue kernel key the
# installer queued (interactive.ks %post, password "universalblue"); this test confirms it over the serial console,
# then checks that the installed TGOS boots Protected Gaming Mode and attests.
#
#   lab/image-install-test.sh [--firstboot-only] [ISO]   (default ISO: newest *-LAB-unattended.iso)
#     --firstboot-only   skip the installation (the VM disk already holds a fresh installation) and continue at the
#                        first boot from disk (MokManager)
#
# Evidence: $EV (default evidence/M5)/tgos-iso-install.txt, tgos-iso-mokmanager.serial, tgos-iso-status.json, tgos-iso-attest.json,
# deployments.json (tools/deployments.py read on the installed system: K-11's digest, D-115, E-284).
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need python3 curl
VM=tgos-iso
EV="${EV:-$REPO/evidence/M5}"              # e.g. EV=$REPO/evidence/M5/0.1.2/iso
mkdir -p "$EV"
FIRSTBOOT_ONLY=0
[[ "${1:-}" == "--firstboot-only" ]] && { FIRSTBOOT_ONLY=1; shift; }
ISO="${1:-$(ls -t "$LAB_IMAGES"/tgos/*-LAB-unattended.iso 2>/dev/null | head -1)}"
[[ -f "$ISO" ]] || die "no LAB unattended ISO (run lab/image-iso.sh --iso-unattended)"
gssh() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
running() { pgrep -f "process=tgos-$VM" >/dev/null; }
wait_ssh() {
  local t0=$SECONDS
  while (( SECONDS - t0 < $1 )); do gssh true >/dev/null 2>&1 && { echo "ssh up after $((SECONDS - t0))s"; return 0; }; sleep 5; done
  echo "ssh did not come up within $1s"; return 1
}

{
step "installer media: $ISO ($(du -h "$ISO" | cut -f1)), sha256 $(cut -d' ' -f1 "$ISO.sha256" 2>/dev/null || echo n/a)"
if (( ! FIRSTBOOT_ONLY )); then
if [[ -d "$(vm_dir "$VM")" ]]; then
  running && "$REPO/lab/vm-stop.sh" "$VM" --force >/dev/null 2>&1
  rm -rf "$(vm_dir "$VM")"
fi
"$REPO/lab/vm-create.sh" "$VM" --size 64G --mem 6144 --cpus 4

step "unattended installation (Secure Boot ON, Microsoft keys only, no MOK pre-enrolled; vTPM; vIOMMU)"
t0=$SECONDS
"$REPO/lab/vm-start.sh" "$VM" --sb on --tpm on --iommu on --cdrom "$ISO"
while running && (( SECONDS - t0 < 3600 )); do sleep 10; done
if running; then echo "installer still running after 60 min - aborting"; "$REPO/lab/vm-stop.sh" "$VM" --force; exit 1; fi
echo "installer powered the VM off after $((SECONDS - t0))s"
sed 's/\x1b\[[0-9;?]*[A-Za-z]//g' "$(vm_dir "$VM")/logs/serial.log" | tr -d '\r' \
  | grep -a -E -i 'TGOS:|kickstart|Installation complete|error|Traceback' | tail -15 || true
fi   # FIRSTBOOT_ONLY

step "first boot from disk: shim -> MokManager (queued Universal Blue key), confirmed over the serial console"
"$REPO/lab/vm-start.sh" "$VM" --sb on --tpm on --iommu on
python3 "$REPO/lab/mokmanager-enroll.py" "$VM" --timeout 600 --transcript "$EV/tgos-iso-mokmanager.serial" \
  || { echo "MokManager step failed"; tail -c 3000 "$(vm_dir "$VM")/logs/serial.log" | sed 's/\x1b\[[0-9;?]*[A-Za-z]//g' | tr -d '\r' | tail -20; }

step "installed system: wait for SSH (Bazzite's first boot may reboot once for hardware kargs)"
wait_ssh 900 || { tail -c 4000 "$(vm_dir "$VM")/logs/serial.log" | sed 's/\x1b\[[0-9;?]*[A-Za-z]//g' | tr -d '\r' | tail -25; exit 1; }
# The services of the first start are part of what is read below, and that restart may come after ssh is up: until the end of the start, again when the connection breaks off.
for _ in 1 2 3; do
  state=$(timeout 700 "$REPO/lab/vm-ssh.sh" "$VM" 'timeout 600 systemctl is-system-running --wait' </dev/null 2>/dev/null) || true
  [[ ! "$state" =~ ^(running|degraded|maintenance)$ ]] || break
  sleep 5; wait_ssh 900 || exit 1; state="not over: ${state:-no answer}"
done
echo "the installed system's start: $state"; [[ "$state" != "not over"* ]] || exit 1

step "what the installer produced"
gssh 'set +e
  echo "--- /proc/cmdline"; cat /proc/cmdline
  echo "--- lockdown $(cat /sys/kernel/security/lockdown) | kexec_load_disabled=$(cat /proc/sys/kernel/kexec_load_disabled) | iommu groups $(ls /sys/kernel/iommu_groups | wc -l): $(cat /sys/kernel/iommu_groups/*/type | sort | uniq -c | tr "\n" " ")"
  echo "--- mokutil --sb-state: $(mokutil --sb-state | tr "\n" " ")"
  echo "--- enrolled MOKs:"; mokutil --list-enrolled | grep -E "Subject:|SHA1 Fingerprint" | sed "s/^ *//"
  echo "--- language: $(tr "\n" " " </etc/locale.conf) keyboard: $(tr "\n" " " </etc/vconsole.conf) time zone: $(timedatectl show -p Timezone --value)"
  echo "--- failed services: $(systemctl --failed --no-legend --plain | cut -d" " -f1 | tr "\n" " ")"
  echo "--- installer logs"; sudo cat /root/tgos-ks-mok.log 2>/dev/null | tail -5; sudo tail -3 /root/tgos-ks-bootentries.log 2>/dev/null; sudo cat /root/tgos-install-report.txt 2>/dev/null | head -30
  echo "--- the clock chip (installer log)"; sudo cat /root/tgos-ks-clock.log 2>&1
  echo "--- the key file (installer log)"; sudo cat /root/tgos-ks-key-file.log 2>&1
  echo "--- the key file now"; sudo ls -l /boot/efi/TGOS-KERNEL-KEY.cer 2>&1; sudo cmp /etc/pki/akmods/certs/akmods-ublue.der /boot/efi/TGOS-KERNEL-KEY.cer 2>&1 && echo "TGOS-KERNEL-KEY.cer is the kernel key"
  echo "--- tgos mode status"; tgos mode status
  echo "--- bootc status"; sudo bootc status 2>&1 | head -20' 2>&1

step "the installed deployment for K-11 (tools/deployments.py read)"
"$REPO/lab/record-deployments.sh" "$VM" "$EV/deployments.json" || echo "the read failed (exit $?): see $EV/deployments.json"

step "where the installed system gets its updates from"
gssh 'sudo tail -2 /root/tgos-ks-update-source.log; sudo bootc status --format=json' >"$EV/tgos-iso-bootc-status.txt" 2>&1
python3 -I - "$EV/tgos-iso-bootc-status.txt" <<'EOF'
import json, sys
raw = open(sys.argv[1]).read()
print(raw[:raw.index("{")].strip())
d = json.loads(raw[raw.index("{"):])
i, b = d["spec"]["image"], d["status"]["booted"]["image"]
print(f"update source: {i['image']} | transport: {i['transport']} | signature: {i.get('signature')} | installed image: {b['imageDigest']}")
EOF
# A version before 0.1.6 has no update rules (lab/github-update-test.sh installs 0.1.5 first); release-all.sh still requires the rule line for its own version.
gssh "sudo python3 -I -c 'import json; r = json.load(open(\"/usr/share/tgos/update-rules.json\")); print(json.dumps({k: v for k, v in json.load(open(\"/etc/containers/policy.json\"))[\"transports\"][\"docker\"].items() if k in r}))'" \
  || echo "update rules: none in this version"

step "status + remote attestation of the installed system"
key=$(curl -fs http://127.0.0.1:8080/v1/verifier | python3 -c 'import json,sys; print(json.load(sys.stdin)["public_key"])')
rc=0; gssh "sudo tgos status --json" > "$EV/tgos-iso-status.json" 2>&1 || rc=$?; echo "tgos status rc=$rc"
flag=$(gssh "tgos attest --help 2>/dev/null | grep -q -e --allow-insecure-http" && echo --allow-insecure-http || true)
rc=0; gssh "sudo tgos attest --verifier http://10.0.2.2:8080 --verifier-key $key $flag --json" > "$EV/tgos-iso-attest.json" 2>&1 || rc=$?; echo "tgos attest rc=$rc"
python3 - "$EV/tgos-iso-attest.json" <<'EOF'
import json, sys
raw = open(sys.argv[1]).read()
try:
    d = json.loads(raw[raw.index("{"):])
except Exception as e:
    print("attestation output not parseable:", e, raw[-300:]); sys.exit(0)
r = d["result"]; v = r["verdicts"]
print("EAC v2 platform requirements:", v["eac_linux_v2_platform_requirements"]["state"], "| trust:", v["hardware_trust"],
      "| authenticated:", d.get("agent_check"), "| measured mode:", r["boot"]["mode"], "| seal:", r["boot"]["boot_seal"]["state"])
for c in r["checks"]:
    if c["status"] != "PASS":
        print(f"    {c['id']:7} {c['status']:8} {c['detail'][:150]}")
EOF
"$REPO/lab/vm-stop.sh" "$VM"
} 2>&1 | tee "$EV/tgos-iso-install.txt"
