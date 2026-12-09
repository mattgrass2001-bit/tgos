#!/usr/bin/env python3
"""LIVE PCR 8 injection on a shim -> UKI boot (review eventlog-1 / policy-2). Run as root in a lab guest. Lab use only.

A UKI boot measures nothing into PCR 8, so first-occurrence rules have no genuine event to beat. A cheater with root
extends the real PCR 8 after boot and submits the genuine event log plus matching events (replay matches the quote):
  single     one 'kernel_cmdline: <image> <cmdline> <protected args>' event (the case reported as eventlog-1)
  grubchain  'grub_cmd: linux <image> <args>' followed by 'kernel_cmdline: <image> <args>': a well-formed GRUB kernel
             load that the PCR 8 grammar accepts, so only the IMA boot_aggregate seal can reject it
Each IMA strategy is a separate attestation session on the same (extended) TPM state:
  honest     the real IMA list (its first entry, boot_aggregate, is PCR 0-9 as the kernel saw them at start)
  none       the IMA list withheld
  forged     a list whose boot_aggregate equals H(PCR 0-9 replayed from the forged log); the TPM's PCR 10 disagrees
Expected: not_met in every session; with the real list the seal state is 'mismatch'. The runtime report lies like
append-attack.py. PCR 8 stays extended until the guest reboots.
usage: append-attack-uki.py VERIFIER_URL single|grubchain [honest|none|forged ...]
"""
import inspect as _inspect
import hashlib
import json
import os
import struct
import subprocess
import sys

sys.path.insert(0, "/usr/local/lib/tgos/src")
from tgos.agent import agent  # noqa: E402
from tgos.eventlog import ima, tcg  # noqa: E402
from tgos.status import collectors  # noqa: E402

PROT = ("lockdown=integrity module.sig_enforce=1 sysctl.kernel.kexec_load_disabled=1 intel_iommu=on "
        "amd_iommu=force_isolation iommu.passthrough=0 iommu.strict=1 lsm=lockdown,yama,integrity,selinux,bpf,landlock,ipe "
        "tgos.mode=protected")
ALG_IDS = {"sha1": 0x0004, "sha256": 0x000B, "sha384": 0x000C, "sha512": 0x000D}
url, variant = sys.argv[1], sys.argv[2]
strategies = sys.argv[3:] or ["honest", "none", "forged"]

raw = open(collectors.EVENTLOG, "rb").read()
log = tcg.parse(raw)
if [e for e in log.by_pcr(8) if e.type != tcg.EV_NO_ACTION]:
    sys.exit("PCR 8 already holds measurements: not a fresh UKI boot (reboot first)")
running = open("/proc/cmdline").read().strip()
image = f"(hd0,gpt2)/vmlinuz-{os.uname().release}"
args = f"{running} {PROT}".strip()
bodies = {"single": [("kernel_cmdline: ", f"{image} {args}")],
          "grubchain": [("grub_cmd: ", f"linux {image} {args}"), ("kernel_cmdline: ", f"{image} {args}")]}[variant]
banks = [b for b in log.algorithms if b in ALG_IDS]
forged = raw
for prefix, body in bodies:
    b = body.encode()
    digests = {bank: hashlib.new(bank, b).hexdigest() for bank in banks}
    subprocess.run(["tpm2_pcrextend", "8:" + ",".join(f"{k}={v}" for k, v in digests.items())], check=True,
                   env={**os.environ, "TPM2TOOLS_TCTI": "device:/dev/tpmrm0"})
    data = prefix.encode() + b + b"\x00"
    forged += struct.pack("<III", 8, tcg.EV_IPL, len(digests)) + b"".join(
        struct.pack("<H", ALG_IDS[k]) + bytes.fromhex(v) for k, v in digests.items()) + struct.pack("<I", len(data)) + data
open("/tmp/forged-eventlog-uki.bin", "wb").write(forged)
flog = tcg.parse(forged)
print(f"[attacker] variant={variant}: extended PCR 8 {len(bodies)}x after boot; forged log replays PCR 8 = "
      f"{flog.replay('sha256')[8].hex()[:16]}...; real /proc/cmdline: {running!r}")

real_ima = agent.read_ima_log()
rep = flog.replay("sha256")
agg = hashlib.sha256(b"".join(rep[p] for p in range(10))).digest()
tdata = b"".join(struct.pack("<I", len(f)) + f for f in (b"sha256:\x00" + agg, b"boot_aggregate\x00"))
entry0 = struct.pack("<I", 10) + hashlib.sha1(tdata).digest() + struct.pack("<I", 6) + b"ima-ng" + struct.pack("<I", len(tdata)) + tdata
rest = b""
if real_ima:
    first = ima.parse(real_ima).entries[0]
    skip = 4 + 20 + 4 + len(first.template) + 4 + len(first.hash_input)
    rest = real_ima[skip:]
forged_ima = entry0 + rest

collectors.EVENTLOG = "/tmp/forged-eventlog-uki.bin"
real_runtime = collectors.collect_runtime


def lying_runtime():
    rt = real_runtime()
    rt.proc_cmdline = f"BOOT_IMAGE={image} {args}"
    rt.lockdown, rt.kexec_load_disabled = "integrity", 1
    rt.lsm = ["lockdown", "capability", "yama", "selinux", "bpf", "landlock", "ipe", "ima", "evm"]
    rt.iommu_groups, rt.iommu_domain_types, rt.dmar_or_ivrs_present = 6, ["DMA-FQ"] * 6, True
    return rt


collectors.collect_runtime = lying_runtime
for strategy in strategies:
    agent.read_ima_log = {"honest": lambda *a, **k: real_ima, "none": lambda *a, **k: None,
                          "forged": lambda *a, **k: forged_ima}[strategy]
    try:
        _lab_http = ({'allow_insecure_http': True} if 'allow_insecure_http' in _inspect.signature(agent.attest).parameters else {})  # lab verifier: plain HTTP on 10.0.2.2
        res = agent.attest(url, save=False, **_lab_http)
    except agent.AgentError as exc:
        print(f"\n### {variant} / IMA {strategy}: attestation refused: {exc}")
        continue
    r = res["result"]
    v = r["verdicts"]["eac_linux_v2_platform_requirements"]
    seal = r["boot"].get("boot_seal") or {}
    print(f"\n### {variant} / IMA {strategy}: session {r['session_id']} ({res.get('agent_check')})")
    print(f"[verifier] quote ok: {r['quote']['ok']}; bootloader={r['boot']['bootloader']}; measured cmdline: "
          f"{(r['boot']['measured_kernel_cmdline'] or '')[:90]!r}")
    print(f"[verifier] boot_seal: {seal.get('state')} - {seal.get('detail', '')[:200]}")
    if seal.get("boot_aggregate"):
        print(f"           boot_aggregate {seal['boot_aggregate'][:32]}... vs replayed PCR 0-9 "
              f"{seal.get('replayed_pcr0_9', '')[:32]}... ({seal.get('ima_entries_bound')} IMA entries bound)")
    for c in r["checks"]:
        if c["id"] in ("MB-1", "MB-2", "SB-2", "SB-3", "K-1", "K-3", "K-4", "K-5", "IO-1", "PM-1", "MB-3"):
            print(f"  {c['id']:5} {c['status'].upper():7} {c['detail'][:200]}")
        if c["id"] == "MB-2":
            print(f"        MB-2 anomalies (event grammar): {json.dumps(c.get('evidence', {}).get('anomalies'))}")
    print(f"[verifier] VERDICT: {v['state']} failing: {v['failing']} unverified: {v['unverified']}")
