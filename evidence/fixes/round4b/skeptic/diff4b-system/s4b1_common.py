"""Skeptic (diff4b-system), S4B-1: shared helpers. Crafted evidence through the real Verifier.appraise(), with the code under test optionally
changed IN THIS PROCESS ONLY (nothing in the repository is edited):
  as-is       the tree as it is
  map         the fix the reviewer proposes: as_written() looks the token up in a map {normalised token: spelling} built once per line
  map+prot    the same, and KernelCmdline.protected computed once per line (it scans every parameter, and
              iommu_allowlist_violations() evaluates it for every IOMMU word)
Needs PYTHONPATH=<tree>/src:<tree>/tests."""
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
import test_bootpath_r4 as R4  # noqa: E402
import test_protocol_hardening as ph  # noqa: E402
from tgos.evidence import derive_nonce  # noqa: E402
from tgos.policy import cmdline as kcmd  # noqa: E402

WORK = "/srv/tgos-lab/r4b-skeptic-system"


def install(name: str) -> None:
    if name == "as-is":
        return
    if hasattr(kcmd, "as_written"):
        original = kcmd.as_written

        def as_written(cmd, token):
            if cmd is None:
                return token
            table = cmd.__dict__.get("_spelling")
            if table is None:
                table = cmd.__dict__["_spelling"] = {}
                for k, v, r in cmd.spelled():
                    table.setdefault(kcmd._tok(k, v), kcmd._tok(r, v))
            return table.get(token, token)
        probe = kcmd.parse(b"(hd0)/vmlinuz a-b=1 a_b=1 a_b=2 sysctl.a-b=1 quiet quiet a-b")       # same answers as the original
        for t in ["a_b=1", "a_b=2", "a_b", "quiet", "sysctl.a-b=1", "absent", "", "a-b=1"]:
            assert as_written(probe, t) == original(probe, t), t
        kcmd.as_written = as_written
    if name == "map+prot":
        plain = kcmd.KernelCmdline.protected.fget

        def protected(self):
            if "_prot" not in self.__dict__:
                self.__dict__["_prot"] = plain(self)
            return self.__dict__["_prot"]
        kcmd.KernelCmdline.protected = property(protected)


class Bench:
    """One simulated TPM and one Verifier; run() appraises one evidence body whose measured line ends in `words`."""

    def __init__(self):
        self.dir = Path(tempfile.mkdtemp(prefix="skb-", dir=WORK))
        self.tpm = ph.QNTPM(self.dir / "t")
        self.v = ph.verifier_for(self.tpm, self.dir / "state")

    def run(self, vm: str, words: str) -> tuple[float, int, dict]:
        raw = R4.with_kargs(vm, words)
        sid, secret, _ = ph.session(self.v, self.tpm)
        body = ph.body(self.tpm, sid, derive_nonce(sid, secret), vm, log_bytes=raw)
        size = len(json.dumps(body))
        t = time.process_time()
        result = self.v.appraise(sid, body)["result"]
        dt = time.process_time() - t
        shutil.rmtree(self.dir / "state" / "results", ignore_errors=True)
        return dt, size, result

    def close(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)


def expand(word: str, n: int) -> str:
    """'{i}' becomes the index; a word starting with '1:' is ONE parameter whose value has n comma-separated elements."""
    if word.startswith("1:"):
        name, element = word[2:].split("=", 1)
        return name + "=" + ",".join(element.replace("{i}", str(i)) for i in range(n))
    return " ".join(word.replace("{i}", str(i)) for i in range(n))
