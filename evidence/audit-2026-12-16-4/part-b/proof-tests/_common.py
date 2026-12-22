"""Shared helpers for the part-B proof tests of the fourth audit (dev 5d3df91, K-10's reading of GRUB's commands after
the kernel, KI-147). They reuse the repository's own test helpers (tests/test_ima_seal.py, tests/test_bootpath_r4.py,
tests/test_cmdline_semantics.py, tests/pm2_support.py) and the genuine 0.1.8 lab vector tests/vectors/tgos-0.1.8-protected.
tests/conftest.py is NOT loaded here, so K-10 reads only the real data/reference/boot-files.json (no test-only Fedora
entry). Run from the copy of the repository: PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider <this dir>."""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path("/tmp/audit4/part-b/repo")
TESTS = REPO / "tests"
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

import test_cmdline_semantics as cs  # noqa: E402
import test_ima_seal as S  # noqa: E402
from pm2_support import enforcement_ok  # noqa: E402
from tgos.eventlog import tcg  # noqa: E402
from tgos.evidence import REQUIRED_BOUND_PCRS  # noqa: E402
from tgos.policy import bootfiles, measured  # noqa: E402
from tgos.policy.checks import EvalContext, RuntimeState, eac_v2_verdict, evaluate  # noqa: E402
from tgos.policy.wellknown import WellKnownKeys  # noqa: E402

VEC = TESTS / "vectors"
V018 = "tgos-0.1.8-protected"
WK = WellKnownKeys.load()
assert not bootfiles.OSTREE_BOOTED.exists(), "run these tests on a machine that is not an ostree system"


def raw(vm: str = V018) -> bytes:
    return (VEC / vm / "eventlog.bin").read_bytes()


def ev(log: bytes, index: int) -> tcg.Event:
    return next(e for e in tcg.parse(log).events if e.index == index)


def find(log: bytes, pred) -> int:
    return next(e.index for e in tcg.parse(log).events if pred(e))


def ipl8(body: str, prefix: str = "grub_cmd: ") -> bytes:
    """A PCR 8 EV_IPL record as GRUB writes it (grub_tpm_verify_string): the label is not hashed, the digest is
    SHA-256 of the body (the expanded words joined by single spaces, grub_script_execute_cmdline)."""
    return S.tcg_event(8, tcg.EV_IPL, (prefix + body).encode() + b"\x00", body.encode())


def pcr9_relabel(log: bytes, index: int, label: str) -> bytes:
    """The PCR 9 record `index` with another file name as its event data. GRUB's PCR 9 label is the name passed to
    grub_file_open(); it is not covered by the digest, so the digest (and PCR 9's replay) stays as it is."""
    import struct
    e = ev(log, index)
    d = e.digests["sha256"]
    d = d if isinstance(d, bytes) else bytes.fromhex(d)
    s1 = e.digests["sha1"]
    s1 = s1 if isinstance(s1, bytes) else bytes.fromhex(s1)
    data = label.encode() + b"\x00"
    rec = (struct.pack("<III", 9, e.type, 2) + struct.pack("<H", 0x0004) + s1 + struct.pack("<H", 0x000B) + d
           + struct.pack("<I", len(data)) + data)
    return S.rewrite(log, replace={index: rec})


def local(log: bytes, vm: str = V018, wk=WK, bound=REQUIRED_BOUND_PCRS):
    """evaluate() as `tgos status` runs it (as tests/test_boot_files.py local() does): log bound to the local TPM, the
    vector's MOK variables, seal ok, the honest protected-mode enforcement facts. Returns (checks by id, verdict, mb)."""
    mb = measured.interpret(tcg.parse(log), bound_pcrs=set(bound), shims=wk.shims)
    mv = {n: (VEC / vm / "mok" / n).read_bytes() for n in S.MOK_NAMES}
    ctx = EvalContext(mode="local", log_bound=True, mok_binding=measured.bind_mok_variables(mb, mv), mok_variables=mv,
                      boot_seal="ok")
    facts = enforcement_ok(mb.kernel_cmdline.raw) if mb.kernel_cmdline else {}
    checks = evaluate(mb, RuntimeState(**dict(cs.CLEAN_RUNTIME, **facts)), wk, ctx)
    return {c.id: c for c in checks}, eac_v2_verdict(checks), mb
