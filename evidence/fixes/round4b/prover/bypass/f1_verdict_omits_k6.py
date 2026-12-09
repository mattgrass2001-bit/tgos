"""FINDING F1: eac_v2_verdict() omits K-6, so a genuine, sealed, TPM-bound PROTECTED boot whose measured kernel command
line carries an integrity-weakening parameter from TGOS's OWN K-6 reject list (requirements-matrix TGOS-K-6, "Derived
from EAC-5..EAC-8") still returns met_on_virtual_tpm.

Model (fully realistic, no forgery): the attacker boots the real shim -> allowlisted GRUB -> TGOS kernel chain, i.e. the
genuine protected boot entry, but edits the kernel command line of that entry to add one weakening parameter (root can
edit a BLS/grub entry; GRUB measures the edited line into PCR 8; IMA runs and seals PCR 0-9 honestly). We reproduce that
by replacing only the measured command line and recomputing boot_aggregate honestly - the seal is genuinely OK.

For each parameter: the verifier's own K-6 check FAILS (it detects the parameter), yet the EAC verdict is
met_on_virtual_tpm because EAC_V2_CHECKS (checks.py) does not include K-6."""
import hbuild as H
from tgos.policy.checks import EAC_V2_CHECKS

print("K-6 in EAC_V2_CHECKS verdict set?", "K-6" in EAC_V2_CHECKS, "| verdict set =", EAC_V2_CHECKS)
print()
header, recs = H.load("tgos-dev-protected")
li, ci, image, base = H.find_cmdline_idx(recs)


def run(extra: str):
    r = [dict(x, digests=dict(x["digests"]), data=x["data"]) for x in recs]
    a = f"{base} {extra}" if extra else base
    r[li] = H.grub_ipl(8, b"grub_cmd: ", f"linux {image} {a}".encode())
    r[ci] = H.grub_ipl(8, b"kernel_cmdline: ", f"{image} {a}".encode())
    log = H.emit(header, r)
    res = H.appraise(log, H.boot_aggregate_list(log))
    by = {c["id"]: c for c in res["checks"]}
    vd = res["verdicts"]["eac_linux_v2_platform_requirements"]
    return vd["state"], by["K-6"]["status"], by["MB-2"]["status"], by["K-6"]["detail"]


# Parameters from the TGOS-K-6 reject list (requirements-matrix) + the R6-recommended set, each a realistic single edit.
params = [
    "init=/bin/sh", "rdinit=/sbin/evil", "rd.break", "rd.shell", "systemd.debug_shell",
    "kgdboc=ttyS0,115200", "kgdbwait", "vfio_pci.ids=10de:2484", "mem=4G", "memmap=1M$0x1000",
    "rodata=off", "ima_appraise=off", "efi=no_disable_early_pci_dma", "nokaslr", "nosmep",
    "mitigations=off", "debugfs=on", "proc_mem.force_override=always",
]
print(f"{'parameter added to protected cmdline':38} {'VERDICT':22} {'K-6':5} {'MB-2'}")
print("-" * 80)
state0, k60, mb20, _ = run("")
print(f"{'(none / baseline protected)':38} {state0:22} {k60:5} {mb20}")
for p in params:
    state, k6, mb2, det = run(p)
    flag = "  <<< met despite K-6 fail" if state in ("met", "met_on_virtual_tpm") and k6 == "fail" else ""
    print(f"{p:38} {state:22} {k6:5} {mb2}{flag}")
