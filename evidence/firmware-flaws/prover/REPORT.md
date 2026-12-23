# Report of the independent test: known firmware flaws in `tgos status`, the dashboard and the Windows pre-check

Change under test: `git diff origin/dev...HEAD` on branch `claude/project-thread-glasp7`, commit 013cf89 (boardinfo.py, ekroca.py,
tpminfo.py, cli.py, dashboard model/app, tools/check-windows-pc.py, tests). Checked on 2026-12-15 without a real TPM, board or
Windows: unit tests, mutation runs, and the primary sources named below. Nothing was sent to `/dev/tpm*`. The working tree was left
clean (`git status --short` is empty; every mutation was restored).

## Verdict: needs_fixes

TPM safety is sound. No path sends a command that needs authorization outside `TPMA_NV_NO_DA`. No path creates an object, session or
handle, and no loop is unbounded. The command bytes, the TPMA_NV bits and the response layouts match TPM 2.0 Part 2/3 (checked against
tpm2-tss's `tss2_tpm2_types.h`). No note changes a check, the verdict or an exit code. The ROCA constants equal the authors' detector.
The Intel PCH ids equal pci.ids 2026.12.14. The Zen ranges equal Linux v6.12. The DMAR and IVRS flag bits equal Linux and ACPICA.

What needs fixing: two ways to get a wrong chipset, one of which gives a false warning on the Windows pre-check; several user-visible
sentences that say more than their sources; and test gaps that let a wrong TPMA_NV bit constant through.

## Findings

### 1. major: the Windows pre-check takes a stale chipset id from a former board and can give a false warning
- **Where:** `tools/check-windows-pc.py:375-391` (`pci_ids`), used at `:306`. The id beats the board's name in `src/tgos/status/boardinfo.py:205-209`.
- **What is wrong:** `pci_ids()` lists every subkey of `HKLM\SYSTEM\CurrentControlSet\Enum\PCI`. Windows keeps those keys for devices that
  are no longer present (they show as hidden devices in Device Manager). The test at `tests/test_firmware_flaws.py:397` says so itself.
  Suppose a Windows install moved from an Intel board to an AMD board. Exactly one Intel PCH id is then found, the old board's. It is
  taken as this board's chipset and beats the board's name.
- **Evidence:**
  `board(ASUS, "ROG STRIX X670E-E GAMING WIFI", "08/20/2024", pci=[(0x8086, 0x4385), (0x1022, 0x790E)])` gives
  `text = "... ROG STRIX X670E-E GAMING WIFI, chipset Z590, ..."`, `chipset_from = "PCI id"` and a `PREBOOT-DMA` **warn**
  ("ASUS lists boards with the Z590 chipset ... cannot have the fix"). ASUS does not list this AMD board.
  An Intel-to-Intel move to an unmapped PCH (for example W790) also gives the old chipset.
- **Fix:** count only present devices, using SetupAPI with `DIGCF_PRESENT` or `CM_Get_DevNode_Status` (not tried here). At the least,
  ignore Intel PCH ids when the processor is `AuthenticAMD` (`cpu` is already read in `collect()`). When the name gives a chipset of
  the other platform, show neither. Add a test for "one stale Intel id + AMD board name".

### 2. minor: "Pro WS W790E-SAGE SE" (an ASUS W790 board) gives chipset "W790E", a wrong label, and no note
- **Where:** `src/tgos/status/boardinfo.py:88` (`CHIPSET_IN_NAME`, the optional `[EA]`).
- **What is wrong:** The optional E/A is accepted after any chipset. In ASUS's "W790E-SAGE" the E belongs to the board, not the chipset.
  The PCI path does not help, because W790 is not in `PCH` (left out on purpose). So the text says "chipset W790E", and the
  `PREBOOT-DMA` note that ASUS's W790 listing calls for is missing. The same pattern turns "B450A PRO MAX" into "B450A" (a wrong label,
  no note), and the embedded Intel chipsets "Q670E" and "H610E" are named but never matched.
- **Evidence:** `chipset_from_name("Pro WS W790E-SAGE SE") == "W790E"`, and
  `board(ASUS, "Pro WS W790E-SAGE SE", "08/20/2024").notes == []`.
- **Fix:** accept the suffix only for the chipset names that have it (`X870E X670E B650E A620A`). Otherwise strip it, or return "".
  Add these names to `test_the_chipset_in_a_boards_name`.

