#!/usr/bin/env python3
"""CPU time of ONE appraisal whose measured kernel line is far longer than the 2047 bytes the kernel keeps (a TPM-holding attester
chooses what it extends into PCR 8; the evidence body may be 32 MiB). REAL Verifier.appraise(), both PCR 8 events paired as GRUB
logs them. Usage: p6_long_line_cpu.py <MiB of line> [token]"""
import json, resource, sys, time
import h
S, tcg, ima = h.S, h.tcg, h.ima
mib, token = float(sys.argv[1]), (sys.argv[2] if len(sys.argv) > 2 else "a")
raw, edits = S.raw_log(h.VM), {}
pad = " ".join([token] * int(mib * 2**20 / (len(token) + 1)))
for e in tcg.parse(raw).by_pcr(8):
    text = e.data.rstrip(b"\x00").decode()
    if text.startswith(("kernel_cmdline: ", "grub_cmd: linux ")):
        prefix, rest = text.split(": ", 1)
        new = rest + " " + pad
        edits[e.index] = S.tcg_event(8, tcg.EV_IPL, f"{prefix}: {new}".encode() + b"\x00", new.encode())
log_bytes = S.rewrite(raw, edits)
ima_bytes = S.ima_with_boot_aggregate(S.raw_ima(h.VM), S.aggregate(log_bytes))
pcrs = S.quoted_pcrs(h.VM)
pcrs.update({p: v for p, v in tcg.parse(log_bytes).replay("sha256").items() if p in h.REQUIRED_BOUND_PCRS})
pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
sid, body = S.evidence_body(h.harness(), h.VM, log_bytes, pcrs, ima_bytes, runtime={})
size = len(json.dumps(body))
t = time.process_time()
res = h.harness()[1].appraise(sid, body)
cpu = time.process_time() - t
v = res["result"]["verdicts"]["eac_linux_v2_platform_requirements"]
print(f"line {mib} MiB of '{token}': evidence body {size / 2**20:.1f} MiB (limit 32), appraisal CPU {cpu:.1f} s, peak RSS "
      f"{resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024:.0f} MiB, signed result {len(json.dumps(res)) / 2**20:.1f} MiB, {v['state']} {v['failing']}")
