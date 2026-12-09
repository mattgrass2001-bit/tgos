"""Skeptic (diff4b-system), S4B-1 step 5: the reviewer's claim "a body near the 32 MiB cap -> hours per slot" is an extrapolation. Here one real
Verifier.appraise() of such a body runs for a limited time, and the progress of the loop it is stuck in is MEASURED: how many of the as_written()
(or, on a non-protected line, _iommu_allowed()) calls it has to make are done. Also its memory: would MemoryMax=2G (lab/verifier-start.sh) kill it first?

The remaining time is still an extrapolation, but a linear one: every call scans the same list, so every call costs the same.
usage: PYTHONPATH=<tree>/src:<tree>/tests python3 -B near_cap.py VM WORD N SECONDS
"""
import json
import os
import sys
import threading
import time

from s4b1_common import Bench, R4, derive_nonce, kcmd, ph
from tgos.verifier import service

vm, word, n, limit = sys.argv[1], sys.argv[2], int(sys.argv[3]), float(sys.argv[4])
calls = {"as_written": 0, "_iommu_allowed": 0}
# evaluate() calls iommu_allowlist_violations() twice (IO-1's reasons and its remediation), and as_written() once per violation for IO-1's
# remediation and once per counted K-6 finding (intel_iommu=off is one in K-6 too, a bare 'iommu' is not)
total = {"as_written": 2 * n if word == "intel_iommu=off" else n, "_iommu_allowed": 2 * n}


def count(name: str) -> None:
    original = getattr(kcmd, name, None)
    if original is None:                                        # as_written() does not exist in the pre-round-4b tree
        calls.pop(name)
        return

    def wrapper(*a):
        calls[name] += 1
        return original(*a)
    setattr(kcmd, name, wrapper)


def kb(field: str) -> int:
    return next(int(ln.split()[1]) for ln in open("/proc/self/status") if ln.startswith(field))


count("as_written"), count("_iommu_allowed")
b = Bench()
raw = R4.with_kargs(vm, " ".join([word] * n))
sid, secret, _ = ph.session(b.v, b.tpm)
wire = json.dumps(ph.body(b.tpm, sid, derive_nonce(sid, secret), vm, log_bytes=raw)).encode()
print(f"{vm}, {n:,} x '{word}': body {len(wire) / 1048576:.1f} MiB (limit {service.MAX_BODY // 1048576}), pre-scan: "
      f"{service.json_body_problem(wire, service.EVIDENCE_LIMITS) or 'PASS'}", flush=True)
del raw
done = threading.Event()


def run() -> None:
    body = service.parse_request_json(wire, service.EVIDENCE_LIMITS)    # what do_POST does before appraise()
    b.v.appraise(sid, body)
    done.set()


t0 = time.monotonic()
threading.Thread(target=run, daemon=True).start()
last, last_t = dict(calls), t0
while not done.is_set() and time.monotonic() - t0 < limit:
    done.wait(limit / 4)
    now = time.monotonic()
    rate = {k: (calls[k] - last[k]) / (now - last_t) for k in calls}
    print(f"   after {now - t0:5.0f} s: " + ", ".join(f"{k}() {calls[k]:,} of {total[k]:,} calls, {rate[k]:.1f}/s" for k in calls)
          + f"; RSS {kb('VmRSS:') // 1024} MiB, peak {kb('VmHWM:') // 1024} MiB", flush=True)
    last, last_t = dict(calls), now
if done.is_set():
    print(f"   appraisal finished after {time.monotonic() - t0:.0f} s")
else:
    busy = max(calls, key=lambda k: rate[k])
    # remaining calls of the loop it is in now, at the rate of the last interval (extrapolated); later loops are not included
    print(f"   still running after {limit:.0f} s, in the {busy}() loop; at the measured {rate[busy]:.1f} calls/s its {total[busy]:,} calls take "
          f"~{total[busy] / rate[busy] / 3600:.1f} h (EXTRAPOLATED from the measured rate)")
sys.stdout.flush()
b.close()
os._exit(0)
