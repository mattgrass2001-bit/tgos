#!/usr/bin/python3
"""Take each word of data/protected-kargs.conf out of a start in Protected Gaming Mode and print what changes in the real policy's checks: on the PC itself and at a verifier (UNIT).

    PYTHONPATH=src python3 each-word.py      from the root of a checkout, also of one from before the change
"""
import sys
from pathlib import Path

sys.path[:0] = ["tests", "src"]
import test_cmdline_semantics as cs
import test_deployment_pin as T
import test_settings as SET
from tgos.policy import checks as C, virtual

virtual.firmware = lambda log: ""                    # as in tests/conftest.py: the test's start-up log is one of a virtual machine and stands for a PC's
words = [w for line in Path("data/protected-kargs.conf").read_text().splitlines() for w in line.split("#")[0].split()]
words = [next(x for x in cs.PROTECTED if x.startswith("lsm=")) if w.startswith("lsm=") else w for w in words]


def start(where, gone=None):
    own = {"own_words": words} if where == "local" and hasattr(C.EvalContext, "own_words") else {}
    return T.appraise(cs.STOCK_ARGV + [w for w in words if w != gone], where, words=SET.words(), entry={"records_state": True, "releases": ("0.9.0",)}, **own)


for where, title in (("local", "On the PC (tgos status)"), ("remote", "At a verifier")):
    full, verdict = start(where)
    print(f"{title}. With every word: {verdict['state']}, PM-1 {full['PM-1'].status}")
    for w in words:
        c, verdict = start(where, w)
        changed = [f"{i} {full[i].status} -> {c[i].status}" for i in full if c[i].status != full[i].status]
        text = [i for i in full if c[i].status == full[i].status and (c[i].detail, c[i].remediation) != (full[i].detail, full[i].remediation)]
        print(f"  without {w.split(',')[0]}: {verdict['state']}; " + (", ".join(changed) or "no status changes") + (f"; the text of {', '.join(text)}" if text else "" if changed else ", no text changes"))
