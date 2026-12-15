"""Reviewer: two properties of bind_ima_pcr10 that no test in tests/ pins down (planted faults B and C in my_mutants.py
passed the whole suite): the SHORTEST bound prefix when entries for another PCR follow it, and the pcrDigest computed
with the quote signature's hash (an AK with a SHA-384 scheme is allowed by check_attestation_key)."""
import hashlib
import struct

import pytest

import test_audit_verifier as tav
from tgos.eventlog import ima as imamod
from tgos.evidence import QUOTE_PCRS
from tgos.tpm import structures as s
from tgos.verifier import service


def _entries(pcrs):
    return b"".join(struct.pack("<I", p) + bytes(20) + struct.pack("<I", 1) + b"x" + struct.pack("<I", 0) for p in pcrs)


def _quote(digest_alg, digest):
    att, sig = tav._bind_quote([s.PCRSelection(s.ALG_SHA256, QUOTE_PCRS)], digest)
    return att, struct.pack(">HH", s.ALG_RSASSA, digest_alg) + sig[4:]


def test_rv_the_shortest_prefix_is_bound_when_entries_for_another_pcr_follow():
    raw = _entries([10, 10, 10, 11, 11, 11])          # IMA policy rules may name another PCR (pcr=11)
    prefixes = imamod.parse(raw).replay_prefixes("sha256", 10)
    assert prefixes[3] == prefixes[4] == prefixes[6]
    values = {p: hashlib.sha256(b"%d" % p).digest() for p in QUOTE_PCRS}
    values[10] = prefixes[3]
    att, sig = _quote(s.ALG_SHA256, hashlib.sha256(b"".join(values[p] for p in QUOTE_PCRS)).digest())
    _, note = service.bind_ima_pcr10(att, sig, {"sha256": {p: v for p, v in values.items() if p != 10}}, raw, None)
    assert note == "PCR 10 equals the replay of the first 3 of 6 IMA measurements."


@pytest.mark.parametrize("alg", [s.ALG_SHA256, s.ALG_SHA384, s.ALG_SHA512])
def test_rv_the_prefix_search_hashes_with_the_quote_signatures_algorithm(alg):
    raw = _entries([10] * 5)
    prefixes = imamod.parse(raw).replay_prefixes("sha256", 10)
    values = {p: hashlib.sha256(b"%d" % p).digest() for p in QUOTE_PCRS}
    values[10] = prefixes[2]
    digest = hashlib.new(s.HASH_ALGS[alg], b"".join(values[p] for p in QUOTE_PCRS)).digest()
    att, sig = _quote(alg, digest)
    _, note = service.bind_ima_pcr10(att, sig, {"sha256": {p: v for p, v in values.items() if p != 10}}, raw, None)
    assert note == "PCR 10 equals the replay of the first 2 of 5 IMA measurements."
