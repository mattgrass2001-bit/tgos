#!/usr/bin/env bash
# A whole TGOS release in the lab, without a person (VIRTUAL). Stops at the first failed step.
#
#   lab/release-all.sh --from SNAPSHOT [--start-at STEP]
#
#   --from SNAPSHOT    snapshot of tgos-dev with the previous version, e.g. m6-protected-0.1.2 (needed for steps 1 and 2)
#   --start-at STEP    continue an interrupted release of the same version at step 2, 3, 4 or 5
#
# The version comes from src/tgos/__init__.py. Steps, with their evidence:
#   1. lab/release-build.sh        unit tests, both images, bit-identical rebuild, signed publication   evidence/M4/VERSION
#   2. lab/release-test.sh         update, refusal, rollback, an update that does not come up, enforcement,
#                                  security suite, leaving TGOS and coming back, NVIDIA image (VM tgos-dev) evidence/M5/VERSION, M6/
#   3. lab/image-iso.sh            installer ISO and lab-only unattended ISO, every RPM verified         evidence/M4/VERSION/iso
#   4. lab/image-install-test.sh   installation from the unattended ISO with the real MokManager step
#                                  (VM tgos-iso is deleted and installed again)                          evidence/M5/VERSION/iso
#   5. on that installation, in Protected Gaming Mode and in General mode: lab/proton-test.sh and
#      lab/dashboard-shots.sh                                                                            evidence/M7, evidence/dashboard
#   6. release/tested-images.json: the digests of both images, now that everything has passed. GitHub publishes exactly these
#      (.github/workflows/image.yml). The installer ISO contains the same image.
# Takes about 90 minutes and stays within the lab's 8 GB. Nothing else may need much memory in the lab at the same time.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need python3
FROM=""; START=1
while [[ $# -gt 0 ]]; do
  case "$1" in
    --from) FROM="${2:?}"; shift 2 ;;
    --start-at) START="${2:?}"; shift 2 ;;
    *) sed -n '2,20p' "$0"; exit 2 ;;
  esac
done
[[ "$START" =~ ^[1-5]$ ]] || die "--start-at takes a step from 1 to 5"
(( START > 2 )) || [[ -n "$FROM" ]] || die "--from SNAPSHOT is needed for steps 1 and 2"
VER=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$REPO/src/tgos/__init__.py")
export PYTHONDONTWRITEBYTECODE=1
L="$REPO/lab"; VM=tgos-iso

if (( START <= 1 )); then
  log "=== TGOS $VER: 1. build"
  "$L/image-update-test.sh" registry
  "$L/release-build.sh"
fi
if (( START <= 2 )); then
  log "=== TGOS $VER: 2. release test"
  "$L/release-test.sh" "$VER" --from "$FROM"
fi
if (( START <= 3 )); then
  log "=== TGOS $VER: 3. ISOs"
  EVID="$REPO/evidence/M4/$VER/iso" "$L/image-iso.sh" --iso --iso-unattended --image "localhost/tgos:$VER"
