"""Run service.bind_ima_pcr10 of whatever tgos is on PYTHONPATH over deterministic random cases; print one JSON line
per case. Used by test_rv_bind_old_vs_new.py with the old (e091fe0) and the new src."""
from __future__ import annotations

import hashlib
import json
import random
import struct
import sys

from tgos.eventlog import ima as imamod
from tgos.tpm import structures as s
from tgos.verifier import service

BANKS = [s.ALG_SHA1, s.ALG_SHA256, s.ALG_SHA384, s.ALG_SHA512]


def tpm2b(b):
    return struct.pack(">H", len(b)) + b


def violation_ima(n):
    return (struct.pack("<I", 10) + bytes(20) + struct.pack("<I", 1) + b"x" + struct.pack("<I", 0)) * n


def selection(entries):
    return struct.pack(">I", len(entries)) + b"".join(struct.pack(">HB", alg, len(bm)) + bm for alg, bm in entries)


def bitmap(pcrs, size=3):
    b = bytearray(size)
    for p in pcrs:
        b[p // 8] |= 1 << (p % 8)
    return bytes(b)


def case(seed):
    rnd = random.Random(seed)
    banks = rnd.sample(BANKS, rnd.randint(1, 3))
    if s.ALG_SHA256 not in banks:
        banks[rnd.randrange(len(banks))] = s.ALG_SHA256
    entries, order = [], []
    for alg in banks:
        mode = rnd.choice(["random", "first", "last", "only10", "no10", "all", "agent"])
        pcrs = set(rnd.sample(range(24), rnd.randint(0, 24)))
        if mode == "first":
            pcrs = {p for p in pcrs if p > 10} | {10}
        elif mode == "last":
            pcrs = {p for p in pcrs if p < 10} | {10}
        elif mode == "only10":
            pcrs = {10}
        elif mode == "no10":
            pcrs.discard(10)
        elif mode == "all":
            pcrs = set(range(24))
        elif mode == "agent":
            pcrs = set(range(16))
        size = 3 if max(pcrs, default=0) < 24 else 3
        entries.append((alg, bitmap(pcrs, size)))
        order.append((alg, sorted(pcrs)))
    names = {s.ALG_SHA1: "sha1", s.ALG_SHA256: "sha256", s.ALG_SHA384: "sha384", s.ALG_SHA512: "sha512"}
    values = {names[alg]: {p: rnd.randbytes(s.DIGEST_SIZES[alg]) for p in range(24)} for alg in banks}
    fault = rnd.random()
    if fault < 0.08:
        b = rnd.choice(list(values))
        values[b].pop(rnd.choice([p for p in values[b] if p != 10] or [0]), None)
    elif fault < 0.16:
        b = rnd.choice(list(values))
        p = rnd.choice([p for p in values[b] if p != 10])
        values[b][p] += b"\x00"
    elif fault < 0.2:
        values.pop(rnd.choice(list(values)))
    n = rnd.randint(0, 40)
    raw = violation_ima(n) if rnd.random() > 0.1 else None
    prefixes = (imamod.parse(raw) if raw is not None else imamod.ImaLog()).replay_prefixes("sha256", 10)
    digest_alg = rnd.choice([s.ALG_SHA256, s.ALG_SHA384, s.ALG_SHA1])
    k = rnd.randrange(len(prefixes) + 1)
    digest = rnd.randbytes(s.DIGEST_SIZES[digest_alg])
    if k < len(prefixes):
        blob = b""
        ok = True
        for alg, pcrs in order:
            bank = values.get(names[alg], {})
            for p in pcrs:
                v = prefixes[k] if (alg == s.ALG_SHA256 and p == 10) else bank.get(p)
                if v is None:
                    ok = False
                    break
                blob += v
        if ok:
            digest = hashlib.new(s.HASH_ALGS[digest_alg], blob).digest()
    att = (struct.pack(">IH", s.TPM_GENERATED_VALUE, s.TPM_ST_ATTEST_QUOTE) + tpm2b(b"\x00\x0b" + bytes(32))
           + tpm2b(bytes(32)) + struct.pack(">QIIB", 1, 7, 0, 1) + struct.pack(">Q", 1)
           + selection(entries) + tpm2b(digest))
    sig = struct.pack(">HH", s.ALG_RSASSA, digest_alg) + tpm2b(b"\x01" * 256)
    pv = {b: dict(v) for b, v in values.items()}
    seal, note = service.bind_ima_pcr10(att, sig, pv, raw, None)
    return {"seed": seed, "state": seal.state, "note": note,
            "pcr10": pv.get("sha256", {}).get(10, b"").hex(), "k": k, "n": len(prefixes)}


if __name__ == "__main__":
    lo, hi = int(sys.argv[1]), int(sys.argv[2])
    for seed in range(lo, hi):
        print(json.dumps(case(seed)))
