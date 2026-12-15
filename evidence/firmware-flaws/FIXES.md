# Known firmware flaws: findings, fixes and sources (E-103, D-048)

The change adds information-only notes to `tgos status`, the dashboard and the Windows pre-check
(`tools/check-windows-pc.py`): the pre-boot DMA flaw of boards (`src/tgos/status/boardinfo.py`), ROCA in an Infineon TPM's endorsement
certificate (`src/tgos/status/ekroca.py`), ST's TPM-Fail firmware and faulTPM (`src/tgos/status/tpminfo.py`). None of it changes a
check, the verdict or an exit code. Level: UNIT. It ran in a cloud container on 2026-12-15, without a real TPM, board or Windows.

## The independent prover's findings

Commit 013cf89 was checked; the [report](prover/REPORT.md) is a copy of the prover's own. Verdict: needs_fixes. TPM safety and the
verdict were found sound.

| # | Severity | Finding | Fix |
|---|---|---|---|
| 1 | major | Windows' `Enum\PCI` also lists devices of a board that the install ran on before; an old Intel chipset id won over the board's name (an X670E board shown as Z590, with a false warning) | On Windows the name wins when the two disagree (`describe(..., pci_current=False)`), and Intel ids count only on an Intel processor. The case left (a name without a chipset, on Intel) is in KI-72 |
| 2 | minor | A trailing E or A was taken as part of any chipset ("W790E-SAGE" gave W790E, "B450A" gave B450A) | The suffix counts only for X870E, X670E, B650E and A620A |
| 3 | minor | The faulTPM note said that the owner could copy the fTPM's identity, which the paper does not say | The note quotes the paper ("complete internal state") and marks the copy as TGOS's conclusion, which the paper does not test |
| 4 | minor | "GIGABYTE lists boards with the X670E chipset", but GIGABYTE names X670 and B650 | "GIGABYTE lists its X670 boards (TGOS counts X670E boards among them; GIGABYTE does not name X670E)" |
| 5 | minor | ASUS also asks for "IOMMU DMA Protection" set to "Enable with Full Protection"; "ASUS names no BIOS versions" was not certain | Both notes name the setting that ASUS and ASRock ask for; "the advisories that TGOS uses name no BIOS versions". ASUS's later advisory for Z390 and C246 (CVE-2026-93495) is in KI-72 |
| 6 | minor | The ROCA warning suggested a firmware update, which leaves the factory certificate as it is | The note says so, and that TGOS will go on showing the warning; it suggests a replacement module (with the UK NCSC's guidance as a source) |
| 7 | minor | ASRock Rack published the same CVE; TGOS treated it as unaffected | ASRock Rack has its own entry (Intel 500 to 800, 500 pending), with its own page as source |
| 8 | minor | ASUS, MSI and GIGABYTE laptops got "compare it with the maker's list" | No hint for a portable chassis type (8 to 14, 30 to 32) on Linux; the hint says "if this is a desktop board". Windows has no chassis type here (KI-72) |
| 9 | minor | 25 of 66 mutations survived: the TPMA_NV constants were not pinned (the fake TPM used them), malformed answers, the catch-all, the whole chipset lists, the regex's edges, two Zen ranges | The fake TPM uses literal bits; the constants are pinned; new tests for odd answers, a 4 KB limit, any exception, every maker's whole list, the regex's edges, the Zen boundaries, Windows' registry reads (a stand-in for `winreg`) |
| 10 | minor | The Zen 4 and 5 test passed for the wrong reason (a KeyError became a failed read without notes) | The test asserts that the TPM was read without error |
| 11 | wording | `BOARD_NOTE`, `TPM_NOTE`, the DMA-PROTECTION note, a test comment; records missing | Reworded: "TGOS can tell only that a BIOS from before 2025 lacks the fix"; `TPM_NOTE` names the certificate and the processor; the setting "makes the firmware offer it (on a board with the pre-boot DMA flaw, only after its BIOS update)"; D-048, E-103, KI-71, KI-72 written |

[Mutations before the fixes](mutations-before.txt): 38 killed, 27 survived. [After](mutations-after.txt): 61 killed, 2 survived, 2
skipped (their patterns no longer occur after the fixes). The survivors left: the DER length field allowing 4 bytes (still bounded by the end check, so it changes no result), and the guard around
`boardinfo.describe` in the Windows `collect()`, which needs Windows to run.

## After merging `dev` with E-134

E-134 (PR 39) made every advice of the checks that names firmware setup end with the BitLocker sentence. The notes here follow the same
rule (`tpminfo.with_bitlocker_note`, a copy of the sentence because the Windows pre-check imports this module with the standard library
only; a test checks that the two are equal). ASRock's setting now says "in firmware setup", so every PREBOOT-DMA note with a setting and
every DMA-PROTECTION note ends with it, once.

## Sources

| Fact | Source |
|---|---|
| The flaw, the CVEs per maker, ASUS's chipsets and setting | [CERT VU#382314](https://kb.cert.org/vuls/id/382314) (vendor statements, 2025-12-16 to 22) |
| GIGABYTE's platforms; TRX50 planned for 2026 Q1 | [GIGABYTE security advisory 2338](https://www.gigabyte.com/Support/Security/2338) |
| MSI: "Intel 600/700 chipset motherboard" | [TWCERT TVN-202512004](https://www.twcert.org.tw/en/cp-139-10577-3cd58-2.html) |
| ASRock: "Intel 500 / 600 / 700 / 800 series platform", 500 in progress, "Pre-boot DMA Protection option" | [ASRock security page](https://www.asrock.com/support/Security.asp?iD=1) |
| ASRock Rack: the same CVE, the same series | [ASRock Rack security page](https://www.asrockrack.com/support/security.asp?iD=1) |
| Riot found it "earlier this year" (2025); VAN:Restriction; "Pre-Boot DMA Protection" | [Riot, 2025-12-18](https://www.riotgames.com/en/news/vanguard-security-update-motherboard) |
| The Kernel DMA Protection flags (DMAR DMA_CTRL_PLATFORM_OPT_IN_FLAG, IVRS IVinfo "DMA remap support") | [Microsoft, OEM Kernel DMA Protection](https://learn.microsoft.com/en-us/windows-hardware/design/device-experiences/oem-kernel-dma-protection); Linux v6.12 `include/linux/dmar.h` (0x4) and `drivers/iommu/amd/amd_iommu_types.h` (offset 36, bit 1) |
| Intel chipset ids | pci.ids version 2026.12.14 ([extract](pci-ids-extract.txt)) |
| ST's TPM-Fail list and fixed versions | [ST, TPM firmware update](https://www.st.com/content/st_com/en/campaigns/tpm-update.html); the form 73.20.17568.6684 of Panasonic's ST update tool |
| faulTPM: Zen 2 and Zen 3 (Ryzen 3600, 5600X, 5600H), two to three hours, under 200 USD, no fix | [Jacob et al., arXiv 2304.14717](https://arxiv.org/abs/2304.14717) |
| Zen generations by family and model | Linux v6.12 `arch/x86/kernel/cpu/amd.c`, `bsp_init_amd` |
| ROCA: the fingerprint, 140.8 CPU-years for 2048 bits | [CRoCS, ROCA](https://crocs.fi.muni.cz/public/papers/rsa_ccs17); `roca/detect.py` of github.com/crocs-muni/roca (MIT) |
| ROCA: updates do not replace weak keys | [UK NCSC guidance](https://www.ncsc.gov.uk/sites/default/files/2026-06/ROCA-Infineon-TPM-and-Secure-Element-RSA-Vulnerability-Guidance.pdf) |

Not readable here: Microsoft's ADV170012 and Infineon's TPM-update page (both need a browser), ASUS's own advisory page.