### 3. minor (overclaim): the FAULTPM note says that the owner could clone the fTPM's identity, which the paper does not say
- **Where:** `src/tgos/status/tpminfo.py:291-294` (`faultpm_note`).
- **What is wrong:** The note says "it means that the owner of such a PC could copy the fTPM's identity into software, which an
  anti-cheat could not tell apart from the real one". faulTPM (arXiv 2304.14717) says the attack "exposes the complete internal TPM
  state". It never names the endorsement key, its seed, attestation, identity or cloning. ("endorsement" and "clone" do not occur in
  the paper.) The step from "complete state" to "the EK's seed, so the identity" is TGOS's inference, and it is stated as fact. For
  Zen 1/Zen+ the paper shows only that the AMD-SP's LSB secret was extracted with the older ROM attack, so the sentence is weaker still
  there.
- **Evidence:** https://arxiv.org/abs/2304.14717 (abstract; the PDF's sections 4.3, 4.4.1 and 6.3.2).
- **Fix:** keep what the paper says ("the complete internal state of the fTPM"), and mark the rest as TGOS's conclusion. For example:
  "That state includes the seed from which the TPM derives its endorsement key (TPM 2.0 Part 1); TGOS concludes that the owner of such
  a PC could ..., which the paper does not test." A test with "two to three hours" already exists; add one for the inference wording.

### 4. minor (overclaim): the note says "GIGABYTE lists boards with the X670E (B650E) chipset", but GIGABYTE names X670 and B650
- **Where:** `src/tgos/status/boardinfo.py:78-79` (the set) and `:182` (the sentence).
- **What is wrong:** GIGABYTE's table says "AMD X870E, X870, B850, B840" and "AMD X670, B650, A620, A620A". So for the 800 series it
  separates E from non-E, and for the 600 series it names no E. Counting X670E/B650E as covered is defensible, because the same page
  and GIGABYTE's CERT statement say "AMD 600/800 ... platforms". The module docstring says it is TGOS's counting. The user-visible
  sentence, however, attributes the listing to GIGABYTE.
- **Evidence:** https://www.gigabyte.com/Support/Security/2338 (and /security/security-advisory/2338): "AMD X670, B650, A620, A620A
  platforms"; X670E and B650E do not occur.
- **Fix:** for X670E/B650E, say "GIGABYTE lists its AMD 600 series boards (it names X670 and B650; TGOS counts this X670E board among
  them) ...". Pin it in a test.

### 5. minor (wording): ASUS's fix also needs a setting, and "ASUS names no BIOS versions" is not certain
- **Where:** `src/tgos/status/boardinfo.py:187-195` (`flaw_note`); also `BOARD_NOTE` in `src/tgos/dashboard/model.py`.
- **What is wrong:**
  (a) In VU#382314 ASUS says to update the BIOS *and* to set "IOMMU DMA Protection" to "Enable with Full Protection". The info note
  (a BIOS from 2025 or later) ends with "this one has every fix that ASUS has released" and never mentions the setting. A player with
  the newest BIOS but the setting off is left with the impression that everything is done.
  (b) ASUS's statement asks for "the specified version from the official website", so ASUS refers to versions that are not in CERT's
  text. ASUS's own advisory page could not be read (it is rendered by JavaScript). PC Gamer (2026-10-01) reports that a later ASUS
  advisory for this class of flaw on Z390/C246 boards (CVE-2026-93495) has a per-model table of affected and fixed BIOS versions.
  "ASUS names no BIOS versions with the fix" may therefore be false for ASUS.
- **Evidence:** https://kb.cert.org/vuls/id/382314 and its CSAF (https://www.kb.cert.org/vuls/api/382314/csaf/), the ASUS vendor
  statement; https://www.pcgamer.com/hardware/motherboards/dont-fear-the-bios-update-asus-has-just-fixed-a-local-access-vulnerability-affecting-older-intel-motherboards/
- **Fix:** add the vendor's setting to both notes, at least for ASUS ("set IOMMU DMA Protection to Enable with Full Protection").
  Write "the advisories that TGOS uses name no BIOS versions" instead of "{maker} names no BIOS versions". Optionally say in the
  docstring that ASUS later named Z390/C246 boards in a separate advisory, so the December 2025 lists are not exhaustive.