fi
if (( START <= 4 )); then
  log "=== TGOS $VER: 4. installation"
  ISO=$(ls -t "$LAB_IMAGES"/tgos/*-tgos."$VER"-x86_64-LAB-unattended.iso | head -1)
  EV="$REPO/evidence/M5/$VER/iso" "$L/image-install-test.sh" "$ISO"
fi
python3 -I - "$REPO/evidence/M5/$VER/iso" <<'EOF' | tee "$REPO/evidence/M5/$VER/iso/judged-install.txt"
import json, pathlib, sys
d = pathlib.Path(sys.argv[1])
doc = lambda n: json.loads((t := (d / n).read_text())[t.index("{"):])
st, at = doc("tgos-iso-status.json"), doc("tgos-iso-attest.json")
local, r = st["verdict"]["state"], at["result"]
remote = r["verdicts"]["eac_linux_v2_platform_requirements"]["state"]
log = (d / "tgos-iso-install.txt").read_text(errors="replace")
german = 'LANG="de_DE.UTF-8"' in log                      # the unattended ISO installs in German on purpose (unattended-lab.ks.in)
src = json.loads((d.parents[3] / "data" / "update-source.json").read_text())
want = f"update source: {src['desktop']}:{src['tag']} | transport: registry | signature: containerPolicy |"
signed = want in log and f'"{src["desktop"]}": [{{"type": "sigstoreSigned", "keyPaths": {json.dumps(src["keys"])}' in log
ok = local == remote == "met_on_virtual_tpm" and at.get("agent_check") == "authenticated" and r["boot"]["mode"] == "protected" and german and signed
print(f"installed system: local {local}, remote {remote} ({at.get('agent_check')}), measured mode {r['boot']['mode']}, "
      f"system language {'German' if german else 'NOT German: the test must run in another language than English'}, "
      f"updates {'signed, from ' + src['desktop'] if signed else 'NOT from the signed source'}")
print("RESULT: PASS" if ok else "RESULT: FAIL")
sys.exit(0 if ok else 1)
EOF

log "=== TGOS $VER: 5. Proton and dashboard on the installed system"
gssh() { "$L/vm-ssh.sh" "$VM" "$@"; }
"$L/vm-start.sh" "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
gssh 'timeout 300 systemctl is-system-running --wait' || true
"$L/proton-test.sh" "$VM" "$REPO/evidence/M7/proton-tgos-$VER" | tail -1
"$L/dashboard-shots.sh" "$VM" "$REPO/evidence/dashboard/screens/tgos-$VER-protected" >/dev/null 2>&1
OLD=$(gssh 'cat /proc/sys/kernel/random/boot_id')
gssh 'sudo tgos mode general --reboot' >/dev/null 2>&1 || true
for _ in $(seq 1 90); do
  sleep 5
  NEW=$(gssh 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null || true)
  [[ -n "$NEW" && "$NEW" != "$OLD" ]] && break
done
gssh 'timeout 300 systemctl is-system-running --wait' || true
"$L/proton-test.sh" "$VM" "$REPO/evidence/M7/proton-tgos-$VER" | tail -1
"$L/dashboard-shots.sh" "$VM" "$REPO/evidence/dashboard/screens/tgos-$VER-general" >/dev/null 2>&1
"$L/vm-stop.sh" "$VM" 2>&1 | tail -1
for m in protected general; do
  n=$(find "$REPO/evidence/dashboard/screens/tgos-$VER-$m" -name '*.png' | wc -l)
  (( n == 16 )) || die "dashboard pictures in $m mode: $n, expected 16"
  python3 -I -c 'import json,sys; d=json.load(open(sys.argv[1])); assert d["ok"] and d["mode"]==sys.argv[2], (d["mode"], d["ok"])' \
    "$REPO/evidence/M7/proton-tgos-$VER/$m.json" "$m" || die "the Proton test did not pass in $m mode"
done

log "=== TGOS $VER: 6. the digests for GitHub"
OCI="$LAB_ROOT/build/oci-release"; rm -rf "$OCI"; mkdir -p "$OCI"; args=()
for n in tgos tgos-nvidia; do
  skopeo copy --quiet "containers-storage:localhost/$n:$VER" "oci:$OCI/$n:$VER"
  args+=("$n=$(python3 -I -c 'import json, sys; print(json.load(open(sys.argv[1]))["manifests"][0]["digest"])' "$OCI/$n/index.json")")
done
rm -rf "$OCI"
grep -q "installed image: ${args[0]#tgos=}\$" "$REPO/evidence/M5/$VER/iso/tgos-iso-install.txt" || die "the image in the installer is not the one that would be published (${args[0]})"
python3 -I "$REPO/tools/tested-images.py" add "$VER" "${args[@]}" || die "release/tested-images.json was not written"
printf '%s\n' "${args[@]}"
log "=== TGOS $VER: every step passed"
