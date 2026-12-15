"""`tgos attest` against an unpinned verifier whose self-signed answer has an unpaired surrogate (sent as the ASCII escape
\\ud800) in a text field that cmd_attest prints. Run as its own process so that stdout is a real pipe; prints nothing of
its own and exits with cli.main's code (or Python's 1 on a traceback). argv[1]: the dotted field to set, argv[2]: tmp dir.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "tests"))   # the repository's tests/


class MP:   # the small part of pytest's monkeypatch these helpers use
    def setattr(self, obj, name, value, raising=True):
        setattr(obj, name, value)


import test_audit_verifier as t   # noqa: E402
from tgos import cli              # noqa: E402

field, tmp = sys.argv[1], Path(sys.argv[2])
mp = MP()
t._unpinned_agent(mp, tmp)
if len(sys.argv) > 3 and sys.argv[3] == "status":    # second run: `tgos status` with the saved latest.json
    sys.exit(cli.main(["status"]))
result = t._printable_result()
t._set(field, "\ud800")(result)
t._answering(mp, b'{"session_id": "s1", "credential": "AAAA"}', t._self_signed(result))
sys.exit(cli.main(["attest", "--verifier", "http://127.0.0.1:9"]))
