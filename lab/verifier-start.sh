#!/usr/bin/env bash
# Run the TGOS development verifier as a transient systemd unit in the lab, trusting ONLY the lab vTPM CA
# (classified "virtual"). Guests reach it at http://10.0.2.2:${PORT}.
#
# Memory (review PROTO-1): request handling is bounded - at most --max-connections (16) request bodies are buffered at
# once (session requests <= 1 MiB, evidence <= 32 MiB), every body's JSON structure is bounded before it is parsed, and
# at most --max-appraisals (2) evidence bodies are parsed and appraised at once; open sessions are capped (1024).
# One client address gets at most 64 of those sessions and 8 of the connections (review P-SESS). All of 127.0.0.0/8 counts as
# one address, and QEMU user networking makes every lab guest 127.0.0.1, so all guests together have one address's share;
# more of their simultaneous requests wait for a free connection (up to 10 s) instead of being refused.
# Measured worst case for that bound: 0.8 GiB (evidence/fixes/round4/protocol/memory-bound.txt; under sustained load, where the
# round-4 code kept the memory of finished requests and reached 1.4-1.5 GiB: evidence/fixes/round4b/protocol/psess_memory.txt and
# psess_appraisal_load_two_addresses.txt). MemoryMax with
# MemorySwapMax=0 makes anything beyond it fail closed - the kernel kills the verifier inside its own cgroup and systemd
# restarts it - instead of exhausting the WSL host (round 3: one client OOM-killed a capped verifier, and the lab unit
# ran with MemoryMax=infinity).
#
# Optional environment, so that a second instance (tests) never touches the lab's tgos-verifier unit:
#   VERIFIER_UNIT        unit name (default tgos-verifier)
#   VERIFIER_STATE       state directory (default $LAB_ROOT/verifier)
#   VERIFIER_MEMORY_MAX  MemoryMax (default 2G)
#   VERIFIER_DATA        a copy of an image's /usr/lib/tgos/data, in place of this checkout's: only a developer build's own list names its initrd (K-10)
#   VERIFIER_SRC         a copy of an image's /usr/lib/tgos/src, in place of this checkout's: the verifier of that version, next to this one's.
#   VERIFIER_KEY_PROOF   "report" accepts an image before 0.9, which sends no key proof (D-365). Without it this checkout's verifier says not_met for one
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
PORT="${1:-8080}"
UNIT="${VERIFIER_UNIT:-tgos-verifier}"
STATE="${VERIFIER_STATE:-$LAB_ROOT/verifier}"
MEMORY_MAX="${VERIFIER_MEMORY_MAX:-2G}"
systemctl stop "$UNIT.service" 2>/dev/null || true
systemctl reset-failed "$UNIT.service" 2>/dev/null || true
systemd-run --unit="$UNIT" --collect --property=WorkingDirectory="$REPO" --setenv=PYTHONPATH="${VERIFIER_SRC:-$REPO/src}" \
  --property=MemoryMax="$MEMORY_MAX" --property=MemorySwapMax=0 \
  --property=Restart=on-failure --property=RestartSec=2 \
  python3 -m tgos verifier --host 127.0.0.1 --port "$PORT" --state "$STATE" \
  --trust-virtual "$LAB_CA/state/swtpm-localca-rootca-cert.pem" \
  --trust-virtual-intermediate "$LAB_CA/state/issuercert.pem" ${VERIFIER_DATA:+--wellknown "$VERIFIER_DATA/wellknown-keys"} \
  ${VERIFIER_KEY_PROOF:+--key-proof-check "$VERIFIER_KEY_PROOF"}
for _ in $(seq 30); do curl -fs "http://127.0.0.1:$PORT/healthz" >/dev/null && break; sleep 0.3; done
curl -fs "http://127.0.0.1:$PORT/v1/verifier" && echo
