#!/usr/bin/env bash
# Release test of a TGOS version published in the lab registry (lab/release-build.sh), on a lab VM. Every stage records
# facts, lab/release_judge.py decides, and the exit status is non-zero if any stage failed.
#
#   lab/release-test.sh VERSION --from SNAPSHOT [--vm VM] [--stages update,fallback,runtime,suite,leave,nvidia,nvidia-update]
#
#   update   from SNAPSHOT (the previous version, Protected Gaming Mode): attest, signed `bootc switch` to VERSION, reboot,
#            attest; unsigned and foreign-signed images refused; rollback and roll-forward, attested after each boot; the
#            deployment's .ostree.cfs digest for K-11 (lab/record-deployments.sh, E-284). Then
#            takes the snapshot m6-protected-VERSION, where every stage below starts and to which it reverts
#   fallback from SNAPSHOT again: the same update, but a lab-only health check fails on VERSION at every start. The previous version must come
#            back by itself (greenboot) and attest
#   runtime  restarts of every service five minutes in (KI-228); lab/image-runtime-checks.sh: masked hardening unit, systemd-sysctl re-run, systemd.mask= on the measured line
#   suite    the complete security suite (tests/system/securitysuite)
#   leave    `bootc switch` to the unchanged Bazzite base: nothing of TGOS may stay behind; then back to TGOS with `bootc rollback`
#   nvidia   `bootc switch` to the NVIDIA-open image of the same version (no GPU in the VM), its restarts five minutes in, and its deployment's digest
#   nvidia-update  from SNAPSHOT again: the NVIDIA-open image that is published for the previous version, from GitHub's registry; the signed update to this build's; rollback (D-486)
#
# After every start of VERSION, and of the version before when it comes back, the units that failed are written down too, and one that is not known to fail in every VM fails the
# stage (D-485). That includes the start from m6-protected-VERSION with which a stage begins, the restarts of the runtime checks and the phases of the suite.
#
# Evidence: evidence/M5/VERSION/ (logs, attestations, deployments-*.json, judged-*.txt, summary.txt) and evidence/M6/<vm>-VERSION/ (suite).
# VIRTUAL lab: the best possible verdict is met_on_virtual_tpm.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need python3 curl

VER="${1:-}"; [[ "$VER" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { sed -n '2,21p' "$0"; exit 2; }
shift
VM=tgos-dev; FROM=""; STAGES=update,fallback,runtime,suite,leave,nvidia,nvidia-update
while [[ $# -gt 0 ]]; do
  case "$1" in
    --from) FROM="$2"; shift 2 ;;
    --vm) VM="$2"; shift 2 ;;
    --stages) STAGES="$2"; shift 2 ;;
    *) die "unknown option $1" ;;
  esac
done
for s in ${STAGES//,/ }; do
  [[ ",update,fallback,runtime,suite,leave,nvidia,nvidia-update," == *",$s,"* ]] || die "unknown stage '$s' (update, fallback, runtime, suite, leave, nvidia, nvidia-update)"
done
[[ "$STAGES" =~ ^[a-z-]+(,[a-z-]+)*$ ]] || die "--stages takes a list without spaces, for example runtime,suite"
load_vm "$VM"
SNAP="m6-protected-$VER"
OUT="$REPO/evidence/M5/$VER"
mkdir -p "$OUT"
JUDGE=(python3 -I "$REPO/lab/release_judge.py")
BUILD="$REPO/evidence/M4/$VER/release.txt"
gssh() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }
quiet() { grep -v "INFO Not using native diff" || true; }
want() { [[ ",$STAGES," == *",$1,"* ]]; }
stop() { "$REPO/lab/vm-stop.sh" "$VM" >/dev/null 2>&1 || true; }
BEGAN=ok
boot_from() {    # boot_from SNAPSHOT : whole-machine revert, start, wait for the end of the boot
  stop; "$REPO/lab/vm-snapshot.sh" "$VM" revert "$1" 2>&1 | tail -1
  "$REPO/lab/vm-start.sh" "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
  BEGAN=ok; vm_up "$VM" || [[ "$1" != "$SNAP" ]] || BEGAN="a service failed in the start with which the stage began"          # the version before is not what is tested here
}
booted_version() { gssh "sudo bootc status --format=json" | python3 -c 'import json,sys; print(json.load(sys.stdin)["status"]["booted"]["image"]["version"].split("-tgos.")[-1])'; }
# `systemctl --failed` never lists a service that systemd starts again and again (KI-228): read the restarts of every service once five minutes have passed since the
# start, before anything else changes the system (E-285).
restarts() {     # restarts FILE
  { gssh 'up=$(cut -d. -f1 /proc/uptime); [ "$up" -ge 300 ] || sleep $((300 - up)); echo "uptime: $(cut -d. -f1 /proc/uptime)"'
    vm_state "$VM"
    gssh 'systemctl show "*.service" -p Id -p NRestarts -p ActiveState -p SubState; echo "end of the services: exit $?"'; } >"$1" 2>&1 || true
}
SUMMARY=(); FAILED=0
result() {       # result STAGE JUDGED-FILE
  local r; r=$(grep -E '^RESULT: ' "$2" | tail -1)
  [[ "$BEGAN" == ok ]] || r="RESULT: FAIL ($BEGAN)"
  SUMMARY+=("$1: ${r:-RESULT: FAIL (no judgement)}"); [[ "$r" == "RESULT: PASS"* ]] || FAILED=1
  echo "##### $1: ${r:-no judgement}"
}

