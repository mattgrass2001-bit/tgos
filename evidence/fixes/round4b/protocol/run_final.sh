#!/usr/bin/env bash
# Round 4b protocol engineer: every offline and live check of my items, one after the other, against the FINAL files. Each step
# writes its own .txt next to this script. The DV-R07 checks (dvr07_image_checks.sh, dvr07_live.sh) are started separately.
#   NEW = private tree: pre-round-4b snapshot + only my changed files (mktree.sh); OLD = the snapshot itself.
# usage (tgos-lab, root): bash run_final.sh [step ...]      (default: all steps)
set -u
D="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$D" || exit 1
OLD=/srv/tgos-lab/snap/pre-r4b-20261204
NEW=/srv/tgos-lab/r4b-protocol/tree
stamp() { echo "# run $(date -u +%FT%TZ) inside tgos-lab; NEW service.py $(sha256sum $NEW/src/tgos/verifier/service.py | cut -c1-16), OLD $(sha256sum $OLD/src/tgos/verifier/service.py | cut -c1-16)"; }
[[ -n "${SKIP_MKTREE:-}" ]] || bash mktree.sh > mktree.txt     # SKIP_MKTREE=1: another run is using the tree just built
cat mktree.txt
STEPS=${*:-"ds1 s1live lockout live burst load load2 memory opentime cpu shapes amplification vectors counterfactual mutations"}
for step in $STEPS; do
  echo "== $step $(date -u +%T)"
  case $step in
    lockout)
      { stamp
        for t in OLD NEW; do echo; echo "## $t: ${!t}"; PYTHONPATH="${!t}/src:${!t}/tests" python3 -B session_cap_lockout.py; done
      } > session_cap_lockout.txt 2>&1 ;;
    ds1)
      { stamp; PYTHONPATH=$NEW/src python3 -B ds1_exhaustive.py 9; } > ds1_exhaustive.txt 2>&1
      { stamp; PYTHONPATH=$NEW/src python3 -B ds1_verify_candidate.py; } > ds1_verify_candidate.txt 2>&1
      { stamp; PYTHONPATH=$NEW/src python3 -B s1_body_check_cpu.py; } > s1_body_check_cpu.txt 2>&1
      { for t in "$NEW" "$OLD"; do stamp; echo "# tree: $t"; TREE=$t PYTHONPATH=$t/src python3 -B s5_honest_limits.py; echo; done; } > s5_honest_limits.txt 2>&1 ;;
    s1live) bash s1_live.sh > s1_live.txt 2>&1 ;;
    live) bash psess_live.sh > psess_live.txt 2>&1 ;;
    burst) TESTS=$NEW bash psess_nat_burst.sh "pre-r4b=$OLD/src" "round-4b=$NEW/src" > psess_nat_burst.txt 2>&1 ;;
    load) TESTS=$NEW CONNS=16 DURATION=30 bash psess_appraisal_load.sh "pre-r4b=$OLD/src" "round-4b=$NEW/src" > psess_appraisal_load.txt 2>&1 ;;
    load2) ATTACKERS="198.18.0.3 198.18.0.5" TESTS=$NEW CONNS=16 DURATION=30 bash psess_appraisal_load.sh "round-4b=$NEW/src" > psess_appraisal_load_two_addresses.txt 2>&1 ;;
    memory) bash psess_memory.sh > psess_memory.txt 2>&1 ;;
    opentime) { stamp; python3 -B psess_session_open_time.py /srv/tgos-lab/verifier/audit.jsonl \
        /srv/tgos-lab/verifier-m6-physical/audit.jsonl /srv/tgos-lab/verifier-r3-protocol/audit.jsonl; } > psess_session_open_time.txt 2>&1 ;;
    cpu) { stamp; PYTHONPATH=$NEW/src:$NEW/tests python3 -B session_request_cpu.py; } > session_request_cpu.txt 2>&1 ;;
    shapes) { stamp; PYTHONPATH=$NEW/src python3 -B ds1_json_loads_shapes.py; } > ds1_json_loads_shapes.txt 2>&1 ;;
    vectors)
      { for t in "$OLD" "$NEW" /srv/tgos-lab/repo; do
          echo "== $(date -u +%FT%TZ) tree $t (service.py $(sha256sum "$t/src/tgos/verifier/service.py" | cut -c1-12), checks.py $(sha256sum "$t/src/tgos/policy/checks.py" | cut -c1-12))"
          (cd "$t" && PYTHONPATH=src python3 -B "$D/genuine_vectors.py" "$t/tests")
        done; } > genuine_vectors.txt 2>&1 ;;
    amplification)
      { stamp; for t in "$NEW" /srv/tgos-lab/repo; do PYTHONPATH=$t/src:$t/tests python3 -B appraisal_amplification.py; done
      } > appraisal_amplification.txt 2>&1 ;;
    counterfactual) bash counterfactual.sh > counterfactual-pre-r4b.txt 2>&1 ;;
    mutations) { stamp; python3 -B mutations.py; } > mutations.txt 2>&1 ;;
    *) echo "unknown step $step" ;;
  esac
done
echo "== done $(date -u +%T)"
