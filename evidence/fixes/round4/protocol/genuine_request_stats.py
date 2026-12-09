"""Round 4, protocol engineer (PROTO-1): sizes and JSON structure of GENUINE agent requests, from which the verifier's
per-endpoint body caps and pre-scan limits (service.SESSION_LIMITS / EVIDENCE_LIMITS) are derived. Read-only.

Inputs (never modified):
  * every content-addressed evidence copy the lab verifiers stored (<state>/results/evidence-<sha256>.json = canonical
    JSON of the evidence body a real agent POSTed), re-serialised exactly as the agent sends it (json.dumps defaults);
  * the genuine vectors in tests/vectors (event log, IMA list, quote, MOK variables, runtime.txt).
The session request (POST /v1/sessions) is not stored by the verifier; it is rebuilt from the same evidence exactly as
tgos.agent.agent.attest() builds it, and the largest one the verifier admits at all (16 chain certificates of 16 KiB).
A large physical machine's runtime block (512 IOMMU groups of 2 devices) is computed from RuntimeState.

usage (tgos-lab): cd /srv/tgos-lab/repo && PYTHONPATH=src python3 evidence/fixes/round4/protocol/genuine_request_stats.py
"""
from __future__ import annotations

import base64
import dataclasses
import glob
import json
import os
import sys

from tgos.policy.checks import RuntimeState
from tgos.verifier import service

STORES = sorted(glob.glob("/srv/tgos-lab/verifier*/results"))


def structure(raw: bytes) -> dict:
    """The quantities json_body_problem() bounds, counted the same way (whole body, strings included)."""
    depth = maxd = 0
    in_str = esc = False
    for c in raw:
        if in_str:
            if esc:
                esc = False
            elif c == 0x5C:
                esc = True
            elif c == 0x22:
                in_str = False
            continue
        if c == 0x22:
            in_str = True
        elif c in (0x5B, 0x7B):
            depth += 1
            maxd = max(maxd, depth)
        elif c in (0x5D, 0x7D):
            depth -= 1
    return {"bytes": len(raw), "depth": maxd, "containers": raw.count(b"[") + raw.count(b"{"),
            "items": raw.count(b",") + raw.count(b":"), "quotes": raw.count(b'"'), "escapes": raw.count(b"\\"),
            "ascii": raw.isascii()}


def wire(doc: dict) -> bytes:
    return json.dumps(doc).encode()      # agent._post: json.dumps(payload).encode() (default separators, ensure_ascii)


def b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def main() -> None:
    docs = []
    for store in STORES:
        for p in sorted(glob.glob(os.path.join(store, "evidence-*.json"))):
            docs.append((p, json.loads(open(p, "rb").read())))
    print(f"# genuine evidence bodies: {len(docs)} from {', '.join(STORES)}; python {sys.version.split()[0]}")
    keys = ("bytes", "depth", "containers", "items", "quotes", "escapes")
    worst = dict.fromkeys(keys, 0)
    arg = {}
    all_ascii = True
    ima_max = log_max = 0
    for p, doc in docs:
        st = structure(wire(doc))
        all_ascii &= st["ascii"]
        for k in keys:
            if st[k] > worst[k]:
                worst[k], arg[k] = st[k], os.path.basename(p)[:30]
        ima_max = max(ima_max, len(doc.get("ima_log") or ""))
        log_max = max(log_max, len(doc.get("event_log") or ""))
    print("# per-body maxima (as the agent serialises them):")
    for k in keys:
        print(f"  {k:11} {worst[k]:>9}   ({arg.get(k, '-')})")
    print(f"  all ASCII   {all_ascii}")
    print(f"  largest ima_log {ima_max} base64 chars ({ima_max * 3 // 4} bytes); largest event_log {log_max} base64 chars")

    sess = []
    for p, doc in docs:
        req = {"ek_public": doc.get("ek_public"), "ek_certificate": doc.get("ek_certificate"), "ek_chain": [],
               "ak_public": doc.get("ak_public"), "challenge": b64(bytes(64))}
        sess.append(structure(wire(req)))
    big = max(sess, key=lambda s: s["bytes"])
    print(f"# largest rebuilt session request (64-byte challenge, no TPM-stored chain): {big}")
    theo = {"ek_public": "A" * 800, "ek_certificate": b64(bytes(16384)), "ek_chain": [b64(bytes(16384))] * 16,
            "ak_public": "A" * 800, "challenge": b64(bytes(64))}
    print(f"# largest session request the verifier admits (16 x 16 KiB chain, 16 KiB EK certificate): {structure(wire(theo))}")

    dev = {"address": "0000:c4:00.0", "vendor": "0x1002", "device": "0x15bf", "class": "0x030000", "bridge": "0000:00:08.1",
           "bridge_vendor": "0x1022", "driver": "amdgpu", "iommu": "ivhd0", "removable": "fixed"}
    for groups, devices in ((64, 2), (512, 2)):
        rt = dataclasses.asdict(RuntimeState(iommu_groups=groups, iommu_domain_types=["DMA-FQ"] * groups,
                                             iommu_group_devices=[{"group": str(g), "type": "DMA-FQ",
                                                                   "devices": [dict(dev)] * devices}
                                                                  for g in range(groups)]))
        print(f"# runtime block of a physical machine with {groups} IOMMU groups x {devices} devices: "
              f"{structure(wire({'runtime': rt}))}")

    print("# verifier limits (service.py) and their margin over the genuine maxima:")
    for lim, ref in ((service.SESSION_LIMITS, structure(wire(theo))), (service.EVIDENCE_LIMITS, worst)):
        print(f"  {lim.name}: max_bytes {lim.max_bytes} ({lim.max_bytes / max(ref['bytes'], 1):.1f}x), "
              f"depth {lim.max_depth} ({lim.max_depth / max(ref['depth'], 1):.1f}x), "
              f"containers {lim.max_containers} ({lim.max_containers / max(ref['containers'], 1):.0f}x), "
              f"items {lim.max_items} ({lim.max_items / max(ref['items'], 1):.0f}x), "
              f"quotes {lim.max_quotes} ({lim.max_quotes / max(ref['quotes'], 1):.0f}x), escapes {lim.max_escapes}")


if __name__ == "__main__":
    main()
