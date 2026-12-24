#!/usr/bin/env bash
# A whole TGOS release in the lab, without a person (VIRTUAL). Stops at the first failed step.
#
#   lab/release-all.sh --from SNAPSHOT [--start-at STEP] [--stages LIST]
#
#   --from SNAPSHOT    snapshot of tgos-dev with the previous version, e.g. m6-protected-0.1.2 (needed for steps 1 and 2)
#   --start-at STEP    continue an interrupted release of the same version at step 2, 3, 4 or 5. Only without a new build: after a change under image/, src/, data/ or
#                      packaging/, or to lab/image-build.sh, lab/lib.sh, lab/bases.sh or lab/ublue-os.pub (GitHub's build runs them too), or to the helper's test (lab/helper-harness.sh,
#                      lab/image-helper-test.sh, which step 1 runs), start again at step 1. Steps 3 to 6 run only on
#                      the images that passed step 2 (evidence/M5/VERSION/release-test-passed.txt).
#   --stages LIST      with --start-at 2: run only these stages of step 2 again (for example suite), after a fault of the test itself, on the same images. Step 2 has
#                      passed only when the last run of EVERY stage on this build passed (lab/release_judge.py stages reads evidence/M5/VERSION/summary.txt).
#                      A stage that failed because of the image needs a new image, so step 1. Needs --from only for the stages update, fallback and nvidia-update.
#
# The version comes from src/tgos/__init__.py. Steps, with their evidence:
#   1. lab/release-build.sh        unit tests, both images, bit-identical rebuild, signed publication   evidence/M4/VERSION
#   2. lab/release-test.sh         update, refusal, rollback, an update that does not come up, enforcement,
#                                  security suite, leaving TGOS and coming back, NVIDIA image and its update (VM tgos-dev) evidence/M5/VERSION, M6/
#   3. lab/image-iso.sh            installer ISO and lab-only unattended ISO, every RPM verified         evidence/M4/VERSION/iso
#   4. lab/image-install-test.sh   installation from the unattended ISO with the real MokManager step
#                                  (VM tgos-iso is deleted and installed again)                          evidence/M5/VERSION/iso
#      then lab/release_judge.py deployments: the .ostree.cfs digests that steps 2 and 4 read for K-11 (D-115, E-284):
#      the release's, booted, one per image (the installation's equal to the updated VM's)            evidence/M5/VERSION/deployments.txt
#   5. on that installation, in Protected Gaming Mode and in General mode: lab/proton-test.sh and
#      lab/dashboard-shots.sh                                                                            evidence/M7, evidence/dashboard
#   6. release/tested-images.json: the digests of both images, now that everything has passed. GitHub publishes exactly these
#      (.github/workflows/image.yml). The installer ISO contains the same image.
# Takes 80 to 105 minutes (0.1.7, 0.1.8) or more (0.1.9: about 3 h 15 min, because the first start of a version goes through all its files) and stays within the lab's 8 GB. Nothing else may need much memory in the lab at the same time.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need python3
FROM=""; START=1; STAGES=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --from) FROM="${2:?}"; shift 2 ;;
    --start-at) START="${2:?}"; shift 2 ;;
    --stages) STAGES="${2:?}"; shift 2 ;;
    *) sed -n '2,23p' "$0"; exit 2 ;;
  esac
