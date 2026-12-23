# Report of the independent test: commit 2bfd1dd ("Show this PC's TPM type and name faulty TPM firmware"), on dev 377d374

Worked only in `/tmp/prover3-wt` (worktree at 2bfd1dd, left unchanged: `git status` is empty) and `/tmp/prover3/`.
Environment: a Docker container (`systemd-detect-virt` says `docker`, kernel 6.18), running as root, with no TPM (`/dev/tpm*` and `/dev/vtpmx` are absent), no Windows and no GTK.
Nothing here ran against a real TPM. All TPM behaviour below comes from fakes, from kernel source, or from the documents named.

Full suite at 2bfd1dd: `PYTHONPATH=src /tmp/venv/bin/python -m pytest -q -p no:cacheprovider tests/ bench/tests/` gave **2312 passed, 58 skipped** (74.6 s).
`tests/test_tpm_info.py` and `tests/test_check_windows_pc.py` together gave 62 passed.

Scratch files (in the tester's container only, not kept): `fuzz_parse.py`/`.out`, `ibm_none.py`/`.out`, `render_overview.py`/`.out` (with a stand-in `fakegi/gi`), `build_tpm_sources.out`, `build_model_odd.out`, `fdleak.py`/`.out`, `select_fd1024.out`, `mutate.py`/`.out`, `classify.out`, `precheck_json.out`, `status-container*.json`.
Kernel sources (v6.2, v6.3, v6.4, v6.5, v6.12, v6.17) are in `src/`, and fwupd's sources are in `web/`.

## Findings

### 1. MEDIUM: the VIRTUAL note claims more than TGOS does: "TGOS's checks never count it as a real TPM (KI-42)"

`classify()` calls a TPM whose maker code is `IBM` "virtual" even when `systemd-detect-virt` says `none`. That case is swtpm in a VM that hides itself, or swtpm behind a vtpm-proxy/CUSE device on bare metal. The note it adds says the checks never count such a TPM as real.

The local TPM-1 check does not use the TPM's maker. It uses only `rt.virtualization` (`src/tgos/policy/checks.py` lines 704 to 706). So in this case TPM-1 passes and the local verdict can be `met`. KI-42 already says exactly this: "In a VM that hides itself, the local TPM-1 passes and the local verdict can be `met`."

Shown by `/tmp/prover3/ibm_none.py`, with `RuntimeState(tpm_present=True, tpm_version=2, virtualization="none")` and properties `IBM\0`, `"SW  "`, `" TPM"`:

```
TPM-1: pass | /dev/tpm0 present=True, TPM major version=2. Genuineness is only established by remote attestation (EK certificate).
This PC's TPM: a virtual TPM (software: IBM's TPM 2.0 code, which swtpm runs), firmware 8217.4131.22.13878
  [INFO] What a virtual TPM measures describes the virtual machine, not a PC; TGOS's checks never count it as a real TPM (KI-42).
```

The same `status` output could then say `met` and also say that the checks never count this TPM as real. This breaks rule 2 ("never overclaim") on a security property.

**Suggested fix.** When the kind is "virtual" only because of the maker code (virtualization `none` or `unknown`), say something like: "The local checks did not detect a virtual machine and do count this TPM. Only remote attestation (its EK certificate) shows that it is not a physical TPM (KI-42)." Add a test for this case.

### 2. MEDIUM: the AMD-FTPM-STUTTER note says more than its sources, and its numbers disagree with the kernel comment it links

a. **"AMD names this fTPM firmware as a cause of short pauses".** AMD PA-410 ("Intermittent System Stutter Experienced with fTPM Enabled on Windows 10 and 11") names no fTPM firmware version. It names only "AMD AGESA 1207 (or newer)" and "AMD Ryzen system configurations". We read it through WebFetch, from a stored copy dated 2026-12-14.
   The versions come only from the Linux kernel's constants in `tpm_amd_is_rng_defective` (v6.3 and v6.4). An AMD employee wrote that patch (the mailing-list post of 2023-02-20; link left out here because its address contains an e-mail address), but PA-410, the link given for the claim, does not contain the versions.

b. **The thresholds are not written "in this form" by any source.** The linked file, `drivers/char/tpm/tpm-chip.c` in v6.4 (lines 513 to 519), says in its own comment: "Fixes are available in two series of fTPM firmware: 6.x.y.z series: 6.0.18.6 + / 3.x.y.z series: 3.57.y.5 +". The code compares against `0x0006000000180006` and `0x0003005700000005`.
   The change shows 6.0.24.6 and 3.87.0.5. Those are the decimal reading of the constants, so the comment evidently writes the hex digits.
   The change does not say this anywhere. The module docstring's claim, "The list of faulty firmware has only entries whose versions a primary source names in this form", is therefore not true for STUTTER.
   Whether the comment or the constant is AMD's intended threshold is genuinely open. On LKML (June 2023, [report](https://lkml.rescloud.iu.edu/2306.3/00576.html)) a user asked whether 0x3005700000004 is decimal or hex, and got no answer from AMD.
   For firmware between 3.57 and 3.86 (decimal) the two readings give opposite results. The code follows the constant, and the tests check that, which is the safer choice, but the note should say so.

c. **"A BIOS update based on AGESA 1.2.0.7 or newer brings the fixed firmware".** The same LKML report shows the opposite case: an MSI B350M MORTAR with "BIOS 1.O7 05/09/2023", which includes "AGESA ComboAm4v2PI 1.2.0.A" (newer than 1.2.0.7). The kernel still flagged its fTPM as `0x3005700000004`, which TGOS shows as 3.87.0.4 with the STUTTER warning.
   A player who follows the advice can update and still see the warning. Also, no cited source ties AGESA 1207 to the 6.x series; our understanding is that 1.2.0.7 is the AM4 AGESA line, but we did not verify that from a primary source.

d. (Judgement, low.) The note is level `warn`, so the dashboard card turns to a warning. Yet the note itself says that Linux 6.5 and newer does not use the AMD fTPM for random numbers, which is the use Linux tied to the stutter. On TGOS the effect is Windows-only, or unmeasured.

**Suggested fix.** Word it as: "The Linux kernel 6.3/6.4 treated AMD fTPM firmware below 0x0003005700000005 / 0x0006000000180006 (shown here as 3.87.0.5 / 6.0.24.6; the kernel's comment writes them 3.57.y.5 / 6.0.18.6) as causing the stutter that AMD describes in PA-410 for Windows." Drop "AMD names". Replace the AGESA sentence with "AMD says a BIOS based on AGESA 1207 or newer resolves the stutter (PA-410); a newer BIOS does not always carry firmware above the kernel's threshold." Consider `info` instead of `warn`.

### 3. MEDIUM (process): D-047 and KI-71 are cited but do not exist; the documents are not updated, and the plan in the documents says something different

- `src/tgos/status/tpminfo.py`, `cli.py`, `model.py`, `app.py` and the tests cite **D-047**. `docs/decisions.md` ends at D-046.
- The module docstring cites **KI-71** for "known flaws not on the list". `docs/known-issues.md` ends at KI-70.
- There is no DEVELOPMENT.md row; the last rows are E-100 and E-101.
- These documents still say the opposite of the change:
  - `docs/requirements-matrix.md` line 138: "RIC-4 | not built: TPM firmware versions are not checked".
  - `docs/anti-cheat-trust-gap.md` line 227 ("TPM firmware versions are not checked (`RIC-4`)") and line 284 ("Not checked (`TGOS-FW-1`)").
- `docs/anti-cheat-trust-gap.md` lines 352 to 355 plan this feature so that it "prevents a `met` on firmware that a vendor already distrusts". The change deliberately never touches the verdict. That may be right, but it is exactly the kind of choice CLAUDE.md wants recorded (D-047).

**Suggested fix.** Add D-047 (shown only, and why not in the verdict, against item 6 of the plan), KI-71, the E-row, and status.md. Update RIC-4, VAN-3 if relevant, and anti-cheat-trust-gap lines 227, 284 and 352 to 355. Run the link check.

### 4. LOW: the 5 s timeout does not bound the time on `/dev/tpmrm0`; the docstring claims it does

Source reading of `drivers/char/tpm/tpm-dev-common.c` (v6.17; the logic is the same in v6.4 and v6.12), `tpmrm-dev.c` and `fs/select.c`. We did not run this: there is no TPM here.

- With `O_NONBLOCK`, `write()` queues `tpm_dev_async_work`. That work takes `priv->buffer_mutex` and holds it across `tpm_try_get_ops()`, which waits for `chip->tpm_mutex` (held by any other TPM user), and across `tpm_dev_transmit()`.
- `select()` calls `tpm_common_poll()`, which does `mutex_lock(&priv->buffer_mutex)` (uninterruptible). After the select timeout expires, `do_select` polls every fd once more before it returns. See the `for (;;)` loop and `if (retval || timed_out ...) break;` after the poll pass, fs/select.c around lines 512 to 576.
  So `select()` cannot return while the command is in progress. The "did not answer within 5 s" path is reachable only if the work has not even started after 5 s.
- `close()` (`tpmrm_release` → `tpm_common_release`) does `flush_work(&priv->async_work)`, so even after a timeout, close waits for the command.
- The real bound is the time spent waiting for other users of the TPM, plus the kernel's own command timeouts. GetCapability is `TPM_MEDIUM` in `tpm2-cmd.c`, and `tpm_transmit` retries RC_RETRY/TESTING for up to about 2.5 s.

This is not a new kind of hang. The PCR reads of the same `tgos status` (`read_pcrs_sysfs` → `tpm_pcr_read` → `tpm_find_get_ops`) already wait on the same `chip->tpm_mutex` with no timeout at all. But the comment "cannot hold up `tgos status` ... for more than `timeout` seconds" is false.

`test_the_device_is_read_without_blocking` uses a FIFO, which has none of these semantics. A mutant that removes `O_NONBLOCK` survives the whole test file (finding 9).

A side note: with any fd number ≥ 1024, `select.select` raises `ValueError: filedescriptor out of range in select()`. `read_linux` turns that into "not read", so it does not crash (`select_fd1024.out`). `select.poll()` would avoid it.

**Suggested fix.** Either use plain blocking I/O and replace the claim with "bounded by the kernel's command timeouts; like the PCR reads, it waits while another program uses the TPM". Or, if a hard bound is wanted, run the read in a separate thread or process that `tgos status` stops waiting for. Even then the kernel finishes the command, and `close()` in that thread still waits.

### 5. LOW: `build_tpm` raises on a non-list `sources`, so the whole dashboard model fails

The docstring says "Every field is checked: a missing or odd block shows as not reported". Yet `n.get("sources") or []` is iterated directly:

```
status = {'checks': [], 'verdict': None, 'tpm': {'read': True, 'notes': [{'level': 'warn', 'text': 't', 'sources': 5}]}}
build_model(Inputs(status=status, now=0))  ->  TypeError: 'int' object is not iterable  (model.py line 1129)
```

The same happens for `True` and `1.5` (`build_tpm_sources.out`). The rest of `build_model` tolerates odd values (`{'checks': 5}`, `{'checks': [5]}`, `{'verdict': 5}`, `{'last_attestation': 5}` are all fine: `build_model_odd.out`). So this is the only spot where a malformed status file (for example via `--status-file`) stops the window from rendering (`app.py` line 277, `reload()`).

**Suggested fix.** Use `srcs = [u for u in (n.get("sources") if isinstance(n.get("sources"), list) else []) if ...]`, and add the case to `test_the_dashboard_shows_what_status_read_and_checks_every_field`.

### 6. LOW: wording that is wrong in some environments

- **Containers.** `systemd-detect-virt` without `--vm` also prints container types. With `docker`, `podman` or `lxc`, the text becomes "a virtual TPM (inside a virtual machine: docker)" (`classify.out`). A container that is given `/dev/tpmrm0` uses the host's real TPM.
  This is consistent with the existing TPM-1 wording ("running under docker, so this TPM is virtual/emulated"), but "virtual machine" is wrong there.
- **No status at all.** `build_model(Inputs(status=None))` (`source.kind == "none"`) shows "Not reported: the status was measured by a tgos that does not read the TPM's type." Nothing was measured in that case.
- **Windows pre-check.**
  - The error text doubles up: "TPM type: not read (the TPM could not be read (0x80284001))".
  - The VIRTUAL note is filed under the item "TPM firmware" (`precheck_json.out`).
  - After INFO lines that name firmware with known attestation failures, the pre-check still ends with "Nothing found that speaks against trying TGOS on this PC". Its docstring says that "Nothing found" "means that the known obstacles in the firmware are not there". Consider a sentence that points to the INFO lines.
- **Maker names.** `MAKERS` says it follows fwupd's `tpm.quirk`, but two names differ: `ANT` ("Ant Group" vs fwupd "ANT") and `STM` ("STMicroelectronics" vs "ST Microelectronics"). This is a nit.

### 7. LOW: the test file misses some cases (mutation run, `mutate.out`)

Each mutant below was applied to a copy of the tree, and `tests/test_tpm_info.py` was run against it.

**Survived** (no test fails):
- removing `O_NONBLOCK`
- leaking the fd (no `os.close`)
- `for _ in WANTED` → `while True` (harmless: `nxt` strictly increases, so the loop is bounded anyway)
- dropping `if nxt > WANTED[-1]: break` (then one extra GetCapability with count 0 is sent when a TPM says moreData after 0x10C)
- `later = list(got)` (out-of-order answers together with moreData)
- dropping `[:16]` (a no-op: 4 × 4 characters)

**Killed:**
- both stutter boundaries
- ATTEST ignoring the third field
- a VM getting firmware notes
- no FileNotFoundError branch
- no catch-all (re-run with `except KeyError`)
- unprintable vendor bytes
- another version format
- IBM classified as a chip

Also missing: a test for finding 1 (IBM with virtualization `none`) and one for finding 5 (`sources` that is not a list).

## Checked and found sound

**Only one kind of command, bounded, safe.**
- `command()` is `8001 00000016 0000017a 00000006 00000105 00000008`: TPM2_GetCapability(TPM_CAP_TPM_PROPERTIES, 0x105, 8), with tag NO_SESSIONS, no handle area and no authorization area.
- It cannot create an object, a session or a persistent handle. It cannot count toward dictionary-attack lockout, which counts only failed authorizations.
- Through tpmrm the kernel's space has nothing to flush; `tpm2_end_auth_session` touches only the kernel's own session.
- In 50,000 random moreData runs, every command sent was GetCapability(6, first in 0x105..0x10C, count reaching exactly 0x10C) (`fuzz_parse.out`).
- `read_properties` sends at most 8 commands. This held for hand-made hostile answers (always moreData; the same property again; properties below the range; 0xFFFFFFFF; one new property per answer) and for 200,000 random answers.

**Parsing never escapes `read_linux`.**
- Truncated answers, a wrong size field (including 2^32−1), huge counts, `moreData = 2`, a sessions tag, trailing bytes, a wrong capability, an error code, and `send` returning `None` or `str` all end as `read=False` with a reason.
- `RecursionError` is caught as well. Only `BaseException` (KeyboardInterrupt, SystemExit) passes through, which is right.
- Repeated properties: the last one wins. Out-of-order properties are handled.

**No fd leak, no partial read.**
- The fd is closed on the success, timeout, write-error, read-error and open-error paths. `FD_CLOEXEC` is set (`fdleak.out`).
- The read size of 4096 equals the kernel's `TPM_BUFSIZE`, and `tpm_common_read` returns `min(size, response_length)`, so the 83-byte answer arrives in one read. A negative `response_length` (a kernel error) comes back as `OSError` and is caught.

**`tgos status` is unchanged apart from the new block.** Run for real in this container (no TPM), old 377d374 vs new 2bfd1dd:
- Both exit with 1.
- The checks and their states are identical, and the verdict is identical.
- The only new key is `tpm`: `{"read": false, ..., "error": "no /dev/tpmrm0: the kernel drives no TPM 2.0"}`.
- The text ends with "This PC's TPM: not read (...)".

**Kernel facts.**
- `tpm_amd_is_rng_defective` exists in v6.3 and v6.4 and not in v6.2 or v6.5. Its rule is exactly the one in `firmware_notes`, and the test `test_the_stutter_rule_is_the_kernels` mirrors it.
- v6.5 `tpm_crb.c` `crb_check_flags` disables hwrng for maker `AMD`.
- v6.12 and v6.17 disable it for CRB TPMs on AMD CPUs except Pluton. So "Linux 6.5 and newer does not use an AMD fTPM as a source of random numbers" holds (fTPM attaches through CRB).
- `ACPI_TPM2_COMMAND_BUFFER_WITH_PLUTON` is in `tpm_crb.c` from v6.3 and not in v6.2, so "Linux drives Pluton as a TPM since kernel 6.3" holds for that ACPI start method. Whether every Pluton PC uses it was not checked.

**PA-420 and Activision facts** (WebFetch stored copies, 2026-12-14; summaries, not full text).
- PA-420:
  - affected: 3.*.0.*; OK: 3.*.2.* and 6.*.*.*
  - error 0x80070490, Windows
  - Ryzen 1000–5000
  - fixes went to motherboard makers in 2022
  - "Gamers may be unable to compete in online cash tournaments"
- Activision:
  - AMD 3.*.0.* "requires a firmware update", with examples 3.92.0.5 (update) and 3.92.5.5 (OK)
  - INTC 302.12.*.* / 303.12.*.* "may require a firmware update"
  - a failed attestation restricts "certain game modes (including Ranked Play)"
- So "ranked play or tournaments" is supported by the two sources together. The ATTEST and INTC notes, and their thresholds (`a == 3 and c == 0`; `a in (302, 303) and b == 12`), match.

**Version format.**
- The four 16-bit halves in decimal match fwupd's `FWUPD_VERSION_FORMAT_QUAD` (`fu_version_from_uint64`; fwupd `fu-tpm-v2-device.c` builds the raw value from FIRMWARE_VERSION_1/2).
- They also match Activision's tpm.msc examples (3.92.0.5 = 0x0003005C/0x00000005; INTC 302.12 = 0x012E000C). A hex reading would give "3.5c.0.5", which nobody reports.
- "3.*.0.*" therefore matches. Not verified on a real tpm.msc.

**Vendor string.** It is built like fwupd's MOD (each 4-byte chunk stripped, then joined), so fwupd's quirk `[TPM\VEN_MSFT&MOD_Pluton.TPM.A]` matches `startswith("Pluton")`.

**Classification.**
- `"STM "`, `"IBM\0"` and `"AMD "` are classified correctly.
- MSFT without the Pluton string gets a hedged text. Inside a detected VM, everything is virtual. `unknown` is treated like TPM-1 treats it.
- Terminal escape sequences from the TPM are removed (test, plus `_ascii`).

**Dashboard.**
- `build_tpm` handles a missing block, `"tpm": "x"`, a not-read block, over-long text, non-printable characters, `javascript:` sources and junk notes. The exception is finding 5.
- Old status files without `tpm` give "Not reported".
- The old dashboard (377d374) accepts a new status file that has `tpm`.
- With a stand-in `gi` module, `DashboardWindow.build_overview` ran without errors for: an AMD warning, no block, not read, and Pluton (`render_overview.out`). The helper names and arguments (`hbox`, `vbox`, `label(..., selectable=True)`, `status_icon("n/a")`, `card(..., css=)`, `provenance_badge("local")`) all exist. Labels are plain text (`Gtk.Label(label=)`), not markup.

**Windows pre-check.**
- Its tests pass. `collect()` catches `OSError` (what `submit` raises), `TpmInfoError` and `struct.error` around the TPM read, and closes the TBS context in `finally`.
- `tpminfo` imports on Windows: `os.O_NONBLOCK` and `O_CLOEXEC` appear only inside `send_linux`.
- Exit status 0 with and without the TPM lines (test plus our run). The JSON entries contain only the texts (`precheck_json.out`).

**Tests against the old code.**
- On 377d374, `tests/test_tpm_info.py` fails at collection (no module).
- With only the new `tpminfo.py` copied onto 377d374, the 5 integration tests fail (status, the two dashboard tests, both pre-check tests) and the 39 module tests pass.

**Privacy.**
- The `tpm` block holds the maker code, the maker's name, the vendor string, the firmware version, the kind, texts and an error. There is no serial number and no EK certificate, and the error texts contain no home paths.
- A TPM's firmware version and vendor string are model-level, not per-device. This was not proven for every vendor's vendor string.
- The development PC's TPM maker and firmware are already public in `evidence/physical/first-start-2026-12-10/system.txt`; future status evidence from that PC will repeat them.

## Not checked / limits

- No real TPM, Windows or GTK. The blocking analysis (finding 4) is from kernel source only.
- The AMD and Activision hosts are blocked for curl here. Their content came from WebFetch's stored copies, as summaries rather than verbatim text.
- Whether tpm.msc formats exactly as fwupd does was not checked on Windows.
- Whether TBS lets a non-administrator send GetCapability was not checked. It is assumed from the existing PCR_Read path.
- The values that Hyper-V, VMware or GCE virtual TPMs report as maker and vendor string were not checked.
