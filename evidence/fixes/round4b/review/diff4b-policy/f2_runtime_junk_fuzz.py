#!/usr/bin/env python3
"""Fuzz evaluate() with nested random JSON in every RuntimeState field (attester data) on protected and general lines, local and
remote: any exception (HTTP 400/500 instead of a signed result; `tgos status` abort) or a PASS that junk created."""
import collections, json, random, sys, time, traceback
import h
from tgos.policy.checks import EvalContext, RuntimeState, evaluate, eac_v2_verdict
from tgos.policy import measured
S, cs = h.S, h.cs
allow = measured.grub_allowlist_for(S.WK)
measured.grub_allowlist_for = lambda wk: allow
ATOMS = [None, True, False, 0, 1, -1, 2, 17, 2**31, 2**64, 10**400, 1.5, -0.0, 1e308, "", "0", "1", "x", "identity", "DMA", "0x1002", "0x030000", "amdgpu",
         "ivhd0", "masked", "failed", "ok", "000001fffffdffff", "4294836223\t511", "off", " ", "7.4", "7.3.5", "7" * 4000 + ".9", "confidentiality",
         "integrity", "nan", " ", "\x00", "kernel/yama/ptrace_scope"]
KEYS = ["boot_id", "hardening", "sysctl", "hardening_error", "sysctl_error", "pid1_capbnd", "usermodehelper_bset", "rawio_holders", "rawio_holders_total",
        "rawio_scan_error", "units", "result", "problems", "errors", "iommu_type_lock", "active", "pid", "comm", "starttime", "mask_files", "load_state",
        "active_state", "unit_file_state", "group", "type", "devices", "vendor", "device", "class", "bridge", "bridge_vendor", "driver", "iommu", "removable",
        "address", "tgos-protected-hardening.service", "tgos-protected-sysctl.service", "kernel/yama/ptrace_scope", "kernel/kexec_load_disabled", "x"]


def junk(r, depth=0):
    x = r.random()
    if depth > 4 or x < .45:
        return r.choice(ATOMS)
    if x < .7:
        return [junk(r, depth + 1) for _ in range(r.randint(0, 4))]
    return {r.choice(KEYS): junk(r, depth + 1) for _ in range(r.randint(0, 6))}


def mutate(r, obj, depth=0):
    """Replace a random subtree of a well-formed report."""
    if isinstance(obj, dict) and obj and r.random() < .85 and depth < 5:
        k = r.choice(list(obj))
        return {**obj, k: mutate(r, obj[k], depth + 1)}
    if isinstance(obj, list) and obj and r.random() < .7 and depth < 5:
        i = r.randrange(len(obj))
        return obj[:i] + [mutate(r, obj[i], depth + 1)] + obj[i + 1:]
    return junk(r, depth)


lines = {"protected": cs.STOCK_ARGV + cs.PROTECTED, "general": cs.STOCK_ARGV + cs.without("tgos.mode")}
from tgos.eventlog import tcg
from tgos.evidence import REQUIRED_BOUND_PCRS
mbs = {k: measured.interpret(tcg.parse(cs.log_for(v)), bound_pcrs=set(REQUIRED_BOUND_PCRS)) for k, v in lines.items()}
fields = list(RuntimeState.__dataclass_fields__)
r = random.Random(20261207)
crashes, n, t0 = collections.Counter(), 0, time.time()
N = int(sys.argv[1]) if len(sys.argv) > 1 else 60000
for n in range(N):
    which, mode = r.choice(list(mbs)), r.choice(["remote", "local"])
    mb = mbs[which]
    common = dict(log_bound=True, mok_binding=measured.bind_mok_variables(mb, cs.MOK), mok_variables=cs.MOK, boot_seal="ok")
    ctx = (EvalContext(mode="remote", tpm_trust="physical", ek_ok=True, ak_bound=True, quote_ok=True, **common) if mode == "remote"
           else EvalContext(mode="local", **common))
    base = dict(cs.CLEAN_RUNTIME, **h.P.enforcement_ok(mb.kernel_cmdline.raw))
    for _ in range(r.randint(1, 3)):
        f = r.choice(fields + ["protected_enforcement"] * 12 + ["iommu_group_devices"] * 5 + ["sysctl_values"] * 3)
        base[f] = mutate(r, base[f]) if base.get(f) and r.random() < .7 else junk(r)
    base = json.loads(json.dumps(base))
    try:
        ch = evaluate(mb, RuntimeState(**base), S.WK, ctx)
        eac_v2_verdict(ch)
        json.dumps([c.to_dict() for c in ch])
    except Exception as exc:  # noqa: BLE001
        tb = traceback.extract_tb(exc.__traceback__)[-1]
        key = (type(exc).__name__, str(exc)[:90], f"{tb.filename.split('/')[-1]}:{tb.lineno} {tb.line[:110]}", mode)
        if key not in crashes:
            print("EXCEPTION", key)
        crashes[key] += 1
print(f"{N} reports, {time.time() - t0:.0f} s, exceptions: {sum(crashes.values())} of {len(crashes)} kinds")
