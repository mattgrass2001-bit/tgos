"""Round 4, protocol engineer (PROTO-1): what one request can make the verifier allocate, before and after the fix, and
the resulting memory bound behind MemoryMax in lab/verifier-start.sh.

Adapted from the reviewer's evidence/fixes/round3/review/protocol/mem_amplification.py (old repo path replaced; same
payloads, same method: one fresh child process per scenario, peak RSS increase from ru_maxrss).

  A. the reviewer's unauthenticated payloads (~32 MiB): json.loads(raw) as the round-3 do_POST ran it for ANY path,
     versus service.parse_request_json(raw, EVIDENCE_LIMITS), the only parse the round-4 handler runs (evidence endpoint,
     open session, inside an appraisal slot);
  B. the worst body the round-4 pre-scan still ADMITS: the evidence limits exhausted (20,000 containers, 250,000
     separators, 500,000 quotes) plus base64 filling the rest of 32 MiB;
  C. an honest maximum-size evidence through the whole verifier (create_session + appraise, simulated TPM keys,
     genuine fc45 event log): a sealed protected boot whose IMA list has realistic ima-ng entries up to ~32 MiB of body.

usage (tgos-lab): cd <tree> && PYTHONPATH=src python3 <this file> [tests-dir]
"""
from __future__ import annotations

import os
import subprocess
import sys

MIB = 1024 * 1024
TESTS = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.getcwd(), "tests")

CHILD_PRELUDE = r"""
import json, resource, sys, os
def rss(): return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
"""

CHILD_A = CHILD_PRELUDE + r"""
from tgos.verifier import service
kind, path = sys.argv[1], sys.argv[2]
D = 32
units = {"ints": (b"0,", b"[", b"0]"), "empty-lists": (b"[],", b"[", b"[]]"), "empty-dicts": (b"{},", b"[", b"{}]"),
         "nested-lists": (b"[" * D + b"]" * D + b",", b"[", b"[]]")}
unit, head, tail = units[kind]
limit = service.MAX_BODY - 64
raw = head + unit * ((limit - len(head) - len(tail)) // len(unit)) + tail
before = rss()
if path == "old":
    obj = json.loads(raw)                       # round 3: Handler.do_POST, for any path, before routing
    out = type(obj).__name__
else:
    try:
        service.parse_request_json(raw, service.EVIDENCE_LIMITS)
        out = "ADMITTED"
    except service.VerifierError as exc:
        out = "refused: " + str(exc)[:70]
print(f"{before:.0f} {rss():.0f} {len(raw)} {out}")
"""

CHILD_B = CHILD_PRELUDE + r"""
from tgos.verifier import service
L = service.EVIDENCE_LIMITS
# Spend every budget on objects: separators (',' + ':') <= max_items, '"' <= max_quotes, brackets <= max_containers.
# A list element costs 1 separator and yields 1 object; 2-character strings defeat CPython's 1-character cache.
n_cont = L.max_containers - 16                       # [7] lists (one int each)
n_str = L.max_items - n_cont - 64                    # "ab" strings in one list
assert 2 * n_str + 16 <= L.max_quotes
parts = [b'{"a":[', b",".join([b"[7]"] * n_cont), b'],"c":[', b",".join([b'"ab"'] * n_str), b'],"d":"']
body = b"".join(parts)
filler = L.max_bytes - len(body) - 2
raw = body + b"A" * filler + b'"}'
problem = service.json_body_problem(raw, L)
before = rss()
obj = service.parse_request_json(raw, L) if problem is None else None
print(f"{before:.0f} {rss():.0f} {len(raw)} {'ADMITTED' if obj is not None else 'refused: ' + problem}")
"""

CHILD_C = CHILD_PRELUDE + r"""
sys.path.insert(0, sys.argv[1])
import base64, hashlib, tempfile
from pathlib import Path
import test_ima_seal as seal, test_protocol_hardening as ph
from tgos.eventlog import ima
from tgos.evidence import derive_nonce
from tgos.verifier import service
log_bytes, ima_bytes, pcrs, cmd = seal.protected_boot()
target = int(sys.argv[2])
out, size, i = [ima_bytes], len(ima_bytes), 0
while size < target:
    path = f"/usr/lib64/python3.15/site-packages/pkg{i % 997}/module_{i}.cpython-315.pyc".encode()
    e = seal.ima_entry("ima-ng", [b"sha256:\x00" + hashlib.sha256(path).digest(), path + b"\x00"])
    out.append(e); size += len(e); i += 1
ima_bytes = b"".join(out); del out
pcrs = dict(pcrs); pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
work = Path(tempfile.mkdtemp(prefix="r4-membound-"))
tpm = ph.QNTPM(work / "t")
v = ph.verifier_for(tpm, work / "state", qualified_signer="enforce")
sid, secret, _ = ph.session(v, tpm)
raw = json.dumps(ph.body(tpm, sid, derive_nonce(sid, secret), log_bytes=log_bytes, pcrs=pcrs, ima_bytes=ima_bytes,
                         runtime=seal.protected_runtime(cmd))).encode()
del ima_bytes
import gc; gc.collect()
before = rss()
body = service.parse_request_json(raw, service.EVIDENCE_LIMITS)   # what the handler does inside its appraisal slot
raw = None
r = v.appraise(sid, body)["result"]
print(f"{before:.0f} {rss():.0f} {len(json.dumps(body))} {r['verdicts']['eac_linux_v2_platform_requirements']['state']}"
      f"/seal={r['boot']['boot_seal']['state']}/ima_entries={i + len(seal.raw_ima('fc45-generic'))}")
"""


