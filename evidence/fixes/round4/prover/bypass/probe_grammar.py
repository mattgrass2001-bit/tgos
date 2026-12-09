"""Grammar battery: start from the genuine protected boot and apply APPEND-ONLY mutations (what a locality-0 root can
really do to the TPM: extend more events, never remove) plus boot-choice variations. Each mutation SHOULD be caught
(verdict not_met). Any that yields met/met_on_virtual_tpm is a bypass. Re-seal honestly after each mutation.

Also tests the task's hinted event-log edges: EV_NO_ACTION, separators, duplicate PCR 9, relabelled PCR 14 (MokSBState),
appended authorities, appended boot apps, second kernel load."""
import hbuild as H
from tgos.eventlog import tcg

G = "tgos-dev-protected"


def reseal_appraise(recs, note):
    log = H.emit(*((recs[0], recs[1]) if isinstance(recs, tuple) else (header, recs)))
    r = H.appraise(log, H.boot_aggregate_list(log))
    vd, by = H.show(r, note)
    if vd["state"] in ("met", "met_on_virtual_tpm"):
        print("    !!!!!!!!!! POSSIBLE BYPASS !!!!!!!!!!")
    return vd, by


header, recs0 = H.load(G)


def copy_recs():
    return [dict(x, digests=dict(x["digests"]), data=x["data"]) for x in recs0]


# sanity baseline
reseal_appraise(copy_recs(), "baseline genuine protected")

# 1. append a 4th PCR4 boot app (another kernel) after the kernel
r = copy_recs()
r.append({"pcr": 4, "type": tcg.EV_EFI_BOOT_SERVICES_APPLICATION, "digests": H.digest_of(b"evilkernel"),
          "data": b"\x00" * 4})
reseal_appraise(r, "append 4th PCR4 app")

# 2. append a 2nd GRUB 'linux' load + cmdline to PCR 8 (protected-looking), after the genuine ones
r = copy_recs()
img = "(hd0,gpt3)/boot/evil"
args = "lockdown=integrity module.sig_enforce=1 sysctl.kernel.kexec_load_disabled=1 intel_iommu=on iommu.passthrough=0 iommu.strict=1 lsm=lockdown,bpf tgos.mode=protected"
r.append(H.grub_ipl(8, b"grub_cmd: ", f"linux {img} {args}".encode()))
r.append(H.grub_ipl(8, b"kernel_cmdline: ", f"{img} {args}".encode()))
reseal_appraise(r, "append 2nd protected linux load to PCR8")

# 3. append EV_NO_ACTION events to PCR 4/8/10 (not extended; should be ignored, not break anything)
r = copy_recs()
r.append({"pcr": 4, "type": tcg.EV_NO_ACTION, "digests": H.digest_of(b"x"), "data": b"StartupLocality\x00\x00"})
reseal_appraise(r, "append EV_NO_ACTION to PCR4")

# 4. append a second separator to PCR 7
r = copy_recs()
r.append({"pcr": 7, "type": tcg.EV_SEPARATOR, "digests": H.digest_of(b"\x00\x00\x00\x00"), "data": b"\x00\x00\x00\x00"})
reseal_appraise(r, "append 2nd PCR7 separator")

# 5. duplicate the kernel image measurement in PCR 9
r = copy_recs()
pcr9 = [x for x in r if x["pcr"] == 9 and x["type"] == tcg.EV_IPL]
r.append(dict(pcr9[-1], digests=dict(pcr9[-1]["digests"]), data=pcr9[-1]["data"]))
reseal_appraise(r, "duplicate last PCR9 file measurement")

# 6. append MokSBState to PCR 14 (shim validation disabled marker) at position 3
r = copy_recs()
r.append(H.grub_ipl(14, b"", b"MokSBState"))
reseal_appraise(r, "append MokSBState to PCR14")

# 7. append an extra PCR 14 MOK-looking entry (position 3)
r = copy_recs()
r.append(H.grub_ipl(14, b"", b"MokListTrusted"))
reseal_appraise(r, "append extra MokListTrusted to PCR14")

# 8. relabel the kernel_cmdline event type to EV_EVENT_TAG (hide it from grammar?)
r = copy_recs()
li, ci, image, args = H.find_cmdline_idx(r)
r[ci] = dict(r[ci], type=tcg.EV_EVENT_TAG)
reseal_appraise(r, "relabel kernel_cmdline -> EV_EVENT_TAG")

# 9. append a GRUB foreign boot (chainloader) to PCR 8
r = copy_recs()
r.append(H.grub_ipl(8, b"grub_cmd: ", b"chainloader /evil.efi"))
reseal_appraise(r, "append chainloader to PCR8")
