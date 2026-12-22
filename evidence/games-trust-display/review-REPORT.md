# Review of b6624f6 (games trust display)

Tests: 241 passed, 8 skipped (the four test files). Personal-data grep on the diff: no hits.
Method: probes in /tmp/games/probe.py and probe2.py, a run of `tgos games` as uid 65534 with a hostile --games list, and the new tests run on origin/dev code in a temporary worktree.

## Findings

### MEDIUM-HIGH 1. Terminal escape injection through `tgos games` (src/tgos/games.py, trust_statements ~L760-768 and _print_report ~L922-925)
`said`, `by` and `source` are only `.strip()[:N]`. They are not passed through `clean()` (L208), which exists to keep control characters off the terminal. The module's own contract says such text must be made safe to print.
Shown: a --games list with `by: "b\u001b]0;x\u0007"`, `said: "ESC\u001b[31mRED\r\nFAKE LINE"` and `source: "https://e.org/\u001b[2J"`. `tgos games --details` printed raw ESC sequences (`cat -v` shows `^[]0;x^G`, `^[[31m`, `^[[2J`) and a CR/LF that breaks the line and lets text pose as a new line. The source check only tests `startswith("https://")`, so a source containing newlines or spaces is accepted.
Fix: apply `clean()` to said/by/source/publisher, or reject control characters and whitespace in the source. Add a test with an ESC and a newline.

### MEDIUM 2. The status icon is green for an unknown platform (src/tgos/dashboard/model.py L1085-1087)
The check is `platform.is_virtual`, but `PlatformView.is_virtual` is `None` when VIRT-1 is missing or unknown (build_platform L689-697, L696). `None` is falsy, so a `pass` stays `pass`.
Shown: probe2.py, the fc45 fixture with VIRT-1 and meta.virtualization removed and SB-1, TPM-1, MB-1 and MB-2 set to pass. Both Valorant statements get `this_pc_status == "pass"` while `platform.is_virtual is None`. The rule stated in the task (never "pass" when it cannot be shown to be a physical PC; KI-42) needs `platform.is_virtual is not False -> warn`.
The new test `test_this_pc_is_green_only_on_a_physical_pc...` only tries `PlatformView(False, ...)` and `True`, never `None`.

### MEDIUM 3. A stale snapshot is still green and still says "On this PC, as `tgos status` measured it"
trust_on_this_pc ignores `SourceView.stale` (build_source L1189-1214, used by the Notice at L1400). A helper snapshot from another boot, or older than STALE_AFTER_SECONDS, counts as current.
Shown: probe2.py with status_source="helper", a snapshot that is stale (also with local_boot_id="OTHER" and with now = +100 Ms). Source.stale is True and the statuses are `['pass','pass']`.
Fix: stale -> at most warn, and say so in the text.

### MEDIUM 4. "attestation" row can be green with no attestation
For signal `attestation` the status is the worst of MB-1/MB-2 only. `att.usable and att.current` only changes the text ("This boot has no current attestation by the verifier configured for TGOS."), not the status. On a physical PC with MB-1 and MB-2 passing and no attestation, the row shows a green icon next to "no current attestation".
MB-1 and MB-2 (checks.py L733-807) are local checks: the event log is bound to the PCRs and is consistent. They are not "attestation". Mapping attestation to them is defensible as "evidence an attester could send", but the green icon implies more than the text. Suggest: without a current attestation, cap at warn or `unknown`, and name MB-1/MB-2 as the local log checks. The attestation status itself (`att.status`, which includes the verdict, not_met and virtual TPM) is not consulted at all: a current attestation with state `not_met` still gets the "This boot was attested by ..." sentence.

