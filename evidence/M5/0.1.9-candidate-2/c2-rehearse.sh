#!/usr/bin/bash
# 0.1.9 candidate 2: a rehearsal of release-all.sh's steps 3, 4 and 5 by hand (as release-all.sh calls them), on candidate 2's images
# tagged :0.1.9-c2, from candidate 2's worktree, with the evidence in the ...-candidate-2 folders; then the hand-off's checks on tgos-iso.
# release/tested-images.json is not written. VIRTUAL.
export HOME=/root; set -u
REPO=/srv/tgos-lab/work/rel019c2-run2-src; cd $REPO && source lab/lib.sh; set +e
L="$REPO/lab"; VM=tgos-iso; C=0.1.9-candidate-2; OUTISO=$LAB_IMAGES/tgos-c2; M5="$REPO/evidence/M5/$C"
export LAB_MEM_RESERVE_MB=${LAB_MEM_RESERVE_MB:-17600}
log "=== rehearsal (candidate 2): 3. ISOs"
mkdir -p $OUTISO; EVID="$REPO/evidence/M4/$C/iso" "$L/image-iso.sh" --iso --iso-unattended --image "localhost/tgos:0.1.9-c2" --out $OUTISO; echo "image-iso exit $?"
ls -la $OUTISO
log "=== rehearsal (candidate 2): 4. installation"
ISO=$(ls -t $OUTISO/*-tgos.0.1.9-x86_64-LAB-unattended.iso | head -1); echo "ISO: $ISO"
EV="$M5/iso" "$L/image-install-test.sh" "$ISO"; echo "image-install-test exit $?"
python3 -I - "$M5/iso" <<'EOF' | tee "$M5/iso/judged-install.txt"
import json, pathlib, re, sys
d = pathlib.Path(sys.argv[1])
doc = lambda n: json.loads((t := (d / n).read_text())[t.index("{"):])
st, at = doc("tgos-iso-status.json"), doc("tgos-iso-attest.json")
local, r = st["verdict"]["state"], at["result"]
remote = r["verdicts"]["eac_linux_v2_platform_requirements"]["state"]
log = (d / "tgos-iso-install.txt").read_text(errors="replace")
german = 'LANG="de_DE.UTF-8"' in log
src = json.loads((d.parents[3] / "data" / "update-source.json").read_text())
want = f"update source: {src['desktop']}:{src['tag']} | transport: registry | signature: containerPolicy |"
signed = want in log and f'"{src["namespace"]}": [{{"type": "sigstoreSigned", "keyPaths": {json.dumps(src["keys"])}' in log
keyfile = "TGOS: the kernel key is on the EFI partition as TGOS-KERNEL-KEY.cer" in log
clock = re.search(r"^TGOS: the chip says .* now, as the new system expects it$", log, re.M) is not None
ok = local == remote == "met_on_virtual_tpm" and at.get("agent_check") == "authenticated" and r["boot"]["mode"] == "protected" and german and signed \
     and keyfile and clock
print(f"installed system: local {local}, remote {remote} ({at.get('agent_check')}), measured mode {r['boot']['mode']}, "
      f"system language {'German' if german else 'NOT German'}, updates {'signed, from ' + src['desktop'] if signed else 'NOT from the signed source'}, "
      f"key file {'on the EFI partition' if keyfile else 'NOT written by the installer'}, "
      f"clock chip {'as the new system expects it' if clock else 'NOT set as the new system expects it'}")
print("RESULT: PASS" if ok else "RESULT: FAIL")
EOF
python3 -I "$L/release_judge.py" deployments --to 0.1.9 --need tgos=2 --need tgos-nvidia=1 \
  "$M5/deployments-update.json" "$M5/iso/deployments.json" "$M5/deployments-nvidia.json" | tee "$M5/deployments.txt"
log "=== rehearsal (candidate 2): 5. Proton and dashboard on the installed system"
gssh() { "$L/vm-ssh.sh" "$VM" "$@"; }
"$L/vm-start.sh" "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
gssh 'timeout 300 systemctl is-system-running --wait' || true
"$L/proton-test.sh" "$VM" "$REPO/evidence/M7/proton-tgos-$C" | tail -1
"$L/dashboard-shots.sh" "$VM" "$REPO/evidence/dashboard/screens/tgos-$C-protected" >/dev/null 2>&1
OLD=$(gssh 'cat /proc/sys/kernel/random/boot_id')
gssh 'sudo tgos mode general --reboot' >/dev/null 2>&1 || true
for _ in $(seq 1 90); do sleep 5; NEW=$(gssh 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null || true); [[ -n "$NEW" && "$NEW" != "$OLD" ]] && break; done
gssh 'timeout 300 systemctl is-system-running --wait' || true
"$L/proton-test.sh" "$VM" "$REPO/evidence/M7/proton-tgos-$C" | tail -1
"$L/dashboard-shots.sh" "$VM" "$REPO/evidence/dashboard/screens/tgos-$C-general" >/dev/null 2>&1
"$L/vm-stop.sh" "$VM" 2>&1 | tail -1
for m in protected general; do
  n=$(find "$REPO/evidence/dashboard/screens/tgos-$C-$m" -name '*.png' | wc -l); echo "dashboard pictures in $m mode: $n (expected 16)"
  python3 -I -c 'import json,sys; d=json.load(open(sys.argv[1])); print(sys.argv[2], "Proton:", "ok" if d["ok"] and d["mode"]==sys.argv[2] else ("FAIL", d["mode"], d["ok"]))' \
    "$REPO/evidence/M7/proton-tgos-$C/$m.json" "$m"
done
log "=== rehearsal (candidate 2): the hand-off's checks on tgos-iso"
EV=/srv/tgos-lab/work/rel019c2-checks-iso /srv/tgos-lab/run/iso-checks.sh; echo "iso-checks exit $?"
log "##### rehearsal (candidate 2) done"
