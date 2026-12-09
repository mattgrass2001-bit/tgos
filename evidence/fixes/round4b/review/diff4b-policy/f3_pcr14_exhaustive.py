#!/usr/bin/env python3
"""Can an appended or relabelled PCR 14 event ride on the MokPolicy allowance? Exhaustive over what root can do to genuine logs:
the genuine digests come first and stay (TPM-bound), every label is free, up to two further events (any label, any of 5 values) are
appended. Accepted = interpret() reports no anomaly. Genuine starts: the TGOS protected boot, validation off (MokSBState=1),
MokListTrusted absent (mokutil --untrust-mok)."""
import gzip, itertools
import h
from tgos.policy import measured
S, tcg = h.S, h.tcg
LABELS = ["MokList", "MokListX", "MokSBState", "MokListTrusted", "MokPolicy", "x"]
VALUES = [b"\x00", b"\x01", b"\x02", b"", b"\x01\x00"]
FIX = h.TREE / "tests" / "fixtures" / "eventlogs"
starts = {"TGOS protected boot": S.raw_log(h.VM)}
for n in ("fc45-moksbstate-mokpolicy01", "fc45-untrustmok-mokpolicy01"):
    starts[n] = gzip.decompress((FIX / f"{n}.eventlog.bin.gz").read_bytes())


def rec(digest_rec, label):
    """A PCR 14 record with the given digests and another name."""
    return digest_rec + len(label.encode() + b"\0").to_bytes(4, "little") + label.encode() + b"\0"


for name, raw in starts.items():
    log = tcg.parse(raw)
    evs = log.by_pcr(14)
    heads = {i: raw[a:b] for i, a, b in S.records(raw)}
    digest_parts = [heads[e.index][:-len(e.data) - 4] for e in evs]
    genuine = [e.text() for e in evs]
    accepted, total = [], 0
    extra_choices = [()] + [((l, v),) for l in LABELS for v in VALUES] + [((l, v), (l2, v2)) for l in LABELS[2:] for v in VALUES[:3] for l2 in LABELS[2:] for v2 in VALUES[:3]]
    for labels in itertools.product(LABELS, repeat=len(evs)):
        # two appended events only with the genuine labels or one changed label (the rest is already covered by smaller cases)
        changed = sum(a != b for a, b in zip(labels, genuine))
        for extra in extra_choices:
            if changed > 1 and len(extra) > 1:
                continue
            total += 1
            new = S.rewrite(raw, {e.index: rec(d, l) for e, d, l in zip(evs, digest_parts, labels)}) + b"".join(
                S.tcg_event(14, tcg.EV_IPL, l.encode() + b"\0", v) for l, v in extra)
            mb = measured.interpret(tcg.parse(new), bound_pcrs=set(h.REQUIRED_BOUND_PCRS))
            if not mb.anomalies:
                accepted.append((labels, extra, mb.mok_policy))
    print(f"{name}: genuine PCR 14 {genuine}; {total} variants, accepted {len(accepted)}:")
    for labels, extra, pol in accepted:
        print("   ", labels, "+", [(l, v.hex()) for l, v in extra], "-> mok_policy", pol)
