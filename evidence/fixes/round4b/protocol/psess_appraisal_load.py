"""Round 4b protocol engineer, P-SESS: can ONE address starve the appraisal slots of the others?

Evidence is parsed and appraised by at most 2 requests at a time (MAX_APPRAISALS); the others wait up to 60 s for a slot.
The most expensive evidence a client can send: a software TPM of its own (no trust anchor needed: sessions are created for
any EK certificate), a valid quote, and an IMA list near the 32 MiB body limit, all of it appraised. The attacker
(198.18.0.3) runs CONNS connections, each looping over {open a session, send such evidence} for DURATION seconds; an
honest attester (198.18.0.2, genuine-size evidence) attests again and again meanwhile. Printed: the attacker's appraisals
and their time, and every honest attestation's latency and status.

ATTACKERS="198.18.0.3 198.18.0.5" (environment) spreads the attacker's connections over several addresses: the limits of
per-address caps, and the verifier's peak memory with all 16 connection slots holding full-size evidence.

usage: PYTHONPATH=<tree>/src:<tree>/tests python3 -B psess_appraisal_load.py PORT [CONNS] [DURATION] [minimal|realistic]
"""
from __future__ import annotations

import base64
import collections
import hashlib
import json
import os
import socket
import struct
import sys
import tempfile
import threading
import time
from pathlib import Path

import test_ima_seal as seal
import test_protocol_hardening as ph
import test_round4_protocol as r4
from tgos.eventlog import ima
from tgos.evidence import Evidence, derive_nonce

PORT = int(sys.argv[1])
CONNS = int(sys.argv[2]) if len(sys.argv) > 2 else 16
DURATION = float(sys.argv[3]) if len(sys.argv) > 3 else 40
KIND = sys.argv[4] if len(sys.argv) > 4 else "realistic"
ATTACKERS = os.environ.get("ATTACKERS", "198.18.0.3").split()


def b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def request(method: str, path: str, body: bytes | list[bytes], source: str, timeout: float = 130) -> tuple[int, dict]:
    parts = [body] if isinstance(body, bytes) else body          # all attacker connections share one ~31 MiB IMA string
    data = b""
    try:
        s = socket.create_connection(("127.0.0.1", PORT), timeout=timeout, source_address=(source, 0))
    except OSError as exc:
        return -1, {"error": f"connect: {exc}"}
    try:
        s.sendall(f"{method} {path} HTTP/1.1\r\nHost: x\r\nContent-Length: {sum(map(len, parts))}\r\n"
                  "Connection: close\r\n\r\n".encode())
        for part in parts:
            s.sendall(part)
        while chunk := s.recv(65536):
            data += chunk
    except OSError as exc:
        if not data:
            return -2, {"error": f"{type(exc).__name__}: {exc}"}
    finally:
        s.close()
    head, _, rest = data.partition(b"\r\n\r\n")
    try:
        return int(head.split(b" ", 2)[1]), json.loads(rest or b"{}")
    except (IndexError, ValueError):
        return -3, {"error": repr(data[:120])}


base = seal.raw_ima("fc45-generic")
if KIND == "realistic":
    big = r4.big_ima(base, 23 * 1024 * 1024)
else:                                                         # minimal 33-byte entries, up to the 300,000-entry cap
    e = struct.pack("<I", 10) + hashlib.sha1(b"").digest() + struct.pack("<I", 1) + b"a" + struct.pack("<I", 0)
    big = base + e * (299_000 - len(ima.parse(base).entries))
log = ima.parse(big)
pcrs = dict(seal.quoted_pcrs("fc45-generic"))
pcrs[10] = log.replay_prefixes()[-1]                          # the quote covers the LAST entry: every prefix is tried
work = Path(tempfile.mkdtemp(prefix="appraisal-"))
attacker, honest = ph.QNTPM(work / "a"), ph.QNTPM(work / "h")


