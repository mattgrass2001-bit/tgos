import os
import sys
from pathlib import Path

# The review tree's tests directory (test_protocol_hardening, test_ima_seal helpers). The tree under test comes from
# PYTHONPATH (src of the review tree, or a mutated copy).
REVIEW = os.environ.get("REVIEW_TREE", str(Path(__file__).resolve().parents[4]))   # default: this repository
sys.path.insert(0, os.path.join(REVIEW, "tests"))
