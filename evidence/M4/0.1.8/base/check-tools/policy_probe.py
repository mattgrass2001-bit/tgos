#!/usr/bin/env python3
"""Independent check: the WHOLE verdict (the real Verifier, remote mode, as tests/test_bootpath_r4.py honest() runs it) on the genuine
protected vector tests/vectors/tgos-dev-protected, with the kernel command line changed the way the new bases would change it.
GRUB's 'linux' command and its kernel_cmdline event are re-measured as GRUB measures them, PCRs replayed, the IMA boot_aggregate
re-sealed: an honest boot whose only difference is the line. Uses the project's test helpers read-only; state goes to a temp dir.
usage: python3 -B policy_probe.py REPO"""
import sys
import tempfile
from pathlib import Path

REPO = Path(sys.argv[1])
sys.path[:0] = [str(REPO / "src"), str(REPO / "tests")]

import pm2_support as P  # noqa: E402
import test_bootpath_r4 as B  # noqa: E402
import test_ima_seal as S  # noqa: E402
from tgos.eventlog import ima, tcg  # noqa: E402
from tgos.evidence import REQUIRED_BOUND_PCRS  # noqa: E402
from tgos.tpm import ekcert  # noqa: E402
from tgos.verifier.service import Verifier  # noqa: E402

PROT = "tgos-dev-protected"
work = Path(tempfile.mkdtemp(prefix="tgos-base-check-"))
tpm = S.SimTPM(work)
trust = ekcert.TrustStore()
trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
h = (tpm, Verifier(trust, S.WK, work / "state"))
EAC = ["lockdown=integrity", "iommu.passthrough=0", "intel_iommu=on", "sysctl.kernel.kexec_load_disabled=1"]


def with_line(vm: str, fn) -> bytes:
    """B.with_kargs, generalised: apply fn to the line in GRUB's 'linux' command and in its kernel_cmdline event."""
    raw = S.raw_log(vm)
    edits = {}
    for e in tcg.parse(raw).by_pcr(8):
        text = e.data.rstrip(b"\x00").decode()
        prefix = "kernel_cmdline: " if text.startswith("kernel_cmdline: ") else "grub_cmd: "
        if text.startswith(("kernel_cmdline: ", "grub_cmd: linux ")):
            new = fn(text[len(prefix):])
            edits[e.index] = S.tcg_event(8, tcg.EV_IPL, (prefix + new).encode() + b"\x00", new.encode())
    return S.rewrite(raw, edits) if edits else raw


def appraise(raw: bytes, fn, pm2: bool) -> dict:
    """B.honest() with the runtime's /proc/cmdline changed the same way (and, optionally, honest PM-2 facts)."""
    rt = B.runtime(PROT)
    rt["proc_cmdline"] = fn(rt["proc_cmdline"])
    if pm2:
        rt.update(P.enforcement_ok(rt["proc_cmdline"]))
    ima_bytes = S.ima_with_boot_aggregate(S.raw_ima(PROT), S.aggregate(raw))
    pcrs = S.quoted_pcrs(PROT)
    pcrs.update({p: v for p, v in tcg.parse(raw).replay("sha256").items() if p in REQUIRED_BOUND_PCRS})
    pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
    res = S.appraise(h, PROT, raw, pcrs, ima_bytes, runtime=rt)
    assert res["quote"]["ok"] and res["boot"]["boot_seal"]["state"] == "ok", res["boot"]["boot_seal"]
    return res


def after_rw(words: str):
    return lambda s: s.replace(" rw ", f" rw {words} ", 1)


VARIANTS = [
    ("A  control: the genuine protected line", lambda s: s),
    ("B  + 'quiet rhgb' at the end (bootc applies a kargs.d change on update)", lambda s: s + " quiet rhgb"),
    ("B2 + 'quiet rhgb' before the TGOS words (kargs.d files in name order on install)", after_rw("quiet rhgb")),
    ("C  + 'quiet rhgb rd.driver.blacklist=nouveau,nova-core' (NVIDIA)", lambda s: s + " quiet rhgb rd.driver.blacklist=nouveau,nova-core"),
    ("D  - the four words 'ujust check-anticheat --unset-kargs' deletes", lambda s: " ".join(w for w in s.split(" ") if w not in EAC)),
    ("E  - the same, but intel_iommu=on kept (its VFIO case)", lambda s: " ".join(w for w in s.split(" ") if w not in EAC[:2] + EAC[3:])),
]
for label, fn in VARIANTS:
    raw = with_line(PROT, fn)
    line = B.interp(raw).kernel_cmdline.raw
    for pm2 in (False, True):
        res = appraise(raw, fn, pm2)
        v = res["verdicts"]["eac_linux_v2_platform_requirements"]
        print(f"--- {label} [{'0.1.2+ agent, honest PM-2 facts' if pm2 else '0.1.1 agent, no PM-2 facts'}]")
        if not pm2:
            print(f"    measured line: {line[line.index(' ') + 1:]}")
        print(f"    verdict {v['state']}; failing {v['failing']}; unverified {v['unverified']}")
        print("    " + " ".join(f"{c['id']}={c['status']}" for c in res["checks"]))
        for c in res["checks"]:
            if c["id"] in v["failing"]:
                print(f"    {c['id']}: {c['detail'][:230]}")
                print(f"      remediation: {c['remediation'][:230]}")
