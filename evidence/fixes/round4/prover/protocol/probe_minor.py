"""Review (protocol + agent lens, round 3): two lower-severity observations, reproduced against real code.

1. verify-result treats a result that has NO `expires_at` (every pre-round-3 verifier result, e.g. the 74 such
   results in /srv/tgos-lab/verifier/results) as NEVER expiring: the expiry gate is skipped when the field is absent.
2. The unprivileged dashboard reads the LOCAL status snapshot from $TGOS_RUN_DIR/status.json with no signature or
   provenance, so the user running the GUI can point the 'locally verified' verdict at a file they wrote.

usage: PYTHONPATH=<repo>/src:<repo>/tests python3 probe_minor.py
"""
from __future__ import annotations

import argparse
import base64
import contextlib
import copy
import io
import json
import os
import tempfile
import time
from pathlib import Path

import test_ima_seal as seal
import test_protocol_hardening as ph
from tgos import cli
from tgos.dashboard.model import build_model
from tgos.dashboard.sources import gather
from tgos.evidence import derive_nonce


def say(*a):
    print(" ".join(str(x) for x in a), flush=True)


def obs1_expiry(tmp: Path):
    say("\n== OBS-1 verify-result and a result without expires_at ==")
    tpm = ph.QNTPM(tmp / "t")
    v = ph.verifier_for(tpm, tmp / "v", qualified_signer="enforce")
    sid, secret, _ = ph.session(v, tpm)
    signed = v.appraise(sid, ph.body(tpm, sid, derive_nonce(sid, secret), "fc45-generic"))
    r = signed["result"]
    say(f"  round-3 result has expires_at={r.get('expires_at')} (issued_at={r.get('issued_at')}, RESULT_TTL=600)")

    # Strip expires_at and RE-SIGN with the verifier's own key (simulates a pre-round-3 verifier that never set it;
    # such results exist in the lab and verify under the same pinned key).
    old = copy.deepcopy(signed)
    old["result"].pop("expires_at", None)
    old["result"]["issued_at"] = int(time.time()) - 7 * 24 * 3600            # a week old
    from tgos.verifier.service import canonical
    old["signature"] = base64.b64encode(v.key.sign(canonical(old["result"]))).decode()
    f = tmp / "old-result.json"
    f.write_text(json.dumps(old))

    ns = argparse.Namespace(file=str(f), public_key=v.public_key_b64, challenge=None,
                            expect_ak_name=None, expect_ek_pseudonym=None)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = cli.cmd_verify_result(ns)
    say(f"  verify-result on a week-old result WITH NO expires_at (pinned key): rc={rc} :: {buf.getvalue().strip()}")
    say("  !! rc=0: a pre-round-3 result is accepted as valid forever (expiry gate skipped when the field is absent)"
        if rc == 0 else "  (rejected)")
    # control: the round-3 result, expires_at forced into the past -> must be rejected
    exp = copy.deepcopy(signed)
    exp["result"]["expires_at"] = int(time.time()) - 10
    exp["signature"] = base64.b64encode(v.key.sign(canonical(exp["result"]))).decode()
    f2 = tmp / "expired.json"
    f2.write_text(json.dumps(exp))
    ns.file = str(f2)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = cli.cmd_verify_result(ns)
    say(f"  control: a result WITH a past expires_at: rc={rc} :: {buf.getvalue().strip()}")


def obs2_dashboard_env(tmp: Path):
    say("\n== OBS-2 dashboard local-status source is $TGOS_RUN_DIR/status.json (no signature) ==")
    forged_run = tmp / "attacker-run"
    forged_run.mkdir()
    # a status.json claiming all EAC checks pass, as the unprivileged user could write in their own run dir
    checks = [{"id": cid, "status": "pass", "title": cid, "basis": "measured", "detail": "forged"}
              for cid in ("TPM-1", "MB-1", "MB-2", "SB-1", "SB-2", "SB-3", "K-1", "K-2", "K-3", "K-4", "K-5", "IO-1")]
    (forged_run / "status.json").write_text(json.dumps({
        "checks": checks,
        "verdict": {"state": "met", "failing": [], "not_evaluated": [], "unverified": [], "note": "forged"},
        "last_attestation": None,
        "meta": {"format": "tgos-status-snapshot/1", "generated_at": int(time.time()),
                 "boot_id": "forged", "kernel_release": "x", "os": "x", "virtualization": "none"}}))
    os.environ["TGOS_RUN_DIR"] = str(forged_run)
    try:
        inp = gather()                         # exactly what `python3 -m tgos.dashboard` does, unprivileged
        model = build_model(inp)
    finally:
        del os.environ["TGOS_RUN_DIR"]
    say(f"  dashboard status source: {inp.status_source} path={inp.status_path}")
    say(f"  dashboard verdict tile:  state={model.verdict.state!r} label={model.verdict.label!r}")
    say("  !! the unprivileged GUI shows a forged local verdict from a user-writable file (impact: the viewer's own "
        "screen only; the signed-attestation panel is NOT affected - it re-checks the pinned key)")


def main():
    tmp = Path(tempfile.mkdtemp(prefix="r3-protocol-minor-"))
    say(f"# tgos {__import__('tgos').__version__}")
    obs1_expiry(tmp)
    obs2_dashboard_env(tmp)
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
