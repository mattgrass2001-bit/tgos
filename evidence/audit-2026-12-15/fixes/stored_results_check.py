"""Every JSON file stored under evidence/ read with strict_json_loads, and every stored signed result checked with its
embedded key (verify_result_signature). Second round of the audit fixes: the stricter readers (no unpaired surrogates,
base64 in its one spelling) must not make a stored file unreadable or a stored signature invalid.

Run from the repository root:  PYTHONPATH=src python3 evidence/audit-2026-12-15/fixes/stored_results_check.py
"""
from __future__ import annotations

import json
from pathlib import Path

from tgos.evidence import strict_json_loads
from tgos.verifier.service import verify_result_signature

n = ok = signed = valid = 0
for f in sorted(Path("evidence").rglob("*.json")):
    try:
        raw = f.read_bytes()
        json.loads(raw)
    except (OSError, ValueError):
        continue
    n += 1
    try:
        doc = strict_json_loads(raw)
    except ValueError as exc:
        print(f"strict_json_loads refuses {f}: {exc}")
        continue
    ok += 1
    if isinstance(doc, dict) and "signature" in doc and "verifier_public_key" in doc:
        signed += 1
        valid += verify_result_signature(doc)
print(f"{n} JSON files under evidence/ that json.loads reads; strict_json_loads reads {ok}; {signed} carry a signature; "
      f"{valid} of those verify with their embedded key")
