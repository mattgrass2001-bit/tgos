"""Shared helpers for the round-4 diff-verdict review repros (fresh-eyes reviewer; nothing here edits src/ or tests/).

Uses the CURRENT tree (/srv/tgos-lab/repo/src) unless TGOS_SRC points elsewhere (e.g. the pre-r4 snapshot), and the
repo's own test helpers read-only:
  * remeasure()/appraise_vector(): the genuine tgos-dev-protected vector (real TGOS 0.1.1 protected boot, swtpm) with an
    argument appended to GRUB's linux line, both PCR 8 events and the IMA boot_aggregate/PCR 10 recomputed exactly as an
    honest boot of that line, appraised by the REAL Verifier (only the TPM key handling is simulated: SimTPM, VIRTUAL
    anchor) - tests/test_verdict_r4.py helpers;
  * cs.appraise(): evaluate() on a GRUB-shaped log for any argv (tests/test_cmdline_semantics.py);
  * P.enforcement_ok(): the PM-2 facts an honest protected boot of a given line reports (tests/pm2_support.py).
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

REPO = Path("/srv/tgos-lab/repo")
SRC = Path(os.environ.get("TGOS_SRC", str(REPO / "src")))
sys.path[:0] = [str(SRC), str(REPO / "tests")]

import pm2_support as P                       # noqa: E402
import test_cmdline_semantics as cs           # noqa: E402
import test_ima_seal as S                     # noqa: E402
import test_verdict_r4 as R                   # noqa: E402
from tgos.policy import checks, cmdline as kcmd  # noqa: E402
from tgos.tpm import ekcert                   # noqa: E402
from tgos.verifier.service import Verifier    # noqa: E402

PROTECTED_ARGV = R.PROTECTED_ARGV


def make_harness():
    """The same (SimTPM, real Verifier) pair as the module fixture tests/test_ima_seal.harness, outside pytest."""
    work = Path(tempfile.mkdtemp(prefix="dv-harness-"))
    tpm = S.SimTPM(work)
    trust = ekcert.TrustStore()
    trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
    return tpm, Verifier(trust, S.WK, work / "state")


def honest_remote_runtime(extra: str = "", **scalars) -> dict:
    """What an honest TGOS 0.1.2 agent on the protected boot of (genuine line + extra) would send: runtime.txt plus the
    PM-2 facts of that line (every measured sysctl in force as the kernel applied it: last occurrence wins)."""
    body = R.remeasure(extra)[3]
    rt = dict(R.runtime_txt(extra), **P.enforcement_ok(body))
    vals = rt["sysctl_values"]
    fields = {"kernel/yama/ptrace_scope": "ptrace_scope", "kernel/kptr_restrict": "kptr_restrict",
              "kernel/unprivileged_bpf_disabled": "unprivileged_bpf_disabled",
              "kernel/perf_event_paranoid": "perf_event_paranoid", "kernel/kexec_load_disabled": "kexec_load_disabled"}
    for path, name in fields.items():
        if path in vals:
            rt[name] = checks._kernel_int(vals[path])
    rt.setdefault("randomize_va_space", 2)
    rt.update(scalars)
    return rt


def rows(res: dict, ids=("K-6", "PM-2", "K-9", "IO-1", "IO-2", "MB-2", "K-1")) -> str:
    by = S.by_id(res) if isinstance(res, dict) and "checks" in res else res
    out = []
    for i in ids:
        c = by.get(i)
        if c is None:
            out.append(f"  {i}: (absent)")
            continue
        st, basis, detail = (c["status"], c["basis"], c["detail"]) if isinstance(c, dict) else (c.status, c.basis, c.detail)
        out.append(f"  {i}: {st} [{basis}] {detail[:260]}")
    return "\n".join(out)


def verdict_of(res: dict) -> dict:
    return res["verdicts"]["eac_linux_v2_platform_requirements"]


def remeasure_tf(transform):
    """Like tests/test_verdict_r4.remeasure(), but the GRUB linux-line body is transformed by `transform(body) -> body`
    (e.g. a word removed), in both PCR 8 events exactly as GRUB measures an edited entry; IMA boot_aggregate and PCR 10
    recomputed (an honest boot of that line)."""
    from tgos.eventlog import ima, tcg
    from tgos.evidence import REQUIRED_BOUND_PCRS
    raw = S.raw_log(R.VM)
    edits, body = {}, ""
    for e in tcg.parse(raw).by_pcr(8):
        text = e.data.rstrip(b"\x00").decode()
        if not text.startswith(("kernel_cmdline: ", "grub_cmd: linux ")):
            continue
        prefix = "kernel_cmdline: " if text.startswith("kernel_cmdline: ") else "grub_cmd: "
        old = text[len(prefix):]
        if prefix == "grub_cmd: ":
            new = "linux " + transform(old[len("linux "):])
        else:
            new = transform(old)
            body = new
        edits[e.index] = S.tcg_event(8, tcg.EV_IPL, (prefix + new).encode() + b"\x00", new.encode())
    log_bytes = S.rewrite(raw, edits)
    ima_bytes = S.ima_with_boot_aggregate(S.raw_ima(R.VM), S.aggregate(log_bytes))
    pcrs = S.quoted_pcrs(R.VM)
    pcrs.update({p: v for p, v in tcg.parse(log_bytes).replay("sha256").items() if p in REQUIRED_BOUND_PCRS})
    pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
    return log_bytes, ima_bytes, pcrs, body


def edit_line(remove=(), append=()):
    """A transform for remeasure_tf(): drop the listed words, append others."""
    def tf(body: str) -> str:
        words = [w for w in body.split(" ") if w not in remove]
        return " ".join(words + list(append))
    return tf


def appraise_tf(h, transform, runtime: dict) -> dict:
    log_bytes, ima_bytes, pcrs, _ = remeasure_tf(transform)
    return S.appraise(h, R.VM, log_bytes, pcrs, ima_bytes, runtime=runtime)


def plain_runtime(body: str, **extra) -> dict:
    """An honest attester's runtime for a boot of `body` (GRUB's kernel_cmdline body), with the genuine VM's values."""
    kernel, _cmdline, lockdown, lsm = (S.VEC / R.VM / "runtime.txt").read_text().splitlines()[:4]
    rt = {"kernel_release": kernel, "proc_cmdline": "BOOT_IMAGE=" + body,
          "lockdown": lockdown.split("[", 1)[1].split("]", 1)[0], "lsm": lsm.split(","), "virtualization": "kvm"}
    rt.update(extra)
    return rt
