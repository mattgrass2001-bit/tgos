"""Reviewer: the real bind_ima_pcr10 of e091fe0 and of the fixed tree, over 1,500 random quotes that the fixed parser
accepts (one to three banks, any order, PCR 10 first/last/alone/absent, missing or wrongly sized values, digest
SHA-1/256/384, with and without an IMA list). Each case's seal state, note and bound PCR 10 must be identical."""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
OLD = os.path.join(HERE, "old_src", "src")
NEW = os.environ.get("PYTHONPATH", "").split(os.pathsep)[0] or os.path.join(HERE, "..", "..", "..", "..", "src")


def _run(src):
    out = subprocess.run([sys.executable, os.path.join(HERE, "bind_cases.py"), "0", "1500"],
                         env=dict(os.environ, PYTHONPATH=src), capture_output=True, text=True, check=True,
                         cwd=tempfile.gettempdir())
    return out.stdout.splitlines()


def test_rv_bind_ima_pcr10_old_and_new_agree_on_every_accepted_selection():
    old, new = _run(OLD), _run(os.path.abspath(NEW))
    assert len(old) == len(new) == 1500
    diff = [(a, b) for a, b in zip(old, new) if a != b]
    assert not diff, diff[:3]
    import json
    bound = sum(1 for line in new if json.loads(line)["note"].startswith("PCR 10 equals"))
    assert bound > 300, bound           # the cases exercise real matches, not just refusals
