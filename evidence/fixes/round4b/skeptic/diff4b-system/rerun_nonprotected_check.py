"""S4B-1 holds on a NON-protected measured line too (tgos.mode=protected not required): N x intel_iommu=off on the
genuine general vector, via the real Verifier.appraise(). usage: PYTHONPATH=<tree>/src:<tree>/tests python3 -B nonprotected_check.py N"""
import sys, time
sys.dont_write_bytecode = True
import test_bootpath_r4 as R4
import test_protocol_hardening as ph
from tgos.evidence import derive_nonce
from pathlib import Path
n = int(sys.argv[1]); tmp = Path("/srv/tgos-lab/r4b-skeptic-system/np-tmp")
tpm = ph.QNTPM(tmp / "t"); v = ph.verifier_for(tpm, tmp / "state")
raw = R4.with_kargs("fc45-generic", " ".join(["intel_iommu=off"] * n))   # NO tgos.mode=protected
sid, secret, _ = ph.session(v, tpm)
body = ph.body(tpm, sid, derive_nonce(sid, secret), "fc45-generic", log_bytes=raw)
t0 = time.monotonic(); r = v.appraise(sid, body)["result"]; secs = time.monotonic() - t0
print(f"  non-protected line, N={n:,}: appraise {secs:.2f} s, verdict {r['verdicts']['eac_linux_v2_platform_requirements']['state']}")
