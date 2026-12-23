# This PC's TPM and faulty TPM firmware: the independent test's findings, the fixes and the sources (2026-12-15)

The change: `src/tgos/status/tpminfo.py` reads the TPM's maker and firmware version with one TPM2_GetCapability and names firmware
that AMD, Activision or the Linux kernel call faulty. `tgos status` (text and `--json`), the dashboard's overview and
`tools/check-windows-pc.py` show it. No check, verdict or exit code depends on it ([D-047](../../docs/decisions.md#d-047)).

The tester's report is [prover/REPORT.md](prover/REPORT.md). It checked `2bfd1dd`. The tester did not write the code; the author who
wrote it made the fixes. Every result here is **UNIT**: tests in a cloud container (a Docker container, Python 3.13), without a TPM,
Windows or GTK. The TPM in the tests is a fake that answers as the TPM 2.0 Library says. The test log is [unit-tests.txt](unit-tests.txt).

| Finding | Severity | State | What changed | Test (`tests/test_tpm_info.py`) |
|---|---|---|---|---|
| 1 A TPM with IBM's maker code and no detected VM was called virtual, with a note that TGOS's checks never count it as real; the local TPM-1 does count it (KI-42) | medium | **Fixed** | Its kind is "software"; the note (warn) says that the local checks count it like a physical TPM and only remote attestation shows that it is not one | `test_software_tpm_without_a_detected_vm_says_that_the_local_checks_count_it`, `test_the_kind_of_tpm` |
| 2 The stutter note said "AMD names this firmware"; PA-410 names no version. The kernel's comment writes the limits 3.57.y.5 and 6.0.18.6, its constants read 3.87.0.5 and 6.0.24.6. A board with AGESA 1.2.0.A was still below the kernel's limit | medium | **Fixed** | The note names the kernel as the source of the limits, gives both notations, says that the reading AMD meant is not known, and that a newer BIOS does not always bring firmware above the limit. Its level is now info: Linux 6.5 and newer avoids the use the kernel tied to the stutter | `test_no_note_says_more_than_its_sources`, `test_amd_firmware_against_amds_and_the_kernels_versions` |
| 3 D-047 and KI-71 cited but missing; no log row; RIC-4, TGOS-FW-1 and anti-cheat-trust-gap.md still said "not checked"; the plan said the check would prevent a `met` | medium | **Fixed** | D-047, KI-71, E-102, status.md, requirements-matrix.md (RIC-4, TGOS-FW-1), anti-cheat-trust-gap.md (three places), install-and-recovery.md, architecture.md | - |
| 4 The 5 s timeout bounded nothing: with `O_NONBLOCK` the kernel's poll and close still wait for the command; `select` fails for descriptors from 1024 on | low | **Fixed** | Plain blocking write and read, as the PCR reads of `tgos status` already wait; the docstring says what bounds it (the kernel's command timeouts) | `test_the_device_is_written_read_and_always_closed` |
| 5 A note whose `sources` is not a list stopped the whole dashboard model | low | **Fixed** | `build_tpm` takes `sources` only if it is a list | `test_the_dashboard_shows_what_status_read_and_checks_every_field` |
| 6 Wording: a container was called a virtual machine; "measured by an older tgos" without any status; the pre-check doubled "not read", filed the virtual note under "TPM firmware" and ended with "Nothing found" after faulty-firmware lines | low | **Fixed** | A container's TPM is judged by its maker ("seen from a container"); "No status yet."; "not read: ..."; only firmware notes are "TPM firmware"; one sentence after them points to a BIOS update. The maker names stay the makers' own (comment says so) | `test_the_kind_of_tpm`, `test_the_windows_precheck_names_the_tpm_and_keeps_its_exit_status` |
| 7 Mutants that survived: no `O_NONBLOCK` (now gone), a leaked descriptor, out-of-order answers with moreData, moreData after the last property | low | **Fixed** | New tests | `test_the_device_is_written_read_and_always_closed`, `test_out_of_order_answers_and_moredata_at_the_end_send_no_extra_command` |

The tests after the tester's report, on the code it checked: 12 failed, 36 passed ([unit-tests.txt](unit-tests.txt)). The test of out-of-order
answers passes on the old code too: the code was right, the test was missing.

## Sources

| What | Source | How it was read |
|---|---|---|
| AMD fTPM 3.\*.0.\* may fail attestation on Windows (0x80070490); 3.\*.2.\* and 6.\*.\*.\* are not affected; Ryzen 1000 to 5000; fixes went to board makers in 2022 | [AMD PA-420](https://www.amd.com/en/resources/support-articles/faqs/pa-420.html) | WebFetch, stored copy of 2026-12-14 (the host is not reachable from the container) |
| AMD 3.\*.0.\* needs a BIOS update (3.92.0.5 does, 3.92.5.5 does not); INTC 302.12.\*.\* and 303.12.\*.\* may; tpm.msc's "Manufacturer Version" | [Activision support](https://support.activision.com/articles/trusted-platform-module-and-secure-boot) | WebFetch, stored copy of 2026-12-14 |
| The stutter on Windows, its cause (fTPM transactions in the board's SPI flash), the fix in a BIOS based on AGESA 1207 or newer | [AMD PA-410](https://www.amd.com/en/resources/support-articles/faqs/pa-410.html) | WebFetch, stored copy of 2026-12-14; it names no fTPM version |
| The stutter limits 0x0003005700000005 and 0x0006000000180006, and the comment "6.0.18.6 +", "3.57.y.5 +" | Linux v6.3 and v6.4, `drivers/char/tpm/tpm-chip.c`, `tpm_amd_is_rng_defective` | raw.githubusercontent.com, read in the container |
| The TPM's random-number source is off for AMD from Linux 6.5 (maker `AMD`), and in 6.12 for CRB TPMs on AMD processors except Pluton | Linux v6.5 and v6.12, `drivers/char/tpm/tpm_crb.c` | the same |
| Pluton through `tpm_crb` from Linux 6.3, not in 6.2 | Linux v6.2 and v6.3, `drivers/char/tpm/tpm_crb.c` (`ACPI_TPM2_COMMAND_BUFFER_WITH_PLUTON`) | the same |
| The version as four 16-bit halves; the maker codes; Pluton's vendor string `Pluton.TPM.A` | fwupd `plugins/tpm/fu-tpm-v2-device.c`, `fu-tpm-device.c` (`FWUPD_VERSION_FORMAT_QUAD`), `plugins/tpm/tpm.quirk` | the same |
| swtpm's maker code `IBM` and vendor string `SW  `, ` TPM` | libtpms `src/tpm2/TPMCmd/Platform/src/VendorInfo.c` | the same |

Not shown, and not possible here: a real TPM's answer (AMD, Intel, Pluton, a chip), tpm.msc's own formatting on Windows, whether a
user without administrator rights may send GetCapability through Windows' TPM Base Services (the pre-check's PCR read works that way,
E-053), the dashboard window (no GTK). Known TPM flaws that are not on the list are in [KI-71](../../docs/known-issues.md).
