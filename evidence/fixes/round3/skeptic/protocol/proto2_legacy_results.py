"""Skeptic (round 3, PROTO-2): is "a signed result without expires_at passes verify-result forever" reachable with
GENUINE results (no re-signing with the verifier key, which no attacker has)?

Reads the lab verifier's stored results READ-ONLY (never its key files), finds the key the lab verifier signs with
today (embedded in, and verifying, its newest result), and runs the real CLI `python3 -m tgos verify-result` on a
genuine legacy result (no expires_at) that this same key signed.

usage: PYTHONPATH=<repo>/src python3 proto2_legacy_results.py [/srv/tgos-lab/verifier/results]
"""
from __future__ import annotations

import collections
import json
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path

from tgos.verifier.service import verify_result_signature

RESULTS = Path(sys.argv[1] if len(sys.argv) > 1 else "/srv/tgos-lab/verifier/results")
now = time.time()
rows = []
for p in sorted(RESULTS.glob("*.json")):
    if p.name.startswith("evidence-"):
        continue
    try:
        signed = json.loads(p.read_text())
        r = signed["result"]
    except (OSError, ValueError, KeyError, TypeError):
        continue
    rows.append({
        "file": p, "key": signed.get("verifier_public_key"), "issued": r.get("issued_at"),
        "has_exp": "expires_at" in r, "version": (r.get("verifier") or {}).get("version"),
        "verdict": ((r.get("verdicts") or {}).get("eac_linux_v2_platform_requirements") or {}).get("state"),
        "trust": (r.get("verdicts") or {}).get("hardware_trust"), "has_subject": isinstance(r.get("subject"), dict),
        "challenge": r.get("relying_party_challenge"), "sig_ok_embedded": verify_result_signature(signed),
    })
rows.sort(key=lambda x: x["issued"] or 0)
print(f"# {len(rows)} signed results in {RESULTS} (read-only), now {int(now)}")
newest = rows[-1]
current_key = newest["key"]
print(f"# key of the newest result ({newest['file'].name}, verifier {newest['version']}): {current_key} "
      f"(signature valid with it: {newest['sig_ok_embedded']})")
by = collections.Counter((r["key"] == current_key, r["has_exp"], r["version"]) for r in rows)
for (same_key, has_exp, ver), n in sorted(by.items(), key=lambda kv: str(kv[0])):
    print(f"  same key as today: {same_key!s:5}  expires_at present: {has_exp!s:5}  verifier version {ver}: {n} results")
legacy = [r for r in rows if not r["has_exp"] and r["key"] == current_key and r["sig_ok_embedded"]]
print(f"# legacy results (no expires_at) signed by today's key, signature valid: {len(legacy)}")
if legacy:
    print(f"  issued between {time.strftime('%F %T', time.gmtime(legacy[0]['issued']))}Z and "
          f"{time.strftime('%F %T', time.gmtime(legacy[-1]['issued']))}Z; verdicts "
          f"{dict(collections.Counter(r['verdict'] for r in legacy))}; hardware_trust "
          f"{dict(collections.Counter(r['trust'] for r in legacy))}; with subject: "
          f"{sum(r['has_subject'] for r in legacy)}; with a relying-party challenge: "
          f"{sum(bool(r['challenge']) for r in legacy)}")
first_exp = next((r for r in rows if r["has_exp"]), None)
if first_exp:
    print(f"# first result WITH expires_at: {first_exp['file'].name} issued "
          f"{time.strftime('%F %T', time.gmtime(first_exp['issued']))}Z (verifier {first_exp['version']})")

env = dict(os.environ, TGOS_ATTESTATION_CONF="/nonexistent/attestation.conf")  # only the --public-key pin counts


def cli(path: Path, *extra: str) -> str:
    p = subprocess.run([sys.executable, "-m", "tgos", "verify-result", str(path), "--public-key", current_key, *extra],
                       capture_output=True, text=True, env=env, timeout=60)
    return f"rc={p.returncode} :: {(p.stdout + p.stderr).strip()}"


pick = next((r for r in legacy if r["verdict"] in ("met", "met_on_virtual_tpm")), legacy[0] if legacy else None)
if pick:
    age_h = (now - pick["issued"]) / 3600
    print(f"\n# GENUINE legacy result (not modified, not re-signed): {pick['file'].name}, verdict {pick['verdict']}, "
          f"hardware_trust {pick['trust']}, verifier {pick['version']}, {age_h:.1f} h old")
    print(f"  verify-result --public-key <today's lab key>                      : {cli(pick['file'])}")
    print(f"  ... plus --challenge <fresh 16-byte hex>                           : "
          f"{cli(pick['file'], '--challenge', secrets.token_hex(16))}")
    print(f"  ... plus --expect-ak-name <some AK name>                           : "
          f"{cli(pick['file'], '--expect-ak-name', '000b' + '00' * 32)}")
ctrl = next((r for r in reversed(rows) if r["has_exp"]), None)
if ctrl:
    print(f"\n# control: newest result WITH expires_at ({ctrl['file'].name}, {(now - ctrl['issued']) / 60:.0f} min old, "
          f"TTL 600 s): {cli(ctrl['file'])}")
