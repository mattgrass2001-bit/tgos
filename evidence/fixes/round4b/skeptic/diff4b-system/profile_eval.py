"""Skeptic (diff4b-system), S4B-1 step 2: WHERE does the time go? cProfile of one real Verifier.appraise() (own code path, not the
reviewer's script): which functions are quadratic, on a protected and on a non-protected measured line, before and after round 4b.

usage: PYTHONPATH=<tree>/src:<tree>/tests python3 -B profile_eval.py VM WORD N     VM: tgos-dev-protected | fc45-generic
       WORD: the repeated word; '{i}' in it becomes the index, so every word is distinct
"""
import cProfile
import io
import pstats
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
import test_bootpath_r4 as R4  # noqa: E402
import test_protocol_hardening as ph  # noqa: E402
from tgos.evidence import derive_nonce  # noqa: E402

vm, word, n = sys.argv[1], sys.argv[2], int(sys.argv[3])
work = Path(tempfile.mkdtemp(prefix="skp-", dir="/srv/tgos-lab/r4b-skeptic-system"))
try:
    tpm = ph.QNTPM(work / "t")
    v = ph.verifier_for(tpm, work / "state")
    raw = R4.with_kargs(vm, " ".join(word.replace("{i}", str(i)) for i in range(n)))
    sid, secret, _ = ph.session(v, tpm)
    body = ph.body(tpm, sid, derive_nonce(sid, secret), vm, log_bytes=raw)
    prof = cProfile.Profile()
    t = time.process_time()
    prof.enable()
    result = v.appraise(sid, body)["result"]
    prof.disable()
    dt = time.process_time() - t
    out = io.StringIO()
    st = pstats.Stats(prof, stream=out)
    st.sort_stats("tottime").print_stats(7)
    print(f"## {vm}, {n:,} x '{word}': {dt:.2f} s CPU under the profiler; quote ok={result['quote']['ok']}, "
          f"verdict {result['verdicts']['eac_linux_v2_platform_requirements']['state']}")
    for line in out.getvalue().splitlines():
        if line.strip() and line.strip()[0].isdigit() and "{" + "built-in method _thread" not in line:
            print("   " + line.strip().replace("/srv/tgos-lab/r4b-skeptic-system/tree/", "cur:").replace(
                "/srv/tgos-lab/snap/pre-r4b-20261204/", "pre:")[:170])
finally:
    shutil.rmtree(work, ignore_errors=True)
