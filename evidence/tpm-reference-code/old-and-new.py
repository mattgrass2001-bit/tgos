"""Attestations between TGOS 0.1.9 and the version with the key proof, in every combination, on a software TPM (E-710).

From the root of the repository, with swtpm, tpm2-tools and OpenSSL: `mkdir OLD && git archive v0.1.9 src data | tar -x -C OLD`, then
`python3 evidence/tpm-reference-code/old-and-new.py OLD`. It takes about 10 seconds."""
import json, sys, tempfile, time, concurrent.futures as cf
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "src")]
import softpc
OLD = Path(sys.argv[1]).resolve() / "src"; NEW = softpc.SRC
def one(case):
    name, pcsrc, vsrc, opts, n = case
    out = []
    with tempfile.TemporaryDirectory(prefix="kp-") as t:
        t = Path(t); maker = softpc.Maker(t / "maker")
        pc = softpc.SoftPC(t / "pc", maker, "tgos-0.1.8-protected"); pc.src = pcsrc
        v = softpc.SoftVerifier(t / "v", maker, *opts, src=vsrc)
        try:
            pc.power_on(); v.start()
            for _ in range(n):
                a = time.monotonic(); d = pc.attest(v.url, v.key, "--allow-insecure-http", "--json"); took = time.monotonic() - a
                r = json.loads(d.stdout)["result"] if d.stdout.strip().startswith("{") else None
                if r is None: out.append(dict(exit=d.returncode, stderr=d.stderr[-300:])); continue
                e = r["verdicts"]["eac_linux_v2_platform_requirements"]
                tpm1 = next(c for c in r["checks"] if c["id"] == "TPM-1")
                out.append(dict(exit=d.returncode, state=e["state"], failing=e["failing"], proof=r.get("attestation_key", {}).get("proof"), tpm1=tpm1["status"],
                                remediation=tpm1["remediation"][:120], detail=tpm1["detail"][-170:], took=round(took, 2)))
            secs = [x.get("answer_seconds") for x in v.audit() if x["event"] == "appraised"]
        finally:
            v.kill(); pc.power_off()
    return name, out, secs
cases = [("new PC, new verifier", NEW, NEW, [], 5), ("0.1.9 PC, new verifier", OLD, NEW, [], 2), ("0.1.9 PC, new verifier --key-proof-check report", OLD, NEW, ["--key-proof-check", "report"], 1),
         ("new PC, 0.1.9 verifier", NEW, OLD, [], 1), ("0.1.9 PC, 0.1.9 verifier", OLD, OLD, [], 3)]
with cf.ThreadPoolExecutor(3) as ex:
    for name, out, secs in ex.map(one, cases):
        print("##", name, "| answer_seconds", secs)
        for o in out: print("  ", json.dumps(o))
