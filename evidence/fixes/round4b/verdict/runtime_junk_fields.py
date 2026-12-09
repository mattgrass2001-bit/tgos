"""Round 4b, DV-R05: every RuntimeState field with every JSON type, through the REAL Verifier (genuine protected vector,
honest TGOS 0.1.2 agent otherwise). Attester data must be judged, never crash the appraisal; and junk must never turn a
verdict that would not be met into a met one. Prints every (field, junk) that raises, and every verdict that stays met.

usage (tgos-lab): [TGOS_SRC=<tree>/src] python3 -B runtime_junk_fields.py
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, "/srv/tgos-lab/repo/evidence/fixes/round4/review/diff-verdict")
import dv_common as D                        # noqa: E402  (honours TGOS_SRC)
from dv_common import R                      # noqa: E402
from tgos.policy.checks import RuntimeState  # noqa: E402

JUNK = ["x", "", 7, -1, 2**70, 1.5, True, False, [], ["a"], [1], [[1]], [{"a": 1}], [None], {}, {"a": 1}, {"devices": [1]},
        [{"type": "identity", "devices": [1]}], [{"type": ["identity"], "group": {}, "devices": [{"address": [1]}]}],
        "\ud800", "x" * 5000, "9" * 5000]


def main():
    h = D.make_harness()
    base = D.honest_remote_runtime("")
    print(f"src under test: {D.SRC}")
    assert D.verdict_of(R.appraise_vector(h, "", runtime=base))["state"] == "met_on_virtual_tpm"
    raised, states = [], Counter()
    for f in RuntimeState.__dataclass_fields__:
        for j in JUNK:
            rt = dict(base, **{f: j})
            try:
                states[(f, D.verdict_of(R.appraise_vector(h, "", runtime=rt))["state"])] += 1
            except Exception as exc:  # noqa: BLE001
                raised.append((f, repr(j)[:60], f"{type(exc).__name__}: {str(exc)[:90]}"))
    print(f"fields {len(RuntimeState.__dataclass_fields__)}, junk values {len(JUNK)}, raised: {len(raised)}")
    for r in raised:
        print("  RAISED", *r, sep=" | ")
    print("verdicts per field (met = the field does not gate, or the junk value is harmless):")
    for f in RuntimeState.__dataclass_fields__:
        print(f"  {f:28} " + " ".join(f"{s}={n}" for (g, s), n in sorted(states.items()) if g == f))


if __name__ == "__main__":
    main()
