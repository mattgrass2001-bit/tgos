"""DV-R02 support, repro adapted from evidence/fixes/round4/review/diff-verdict/r02_initcall_blacklist_off_protected.py (same
method: the genuine tgos-dev-protected boot with an edited GRUB line, both PCR 8 events, the IMA boot_aggregate and PCR 10
recomputed, appraised by the REAL Verifier; only TPM key handling is simulated, VIRTUAL anchor).

Every line is the genuine protected line WITHOUT tgos.mode=protected ("judged like any distribution": Epic's 12 + K-6), plus
one initcall_blacklist= word. For the initcalls IMA needs (crypto_sha256_mod_init, crypto_sha1_mod_init, ecdh_init, cryptomgr_init, acpi_init)
the simulated seal is what root can fabricate after such a boot, because PCR 10 is still zero then (shown live:
vm_genuine_boots.log part I, vm_ima_closure.log, vm_cryptomgr.log).

  TREE=/srv/tgos-lab/snap/pre-r4b-20261204 python3 -B dvr02_repro.py     # before
  TREE=/srv/tgos-lab/repo                 python3 -B dvr02_repro.py     # now
"""
from __future__ import annotations

import hashlib
import os
import sys
import tempfile
from pathlib import Path

TREE = Path(os.environ.get("TREE", "/srv/tgos-lab/repo"))
sys.path[:0] = [str(TREE / "src"), str(TREE / "tests")]

import test_ima_seal as S                     # noqa: E402
from tgos.eventlog import ima, tcg            # noqa: E402
from tgos.evidence import REQUIRED_BOUND_PCRS  # noqa: E402
from tgos.tpm import ekcert                   # noqa: E402
from tgos.verifier.service import Verifier    # noqa: E402

VM = "tgos-dev-protected"
MARK = "tgos.mode=protected"
CASES = [("(nothing added: control)", ""), ("registers kernel.kexec_load_disabled", "kexec_core_sysctl_init"),
         ("registers kernel.kptr_restrict, dmesg_restrict", "printk_late_init"), ("starts the IOMMU driver", "pci_iommu_init"),
         ("interrupt remapping scopes", "ir_dev_scope_init"), ("kernel BTF for BPF LSM programs", "btf_vmlinux_init"),
         ("IMA's hash", "crypto_sha256_mod_init"), ("IMA's second hash", "crypto_sha1_mod_init"),
         ("TPM2_PCR_Extend sessions", "ecdh_init"), ("crypto API self-tests", "cryptomgr_init"), ("TPM enumeration", "acpi_init"),
         ("name TGOS does not know", "foo_driver_init"), ("known harmless (FF3-3)", "acpi_cpufreq_init"),
         ("CVE-2026-31431 mitigation (RHSB-2026-002)", "algif_aead_init"), ("CVE-2026-31431 mitigation", "af_alg_init"),
         ("CVE-2026-31431 mitigation", "crypto_authenc_esn_module_init")]


def boot(extra: str) -> tuple[bytes, bytes, dict, str]:
    raw, edits, body = S.raw_log(VM), {}, ""
    for e in tcg.parse(raw).by_pcr(8):
        text = e.data.rstrip(b"\x00").decode()
        prefix = "kernel_cmdline: " if text.startswith("kernel_cmdline: ") else "grub_cmd: "
        if text.startswith(("kernel_cmdline: ", "grub_cmd: linux ")):
            new = " ".join([w for w in text[len(prefix):].split(" ") if w != MARK] + ([extra] if extra else []))
            edits[e.index] = S.tcg_event(8, tcg.EV_IPL, (prefix + new).encode() + b"\x00", new.encode())
            body = new if prefix == "kernel_cmdline: " else body
    log = S.rewrite(raw, edits)
    ima_bytes = S.ima_with_boot_aggregate(S.raw_ima(VM), S.aggregate(log))
    pcrs = S.quoted_pcrs(VM)
    pcrs.update({p: v for p, v in tcg.parse(log).replay("sha256").items() if p in REQUIRED_BOUND_PCRS})
    pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
    return log, ima_bytes, pcrs, body


def main() -> None:
    work = Path(tempfile.mkdtemp(prefix="dvr02-"))
    tpm = S.SimTPM(work)
    trust = ekcert.TrustStore()
    trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
    h = (tpm, Verifier(trust, S.WK, work / "state"))
    sha = {n: hashlib.sha256((TREE / "src/tgos/policy" / n).read_bytes()).hexdigest()[:12] for n in ("checks.py", "cmdline.py", "measured.py")}
    print(f"tree {TREE} {sha}")
    print(f"{'initcall_blacklist=':26} {'verdict':20} {'failing':16} MB-2 / K-4 / K-6   MB-2 says the seal is")
    kernel, _c, lockdown, lsm = (S.VEC / VM / "runtime.txt").read_text().splitlines()[:4]
    for what, fn in CASES:
        extra = f"initcall_blacklist={fn}" if fn else ""
        log, ima_bytes, pcrs, body = boot(extra)
        rt = {"kernel_release": kernel, "proc_cmdline": "BOOT_IMAGE=" + body, "lockdown": lockdown.split("[", 1)[1].split("]", 1)[0],
              "lsm": lsm.split(","), "virtualization": "kvm"}
        res = S.appraise(h, VM, log, pcrs, ima_bytes, runtime=rt)
        v, c = res["verdicts"]["eac_linux_v2_platform_requirements"], S.by_id(res)
        seal = ("fabricable: 'keeps IMA from extending PCR 10'" if "keeps IMA from extending PCR 10" in c["MB-2"]["detail"] else
                "'verified'" if "seal verified" in c["MB-2"]["detail"] else "(not mentioned)")
        print(f"{fn or '-':26} {v['state']:20} {','.join(v['failing']) or '-':16} {c['MB-2']['status']} / {c['K-4']['status']} / "
              f"{c['K-6']['status']:6}  {seal:50} {what}")


if __name__ == "__main__":
    main()
