"""Round-3 policy-honesty evidence: full check details through the REAL Verifier (simulated TPM, VIRTUAL EK anchor) on
boots built from the genuine fc45-generic vector, plus the genuine vectors themselves. Usage: python3 honesty_evidence.py REPO"""
import hashlib
import sys
import tempfile
from pathlib import Path

REPO = Path(sys.argv[1])
sys.path[:0] = [str(REPO / "src"), str(REPO / "tests")]

import test_cmdline_semantics as cs  # noqa: E402
import test_ima_seal as seal  # noqa: E402
from tgos.eventlog import ima, tcg  # noqa: E402
from tgos.evidence import REQUIRED_BOUND_PCRS  # noqa: E402
from tgos.tpm import ekcert  # noqa: E402
from tgos.verifier.service import Verifier  # noqa: E402

work = Path(tempfile.mkdtemp(prefix="r3-honesty-"))
tpm = seal.SimTPM(work)
trust = ekcert.TrustStore()
trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor (VIRTUAL)")
H = (tpm, Verifier(trust, seal.WK, work / "state"))
DMA = b"DMA Protection Disabled"


def with_dma(log_bytes):
    sep = next(e.index for e in tcg.parse(log_bytes).by_pcr(7) if e.type == tcg.EV_SEPARATOR)
    return seal.rewrite(log_bytes, insert_before={sep: seal.tcg_event(7, tcg.EV_EFI_ACTION, DMA)})


def booted(log_bytes, vm="fc45-generic"):
    ima_bytes = seal.ima_with_boot_aggregate(seal.raw_ima(vm), seal.aggregate(log_bytes))
    pcrs = seal.quoted_pcrs(vm)
    pcrs.update({p: v for p, v in tcg.parse(log_bytes).replay("sha256").items() if p in REQUIRED_BOUND_PCRS})
    pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
    return ima_bytes, pcrs


def show(title, res, ids=("TPM-1", "IO-1", "IO-2", "K-5", "K-8", "K-9", "VIRT-1")):
    v = res["verdicts"]["eac_linux_v2_platform_requirements"]
    print(f"\n=== {title}")
    print(f"verdict={v['state']} failing={v['failing']} unverified={v['unverified']} hardware_trust="
          f"{res['verdicts']['hardware_trust']} quote_ok={res['quote']['ok']} seal={res['boot']['boot_seal']['state']}")
    by = {c["id"]: c for c in res["checks"]}
    for i in ids:
        if i in by:
            print(f"  {i:6} {by[i]['status']:7} [{by[i]['basis']}] {by[i]['detail']}")
        else:
            print(f"  {i:6} (not emitted)")


log_p, ima_p, pcrs_p, body = seal.protected_boot()
rt = seal.protected_runtime(body)
show("A. Protected Gaming Mode boot (genuine fc45-generic GRUB vector + protected-kargs.conf, sealed), honest runtime",
     seal.appraise(H, "fc45-generic", log_p, pcrs_p, ima_p, runtime=rt))
rt_omit = dict(rt, iommu_groups=None, iommu_domain_types=[], dmar_or_ivrs_present=None, virtualization="none")
show("B. Same boot; attester omits every runtime IOMMU fact and claims virtualization 'none' (vfy_agent v1 (3))",
     seal.appraise(H, "fc45-generic", log_p, pcrs_p, ima_p, runtime=rt_omit))
dma_log = with_dma(log_p)
ima_d, pcrs_d = booted(dma_log)
show("C. Same boot, firmware measured EV_EFI_ACTION 'DMA Protection Disabled' into PCR 7 before the separator; attester "
     "claims DMAR + 6 translated groups (exp7 / v1_io1 D)", seal.appraise(H, "fc45-generic", dma_log, pcrs_d, ima_d, runtime=rt))
idx = next(e.index for e in tcg.parse(dma_log).by_pcr(7) if e.type == tcg.EV_EFI_ACTION and e.text() == DMA.decode())
show("D. Hiding attempt: the TPM holds C's PCR 7, the uploaded log drops the DMA event",
     seal.appraise(H, "fc45-generic", seal.rewrite(dma_log, {idx: None}), pcrs_d, ima_d, runtime=rt), ids=("MB-1", "IO-1"))
for vm in seal.VMS:
    show(f"E. Genuine vector {vm} (general boot, genuine vTPM quote values and IMA list); attester claims 'none'",
         seal.appraise(H, vm, seal.raw_log(vm), seal.quoted_pcrs(vm), seal.raw_ima(vm), runtime={"virtualization": "none"}),
         ids=("TPM-1", "MB-2", "IO-1", "K-5", "VIRT-1"))

print("\n=== F. policy-3: iommu.passthrough / iommu.strict spellings on the protected line (remote, physical anchor policy)")
argv = cs.STOCK_ARGV + cs.PROTECTED
for tok, vals in (("iommu.passthrough=0", ["0", "n", "no", "No", "off", "OFF", "false", "f", "disable", "0x1", "01",
                                           "off,pt", "1", "on"]),
                  ("iommu.strict=1", ["1", "y", "yes", "on", "ON", "true", "enable", "1,0", "10", "0", "off"])):
    name = tok.split("=")[0]
    for val in vals:
        a = [x for x in argv if x != tok] + [f"{name}={val}"]
        _, c, v = cs.appraise(a, "remote")
        print(f"  {name}={val:8} IO-1={c['IO-1'].status:5} IO-2={c['IO-2'].status:5} verdict={v['state']}")
print(f"\n# source hashes: " + " ".join(f"{p}={hashlib.sha256((REPO / p).read_bytes()).hexdigest()[:12]}" for p in (
    "src/tgos/policy/checks.py", "src/tgos/policy/cmdline.py", "src/tgos/policy/measured.py", "src/tgos/verifier/service.py")))
