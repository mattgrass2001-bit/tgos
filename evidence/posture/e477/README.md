# A PC that lies about its IOMMU, judged by the old rule and by the new one, in a VM (E-477)

2026-12-22, **VIRTUAL**. One VM on GitHub's machines ([job](https://github.com/mattgrass2001-bit/tgos/actions/runs/51090155884/job/157757949627), commit `d1186e59`), with the developer
build of that day over 0.1.8's base (kernel 7.3.6-ogc4.1), a software TPM and QEMU's Intel IOMMU. The case is `a-report-that-hides-an-iommu-that-is-off` in `lab/edge-cases.py`; its
[whole output](a-report-that-hides-an-iommu-that-is-off.txt): 18 checks passed, 0 failed.

The question is [KI-30](../../../docs/known-issues.md)'s: a remote verifier learns the IOMMU's state from the PC's own report, and root on that PC writes the report. The PC starts twice in Protected
Gaming Mode, with the IOMMU and without one. In the second start it attests twice: once as it is, and once with an agent whose report was given the IOMMU groups and the DMAR table of the first start.
The quote, the firmware log and PCR 11 are genuine every time. Two verifiers judge each report: the one of the developer build, which 0.1.9 has too, and the one of this checkout, with
[D-219](../../../docs/decisions.md#d-219). In both verifiers' copies of `boot-files.json` the case sets `pins_deployment` for the build's own initrd; no published entry has it.

| Start | Report | Build's verifier (as in 0.1.9) | This checkout's verifier (D-219) |
|---|---|---|---|
| with an IOMMU | honest | IO-1 `pass` (measured request, the attester's report), exit 3 | IO-1 `pass`, basis `measured`, exit 3 |
| without one | honest | IO-1 `fail`, from the report, exit 1 | IO-1 `fail`, basis `measured`, exit 1 |
| without one | says that there is one | **IO-1 `pass`, no failing check, exit 3 (`met_on_virtual_tpm`)** | **IO-1 `fail`, basis `measured`, exit 1** |

So the lie works against the rule of 0.1.8 and 0.1.9, as KI-30 says, and does not work against D-219: the initrd had measured `iommus=0;groups=none` into PCR 11 before any program of the
installed system ran. K-13 said `fail` to both verifiers in the third row, but it does not count in the verdict.

For the honest start with an IOMMU the new rule changes only what the pass rests on: K-2 to K-5, IO-1 and IO-2 pass on both sides, and the attester's report is out of the basis of K-5 and IO-1.

## Not shown

- No PC. The IOMMU, the TPM and its EK certificate are emulated. A real TPM's certificate would give `met` in place of `met_on_virtual_tpm`.
- No AMD IOMMU, and no `identity` group.
- Only the IOMMU was hidden. A report that hides a missing lockdown, a missing BPF LSM or an open kexec was judged in unit tests only ([E-476](../e476/README.md)).
- With the published lists D-219 has no effect until a release's initrd is marked `pins_deployment`.
