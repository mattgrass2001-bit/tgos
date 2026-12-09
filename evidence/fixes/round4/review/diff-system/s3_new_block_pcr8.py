"""diff-system S3: does the round-4 bootentries block format (each menuentry wrapped in `if [ -f ($root)<kernel> ];
then ... fi`) change PCR 8 so the policy rejects a genuine protected boot? (lead L3 concern.)

Method: start from the GENUINE tgos-dev-protected event log (captured on 0.1.1, whose custom.cfg had NO `[ -f ]`
guards). Insert, immediately before each `menuentry ... --id tgos-general-N ... {` event in PCR 8, the
`grub_cmd: [ -f (hd0,gpt3)<kernel> ]` event GRUB 2.12 would measure for the new guard (the kernel path taken from
inside that menuentry's own `linux` line). Recompute PCR 8 + boot_aggregate honestly and appraise through the REAL
verifier. A no-regression result keeps the baseline verdict (met_on_virtual_tpm); a changed verdict is the finding.

Also appraises every genuine vector unmodified as a baseline. Run inside tgos-lab with PYTHONPATH as set by hbuild.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

sys.path[:0] = [str(Path("/srv/tgos-lab/repo/evidence/fixes/round4/verdict/repro"))]
import hbuild as H  # noqa: E402


def verdict(res):
    return res["verdicts"]["eac_linux_v2_platform_requirements"]["state"]


print(f"# TGOS_SRC={os.environ.get('TGOS_SRC', '(current tree)')}")
print("## baseline: genuine vectors, unmodified")
for vm in ("tgos-dev-protected", "tgos-dev-general", "fc45-generic", "fc45-uki"):
    header, recs = H.load(vm)
    log = H.emit(header, recs)
    ima = H.boot_aggregate_list(log) if vm.startswith("tgos") else None
    try:
        r = H.appraise(log, ima, mok_from=vm)
        print(f"  {vm:22} -> {verdict(r)}")
    except Exception as exc:  # noqa: BLE001
        print(f"  {vm:22} -> EXCEPTION {type(exc).__name__}: {exc}")

print("\n## tgos-dev-protected with the round-4 '[ -f ($root)<kernel> ]' guard added before each General menuentry")
header, recs = H.load("tgos-dev-protected")


def body_of(rec):
    d = rec["data"].rstrip(b"\x00")
    return d.decode("utf-8", "replace")


# find each General menuentry event and the kernel path inside its linux line
new_recs = []
guards = 0
for rec in recs:
    txt = body_of(rec) if rec["type"] == H.tcg.EV_IPL else ""
    m = re.search(r"menuentry .*--id (tgos-general-\d+).*", txt, re.DOTALL)
    if rec["pcr"] == 8 and m:
        lm = re.search(r"\n\tlinux (\(\S+\)\S*vmlinuz\S*) ", txt)
        if lm:
            guard_body = f"[ -f {lm.group(1)} ]".encode()
            new_recs.append(H.grub_ipl(8, b"grub_cmd: ", guard_body))
            guards += 1
            print(f"  inserted guard for {m.group(1)}: grub_cmd: {guard_body.decode()}")
    new_recs.append(rec)

print(f"  ({guards} guards inserted)")
log2 = H.emit(header, new_recs)
r2 = H.appraise(log2, H.boot_aggregate_list(log2), mok_from="tgos-dev-protected")
print(f"  verdict with new-format block -> {verdict(r2)}")
mb = r2.get("measured_boot") or {}
anomalies = [c for c in r2.get("checks", []) if c.get("id") in ("MB-2", "K-1") and c.get("status") == "fail"]
for c in anomalies:
    print(f"    {c['id']} FAIL: {c.get('detail','')[:200]}")
print("  (baseline tgos-dev-protected must stay met_on_virtual_tpm; any change is the finding)")
