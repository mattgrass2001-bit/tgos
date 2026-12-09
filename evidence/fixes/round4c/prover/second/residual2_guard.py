#!/usr/bin/env python3
"""Prover (round 4c, second proof): RESIDUAL 2 - the COVER completeness guard really consults K6_REVIEWED.

Imports the shipped test helper _reviewed_or_judged from tests/test_round4c.py and shows: a future unreviewed efi= element is
flagged (None), every current efi word resolves, and popping a K6_REVIEWED reason makes that word unaccounted (None).
usage (tgos-lab): PYTHONPATH=src:tests python3 -B residual2_guard.py"""
import sys
sys.dont_write_bytecode = True
import test_round4c as T                                       # the shipped test module (helper lives there)
from tgos.policy import cmdline as kcmd

rows = [("efi=an_unreviewed_future_element", None), ("efi", "reviewed"), ("efi=no_disable_early_pci_dma", "counted"),
        ("efi=debug", "reviewed"), ("efi=novamap", "reviewed"), ("efi=nochunk", "reviewed"),
        ("efi=nosoftreserve", "reviewed"), ("efi=disable_early_pci_dma", "reviewed"),
        ("no5lvl", "reviewed"), ("mem_encrypt", "reviewed")]
bad = 0
for word, want in rows:
    got = T._reviewed_or_judged(word)
    ok = got == want
    bad += not ok
    print(f"  {word:34} -> {str(got):10} (want {want}){'' if ok else '   MISMATCH'}")
saved = kcmd.K6_REVIEWED.pop("no5lvl")
try:
    after = T._reviewed_or_judged("no5lvl")
    print(f"  no5lvl with its reason popped -> {after}  (guard rests on K6_REVIEWED: {'OK' if after is None else 'STILL STAMPED'})")
    bad += after is not None
finally:
    kcmd.K6_REVIEWED["no5lvl"] = saved
print(f"mismatches: {bad}")
