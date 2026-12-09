"""Independent prover3 mutation check: on the CURRENT (round-3) tree, neuter each fix element in memory and
confirm the boot-path attacks flip from not_met back to met_on_virtual_tpm. Proves which code is load-bearing.

For each mutant we re-run three attacks through the REAL Verifier:
  A1  fc45-uki residual (PCR 8 forged GRUB chain; PCR 4 anchor is what should block it)
  A4  shim -> old signed kernel directly + forged chain (PCR 4 anchor)
  A5c genuine protected GRUB boot whose measured line carries initcall_blacklist=security_initcall_late (ima_seal_params)
Mutants:
  baseline   no patch (expect all not_met)
  no_anchor  measured.tgos_boot_path -> always-ok BootPath (removes the PCR 4/8/9 anchor)
  no_seal    measured.ima_seal_params -> empty (removes the IMA-disabling-parameter rule)
  both       both neutered (reproduces pre-round-3 behaviour for these vectors)
"""
import sys, tempfile
from pathlib import Path
REPO = Path("/srv/tgos-lab/repo")
sys.path[:0] = [str(REPO / "src"), str(REPO / "tests")]
import tgos                              # noqa: E402
from tgos.policy import measured        # noqa: E402
import test_bootpath_anchor as A        # noqa: E402
import test_ima_seal as S               # noqa: E402

print(f"# tgos imported from {Path(tgos.__file__).parent}")
work = Path(tempfile.mkdtemp(prefix="prover3-mut-"))
from tgos.tpm import ekcert             # noqa: E402
from tgos.verifier.service import Verifier  # noqa: E402
tpm = S.SimTPM(work)
trust = ekcert.TrustStore(); trust.add_file(tpm.ca_path, "virtual", label="prover3")
vfy = (tpm, Verifier(trust, S.WK, work / "state"))
body = A.protected_body()
uki = S.raw_log("fc45-uki")

def verdict(res):
    return res["verdicts"]["eac_linux_v2_platform_requirements"]["state"]

def run_attacks():
    out = {}
    out["A1"] = verdict(A.appraise_ima_off(vfy, "fc45-uki",
                        uki + b"".join(A.forged_grub_chain(body, pcr4=False, pcr9=False)), body))
    raw, _ = A._direct_kernel_boot()
    out["A4"] = verdict(A.appraise_ima_off(vfy, "fc45-generic", raw + b"".join(A.forged_grub_chain(body)), body))
    lb, bd = A._protected_grub_boot("initcall_blacklist=security_initcall_late")
    out["A5c"] = verdict(A.appraise_ima_off(vfy, "fc45-generic", lb, bd))
    return out

orig_path, orig_seal = measured.tgos_boot_path, measured.ima_seal_params
from types import SimpleNamespace  # noqa: E402


def permissive_path(mb, shims, grubs=None):
    """Simulate the pre-round-3 absence of the anchor: an always-ok BootPath with the fields the detail strings read."""
    bp = measured.BootPath()
    bp.grub = SimpleNamespace(label="MUTANT-GRUB")
    k = mb.boot_apps[2] if len(mb.boot_apps) > 2 else mb.boot_apps[-1]
    bp.kernel = SimpleNamespace(index=k.index, sha256=k.sha256)
    return bp


mutants = {
    "baseline":  (orig_path, orig_seal),
    "no_anchor": (permissive_path, orig_seal),
    "no_seal":   (orig_path, lambda cmd: measured.ImaSealParams()),
    "both":      (permissive_path, lambda cmd: measured.ImaSealParams()),
}
for name, (p, sp) in mutants.items():
    measured.tgos_boot_path, measured.ima_seal_params = p, sp
    print(f"{name:10} {run_attacks()}")
measured.tgos_boot_path, measured.ima_seal_params = orig_path, orig_seal