CHILD_D = CHILD_PRELUDE + r"""
sys.path.insert(0, sys.argv[1])
import hashlib, struct, tempfile
from pathlib import Path
import test_ima_seal as seal, test_protocol_hardening as ph
from tgos.eventlog import ima
from tgos.evidence import derive_nonce
from tgos.verifier import service
entry = struct.pack("<I", 10) + hashlib.sha1(b"").digest() + struct.pack("<I", 1) + b"a" + struct.pack("<I", 0)  # 33 B
n = int(sys.argv[2])
ima_bytes = entry * n
pcrs = seal.quoted_pcrs("fc45-generic")
value = bytes(32)                                       # PCR 10 = replay of the crafted list (the TPM really extended it)
for _ in range(n):
    value = hashlib.sha256(value + hashlib.sha256(b"").digest()).digest()
pcrs[10] = value
work = Path(tempfile.mkdtemp(prefix="r4-membound-d-"))
tpm = ph.QNTPM(work / "t")
v = ph.verifier_for(tpm, work / "state", qualified_signer="enforce")
sid, secret, _ = ph.session(v, tpm)
raw = json.dumps(ph.body(tpm, sid, derive_nonce(sid, secret), pcrs=pcrs, ima_bytes=ima_bytes)).encode()
del ima_bytes
import gc; gc.collect()
before = rss()
body = service.parse_request_json(raw, service.EVIDENCE_LIMITS)
raw = None
r = v.appraise(sid, body)["result"]
print(f"{before:.0f} {rss():.0f} {len(json.dumps(body))} seal={r['boot']['boot_seal']['state']}: "
      f"{r['boot']['boot_seal']['detail'][:60]}")
"""


def child(code: str, *args: str) -> tuple[float, float, int, str]:
    p = subprocess.run([sys.executable, "-c", code, *args], capture_output=True, text=True, timeout=1200,
                       env=dict(os.environ))
    if p.returncode:
        return 0.0, 0.0, 0, f"child failed rc={p.returncode}: {p.stderr.strip()[-300:]}"
    before, after, size, what = p.stdout.strip().split(" ", 3)
    return float(before), float(after), int(size), what


def main() -> None:
    from tgos.verifier import service
    print(f"# python {sys.version.split()[0]}; MAX_BODY {service.MAX_BODY}, session cap {service.MAX_SESSION_BODY}, "
          f"MAX_CONNECTIONS {service.MAX_CONNECTIONS}, MAX_APPRAISALS {service.MAX_APPRAISALS}, "
          f"MAX_OPEN_SESSIONS {service.MAX_OPEN_SESSIONS}")
    print("## A. reviewer payloads (~32 MiB): peak RSS increase of the parse step, fresh process each")
    print("#  kind          path  body_MiB  peak_increase_MiB  amplification  outcome")
    for kind in ("ints", "empty-lists", "empty-dicts", "nested-lists"):
        for path in ("old", "new"):
            b, a, size, what = child(CHILD_A, kind, path)
            inc = a - b
            print(f"   {kind:13} {path:4} {size / MIB:8.1f}  {inc:17.0f}  {inc / (size / MIB):12.1f}x  {what}")
    print("## B. worst body the round-4 evidence pre-scan still admits (limits exhausted, 32 MiB)")
    b, a, size, what = child(CHILD_B)
    worst_b = a - b
    print(f"   body {size / MIB:.1f} MiB: peak increase {worst_b:.0f} MiB ({worst_b / (size / MIB):.1f}x)  {what}")
    print("## C. honest maximum-size evidence through create_session + appraise (realistic IMA entries)")
    worst_c = 0.0
    for target in (8 * MIB, 23 * MIB):
        b, a, size, what = child(CHILD_C, TESTS, str(target))
        worst_c = max(worst_c, a - b)
        print(f"   IMA list ~{target / MIB:.0f} MiB -> evidence body {size / MIB:.1f} MiB: peak increase {a - b:.0f} MiB "
              f"(baseline RSS {b:.0f} MiB)  {what}")
    print("## D. a TPM-holding client (session AK, valid quote) sends an IMA list of minimal 33-byte entries")
    worst_d = 0.0
    for n in (service.MAX_IMA_ENTRIES, (service.MAX_BODY * 3 // 4 - 256 * 1024) // 33):   # the most that fits the body
        b, a, size, what = child(CHILD_D, TESTS, str(n))
        worst_d = max(worst_d, a - b)
        print(f"   {n} entries -> evidence body {size / MIB:.1f} MiB: peak increase {a - b:.0f} MiB  {what}")
    worst = max(worst_b, worst_c, worst_d)
    base = 64.0
    bound = base + service.MAX_CONNECTIONS * service.MAX_BODY / MIB + service.MAX_APPRAISALS * worst
    print("## bound = idle verifier (~64 MiB) + MAX_CONNECTIONS buffered evidence bodies + MAX_APPRAISALS x worst parse/"
          "appraisal peak (B, C, D)")
    print(f"   {base:.0f} + {service.MAX_CONNECTIONS} x {service.MAX_BODY / MIB:.0f} + {service.MAX_APPRAISALS} x "
          f"{worst:.0f} = {bound:.0f} MiB  (lab/verifier-start.sh MemoryMax default 2G = 2048 MiB)")


if __name__ == "__main__":
    main()
