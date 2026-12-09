"""Final review: the same words through the REAL Verifier on the genuine sealed protected vector (SimTPM, offline).
PYTHONPATH=src:tests python3 -m pytest -q -s -p no:cacheprovider evidence/fixes/round4c/final-review/verifier_words.py"""
import test_verdict_r4 as R
from test_ima_seal import harness  # noqa: F401
def test_words(harness):  # noqa: F811
    for w in ("nolapic", "disableapic", "video=efifb:base:0x80000000", "video=efifb:macbook", "video=macbook", "video=efifb:stride:65536,height:16384"):
        v = R.verdict(R.appraise_vector(harness, w)); print(f"\n{w:45s} {v['state']:20s} {v['failing']}", end="")