### 6. minor (wording): the ROCA warning's remedy would not clear the warning
- **Where:** `src/tgos/status/ekroca.py:215-220`.
- **What is wrong:** "Infineon fixed the key generator with firmware updates in 2017; ask ... for a firmware update or a replacement."
  The note tests the certificate stored in NV index 0x01C00002, which was written at the factory. A firmware update does not rewrite
  that certificate, so TGOS would keep warning after the update. The UK NCSC's ROCA guidance says "it is not sufficient to simply
  install updates": weak keys must be revoked and regenerated. Whether a given Infineon TPM 2.0 update changes the EK could not be
  confirmed from a primary source (Infineon's page could not be read).
- **Evidence:** https://www.ncsc.gov.uk/sites/default/files/2026-06/ROCA-Infineon-TPM-and-Secure-Element-RSA-Vulnerability-Guidance.pdf
- **Fix:** "A firmware update fixes keys made after it; this certificate and its key were made at the factory and stay as they are. Ask
  the maker of the PC or of the TPM module for a replacement module or a re-issued certificate."

### 7. minor: ASRock Rack published the same CVE, but the code treats it as unaffected
- **Where:** `src/tgos/status/boardinfo.py:134` (comment "ASRock Rack ... is another company") and
  `tests/test_firmware_flaws.py:380` (`("ASRockRack", "Z790", False)`).
- **What is wrong:** asrockrack.com's Security Center lists "UEFI Firmware bug prevents IOMMU initialization on certain motherboards",
  CVE-2025-14304, released 12/12/2025, "Intel 600 / 700 / 800 series platform", with 500-series updates in progress. TGOS shows no note
  for these boards. This is a false negative, not a wrong note, but the comment and the test record a wrong reason.
- **Evidence:** https://www.asrockrack.com/support/security.asp?iD=1
- **Fix:** add an ASRock Rack advisory (Intel 600/700/800, with 500 pending as on its page) with its own source. Or at least change the
  comment, and drop the test row that pins the exclusion as correct.

### 8. minor: laptops, NUCs and OEM PCs of ASUS/MSI/GIGABYTE get "compare it with the maker's list"
- **Where:** `src/tgos/status/boardinfo.py:225-229`.
- **What is wrong:** Every machine whose board vendor is ASUSTeK, Micro-Star or GIGABYTE and whose chipset cannot be told gets the
  PREBOOT-DMA info note. That includes all their laptops (mobile PCHs are not in `PCH`, and laptop board names hold no chipset) and
  ASUS NUCs. The makers' lists are of desktop motherboards, and the module docstring says mobile chipsets are not on them.
- **Fix:** skip the hint when `/sys/class/dmi/id/chassis_type` is a portable type (8-14, 30-32), or when an Intel mobile PCH id is
  present. The chassis type is model-level and world-readable; on Windows, WMI's `Win32_SystemEnclosure.ChassisTypes` gives the same
  (not tried here). Otherwise word the hint "if this is a desktop board".

### 9. minor (test gaps): mutations that survive the four test files
Run with the tester's mutation script ([mutate.py](mutate.py); output in [mutations-before.txt](../mutations-before.txt)): 66 mutations, 41 killed, 25 survived.
The ones that matter:
- **TPMA_NV bit constants are not pinned to the specification.** Changing `TPMA_NV_AUTHREAD` to bit 19, `TPMA_NV_NO_DA` to bit 26,
  `READLOCKED` to bit 27 or `WRITTEN` to bit 30 still passes all 252 tests. The cause: the fake TPM builds its attributes from the same
  module constants (`tests/test_firmware_flaws.py:39`). This is the lockout guard, so the constants should be pinned
  (`R.TPMA_NV_AUTHREAD == 0x00040000`, `R.TPMA_NV_NO_DA == 0x02000000`, `0x10000000`, `0x20000000`, the NT mask `0xF0`), and the fake TPM
  should use literal bits. (Changing the `TPM_NT` mask from `0xF` to `0x7` also survives.)
- **Robustness checks that no test exercises:** `MAX_CERT` (dropped, or raised to 65535), `nv_buffer_max`'s upper bound, the
  `TPM_RC_HANDLE` variants (dropping `0x08B`, or a mask of `0xFF`), `_header`'s tag check, and NV_Read's `got != n` and `parameterSize`
  checks. Add fake-TPM answers that are malformed at each of these points.
- **`ekroca.note`'s catch-all `except Exception` is not tested.** It is load-bearing. In the Windows pre-check `with_roca` sits inside
  `except (OSError, TpmInfoError, struct.error)` (`tools/check-windows-pc.py:341`), and `main` catches only `OSError`. So any other
  exception from the ROCA path would end the pre-check with a traceback. Add a test whose `send` raises, say, `ValueError` on NV_Read.
- **The chipset lists are only spot-checked.** Dropping W680 or B460 from ASUS, adding H770 to ASUS, or dropping B650E or Q670 from
  GIGABYTE survives. Pin each maker's whole set against the sources' lists.
- **Untested details:** the regex's lookbehind and lookahead (dropping either survives), the Zen 2 range 0xA0-0xAF, Zen 5's
  0x60-0x7F, and the guard in the Windows `collect()` around `boardinfo.describe`.

### 10. minor (test passes for the wrong reason): the Zen 4/5 "no faulTPM note" test
- **Where:** `tests/test_firmware_flaws.py:295-298`.
- **What is wrong:** If `describe` adds the note for Zen 4 too (`in (1, 2, 3, 4)`), `faultpm_note(4)` raises `KeyError`. `read_linux`
  turns that into `TpmInfo(read=False, error="... KeyError: 4")` with no notes, so `ids(...) == []` still holds and the mutation
  survives.
- **Evidence:** with the mutation, `amd(("AuthenticAMD", 25, 97))` gives `read=False`,
  `error='the TPM could not be read: KeyError: 4'`, and `notes=[]`.
- **Fix:** assert `i.read` (and `i.error == ""`) in that test, and in every test that asserts an empty note list.

### 11. wording: summary texts that are now too broad or too narrow
- `src/tgos/dashboard/model.py` `BOARD_NOTE`: "only a BIOS from before 2025 is known to lack the fix". This is not so for ASRock's 500
  series and GIGABYTE's TRX50, where the makers said that no update was out yet. The PREBOOT-DMA note says so itself. Suggest: "TGOS
  can tell only that a BIOS from before 2025 lacks the fix."
- `TPM_NOTE` still says that `tgos status` reads "its maker and firmware version". It now also reads the processor's family and model,
  and, on an Infineon TPM, the endorsement certificate. Say so, because the certificate is identifying data, even though it is never
  printed.
- The DMA-PROTECTION note (`boardinfo.py:231-235`) says that turning the firmware setting on "adds that protection". On exactly the
  boards with this flaw, the setting did not protect until the BIOS update. Suggest "makes the firmware offer it (on a board with the
  pre-boot DMA flaw, only after the BIOS update)". Riot's page asks for "Pre-Boot DMA Protection"; it never says "Kernel DMA
  Protection".