done
[[ "$START" =~ ^[1-5]$ ]] || die "--start-at takes a step from 1 to 5"
[[ -z "$STAGES" || "$START" == 2 ]] || die "--stages goes only with --start-at 2"
(( START > 2 )) || [[ -n "$FROM" ]] || [[ -n "$STAGES" && ! ",$STAGES," =~ ,(update|fallback|nvidia-update), ]] || die "--from SNAPSHOT is needed for steps 1 and 2"
VER=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$REPO/src/tgos/__init__.py")
export PYTHONDONTWRITEBYTECODE=1
L="$REPO/lab"; VM=tgos-iso
# What GitHub may sign is what step 2 tested (second review of 0.1.6, GH-2). Step 2 tests the copies in the lab registry, step 3 builds the ISOs from the storage, and step 6
# records the storage's digests. So both must be the image of step 1's record, and step 2 writes down which images passed it: running step 1's script again by hand rewrites the
# registry and release.txt as well, and a continuation at step 3 would then test only the desktop image's installation.
TESTED="$REPO/evidence/M5/$VER/release-test-passed.txt"
ids() { local n; for n in tgos tgos-nvidia; do echo "$n $(podman image inspect "localhost/$n:$VER" --format '{{.Id}}')"; done; }
same_as_built() {
  local n id reg
  grep -qE '^unit tests: +[0-9]+ passed' "$REPO/evidence/M4/$VER/release.txt" || die "step 1 did not run the unit tests, or they failed: start again at step 1"
  for n in tgos tgos-nvidia; do
    id=$(podman image inspect "localhost/$n:$VER" --format '{{.Id}}') || die "no localhost/$n:$VER"
    reg=$(skopeo inspect --raw --tls-verify=false "docker://registry.tgos.lab:5000/$n:$VER" | python3 -I -c 'import json, sys; print(json.load(sys.stdin)["config"]["digest"].split(":")[1])')
    [[ "$id" == "$reg" ]] && grep -q "localhost/$n:$VER id $id " "$REPO/evidence/M4/$VER/release.txt" \
      || die "localhost/$n:$VER is not the image of step 1 (built again, or the lab registry has another one): start again at step 1"
  done
  # fifth review, HARN-8; independent check of d1f3d5d: the record must be a release run (no --tree, no --only) of THIS desktop image, not of another one
  local hid; hid=$(podman image inspect "localhost/tgos:$VER" --format '{{.Id}}' | cut -c1-12)
  head -1 "$REPO/evidence/M4/$VER/helper.txt" | grep -qF "of localhost/tgos:$VER (id $hid) against" && grep -q '^RESULT: PASS' "$REPO/evidence/M4/$VER/helper.txt" \
    || die "the helper's test of step 1 has not passed for localhost/tgos:$VER (id $hid) (evidence/M4/$VER/helper.txt): start again at step 1"
}
same_as_tested() {
  same_as_built
  [[ -f "$TESTED" && "$(ids)" == "$(cat "$TESTED")" ]] || die "these images have not passed step 2 (the release test): start again at step 1 or 2"
}
if (( START > 1 )); then
  # A continuation, for example after the PC was restarted: the lab registry and the verifier that step 1 started are gone. The verifier comes from the code step 1 froze.
  SNAP="$LAB_ROOT/snap/release-$VER"
  [[ -f "$SNAP/lab/verifier-start.sh" ]] || die "no code of step 1 in $SNAP: start again at step 1"
  "$L/image-update-test.sh" registry >/dev/null
  # Always from the frozen code, never a verifier that someone started from the working tree in between (third review, LAB3-STARTAT-VERIFIER).
  bash "$SNAP/lab/verifier-start.sh" 8080 >/dev/null 2>&1 || true
  for _ in $(seq 30); do curl -fs http://127.0.0.1:8080/v1/verifier | grep -q "\"version\": *\"$VER\"" && break; sleep 1; done
  curl -fs http://127.0.0.1:8080/v1/verifier | grep -q "\"version\": *\"$VER\"" || die "the verifier on port 8080 (from $SNAP) does not report version $VER"
fi
case "$START" in 1) ;; 2) same_as_built ;; *) same_as_tested ;; esac

if (( START <= 1 )); then
  log "=== TGOS $VER: 1. build"
  rm -f "$TESTED"
  "$L/image-update-test.sh" registry
  "$L/release-build.sh"
fi
if (( START <= 2 )); then
  log "=== TGOS $VER: 2. release test"
  before=$(ids)
  rm -f "$TESTED"      # a stage that fails now takes back what an earlier run had proved
  "$L/release-test.sh" "$VER" ${FROM:+--from "$FROM"} ${STAGES:+--stages "$STAGES"}
  python3 -I "$L/release_judge.py" stages "$REPO/evidence/M5/$VER/summary.txt" --to "$VER" --build "$REPO/evidence/M4/$VER/release.txt" \
    | tee "$REPO/evidence/M5/$VER/judged-stages.txt"
  same_as_built
  # The record names only images that stayed the same from the beginning to the end of step 2 (third review, LAB3-TESTED-DURING-STEP2).
  [[ "$(ids)" == "$before" ]] || die "the images changed during step 2: start again at step 1"
  mkdir -p "$(dirname "$TESTED")" && ids > "$TESTED"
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
import json, pathlib, re, sys
d = pathlib.Path(sys.argv[1])
doc = lambda n: json.loads((t := (d / n).read_text())[t.index("{"):])
st, at = doc("tgos-iso-status.json"), doc("tgos-iso-attest.json")
local, r = st["verdict"]["state"], at["result"]
remote = r["verdicts"]["eac_linux_v2_platform_requirements"]["state"]
log = (d / "tgos-iso-install.txt").read_text(errors="replace")
german = 'LANG="de_DE.UTF-8"' in log                      # the unattended ISO installs in German on purpose (unattended-lab.ks.in)
src = json.loads((d.parents[3] / "data" / "update-source.json").read_text())
want = f"update source: {src['desktop']}:{src['tag']} | transport: registry | signature: containerPolicy |"
signed = want in log and f'"{src["namespace"]}": [{{"type": "sigstoreSigned", "keyPaths": {json.dumps(src["keys"])}' in log
# since 0.1.8 (installer part's needs; no lab has run this yet): the installer's logs of the key file and of the clock chip
keyfile = "TGOS: the kernel key is on the EFI partition as TGOS-KERNEL-KEY.cer" in log
clock = re.search(r"^TGOS: the chip says .* now, as the new system expects it$", log, re.M) is not None
# lab/lib.sh, vm_state, at the end of the first start and again at the end of the test: a unit can fail a moment after "running" (0.1.7, evidence/M5/0.1.7/nvidia-open.txt; D-485)
up = re.findall(r"^system state: .*(?:\n--- failed units: .*)?$", log, re.M) == ["system state: running\n--- failed units: none"] * 2
ok = local == remote == "met_on_virtual_tpm" and at.get("agent_check") == "authenticated" and r["boot"]["mode"] == "protected" and german and signed \
     and keyfile and clock and up
