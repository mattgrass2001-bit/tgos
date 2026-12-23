#!/usr/bin/env python3
"""The gap of KI-390 with two simulated PCs (tests/softpc.py), on any version from 0.1.9 on: python3 evidence/player-session/gap.py
UNIT: each PC is a genuine TPM in software with the measurements of a real start of a lab VM."""
import json
import secrets
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "src")]
import softpc  # noqa: E402

base = Path(tempfile.mkdtemp())
maker = softpc.Maker(base / "ca")
clean = softpc.SoftPC(base / "clean", maker).power_on()
other = softpc.SoftPC(base / "other", maker, "tgos-0.1.8-general").power_on()
verifier = softpc.SoftVerifier(base / "verifier", maker).start()
try:
    challenge = secrets.token_hex(32)
    for name, pc in (("the other PC itself", other), ("the clean PC, with the challenge that the game gave the other PC", clean)):
        since = time.monotonic()
        done = pc.attest(verifier.url, verifier.key, "--allow-insecure-http", "--challenge", challenge)
        verdict = json.loads(done.stdout)["result"]["verdicts"]["eac_linux_v2_platform_requirements"]
        print(f"{name}: exit {done.returncode}, {verdict['state']}, failing: {', '.join(verdict['failing']) or 'nothing'}, {time.monotonic() - since:.2f} s")
    (base / "proof.json").write_text(done.stdout)
    judged = other.tgos("verify-result", str(base / "proof.json"), "--public-key", verifier.key, "--challenge", challenge, "--require-pass", "PM-1", "--require-pass", "K-10")
    print(f"the game's judge, given the clean PC's answer by the other PC (tgos verify-result --challenge --require-pass PM-1 --require-pass K-10): exit {judged.returncode}\n{judged.stdout}{judged.stderr}")
finally:
    clean.power_off()
    other.power_off()
    verifier.kill()
