"""Review of the CMD-1/CMD-2 fix: make the review tree's tests/ importable (appraise(), grub_cmdline(), ...)."""
import os
import sys

REVIEW = os.environ.get("REVIEW_TREE", ".")
sys.path.insert(0, os.path.join(REVIEW, "tests"))
