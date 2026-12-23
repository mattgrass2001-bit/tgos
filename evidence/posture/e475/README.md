# Version 2 of the posture word, K-13's own verdict and a second verifier, in a VM (E-475)

2026-12-22, **VIRTUAL**. One VM on GitHub's machines ([job](https://github.com/mattgrass2001-bit/tgos/actions/runs/51078089832), commit `2beb9052`), with the developer build of
that day over 0.1.8's base (kernel 7.3.6-ogc4.1), a software TPM and QEMU's Intel IOMMU. The case is `a-protected-start-judged-by-two-verifiers` in `lab/edge-cases.py`;
its [whole output](a-protected-start-judged-by-two-verifiers.txt): 14 checks passed, 0 failed.

The case starts the PC twice in Protected Gaming Mode, with the IOMMU and without one. A verifier with the version's own lists judges both starts. In the
verifier's copy of `boot-files.json` the case sets `pins_deployment` for the build's own initrd, because K-13 judges nothing before that; no published entry has it.

| | With an IOMMU | Without one |
|---|---|---|
| The word in PCR 11 | version 2: `iommus=1;groups=DMA:6;no_group=none;...;identity=none` | version 2: `iommus=0;groups=none;no_group=?;...;identity=none` |
| K-13 (shown, not counted) | `pass` | `fail`: "no IOMMU was running" |
| IO-1 | `pass` (measured request, the attester's report) | `fail`, from the attester's report only |
| `tgos attest` | exit 3 (`met_on_virtual_tpm`) | exit 1 (`not_met`) |

So version 2 of the word ([D-216](../../../docs/decisions.md#d-216)) was measured by a start, and K-13 gave a verdict of its own, for the first time. The second column also shows a gap: IO-1
fails there only because the PC itself says so, while the measured word says it too. A change after 0.1.9 (E-476) lets the word decide.

**The second verifier.** `tools/evidence-files.py` wrote the evidence that the verifier kept as 15 files, and `tools/check-evidence-files.py` read them inside the PC with Fedora's own
tpm2-tools 5.8-1.fc45 and OpenSSL 4.0.3-1.fc45, without TGOS's code ([D-218](../../../docs/decisions.md#d-218)). Nothing failed: the quote's signature, the firmware log, the data of 66 of its
events, IMA's 88 entries, `boot_aggregate`, PCR 11's records and the EK certificate's chain. It ended with exit 3, because the case gives it no nonce, and it says so.

## Not shown

- No PC. The IOMMU, the TPM and its EK certificate are emulated.
- No AMD IOMMU, and no `identity` group: the exemption of D-216 did not apply here.
- K-11 said `fail` in this VM ("composefs without fs-verity"), as it should before the fs-verity migration has run. The case does not wait for it.
- K-13 still says `unknown` with the published lists, until a release's initrd is marked `pins_deployment`.