### LOW 5. Wording in trust_meaning (src/tgos/games.py L735-745)
- `required_on_windows`: "no Linux path of the game asks for them" is an unproven negative stated as fact. It is true to the list for the 11 current entries (all but Fortnite have profile null or are blocked/pending; Rainbow Six Siege X is `pending_publisher_authorization` with profile proton-runtime), but a Linux path may appear (R6's own blocker text says a protected Linux path "would additionally need" attestation, i.e. the question is open). Say "the game list records no Linux path that asks for them". Same for FACEIT, "no Linux client by design", which is fine.
- `said_missing_on_linux`: "no verifier of {publisher} checks a TGOS PC" is also an assertion about the publisher. The first half ("Protected Gaming Mode is built to give a verifier proof of the boot (Secure Boot, the TPM, the measured boot)") is mostly in line with VAN-1 ("TGOS's measured protected boot makes the boot state verifiable") but VAN-1 and TGOS-IMA-1 say module loads are not judged, and Riot's quote is "boot state or kernel modules". The text should not read as an answer to the Riot quote. Add "(not which kernel modules loaded)" or similar. "Built to" is an intent claim, fine; it is not "proves". For Apex the `meaning` is the same sentence and does not repeat that the reading is ours (it is in `said`, so shown with --details and in the dashboard, but not in the default text output line). Low.
- In the default text output the meaning is not shown without --details; only "says Linux lacks it" with the publisher name and date. "Says Linux lacks it" for Apex: EA names neither attestation, Secure Boot nor a TPM; the label is our reading shown as the publisher's statement. Suggest the label stay but the one-line output add "(our reading)" for that kind or when `said` contains it.

### LOW 6. Smaller points
- `date` check `hasattr(date, "isoformat")` accepts any object (a datetime gives `2026-01-02T10:00:00`, and an object whose isoformat returns an int gives a non-str date). Not reachable with yaml.safe_load, but cheap to tighten to `datetime.date`.
- `--details` help text ("blocker text") is not updated; the new line "(tgos games --details for the words and the source)" is printed even when --details is already on.
- JSON `trust` has `meaning` and `signals`, plus the CLI pointer is only in text mode; fine by D-045.
- No test covers: control characters, stale, `None` virtualization, check status `n/a`/missing in the same call, `--games` list given as JSON list or huge strings in the CLI.

## Tests
- On origin/dev code (worktree with the new test files): 20 failed, 137 passed. All new tests fail, but nearly all for the same trivial reason (`AttributeError`: no `trust_statements`/`TRUST_KINDS`/`trust_on_this_pc`). The 14 parametrized malformed cases therefore prove nothing about each case on old code. That fits the project's rule only weakly. They do pass on the new code and their assertions are meaningful.
- test_the_dashboard_renders_the_publisher_and_this_pc_rows only greps the source of app.py for strings; it cannot show the rows render (GTK not importable).
- Bench test comparing labels with ggm.TRUST_KINDS/TRUST_SIGNALS: fine, and fails on old code.

## Checked and right
- trust_statements: none of the 15 malformed probes raised (non-dict entries, publisher not a string or 1 MB, lists/dicts for kind/signals, `True` in signals, whitespace date `"2026-01-02\n"`, Arabic-Indic digit dates, 1 MB said/by, uppercase `HTTPS://`, datetime/date(1,1,1)); bad ones are dropped, long ones cut (said 1000, by/source 300).
- build_games with publisher `5`/list does not crash (`_str`).
- app.py: `action_row` sets `set_use_markup(False)`, titles use fixed names and `t.label`; group titles are escaped. No markup injection found.
- VM: a fixture with a virtual TPM never gives green; untrusted sources ("file", "testing") never give green; a check with status n/a or missing from the data gives `unknown`; no status gives "Not measured on this PC yet".
- `tgos games` reads no measurements (no status read added), refuses root (exit 2; I ran it as uid 65534). Forbidden words ("works", "supported", "playable", "compatible") are not in the new texts; the test checks them for the real list.
- Statements change no advice (tested for every real entry); the 11 real statements parse (12 entries incl. two for Valorant).
- Personal-data grep: no hits.

## What was done about the findings

Added after the review, by the thread that wrote the change. Each test named here fails on the reviewed draft
`b6624f6` and passes on the final code ([tests-on-first-draft.txt](tests-on-first-draft.txt)).

1. **Fixed.** `said`, `by`, the publisher's name and the source go through `clean()` (control characters, including
   CR, LF, ESC and the bidirectional controls, become spaces, and long text is cut with "..."). A source
   must be one `http(s)://` address of printable ASCII without spaces, at most 300 characters; any other source drops
   the statement. Test: `test_a_statement_from_another_list_cannot_reach_the_terminal_with_control_characters`.
2. **Fixed.** A pass is shown as WARNING unless VIRT-1 says the PC is physical (`platform.is_virtual is not False`),
   and the text says "Whether this is a virtual machine is not known (VIRT-1)." Test:
   `test_this_pc_is_green_only_on_a_physical_pc_measured_by_the_root_helper` (the `PlatformView(None, ...)` case).
3. **Fixed.** `build_games` gets the source's `stale`; a stale snapshot is at most WARNING and the text adds "The
   snapshot may be out of date (see the source above); Refresh measures again." Tests: the same test, and
   `test_dashboard_shows_each_statement_next_to_this_pcs_checks` (a helper snapshot of another boot).
4. **Fixed.** For attestation, MB-1 and MB-2 alone give UNKNOWN, with "The checks above are this PC's own; this boot
   has no current attestation by the verifier configured for TGOS, so nobody outside this PC has checked them." With a
   current result, its status counts (NOT MET gives FAIL, MET ON VIRTUAL TPM gives WARNING), and the sentence names
   the verifier and its headline without saying the boot passed: "The verifier configured for TGOS (name), not one of
   the publisher's, checked this boot: NOT MET - ...".
5. **Fixed.** "no verifier of X **is known to** check a TGOS PC"; "(Secure Boot, the TPM, the measured boot; **not
   which kernel modules were loaded**)"; "TGOS's game list records no Linux path of the game that asks for them".
   For the label shown without `--details`: the text output now ends with "which of the three a statement is about is
   the list's reading", which covers Apex (EA names none of the three; the entry's `said` says the reading is ours).
6. **Fixed.** The date must be a `datetime.date` or a `YYYY-MM-DD` string (a datetime gives its day); the `--details`
   help names the publisher's words and source; the pointer to `--details` is not printed when `--details` is on.
   Tests: `test_a_statement_date_is_a_day`, `test_cli_shows_publisher_statements_and_points_to_tgos_status`.

**Accepted, not changed.** On the old code (`origin/dev` `f85c8ed`) the new tests fail mostly with `AttributeError`,
as the review says; the run on the first draft shows the review's cases one by one. The test of `app.py` only reads
its text: GTK is not available in CI or in the cloud container, so the dashboard window was not opened (UNIT only).
