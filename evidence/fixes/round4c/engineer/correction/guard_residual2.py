#!/usr/bin/env python3
"""COVER residual 2 (round 4c correction): the completeness guard must consult K6_REVIEWED, not rubber-stamp an 'efi' prefix.

OLD guard (first pass): base.startswith('efi') / an OTHER_CHECK set -> any efi= element, and no5lvl/mem_encrypt, pass with no
reference to K6_REVIEWED, so a future unreviewed efi= element (or a dropped reason) is NOT flagged. NEW guard: exact
K6_REVIEWED for efi= elements, base-review for everything else, efi= falls through otherwise. This prints both on the same
words. usage (tgos-lab): python3 -B guard_residual2.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents if (p / "src/tgos").exists()) / "src"))
sys.dont_write_bytecode = True
from tgos.policy import cmdline as kcmd

PROT = "/vmlinuz root=UUID=x tgos.mode=protected"
def _counted(word, vf=("", "=1", "=0", "=x", "=on", "=off", "=always", "=force")):
    return any(kcmd.k6_findings(kcmd.parse(f"{PROT} {word}{v}")).gating for v in vf)

def OLD(word):
    if _counted(word):
        return "counted"
    base = word.split("=", 1)[0]
    if base in kcmd.K6_REVIEWED or word in kcmd.K6_REVIEWED:
        return "reviewed"
    if base in {"nokaslr", "mem_encrypt", "no5lvl"} or base.startswith(("efi",)):
        return "other-check/reviewed"       # <-- rubber stamp: never consulted K6_REVIEWED for efi=/no5lvl/mem_encrypt
    return None

def NEW(word):
    if _counted(word):
        return "counted"
    if word in kcmd.K6_REVIEWED:
        return "reviewed"
    base = word.split("=", 1)[0]
    if base == "efi":
        return "reviewed" if word == "efi" else None
    return "reviewed" if base in kcmd.K6_REVIEWED else None

WORDS = ["efi", "efi=debug", "efi=novamap", "efi=no_disable_early_pci_dma", "efi=an_unreviewed_future_element",
         "no5lvl", "mem_encrypt", "mem_encrypt=on"]
print(f"{'word':38} {'OLD guard':22} {'NEW guard':22} flagged-now?")
for w in WORDS:
    o, n = OLD(w), NEW(w)
    print(f"{w:38} {str(o):22} {str(n):22} {'YES (would be a finding)' if n is None else ''}")
print("\n# the only change: efi=<unreviewed element> is 'other-check/reviewed' (OLD, rubber-stamped) -> None (NEW, flagged).")
print("# every CURRENT efi word stays counted/reviewed, so the completeness test still passes; no verdict changes.")
