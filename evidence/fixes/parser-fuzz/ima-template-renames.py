"""KI-136 evidence: each IMA entry renamed (first and last entry) and sent to the real verifier with the honest quote.

Run from the repository's root: PYTHONPATH=src python3 evidence/fixes/parser-fuzz/ima-template-renames.py
"""
import base64, contextlib, copy, io, json, sys
sys.path.insert(0, "tests")
import fuzzing as F
import test_fuzz_regression as T
from tgos.eventlog import ima
with contextlib.redirect_stdout(io.StringIO()):
    live = F.LiveVerifier()
try:
    sid, honest = live.honest_evidence()
    status, res = T._send(live, sid, honest)
    print(f"honest evidence: {status} {T._state(res)}, seal {T._seal(res)['state']}")
    raw = base64.b64decode(honest["ima_log"])
    entries = ima.parse(raw).entries
    for index in (0, len(entries) - 1):
        print(f"entry {index} ({entries[index].template!r}, {entries[index].name!r}) renamed to:")
        for name in T.RENAMES:
            sid, body = live.honest_evidence()
            body["ima_log"] = base64.b64encode(T._ima_with(raw, index, template=name)).decode()
            status, res = T._send(live, sid, body)
            seal = T._seal(res)
            print(f"  {name!r:16} -> {status} {T._state(res):19} seal {seal['state']:8} {seal['detail'][:90]}")
finally:
    live.close()
