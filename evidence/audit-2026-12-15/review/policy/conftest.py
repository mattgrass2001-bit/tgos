"""Review of the policy fixes (audit 2026-12-15): make the review tree's test helpers importable.

Run from the repository root:  PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider evidence/audit-2026-12-15/review/policy/
REVIEW_TREE (default ., the repository root) names the tree whose tests/ hold the helpers and vectors.
"""
import os
import sys
from pathlib import Path

TREE = Path(os.environ.get("REVIEW_TREE", "."))
sys.path.insert(0, str(TREE / "tests"))
