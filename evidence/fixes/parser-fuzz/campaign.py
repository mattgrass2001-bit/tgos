"""A longer run of the fuzz targets of tests/fuzzing.py (E-218): each target for SECONDS seconds from seed SEED.

    PYTHONPATH=src python3 evidence/fixes/parser-fuzz/campaign.py [SECONDS] [SEED] [TARGET,...] > campaign.txt

Prints, per target, the number of inputs, the outcomes, the slowest input, and every finding: an exception that
escaped the target (its generator state saved under /tmp/tgos-fuzz-findings/), or an input slower than SLOW seconds.
Exit status 1 if there was a finding.
"""
import collections
import contextlib
import io
import random
import sys
import time
import traceback
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tests"))
import fuzzing as F  # noqa: E402

SECONDS = float(sys.argv[1]) if len(sys.argv) > 1 else 60
SEED = sys.argv[2] if len(sys.argv) > 2 else "campaign-1"
OUT = Path("/tmp/tgos-fuzz-findings")
SLOW = 1.0    # seconds: one input slower than this is a finding (the verifier's request limits assume milliseconds)
warnings.simplefilter("ignore")


def run(name, one, save) -> bool:
    rng = random.Random(f"{SEED}-{name}")
    seen, findings, slowest, n = collections.Counter(), {}, (0.0, None), 0
    end = time.monotonic() + SECONDS
    while time.monotonic() < end:
        state = rng.getstate()
        t0 = time.monotonic()
        try:
            label = one(rng)
            seen[label.split(":")[0] if label.startswith("refused") else label] += 1
        except Exception as exc:   # noqa: BLE001
            where = [f for f in traceback.extract_tb(exc.__traceback__) if "/src/tgos/" in f.filename or "fuzzing" in f.filename]
            key = (type(exc).__name__, *(f"{Path(w.filename).name}:{w.lineno}" for w in where[-1:]))
            if key not in findings:
                findings[key] = str(exc)[:300]
                OUT.mkdir(exist_ok=True)
                save(OUT / f"{name}-{len(findings)}", state)
            seen["FINDING"] += 1
        dt = time.monotonic() - t0
        slowest = max(slowest, (dt, n))
        n += 1
    if slowest[0] > SLOW:
        findings[("SLOW",)] = f"input {slowest[1]} took {slowest[0]:.2f} s"
    print(f"{name}: {n:,} inputs in {SECONDS:.0f} s; outcomes {dict(seen)}; slowest input {slowest[0] * 1000:.1f} ms")
    for key, msg in findings.items():
        print(f"  FINDING {key}: {msg}")
    return not findings


def save_rng(path, state):   # the generator state before the input: random.Random().setstate(state) replays it
    path.with_suffix(".state").write_text(repr(state))


ok = True
wanted = set(sys.argv[3].split(",")) if len(sys.argv) > 3 else None
for name, (target, seeds) in sorted(F.BYTE_TARGETS.items()):
    if wanted and name not in wanted:
        continue
    pool = seeds()
    ok &= run(name, lambda rng, t=target, p=pool: t(F.mutate(rng, rng.choice(p))), save_rng)
if not wanted or "structured-log" in wanted:
    ok &= run("structured-log", lambda rng: F.t_eventlog(F.structured_log(rng)), save_rng)
if not wanted or "structured-ima" in wanted:
    ok &= run("structured-ima", lambda rng: F.t_ima(F.structured_ima(rng)), save_rng)
if not wanted or "structured-siglists" in wanted:
    ok &= run("structured-siglists", lambda rng: F.t_signature_lists(F.structured_signature_lists(rng)), save_rng)
if not wanted or "structured-pcr11" in wanted:      # E-247
    ok &= run("structured-pcr11", F.t_pcr11_structured, save_rng)
if not wanted or "pcr11-dict" in wanted:           # E-247
    ok &= run("pcr11-dict", F.t_pcr11_dict, save_rng)
if not wanted or "structured-ek" in wanted:        # E-247, review RF2-3
    ok &= run("structured-ek", lambda rng: F.t_tpm_public(F.structured_ek(rng)), save_rng)
if not wanted or {"runtime", "http", "verify-result"} & wanted:
    with contextlib.redirect_stdout(io.StringIO()):
        live = F.LiveVerifier()
    try:
        if not wanted or "runtime" in wanted:
            ok &= run("runtime", lambda rng: F.t_runtime(live, rng), save_rng)
        if not wanted or "http" in wanted:
            def quiet_http(rng):
                with contextlib.redirect_stdout(io.StringIO()):
                    return F.t_http(live, rng)
            ok &= run("http", quiet_http, save_rng)
        if not wanted or "verify-result" in wanted:
            with contextlib.redirect_stdout(io.StringIO()):
                sr = F.SignedResult(live)
            ok &= run("verify-result", lambda rng: F.t_verify_result(live, sr, rng), save_rng)
    finally:
        live.close()
print("no findings" if ok else "FINDINGS above")
sys.exit(0 if ok else 1)
