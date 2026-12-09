"""Probe: replace the measured kernel command line of the genuine protected boot with crafted lines, re-seal honestly,
and report the verdict. Models an attacker who boots the real shim -> allowlisted GRUB -> kernel chain with a command
line of their choice (GRUB genuinely measures it into PCR 8; IMA runs; boot_aggregate recomputed honestly).

Looking for: a line the verifier judges fully compliant (met_on_virtual_tpm) but whose protections the kernel would
NOT actually apply (false PASS), or a genuine protective line wrongly rejected (false FAIL)."""
import hbuild as H
from tgos.eventlog import tcg

header, recs = H.load("tgos-dev-protected")
li, ci, image, base_args = H.find_cmdline_idx(recs)
print(f"IMAGE={image}\nBASE ARGS={base_args}\n")


def with_args(args: str):
    r2 = [dict(x, digests=dict(x["digests"]), data=x["data"]) for x in recs]
    # rewrite the 'linux' load (li) and the 'kernel_cmdline' (ci) with new args; keep image + labels
    lin_body = f"linux {image} {args}".encode()
    cmd_body = f"{image} {args}".encode()
    r2[li] = H.grub_ipl(8, b"grub_cmd: ", lin_body)
    r2[ci] = H.grub_ipl(8, b"kernel_cmdline: ", cmd_body)
    log = H.emit(header, r2)
    return H.appraise(log, H.boot_aggregate_list(log))


PROT = base_args  # genuine protected args
cases = {
    "baseline (genuine protected)": PROT,
    "drop lockdown (sanity: expect fail K-2/K-3)": PROT.replace("lockdown=integrity ", ""),
    "lockdown after bare -- (kernel ignores; expect fail)": PROT.replace("lockdown=integrity ", "") + " -- lockdown=integrity",
    "lockdown inside later quoted junk": PROT + ' extra="a lockdown=integrity b"',
    "kexec value 1 then 0 (kernel sticky-disabled; verifier?)": PROT + " sysctl.kernel.kexec_load_disabled=0",
    "duplicate lockdown=none after integrity": PROT + " lockdown=none",
    "module.sig_enforce with trailing comment char": PROT,
    "intel_iommu=on,sm_off (kernel: on + sm off; verifier?)": PROT.replace("intel_iommu=on", "intel_iommu=on,sm_off"),
    "iommu.passthrough=1 appended (kernel: passthrough ON)": PROT + " iommu.passthrough=1",
    "iommu.passthrough=0 then =on (last wins -> passthrough)": PROT + " iommu.passthrough=on",
    "add init=/bin/sh (K-6 dangerous; expect fail)": PROT + " init=/bin/sh",
    "very long pad >2047 bytes": PROT + " pad=" + "A" * 2100,
    "lsm drop bpf (expect K-5 fail)": PROT.replace(",bpf", ""),
    "lsm drop lockdown only (TGOS kernel: lockdown early, still ok)": PROT.replace("lsm=lockdown,", "lsm="),
}
for name, args in cases.items():
    r = with_args(args)
    vd, by = H.show(r, name)
