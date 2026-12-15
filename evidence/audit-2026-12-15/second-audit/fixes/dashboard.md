# Fix: the dashboard's privilege boundary (second audit, H-1 to H-3; E-153)

2026-12-15, cloud container, level **UNIT**. Based on `dev` at `5b17700` (after PR 48, which made the dashboard read results
strictly, [record](../../../fixes/dashboard-strict/README.md)). No polkitd, no pkexec, no systemd as PID 1, no GTK window, no
lab VM and no real PC ran this change. The auditor's findings: [helper-audit.md](../helper-audit.md). Raw output: the folder
[dashboard/](dashboard/).

## H-1 (KI-95, medium): a polkit yes to systemd's manage-units covers every job mode

**Problem.** `packaging/dashboard/50-tgos-dashboard.rules` said yes to `org.freedesktop.systemd1.manage-units` for `start` and
`restart` of `tgos-status.service` and `tgos-attest.service` in the active local session. systemd passes polkit only the
unit and the verb, so the user could also choose `--job-mode=flush` (cancels every queued job of the system, a reboot
included), `replace-irreversibly` (reboots fail while the job runs) or `ignore-dependencies`.

**Change** ([D-073](../../../../docs/decisions.md#d-073)).

| Where | Now |
|---|---|
| `packaging/dashboard/50-tgos-dashboard.rules` | Deleted. No polkit rule of TGOS answers for `manage-units`. |
| `packaging/dashboard/tgos-dashboard-trigger` (new, installed 0755 to `/usr/libexec/tgos/`) | `#!@PYTHON@ -I`, imports nothing of TGOS. Accepts exactly one argument, `status` or `attest` (`command`, line 24), and runs `os.execv("/usr/bin/systemctl", [..., "--no-ask-password", "start", "--job-mode=fail", UNIT])` (`main`; `--no-ask-password` since the review, RD-3). `fail` and not systemctl's default `replace`: a start that would reverse a job already queued (a stop job of an isolate or shutdown) fails instead of cancelling it ([D-073](../../../../docs/decisions.md#d-073), alternative 5). Anything else: usage on stderr, exit 2. |
| `packaging/dashboard/org.tgos.dashboard.policy:23-37` | New action `org.tgos.dashboard.trigger`: `allow_active` `yes`, `allow_inactive` and `allow_any` `no` (no dialog either), `exec.path` pinned to `@LIBEXECDIR@/tgos/tgos-dashboard-trigger`. |
| `packaging/dashboard/install.sh:64-69` | Installs the trigger, no longer the rule. |
| `src/tgos/dashboard/actions.py:26-28, 57-75` | `PKEXEC`, `TRIGGER`; `unit_startable` (the unit and the trigger installed); `refresh_command` and `attest_command` give `[PKEXEC, TRIGGER, "status"\|"attest"]`. The parameter `interactive` (`systemctl --no-ask-password`) is gone: polkit answers the trigger with yes or no, never with a dialog. The `restart` verb is gone; the dashboard never used it. |
| `src/tgos/dashboard/actions.py:107-136, 165, 179` | `_is_trigger`, `_unit_failed` (was `_systemctl_failed`): the outcome of the trigger is read; a pkexec 127 for the trigger says that only the user of the active local session may re-measure or attest. |
| `src/tgos/dashboard/sources.py:205`, `app.py:300, 672` | `unit_startable` instead of `unit_installed`. |
| `image/build/build.sh:144-146` | The image build stops if the installed trigger does not refuse `status --job-mode=flush` with exit 2. |
| `packaging/dashboard/tgos-status.service:6-7` | Comment: how the dashboard starts it. |

The user experience is meant to stay the same: Refresh, Run attestation and the refresh at the start of the window need
no password in the active local session **[UNTESTED]**: no polkitd or pkexec ran here.

## H-2 (KI-98, low): attestation files named on the command line were trusted

**Problem.** `--attestation-file` and `--attestation-conf` were read like root's `/var/lib/tgos/attestation/latest.json` and
`/etc/tgos/attestation.conf`. A `~/.local/share/applications` override, an alias or an autostart entry could add them: a
forged result signed with the user's own key showed "MET - physical TPM", signature valid, current, next to "Root status
helper", with Run attestation and the mode switches on, and the Games page used it. With `--attestation-file` alone, a fresh
genuine result of another PC from the same verifier passed when the TPM reset counters matched.

**Change** ([D-074](../../../../docs/decisions.md#d-074), part 1).

| Where | Now |
|---|---|
| `src/tgos/dashboard/sources.py:206` | `gather` sets `Inputs.attestation_untrusted` to the options given ("--attestation-file", "--attestation-conf", or both). |
| `src/tgos/dashboard/model.py:818-822` | `build_attestation`: such a result is shown as "UNTRUSTED TEST DATA: ... not checked and not used", status WARN, never usable or current, so the Games page never uses it. |
| `src/tgos/dashboard/model.py:1155-1161` | `build_actions`: Run attestation and both mode switches are off, with the reason. Refresh stays: it only has root measure this machine again, and its result is root's. |
| `src/tgos/dashboard/model.py:1278-1281` | An error notice names the options. |
| `src/tgos/dashboard/__main__.py:24-29` | The options' help says "development/testing only", untrusted, actions off. |

The status source stays "Root status helper" when it is: the status is still root's, only the attestation is not.

**Not done: binding a result to this PC's AK.** Comparing `subject.ak_name` with `/var/lib/tgos/ak.pub` would add nothing against
an ordinary user once the two options are untrusted: the dashboard now uses only `latest.json` in root's
`/var/lib/tgos/attestation` and the result root's helper embedded in `/run/tgos/status.json`, and only root's agent writes
those. It would also show a genuine result as foreign after the agent made a new AK (it renames an unusable `ak.pub`), until
the next attestation. Recorded as remaining in KI-98.

## H-3 (KI-99, low): the way to the administrator's password was not pinned

**Problem.** (a) `org.tgos.dashboard.run-tgos` gave one fixed message for `pkexec /usr/bin/tgos` with any arguments, so a program
of the same user could ask for the password for `tgos attest --verifier http://ATTACKER --allow-insecure-http` under the
familiar text. (b) The window ran `pkexec` and `systemctl` by name and found `tgos` with `shutil.which`: a `pkexec` in
`~/.local/bin` received the click on "Restart into General mode".

**Change** ([D-074](../../../../docs/decisions.md#d-074), part 2).

| Where | Now |
|---|---|
| `packaging/dashboard/org.tgos.dashboard.policy:14` | "Authentication is required to run this TGOS command as administrator: $(command_line)". Requirement unchanged (`auth_admin`, not kept). |
| `src/tgos/dashboard/actions.py:26, 87-89, 101, 112` | Every command starts with `/usr/bin/pkexec`; the mode helper and the trigger by their absolute paths; `_spawn_failed` and `_pkexec_denied` recognise `PKEXEC`. |
| `src/tgos/dashboard/sources.py:30, 173-174` | `tgos_command` returns `/usr/bin/tgos` or `/usr/local/bin/tgos` (the first that is an executable file), never a PATH lookup. |
| `src/tgos/dashboard/app.py:644` | `SHELL` for pkexec (review ENV-1) is set for `act.PKEXEC`. |

Kept as they are: the `ujust` recipes run `pkexec` by name in the user's own shell, whose PATH, aliases and startup files a
program of the same user can change anyway; the login notice opens `tgos-dashboard` through PATH, and the desktop entries
name `tgos-dashboard` by name. None of these asks for a password by itself, and a same-user program can override a desktop
entry in `~/.local/share/applications` in any case.

## Tests

[`tests/test_audit2_dashboard.py`](../../../../tests/test_audit2_dashboard.py), 42 tests: the auditor's three findings ported
(the repository from `Path(__file__)`, node optional with the auditor's fallback that reads the rule's text), widened, and
tests of the fix:

- H-1: every shipped polkit rules file (`packaging/`, `image/files/`, and what `install.sh` installs) is evaluated for
  `manage-units` of both units, six verbs, active, inactive and remote users; none may answer yes. A control shows that the
  harness answers yes to the old rule. The trigger's action: exactly `no`/`no`/`yes` and one annotation, the path the
  dashboard runs. No other dashboard action is `yes`. The installed trigger (loaded as a module, `os.execv` replaced) starts
  exactly the two units with `--job-mode=fail` by `/usr/bin/systemctl`, and refuses 23 other argument lists (job modes
  before and after, other verbs, two words, spaces, case, a unit name); run as a program it exits 2 with a job mode. The
  dashboard's commands and how their outcome is explained.
- H-2: the auditor's case (both files), a result file alone that root's pinned key verifies, a key file alone with root's
  own result, and the command line through `--dump-model`: never usable or current, a notice, attestation and mode switches
  off. A control shows that the same bytes in root's files are shown as valid.
- H-3: the message of the action for `tgos` contains `$(command_line)` (source and installed); with `tgos`, `pkexec` and
  `systemctl` first in PATH, every command plan starts with `/usr/bin/pkexec` and names no program from PATH; no module of the
  window looks these programs up in PATH or names them bare; pkexec's answers at its absolute path are still recognised.

Changed tests: `tests/test_dashboard_helper.py` (`test_command_plans`, `test_interpret_refresh`, `test_interpret_attest`),
`tests/test_dashboard_model.py` (absolute pkexec, the trigger; `test_dump_model_does_not_need_gtk` now expects the result of
a key from `--attestation-conf` to be untrusted), `tests/test_dashboard_packaging.py` (the trigger installed 0755, no rule;
`test_polkit_action_and_rule` became `test_polkit_actions`), `tests/test_honest_machines.py` (the `SHELL` line in `app.py`).

## Runs

| Run | Result | Output |
|---|---|---|
| The new tests on the old code (`5b17700`, only the test file added) | 38 failed, 4 passed (the two controls, the auditor's own control that the dashboard needs no job mode, and the check that no other action is `yes`, which held before) | [tests-on-old-code.txt](dashboard/tests-on-old-code.txt) |
| The new tests on the fix | 42 passed | [tests-on-new-code.txt](dashboard/tests-on-new-code.txt) |
| The auditor's originals on the old code | 4 failed, 1 passed (the auditor's control) | [proof-tests-on-old-code.txt](dashboard/proof-tests-on-old-code.txt) |
| The auditor's originals on the fix | 3 passed (H-2, both H-3); the two H-1 tests fail because of the fix itself: the rule file they read is deleted, and `refresh_command` has no `interactive` any more | [proof-tests-on-new-code.txt](dashboard/proof-tests-on-new-code.txt) |
| The new tests without node (the fallback reads the rules' text) | 42 passed on the fix | last line of [tests-on-new-code.txt](dashboard/tests-on-new-code.txt) |
| Whole suite on the fix | 3505 passed, 63 skipped | [unit-tests.txt](dashboard/unit-tests.txt) |
| `systemd-analyze verify` (systemd 255) of both units, `@LIBEXECDIR@` replaced | only "Command /usr/libexec/tgos/tgos-dashboard-helper is not executable" (not installed here) | not saved |
| `xmllint --noout` of the policy | well-formed (not validated against the DTD, which is not here) | not saved |

## Planted faults

19 single changes to the fixed code, each tested with the five dashboard test files and then taken back
([planted_faults.py](dashboard/planted_faults.py), [output](dashboard/planted-faults.txt)). **19 of 19 are caught.**

| Fault | Failing tests |
|---|---|
| The trigger accepts a third verb (`restart`) | 2 |
| The trigger passes further arguments (a job mode) on to systemctl | 9 |
| The trigger starts the unit with `--job-mode=flush` | 1 |
| The trigger starts the unit with systemctl's default `--job-mode=replace` | 1 |
| The trigger runs `systemctl` through PATH | 1 |
| The trigger's action says yes to an inactive session | 3 |
| The trigger's action says yes to any session | 3 |
| The trigger's action has no `exec.path` (not pinned) | 2 |
| The trigger's action is pinned to the root helper, which takes arguments | 2 |
| The message for pkexec of tgos hides the command line | 2 |
| install.sh ships the old manage-units rule again | 3 |
| The dashboard starts `tgos-status.service` with systemctl again | 4 |
| `--attestation-conf` does not set the untrusted flag | 2 |
| `--attestation-file` does not set the untrusted flag | 1 |
| The model checks and uses an untrusted result | 5 |
| Run attestation and the mode switches stay on next to untrusted data | 3 |
| `tgos` looked up in PATH again | 2 |
| `pkexec` run by its bare name | 10 |
| The window sets `SHELL` only for a bare `pkexec` | 2 |

Not covered by a unit test: the self-check added to `image/build/build.sh` (it runs only in an image build).

## What is not shown, and what a lab run must check

Nothing here ran polkitd, pkexec or systemd as PID 1. A lab VM with a build of this change must show, as an ordinary user
in the active local session:

1. Refresh and Run attestation in the window, and `pkexec /usr/libexec/tgos/tgos-dashboard-trigger status`, work without a
   dialog and write `/run/tgos/status.json` and `/run/tgos/attest-last.json` **[UNTESTED]**.
2. From an SSH session of a user who is **not** active at the seat (not active, not local) the same command ends with pkexec's
   "Not authorized" (exit 127) and no dialog **[UNTESTED]**. If that user is also active at the seat's console, polkit maps a
   process outside any session to the user's display session (`sd_uid_get_display`) and the answer is `yes`, for example for
   `systemd-run --user pkexec ...` (review N-1; the old rule behaved the same). Check both and write down which was seen.
3. `systemctl start --job-mode=flush tgos-status.service` as that user now asks for an administrator's password (systemd's
   default for `manage-units`) instead of running; `systemctl list-jobs` shows a queued job of root's unchanged
   **[UNTESTED]**.
4. `pkexec /usr/bin/tgos status --json` shows the dialog with the whole command line in it (`$(command_line)` expanded)
   **[UNTESTED]**.
5. A `pkexec` and a `tgos` in `~/.local/bin`, first in PATH, are not run by the window's buttons **[UNTESTED]**.
6. With a job of root's queued that the start would reverse (for example during `systemctl isolate rescue.target`, or a
   `systemctl stop --no-block` of `network-online.target`), Run attestation fails with systemd's "destructive transaction"
   instead of cancelling that job; with only the boot's own start job of `tgos-status.service` queued, Refresh waits for it
   and succeeds (`--job-mode=fail`, read in systemd's documentation, not tried) **[UNTESTED]**.
7. The image build's new self-check passes (the trigger refuses a job mode) **[UNTESTED]**.

That systemd 262 (TGOS's) gives polkit no job mode for `manage-units` is the auditor's reading of systemd 255 (THEORETICAL for
262). The fix does not depend on it: no rule answers for `manage-units` any more.

## Review

An independent reviewer read round 1 (`0b66039`, with `dev` merged at `15b6837`) and said "needs fixes" (all findings low).
Their files are in [review/dashboard/](../review/dashboard/): [tests](../review/dashboard/test_review_dash.py) (5),
[planted faults](../review/dashboard/planted.py) and [their output](../review/dashboard/planted-output.txt) (20 of 22
caught), [the tests on the branch](../review/dashboard/review-tests-on-branch.txt) (5 failed),
[the tests on this round](../review/dashboard/review-tests-on-round2.txt) (4 passed; `test_rd2_*` fails by design, see RD-2) and
[their whole-suite run](../review/dashboard/whole-suite.txt).

| Finding | What was done |
|---|---|
| RD-1 (low): `--status-file` and `--testing-env-run-dir` still gave a checked, used attestation result: the result inside the status file the user chose was checked against root's pinned key, and its reset counter and mode came from the same file. A genuine result of another PC of the same verifier, or of an earlier boot, showed as "MET - physical TPM", signature valid, current; the Games page used it. D-074, `docs/status.md` and the threat-model row overclaimed | `model.untrusted_attestation(inp)` names the options that make the result a user's file: the two attestation options and, from the status source (`file`, `testing`), `--status-file` and `--testing-env-run-dir`. `build_attestation` returns the untrusted view for any of them, the error notice names them, and the actions were already off for those sources. Chosen in the model (not only in `gather`) so that an `Inputs` built by any caller is covered. Fixtures that expected a valid result from a `file` source now say `helper` (4 in `test_dashboard_model.py`, 1 each in `test_games_profile.py`, `test_protocol_hardening.py`, `test_round4_protocol.py`; the one `same_boot is None` check was vacuous and now uses `helper`). The records are corrected (D-074, INV-18, KI-98, threat model, status). Tests: `test_rd1_*` (4, with a control that root's own snapshot still shows the same bytes as valid) |
| RD-2 (low): the hidden `--now` had no mark; a desktop-file override could add it to make root's expired result "current" and a three-day-old snapshot "fresh", labelled "Root status helper", with no notice; it also stopped the reload in `on_return` | Chosen: `parse_args` refuses `--now` (exit 2, a message) unless `--status-file` or `--testing-env-run-dir` is given. Reason: those two already show the data as untrusted test data and switch the actions off, so a fixed clock changes nothing that is trusted; `--screenshot` is not enough (it renders root's own files). The tests that need a fixed clock use `--status-file`. The reviewer's `test_rd2_hidden_now_option_is_marked_untrusted` parses `--now` alone and now fails with exit 2: it states the old goal (a notice), the fix refuses instead. Tests: `test_rd2_*` (2) |
| RD-3 (low, introduced by round 1): the trigger ran root's `systemctl start` without `--no-ask-password`; with a terminal as stdin systemd forks `systemd-tty-ask-password-agent --watch` as root, so a user who ran `pkexec .../tgos-dashboard-trigger attest` in a terminal saw and could answer every system password query (a disk passphrase, say) for up to 180 s | `[SYSTEMCTL, "--no-ask-password", "start", "--job-mode=fail", UNIT]`. D-073's sentence that dropped `--no-ask-password` ("polkit never asks") is corrected: that is polkit's dialog, not systemd's own queries. `test_rd3_*`, and the exact argument list in `test_h1_the_trigger_starts_exactly_the_two_units_with_the_job_mode_fail` |
| RD-4 (info, outside round 1's scope): `$TGOS_GAMES_FILE` and `--games` were read with no mark; a profile with `checks: []` showed "Platform requirements satisfied" and "Fully verified" on a `not_met` machine | Recorded as [KI-106](../../../../docs/known-issues.md) and fixed, because it is cheap and breaks no normal flow: `gather` sets `Inputs.games_untrusted` (`--games` or `$TGOS_GAMES_FILE`) when the list is not the packaged one; the model gives an error notice "UNTRUSTED TEST DATA: the game list comes from ..." and the Games page's heading says "UNTRUSTED: a list chosen with ...". The page is still shown; the image's list is not marked. Tests: `test_rd4_*` (3: control, env, option) |
| TG-1 (test gap): a new image rule granting `manage-units` to `wheel` (no unit named) was not caught | `manage_units_cases` has two subjects with `groups: ["wheel"]` (active and inactive); the no-node fallback no longer needs a unit name in the rule's text (no shipped rule mentions `manage-units`). The reviewer's planted fault is caught |
| TG-2 (test gap): `unit_startable` ignoring whether the trigger is installed was not caught | `test_tg2_a_unit_is_not_startable_without_the_trigger`: a unit without the trigger, with a trigger that is not executable, with both, and the unit missing; the fallback command is `pkexec tgos status --json` |
| N-1 (note): polkit maps a process outside any session to the user's display session (`sd_uid_get_display`), so an SSH login of a user who is also active at the seat gets `yes` (`systemd-run --user pkexec ...`); the old rule behaved the same | said in INV-18, D-073 and lab check 2 above; nothing changed in the code: the user gains nothing the active session does not have |
| N-2 (note): `$(command_line)` joins arguments with spaces, so arguments containing spaces cannot be told apart | said in D-074 (accepted) and KI-99 |
| Follow-up, KI-105: the dashboard's own `attestation.conf` parser | `sources.parse_attestation_conf` and `load_attestation_conf` call `tgos.attestconf` (parse and load) and convert the result; the fail-safe is kept (a file that cannot be read gives `present=True`, no key, no URL and the reason; a missing file `present=False`). The dashboard now also shows unknown keys and unclear switch values as problems. The 7 other tests of the old parser pass unchanged. Tests: `test_ki105_*` (2: the same fields as `attestconf.parse` for 5 texts, and the fail-safe) |
| Follow-up, KI-102: the helper's `_http_error_text` | it already read at most `MAX_ERROR_BODY` (64 KiB, since E-104; the KI-102 and KI-105 rows had not noticed). It now takes its cut from `MAX_REASON` (300), and a test keeps both constants equal to the agent's (`agent.MAX_ERROR_BODY`, `agent.MAX_REASON`); the agent module is not imported by the helper at load (it needs the TPM tooling), so the constants are copied and compared. `test_ki102_*` |

### Runs

| What | Result | File |
|---|---|---|
| New tests of this round | 14 new test cases (the whole suite had 3709 before, 3723 after); 10 fail on the sources of `15b6837` and 4 pass there (two controls, TG-2 and the fail-safe test of the conf reader: they check code that was already right) | in `tests/test_audit2_dashboard.py` (`test_rd*`, `test_tg2_*`, `test_ki10*`) |
| The reviewer's tests on this round | 4 passed, 1 failed (`test_rd2_*`: `--now` alone is refused, exit 2) | [review-tests-on-round2.txt](../review/dashboard/review-tests-on-round2.txt) |
| Planted faults (round 1's 19, the reviewer's 22, and new ones) | 62 of 62 caught | [dashboard-mutants-round2.txt](dashboard-mutants-round2.txt), [planted_faults_round2.py](dashboard/planted_faults_round2.py) |
| Whole suite | 3723 passed, 63 skipped | not saved |

Not changed, and why: `src/tgos/tpm/ekcert.py`, `src/tgos/agent/*` and `image/files/usr/libexec/tgos/tgos-update-rule` belong to other
fixes. Still **[UNTESTED]**: a real polkitd, pkexec and systemd (the lab checks above, now with checks 2 and 8 below).

8. (RD-3) As an ordinary user in a terminal, `pkexec /usr/libexec/tgos/tgos-dashboard-trigger attest` shows no password query
   of the system (for example while a `systemd-ask-password` request is pending) **[UNTESTED]**.
