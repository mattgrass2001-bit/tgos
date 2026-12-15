"""Reviewer: is quote.first_matching_pcr_value exactly the old per-prefix search of bind_ima_pcr10 (dev e091fe0)?

The old search (copied below from e091fe0 service.bind_ima_pcr10 / quote.expected_pcr_digest) put the whole selection
together for every candidate. Random selections, bank orders, PCR 10 first/last/absent, several banks, missing and
wrongly sized values, sha256/sha384/sha512/sha1 digest algorithms."""
from __future__ import annotations

import hashlib
import hmac
import random

import pytest

from tgos.tpm import quote as q
from tgos.tpm import structures as s


def old_expected_pcr_digest(attest, pcr_values, digest_alg):
    blob = b""
    for sel in attest.pcr_selections:
        bank = pcr_values.get(sel.hash)
        if bank is None:
            raise KeyError(f"no {sel.hash} PCR values supplied")
        size = s.DIGEST_SIZES.get(sel.hash_alg)
        for p in sel.pcrs:
            if p not in bank:
                raise KeyError(f"PCR {p} ({sel.hash}) not supplied")
            if size is None or len(bank[p]) != size:
                raise KeyError("size")
            blob += bank[p]
    return s.tpm_hash(digest_alg, blob)


def old_search(att, pcr_values, digest_alg, candidates):
    bound = None
    trial = {bank: dict(vals) for bank, vals in pcr_values.items()}
    trial.setdefault("sha256", {})
    for k, value in enumerate(candidates):
        trial["sha256"][10] = value
        try:
            if hmac.compare_digest(old_expected_pcr_digest(att, trial, digest_alg), att.pcr_digest):
                bound = k
                break
        except (KeyError, s.TPMParseError):
            break
    return bound


def new_search(att, pcr_values, digest_alg, candidates):
    pcr_values = {b: dict(v) for b, v in pcr_values.items()}
    pcr_values.setdefault("sha256", {})        # as bind_ima_pcr10 does before it calls the search
    try:
        return q.first_matching_pcr_value(att, pcr_values, digest_alg, "sha256", 10, candidates)
    except (KeyError, s.TPMParseError):
        return None


BANKS = [s.ALG_SHA1, s.ALG_SHA256, s.ALG_SHA384, s.ALG_SHA512, s.ALG_SHA3_256]


def _attest(selections, digest):
    return s.Attest(s.TPM_GENERATED_VALUE, s.TPM_ST_ATTEST_QUOTE, b"", b"", s.ClockInfo(0, 0, 0, True), 0,
                    pcr_selections=selections, pcr_digest=digest)


@pytest.mark.parametrize("seed", range(400))
def test_rv_new_prefix_search_equals_the_old_one(seed):
    rnd = random.Random(seed)
    banks = rnd.sample(BANKS, rnd.randint(1, 3))
    if s.ALG_SHA256 not in banks and rnd.random() < 0.8:
        banks[rnd.randrange(len(banks))] = s.ALG_SHA256
    sels = []
    for alg in banks:
        mode = rnd.choice(["random", "first", "last", "only10", "no10", "all"])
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
        sels.append(s.PCRSelection(alg, tuple(sorted(pcrs))))
    values = {}
    for sel in sels:
        size = s.DIGEST_SIZES[sel.hash_alg]
        values[sel.hash] = {p: rnd.randbytes(size) for p in range(24)}
    values.setdefault("sha256", {})
    values["sha256"].pop(10, None)
    # faults: a missing value or a wrong size, sometimes
    fault = rnd.random()
    if fault < 0.1:
        b = rnd.choice(list(values))
        if values[b]:
            values[b].pop(rnd.choice(list(values[b])))
    elif fault < 0.2:
        b = rnd.choice(list(values))
        if values[b]:
            p = rnd.choice(list(values[b]))
            values[b][p] = values[b][p] + b"\x00"
    elif fault < 0.25:
        values.pop(rnd.choice(list(values)))
    candidates = [rnd.randbytes(32) for _ in range(rnd.randint(1, 30))]
    if rnd.random() < 0.15:
        candidates[rnd.randrange(len(candidates))] = rnd.randbytes(rnd.choice([31, 33]))
    digest_alg = rnd.choice([s.ALG_SHA256, s.ALG_SHA384, s.ALG_SHA512, s.ALG_SHA1])
    k = rnd.randrange(len(candidates) + 1)          # == len: no candidate matches
    digest = rnd.randbytes(s.DIGEST_SIZES[digest_alg])
    if k < len(candidates):
        trial = {b: dict(v) for b, v in values.items()}
        trial.setdefault("sha256", {})[10] = candidates[k]
        try:
            digest = old_expected_pcr_digest(_attest(sels, b""), trial, digest_alg)
        except KeyError:
            pass
    att = _attest(sels, digest)
    covered = any(sel.hash_alg == s.ALG_SHA256 and 10 in sel.pcrs for sel in sels)
    old = old_search(att, values, digest_alg, candidates) if covered else None
    new = new_search(att, values, digest_alg, candidates) if covered else None
    assert old == new, (sels, k, old, new, digest_alg, {b: len(v) for b, v in values.items()}, [len(c) for c in candidates], fault)


def test_rv_new_search_reports_a_wrongly_sized_candidate_only_when_reached():
    """Old: a wrongly sized candidate (never produced by replay) broke the loop when reached. New: also when reached."""
    sels = [s.PCRSelection(s.ALG_SHA256, (0, 10))]
    vals = {"sha256": {0: bytes(32)}}
    good = bytes([7]) * 32
    digest = hashlib.sha256(bytes(32) + good).digest()
    att = _attest(sels, digest)
    for cands in ([good, b"x"], [b"x", good]):
        assert old_search(att, vals, s.ALG_SHA256, cands) == new_search(att, vals, s.ALG_SHA256, cands)