print(f"installed system: local {local}, remote {remote} ({at.get('agent_check')}), measured mode {r['boot']['mode']}, "
      f"system language {'German' if german else 'NOT German: the test must run in another language than English'}, "
      f"updates {'signed, from ' + src['desktop'] if signed else 'NOT from the signed source'}, "
      f"key file {'on the EFI partition' if keyfile else 'NOT written by the installer'}, "
      f"clock chip {'as the new system expects it' if clock else 'NOT set as the new system expects it'}, "
      f"its services {'all started' if up else 'NOT all started, or not read'}")
print("RESULT: PASS" if ok else "RESULT: FAIL")
sys.exit(0 if ok else 1)
EOF
# K-11's reference values (D-115): "Publishing a version" step 4 lists these digests in data/reference/deployments.json
M5="$REPO/evidence/M5/$VER"
python3 -I "$L/release_judge.py" deployments --to "$VER" --need tgos=2 --need tgos-nvidia=1 \
  "$M5/deployments-update.json" "$M5/iso/deployments.json" "$M5/deployments-nvidia.json" | tee "$M5/deployments.txt"

log "=== TGOS $VER: 5. Proton and dashboard on the installed system"
# What is counted at the end of this step must come from this run, also in a continuation.
rm -rf "$REPO/evidence/M7/proton-tgos-$VER" "$REPO/evidence/dashboard/screens/tgos-$VER-protected" "$REPO/evidence/dashboard/screens/tgos-$VER-general"
gssh() { "$L/vm-ssh.sh" "$VM" "$@"; }
shots() {
  local out="$LAB_ROOT/build/logs/dashboard-shots-$1.log"
  "$L/dashboard-shots.sh" "$VM" "$REPO/evidence/dashboard/screens/tgos-$VER-$1" >"$out" 2>&1 || { tail -20 "$out"; die "no dashboard pictures in $1 mode"; }
}
"$L/vm-start.sh" "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
vm_up "$VM" || die "a service of the installed system failed in Protected Gaming Mode"
"$L/proton-test.sh" "$VM" "$REPO/evidence/M7/proton-tgos-$VER" | tail -1
shots protected
OLD=$(gssh 'cat /proc/sys/kernel/random/boot_id')
gssh 'sudo tgos mode general --reboot' 2>&1 | tail -5 || true      # a restart that is refused says why
for _ in $(seq 1 90); do
  sleep 5
  NEW=$(gssh 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null || true)
  [[ -n "$NEW" && "$NEW" != "$OLD" ]] && break
done
[[ -n "$NEW" && "$NEW" != "$OLD" ]] || die "the VM did not restart into General mode"
gssh 'grep -qw tgos.mode=general /proc/cmdline' || die "the VM restarted, but not into General mode"
vm_up "$VM" || die "a service of the installed system failed in General mode"
"$L/proton-test.sh" "$VM" "$REPO/evidence/M7/proton-tgos-$VER" | tail -1
shots general
"$L/vm-stop.sh" "$VM" 2>&1 | tail -1
for m in protected general; do
  n=$(find "$REPO/evidence/dashboard/screens/tgos-$VER-$m" -name '*.png' | wc -l)
  (( n == 24 )) || die "dashboard pictures in $m mode: $n, expected 24"
  python3 -I -c 'import json,sys; d=json.load(open(sys.argv[1])); assert d["ok"] and d["mode"]==sys.argv[2], (d["mode"], d["ok"])' \
    "$REPO/evidence/M7/proton-tgos-$VER/$m.json" "$m" || die "the Proton test did not pass in $m mode"
done

log "=== TGOS $VER: 6. the digests for GitHub"
same_as_tested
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
