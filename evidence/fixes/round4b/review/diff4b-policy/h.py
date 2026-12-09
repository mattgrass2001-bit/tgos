"""Shared harness of the diff4b-policy review scripts: an HONEST boot of any kernel line, appraised by the REAL Verifier.

Genuine data: tests/vectors/tgos-dev-protected (TGOS 0.1.1, OVMF Secure Boot, swtpm: VIRTUAL TPM). The two PCR 8 events are
re-measured exactly as GRUB measures an edited entry, IMA's boot_aggregate and PCR 10 are recomputed for that boot, and only
the TPM's key handling is simulated (tests/test_ima_seal.SimTPM). Nothing in src/ or tests/ is changed.

Run:  PYTHONPATH=<tree>/src python3 -B <script>     (the tests/ directory of the same tree is used)"""
import sys, tempfile
from pathlib import Path

import tgos

TREE = Path(tgos.__file__).resolve().parents[2]
sys.path.insert(0, str(TREE / "tests"))
sys.dont_write_bytecode = True
import pm2_support as P                                                   # noqa: E402
import test_cmdline_semantics as cs                                       # noqa: E402
import test_ima_seal as S                                                 # noqa: E402
from tgos.eventlog import ima, tcg                                        # noqa: E402
from tgos.evidence import REQUIRED_BOUND_PCRS                             # noqa: E402
from tgos.policy import checks, measured                                  # noqa: E402
from tgos.policy import cmdline as kcmd                                   # noqa: E402
from tgos.tpm import ekcert                                               # noqa: E402
from tgos.verifier.service import Verifier                                # noqa: E402

VM = "tgos-dev-protected"
MARK = "tgos.mode=protected"
_H = None


def harness():
    global _H
    if _H is None:
        work = Path(tempfile.mkdtemp(prefix="diff4b-policy-"))
        tpm = S.SimTPM(work)
        trust = ekcert.TrustStore()
        trust.add_file(tpm.ca_path, "virtual", label="diff4b-policy-anchor")
        _H = (tpm, Verifier(trust, S.WK, work / "state"))
    return _H


def line(remove=(), append=()):
    raw, edits, body = S.raw_log(VM), {}, ""
    for e in tcg.parse(raw).by_pcr(8):
        text = e.data.rstrip(b"\x00").decode()
        if not text.startswith(("kernel_cmdline: ", "grub_cmd: linux ")):
            continue
        prefix, rest = text.split(": ", 1)
        new = " ".join([w for w in rest.split(" ") if w not in remove] + list(append))
        edits[e.index] = S.tcg_event(8, tcg.EV_IPL, f"{prefix}: {new}".encode() + b"\x00", new.encode())
        if prefix == "kernel_cmdline":
            body = new
    return S.rewrite(raw, edits), body


def honest_runtime(body: str, enforcement: bool) -> dict:
    kernel, _, lockdown, lsm = (S.VEC / VM / "runtime.txt").read_text().splitlines()[:4]
    rt = {"kernel_release": kernel, "proc_cmdline": "BOOT_IMAGE=" + body, "virtualization": "kvm",
          "lockdown": lockdown.split("[", 1)[1].split("]", 1)[0], "lsm": lsm.split(",")}
    if enforcement:
        rt.update(P.enforcement_ok(body))
    return rt


def remote(remove=(), append=(), runtime=None, enforcement=True) -> dict:
    """The REAL Verifier's result for an honest, sealed boot of the genuine protected line with words removed/appended."""
    log_bytes, body = line(remove, append)
    ima_bytes = S.ima_with_boot_aggregate(S.raw_ima(VM), S.aggregate(log_bytes))
    pcrs = S.quoted_pcrs(VM)
    pcrs.update({p: v for p, v in tcg.parse(log_bytes).replay("sha256").items() if p in REQUIRED_BOUND_PCRS})
    pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
    protected = MARK in body
    rt = honest_runtime(body, enforcement and protected)
    rt.update(runtime or {})
    res = S.appraise(harness(), VM, log_bytes, pcrs, ima_bytes, runtime=rt)
    assert res["boot"]["boot_seal"]["state"] == "ok"
    return res


def verdict(res):
    return res["verdicts"]["eac_linux_v2_platform_requirements"]


def show(label, res, ids=("K-6",), width=170):
    v, c = verdict(res), S.by_id(res)
    print(f"{label:58} {v['state']:20} failing={v['failing']} " + " ".join(f"{i}={c[i]['status']}" for i in ids))
    return v, c


print(f"# tree: {TREE}")