KEY=$(curl -fs http://127.0.0.1:8080/v1/verifier | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["public_key"], d["version"])') \
  || die "no verifier on 127.0.0.1:8080 (lab/release-build.sh starts it)"
[[ "${KEY#* }" == "$VER" ]] || log "WARNING: the verifier on 8080 runs ${KEY#* }, not $VER"
KEY="${KEY%% *}"

# A run that stops in the middle writes no results below. Its beginning stands here, so that lab/release_judge.py stages counts its stages as failed.
echo "# TGOS $VER release test on $VM, stages $STAGES, started $(date -Is) (VIRTUAL lab)" >>"$OUT/summary.txt"

if want update; then
  [[ -n "$FROM" ]] || die "--from SNAPSHOT is required for the update stage"
  log "stage update: $VM from $FROM to $VER"
  boot_from "$FROM"
  OLD=$(booted_version)
  export VM EV="$OUT"
  {
    echo "# signed update $OLD -> $VER on $VM (snapshot $FROM), $(date -Is), VIRTUAL lab; verifier code $VER"
    "$REPO/lab/image-update-test.sh" guest-trust; "$REPO/lab/image-update-test.sh" negative
    "$REPO/lab/image-update-test.sh" update "$VER"; "$REPO/lab/image-update-test.sh" rollback
    echo "# finished $(date -Is)"
  } 2>&1 | quiet >"$OUT/update-$OLD-to-$VER.txt" || log "a step of the update stage failed; the judge reads what was recorded"
  unset EV
  "${JUDGE[@]}" negative "$OUT/update-$OLD-to-$VER.txt" | tee "$OUT/judged-negative.txt" || true
  result "unsigned and foreign-signed images refused" "$OUT/judged-negative.txt"
  "${JUDGE[@]}" update "$OUT/update-$OLD-to-$VER.txt" --from "$OLD" --to "$VER" --build "$BUILD" | tee "$OUT/judged-update.txt" || true
  result "update $OLD -> $VER, rollback, roll-forward" "$OUT/judged-update.txt"
  [[ "$(booted_version)" == "$VER" ]] || die "$VM does not run $VER after the update stage; see $OUT/update-$OLD-to-$VER.txt"
  # K-11's reference value (D-115): this deployment's .ostree.cfs digest; lab/release-all.sh compares it with the installation's
  "$REPO/lab/record-deployments.sh" "$VM" "$OUT/deployments-update.json" || true
  "${JUDGE[@]}" deployments --to "$VER" "$OUT/deployments-update.json" | tee "$OUT/judged-deployments-update.txt" || true
  result "deployment of $VER read for K-11 (updated VM)" "$OUT/judged-deployments-update.txt"
  stop
  if [[ -d "$VM_DIR/snapshots/$SNAP" ]]; then "$REPO/lab/vm-snapshot.sh" "$VM" delete "$SNAP" 2>&1 | tail -1; fi
  "$REPO/lab/vm-snapshot.sh" "$VM" create "$SNAP" 2>&1 | tail -1
fi

if want fallback; then
  [[ -n "$FROM" ]] || die "--from SNAPSHOT is required for the fallback stage"
  log "stage fallback (an update that does not come up)"
  boot_from "$FROM"
  OLD=$(booted_version)
  export VM EV="$OUT"
  { "$REPO/lab/image-update-test.sh" guest-trust; "$REPO/lab/image-update-test.sh" fallback "$VER"; } 2>&1 | quiet >"$OUT/fallback.txt" || true
  unset EV
  "${JUDGE[@]}" fallback "$OUT/fallback.txt" --from "$OLD" --to "$VER" | tee "$OUT/judged-fallback.txt" || true
  result "$VER does not come up: back to $OLD by itself" "$OUT/judged-fallback.txt"
fi

if want runtime; then
  log "stage runtime"
  boot_from "$SNAP"
  restarts "$OUT/restarts.txt"
  "${JUDGE[@]}" restarts "$OUT/restarts.txt" | tee "$OUT/judged-restarts.txt" || true
  result "no service started again and again" "$OUT/judged-restarts.txt"
  { ALLOW_LEAD_VM=yes OUT="$OUT/runtime-checks" "$REPO/lab/image-runtime-checks.sh" "$VM" http://10.0.2.2:8080 "$KEY" \
      && echo "RESULT: PASS (every runtime check)" || echo "RESULT: FAIL (see above)"; } 2>&1 | quiet >"$OUT/runtime-checks.txt"
  grep -E '^>>> ' "$OUT/runtime-checks.txt" || true
  grep -E '^RESULT: ' "$OUT/runtime-checks.txt" | tail -1 >"$OUT/judged-runtime.txt"
  result "runtime enforcement" "$OUT/judged-runtime.txt"
fi

if want suite; then
  log "stage suite (complete security suite)"
  boot_from "$SNAP"
  SUITE="$REPO/evidence/M6/$VM-$VER"
  # An earlier run's results stay as evidence, and never stand in for a case that this run did not get to (the report reads every file in results/).
  if [[ -d "$SUITE" ]]; then
    n=1; while [[ -e "$SUITE-earlier-$n" ]]; do n=$((n + 1)); done
    mv "$SUITE" "$SUITE-earlier-$n"
    for f in suite.log judged-suite.txt; do [[ ! -f "$OUT/$f" ]] || mv "$OUT/$f" "$SUITE-earlier-$n/"; done
    log "the suite's earlier results are now in ${SUITE#"$REPO/"}-earlier-$n"
  fi
  "$REPO/lab/suite/run-suite.sh" --target tgos-bootc --vm "$VM" --out "$SUITE" --revert-to "$SNAP" >"$OUT/suite.log" 2>&1 || true
  "${JUDGE[@]}" suite "$SUITE/security-report.json" | tee "$OUT/judged-suite.txt" || true
  result "security suite" "$OUT/judged-suite.txt"
fi

if want leave; then
  log "stage leave (stock Bazzite)"
  boot_from "$SNAP"
  export SRC_IMAGE="localhost/tgos:$VER"
  { "$REPO/lab/image-leave-test.sh" publish-base; "$REPO/lab/image-leave-test.sh" leave "$VM"; } 2>&1 | quiet >"$OUT/leave.txt" || true
  "${JUDGE[@]}" leave "$OUT/leave.txt" | tee "$OUT/judged-leave.txt" || true
  result "leaving TGOS" "$OUT/judged-leave.txt"
fi

if want nvidia; then
  log "stage nvidia (NVIDIA-open image, no GPU)"
  boot_from "$SNAP"
  "$REPO/lab/image-nvidia-test.sh" "$VER" "$VM" 2>&1 | quiet >"$OUT/nvidia-open.txt" || true
  "${JUDGE[@]}" nvidia "$OUT/nvidia-open.txt" --to "$VER" --build "$BUILD" | tee "$OUT/judged-nvidia.txt" || true
  result "NVIDIA-open image" "$OUT/judged-nvidia.txt"
  restarts "$OUT/restarts-nvidia.txt"
  "${JUDGE[@]}" restarts --nvidia "$OUT/restarts-nvidia.txt" | tee "$OUT/judged-restarts-nvidia.txt" || true
  result "no service of the NVIDIA image started again and again" "$OUT/judged-restarts-nvidia.txt"
  # The NVIDIA image's only deployment in the release run: read it before the VM goes back to the snapshot
  "$REPO/lab/record-deployments.sh" "$VM" "$OUT/deployments-nvidia.json" || true
  "${JUDGE[@]}" deployments --to "$VER" "$OUT/deployments-nvidia.json" | tee "$OUT/judged-deployments-nvidia.txt" || true
  result "deployment of the NVIDIA image $VER read for K-11" "$OUT/judged-deployments-nvidia.txt"
fi

if want nvidia-update; then
  [[ -n "$FROM" ]] || die "--from SNAPSHOT is required for the nvidia-update stage"
  log "stage nvidia-update (a PC that has the NVIDIA-open image already)"
  boot_from "$FROM"
  OLD=$(booted_version)
  export VM EV="$OUT"
  { "$REPO/lab/image-update-test.sh" guest-trust; "$REPO/lab/image-nvidia-test.sh" update "$OLD" "$VER" "$VM"; } 2>&1 | quiet >"$OUT/nvidia-update.txt" || true
  unset EV
  "${JUDGE[@]}" nvidia-update "$OUT/nvidia-update.txt" --from "$OLD" --to "$VER" --build "$BUILD" --published "$(python3 -I "$REPO/tools/tested-images.py" show "$OLD" tgos-nvidia)" \
    | tee "$OUT/judged-nvidia-update.txt" || true
  result "NVIDIA update $OLD -> $VER, rollback" "$OUT/judged-nvidia-update.txt"
fi

stop
"$REPO/lab/vm-snapshot.sh" "$VM" revert "$SNAP" 2>&1 | tail -1 || true
{
  echo "# TGOS $VER release test on $VM, stages $STAGES, finished $(date -Is) (VIRTUAL lab)"
  printf '%s\n' "${SUMMARY[@]}"
  (( FAILED )) && echo "RELEASE TEST: FAIL" || echo "RELEASE TEST: PASS"
} | tee -a "$OUT/summary.txt"
exit "$FAILED"