- Records still to write, as the brief says: docstrings cite D-048, which is not in `docs/decisions.md` yet. `docs/known-issues.md`
  KI-71 and `docs/status.md` (the row on "This PC's TPM") still say that ROCA, TPM-Fail (ST33) and faulTPM are not detected. Update
  them with this change, and search the other documents for the same wording.
- A nit in the tests: `tests/test_firmware_flaws.py:39` labels `(1 << 1)` as PPREAD; bit 1 is OWNERWRITE, and PPREAD is bit 16.

## Checked and found correct

- **TPM commands (Part 3):** NV_ReadPublic is `8001, 14, 0x169, nvIndex`, with no auth. NV_Read is `8002`, `0x14E`,
  authHandle = nvIndex = 0x01C00002, authorizationSize 9, then `TPM_RS_PW 0x40000009`, an empty nonce, sessionAttributes `0x01`
  (continueSession) and an empty hmac, then `size, offset`. The response parsing (`parameterSize` at offset 10, a TPM2B at 14, data at
  16) and the NV_ReadPublic layout (TPM2B_NV_PUBLIC: index, nameAlg, attributes, authPolicy TPM2B, dataSize) are right.
  `TPM_PT_NV_BUFFER_MAX` is 0x12C (PT_FIXED + 44). `TPM_RC_HANDLE` is 0x08B, and with `TPM_RC_1` it is 0x18B, both format 1, so they
  cannot be confused with format-0 codes.
- **TPMA_NV bits:** AUTHREAD bit 18, NO_DA bit 25, READLOCKED bit 28, WRITTEN bit 29, TPM_NT bits 4-7 (tpm2-tss
  `tss2_tpm2_types.h`).
