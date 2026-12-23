"""How long `tgos session` takes for each question with the key proof (E-710), UNIT: one simulated PC (tests/softpc.py) with a TPM in software.
From the root of a checkout: `python3 evidence/tpm-reference-code/session-times.py [ROOT OF ANOTHER CHECKOUT]`. About ten seconds."""
import base64, json, os, subprocess, sys, tempfile, time
from pathlib import Path
root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
sys.path[:0] = [str(root / "tests"), str(root / "src")]
import softpc
with tempfile.TemporaryDirectory() as d:
    maker = softpc.Maker(Path(d) / "ca")
    v, pc = softpc.SoftVerifier(Path(d) / "v", maker).start(), softpc.SoftPC(Path(d) / "pc", maker, "tgos-0.1.8-protected").power_on()
    p = subprocess.Popen(pc.command("tgos", "session", "--verifier", v.url, "--verifier-key", v.key, "--allow-insecure-http"),
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        for n in range(1, 9):
            value = lambda: base64.b64encode(os.urandom(32)).decode()
            start = time.monotonic()
            p.stdin.write(json.dumps({"nonce": value(), "exported": value(), "account": "a", "sequence": n}) + "\n")
            p.stdin.flush()
            a = json.loads(p.stdout.readline())
            proof = a["answer"]["result"].get("attestation_key", {}).get("proof", "not asked for") if "answer" in a else a["error"]
            print(f"question {n}: {time.monotonic() - start:.2f} s, key proof: {proof}")
    finally:
        p.kill(); v.kill(); pc.power_off()
