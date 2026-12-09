"""Skeptic (diff-system) DS-1: the repo's own protocol tests with the CANDIDATE token regex patched into this process
only (the tree is not modified). Shows the candidate keeps every round-4 PROTO-1 behaviour the tests pin.

usage (tgos-lab, from the repo root):  PYTHONPATH=src python3 <this file>
"""
import re
import sys

sys.dont_write_bytecode = True
from tgos.verifier import service  # noqa: E402

service._JSON_TOKEN = re.compile(rb'"[^"\\]*(?:\\.[^"\\]*)*(?:"|\\?\Z)|[\[\]{}]', re.DOTALL)
print(f"# patched in-process: service._JSON_TOKEN = {service._JSON_TOKEN.pattern!r}", flush=True)
import pytest  # noqa: E402

rc = pytest.main(["-q", "-p", "no:cacheprovider", "tests/test_round4_protocol.py", "tests/test_protocol_hardening.py"])
mod = sys.modules["tgos.verifier.service"]
print(f"# after the run: same module object: {mod is service}; pattern still the candidate: "
      f"{mod._JSON_TOKEN.pattern == service._JSON_TOKEN.pattern and b'Z' in mod._JSON_TOKEN.pattern}; pytest rc={rc}")
sys.exit(rc)