def session(tpm, source):
    code, sess = request("POST", "/v1/sessions", json.dumps({
        "ek_public": b64(tpm.ek_public), "ak_public": b64(tpm.ak_public), "ek_certificate": b64(tpm.ek_cert_der)}).encode(),
        source)
    if code != 200:
        return code, sess, None
    return 200, sess["session_id"], tpm.activate_credential(base64.b64decode(sess["credential"]))


big_b64 = b64(big).encode()


def attacker_body(sid, secret) -> list[bytes]:
    msg, sig = attacker.quote(derive_nonce(sid, secret), pcrs)
    d = json.loads(Evidence(session_id=sid, ek_public=attacker.ek_public, ek_certificate=attacker.ek_cert_der,
                            ak_public=attacker.ak_public, quote_message=msg, quote_signature=sig,
                            quoted_pcrs={"sha256": dict(pcrs)}, event_log=seal.raw_log("fc45-generic"),
                            uefi_variables={n: (ph.VEC / "fc45-generic" / "mok" / n).read_bytes() for n in ph.MOK_NAMES},
                            runtime={}, ima_log=b"").to_json())
    del d["ima_log"]
    return [json.dumps(d)[:-1].encode() + b', "ima_log": "', big_b64, b'"}']


size = sum(map(len, attacker_body("0" * 32, b"x" * 32)))
code, sid, secret = session(attacker, "198.18.0.3")
t = time.monotonic()
code, doc = request("POST", f"/v1/sessions/{sid}/evidence", attacker_body(sid, secret), "198.18.0.3")
print(f"# attacker evidence: {size / 1048576:.1f} MiB, {len(log.entries)} IMA entries ({KIND}); ONE alone: HTTP {code} in "
      f"{time.monotonic() - t:.2f} s")

stop = time.monotonic() + DURATION
att, lock = [], threading.Lock()


def attack(source: str):
    while time.monotonic() < stop:
        code, sid, secret = session(attacker, source)
        if code != 200:
            with lock:
                att.append((f"session {code}", 0.0))
            time.sleep(0.2)
            continue
        raw = attacker_body(sid, secret)
        t = time.monotonic()
        code, _ = request("POST", f"/v1/sessions/{sid}/evidence", raw, source)
        with lock:
            att.append((f"evidence {code}", time.monotonic() - t))


threads = [threading.Thread(target=attack, args=(ATTACKERS[i % len(ATTACKERS)],)) for i in range(CONNS)]
for t in threads:
    t.start()
time.sleep(3)
rows = []
while time.monotonic() < stop - 1:
    t0 = time.monotonic()
    code, sid, secret = session(honest, "198.18.0.2")
    t1 = time.monotonic()
    if code == 200:
        raw = json.dumps(ph.body(honest, sid, derive_nonce(sid, secret))).encode()
        code2, doc = request("POST", f"/v1/sessions/{sid}/evidence", raw, "198.18.0.2", timeout=60)   # the agent's timeout
    else:
        code2, doc = 0, sid
    rows.append((code, round(t1 - t0, 2), code2, round(time.monotonic() - t1, 2), doc.get("error", "") if code2 != 200 else ""))
    time.sleep(1)
for t in threads:
    t.join()
done = [d for k, d in att if k == "evidence 200"]
print(f"# attacker ({', '.join(ATTACKERS)}) over {DURATION:.0f} s with {CONNS} connections: {dict(collections.Counter(k for k, _ in att))}; "
      f"appraised evidence took {min(done, default=0):.1f}-{max(done, default=0):.1f} s")
ok = [r for r in rows if r[0] == 200 and r[2] == 200]
print(f"# honest attester (198.18.0.2): {len(ok)} of {len(rows)} attestations served; evidence latency "
      f"max {max((r[3] for r in rows), default=0):.1f} s, session latency max {max((r[1] for r in rows), default=0):.1f} s")
for r in rows:
    print(f"   session HTTP {r[0]} {r[1]:.2f} s, evidence HTTP {r[2]} {r[3]:.2f} s {r[4]}")