- **Lockout and handle safety:** NV_Read is sent only after NV_ReadPublic showed an ordinary index with WRITTEN, AUTHREAD and NO_DA, and
  without READLOCKED. A password session creates no session or handle. No other command is added. The loops are bounded: NV_Read runs
  at most ceil(4096/64) = 64 times, each step adds exactly n > 0 bytes or raises, and the DER walker advances at least 2 bytes per
  element. `ekroca.note` and `boardinfo.read_linux` never raise (all exceptions are caught). The ROCA test runs only for
  `kind == "chip"` and `IFX`, never in a VM.
- **ROCA:** `PRIMES` and `MASKS` equal crocs-muni/roca `detect.py` (`self.primes`, `self.prints`), and the test is
  `has_fingerprint_moduli`. The false-positive figure 2^-27.8 (1 in 238,878,720) is right for moduli coprime to the primes. The paper's
  site gives "2048 bit RSA keys – 140.8 CPU years, (the cost of $20,000 - $40,000)".
- **Kernel facts:** the Zen ranges equal Linux v6.12 `bsp_init_amd`. DMAR flags is at offset 37 and `DMAR_PLATFORM_OPT_IN` is 0x4
  (`include/linux/dmar.h`). IVRS IVinfo is at offset 36 and `IOMMU_IVINFO_DMA_REMAP` is BIT(1) (`amd_iommu_types.h`, `init.c`).
  Microsoft's KDMA page names the same two flags.
- **Intel PCH ids:** `evidence/firmware-flaws/pci-ids-extract.txt` equals pci.ids version 2026.12.14 line by line. No mobile or server
  id is mapped. Leaving out 7a8a (W790) is conservative.
- **Vendor lists:** ASUS (the CERT statement): Z490 W480 B460 H410 Z590 B560 H510 Z690 B660 W680 Z790 B760 W790, which matches.
  GIGABYTE: the table matches, TRX50 was planned for 2026 Q1, and for X670E/B650E see finding 4. MSI (TWCERT TVN-202512004):
  "Intel 600/700 chipset motherboard", which matches. ASRock: "Intel 500 / 600 / 700 / 800 series platform", with the 500 series in
  progress, which matches. CVE-to-maker mapping and dates: CERT published 2025-12-17, and Riot's post is 2025-12-18, "earlier this
  year we discovered", "VAN:Restriction".
- **"A BIOS dated before 2025 cannot have the fix":** sound as worded, because the flaw was found in 2025 and no source names an
  earlier fix. The note does not claim that such a BIOS has the flaw. It only warns at dates before 2025-01-01, a conservative
  boundary that the tests pin.
- **ST TPM-Fail:** the table equals ST's page (14 versions with their fixes) and CVE-2019-16863. Reading ST's "73.4" as the
  `TPM_PT_FIRMWARE_VERSION_1` halves (73, 4) agrees with Panasonic's ST update to "Ver.73.20.17568.6684", whose first two parts are
  ST's fix "73.20".
- **faulTPM facts:** Zen 2 and Zen 3 were attacked (Table 2: 5600H, 5600X, 3600), "within two to three hours", hardware "under 200
  USD", and no firmware fix. Zen 1/+ is covered by the older ROM attack, as the note says. Only the identity sentence goes beyond the
  paper (finding 3).
- **Verdict and exit codes:** `cmd_status` adds `board` to the JSON and text only. The Windows `assess_board` returns INFO rows only.
  `closing()` only prints. `main`'s exit status still depends only on FIX rows. The tests confirm that the status exit code is the same
  with and without the board.
- **Privacy:** only `board_vendor`, `board_name`, `bios_version` and `bios_date` are read (a test opens a sysfs tree containing
  `board_serial` and `product_uuid` and shows that they are not opened). The EK certificate and its modulus never reach the JSON or
  the output. The Windows code reads no Serial or UUID values. The CLAUDE.md personal-data grep over the diff is empty.
- **Dashboard:** every field of `board` is type-checked, source URLs must start with `https://`, and GTK labels are plain text (no
  markup).
- **Tests:** `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/ bench/tests/` gives 2584 passed and 59 skipped. The four
  named files give 252 passed.

## Sources that could not be read
- ASUS's own security-advisory page (https://www.asus.com/security-advisory/) is rendered by JavaScript, and no entries were visible.
- Infineon's TPM-update page (https://www.infineon.com/TPM-update) came back cut short, before its TPM details.
