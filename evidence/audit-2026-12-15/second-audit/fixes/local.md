# Fixes for L-1 to L-5 (second audit of 2026-12-15, local part)

The findings are in the auditor's report, [local-audit.md](../local-audit.md). This file says what was changed, why,
which tests show it, and what is not shown.

- **Level: UNIT.** A cloud container, as root: Python 3.13.18, a Linux 6.18 kernel in a small VM, IPv6 switched off. No
  TPM, no lab VM, no real PC. The TPM steps below the agent's network exchange are replaced in the tests; the sockets,
  the HTTP exchange, the processes of another user (uid 65534) and the kernel's `/proc/net/tcp` are real.
- **Base:** `dev` at `cf58885`. Branch `local/fix-local`. The auditor read `eb8bf1e`. Between the two, the only change in
  these files is a few lines in `src/tgos/cli.py` about the board's information, which the findings do not touch. The same
  faulty code is in the tag `v0.1.7` (read, not run).
- **Files changed:** `src/tgos/agent/agent.py`, `src/tgos/evidence.py`, `src/tgos/cli.py`,
  `src/tgos/status/collectors.py`, new `src/tgos/attestconf.py`; `lab/suite/physical.py`; three older tests
  (see [Other changes in behaviour](#other-changes-in-behaviour)); documents (see [Documents changed](#documents-changed)).
  New tests: `tests/test_audit2_local.py`. Not changed, on purpose: `src/tgos/dashboard/*` and `src/tgos/tpm/ekcert.py`
  (other threads change them).
- **Numbers:** known issues KI-97 and KI-102 to KI-105, experiment E-151, decision D-070, from the coordinator's block.
  The rows for `docs/known-issues.md`, `DEVELOPMENT.md` and `docs/decisions.md` are at the end, in
  [Record rows](#record-rows); they are not in those files yet.

## Results in short

| Finding | State | Tests (all in `tests/test_audit2_local.py`) |
|---|---|---|
| L-1 (medium, KI-97) | fixed: over plain `http://` the agent sends nothing until the kernel shows that root, or the agent's own user, owns the socket that took this very connection; `localhost` is refused for plain `http://` ([D-070](#docsdecisionsmd)) | `test_l1_*` (15 with their parameters) |
| L-2 (low, KI-102) | fixed: an answer is read up to 4 MiB, a refusal text is cut to 300 characters, a result that would make `latest.json` larger than 4 MiB is refused, `tgos status` reads at most 4 MiB | `test_l2_*` (11) |
| L-3 (low, KI-103) | fixed: a task that has ended during the scan is left out; one that cannot be read and is still there counts | `test_l3_*` (5) |
| L-4 (low, KI-104) | fixed: a failing `systemd-detect-virt` means "cannot tell", and the CPU's hypervisor flag decides | `test_l4_*` (5) |
| L-5 (low, KI-105) | fixed for the agent, `tgos status` and `tgos verify-result`: one parser, `src/tgos/attestconf.py`; the dashboard must switch to it ([below](#changes-needed-outside-this-files-scope)) | `test_l5_*` (37) |

- **New tests:** 73. On the old code 56 fail and 17 pass; the 17 that pass are the `..._control_...` tests, which pass on
  purpose: they show that what must keep working still works
  ([old code](local-tests-on-old.txt): `cf58885` with only the test file copied in; [fixed code](local-tests-on-new.txt):
  73 passed).
- **The auditor's own tests** ([proof-tests/local/](../proof-tests/local/)) on the fixed code: 13 pass, 3 fail
  ([output](local-proof-tests-on-new.txt)). The 3 are the three cases of
  `test_l5_the_attestation_run_and_tgos_status_pin_different_keys`. They fail with `AttributeError`, because
  `agent._config()` now returns the parsed settings (`attestconf.AttestationConf`), not a dictionary; the test calls
  `.get("VERIFIER_PUBLIC_KEY")` on it. The behaviour they check is fixed: the adapted copy in the suite reads
  `agent._config().verifier_public_key` and passes for the same three lines and a fourth, and
  `test_l5_tgos_status_pins_the_key_the_service_pins` checks the same through `tgos status`'s own code.
- **Planted faults:** 24 changes, each undoing or weakening one part of a fix, in a copy of `src/`: 24 of 24 make the new
  tests fail ([script](local_mutants.py), [output](local-mutants.txt)). Three were not caught by the first version of the
  tests (a whole read followed by the size check, for the answer, the refusal and `latest.json`); the tests
  `test_l2_an_answer_is_read_with_a_bound`, `test_l2_a_refusal_is_read_with_a_bound` and the second half of
  `test_l2_tgos_status_reads_latest_json_with_a_bound` were added for them.
- **Whole suite:** 3396 passed, 61 skipped (96.6 s); on `cf58885` 3323 passed, 61 skipped. The difference, 73, is the
  new tests ([output](local-whole-suite.txt), [Checks](#checks)).

## L-1: any local user could answer a plain-http loopback verifier

**Problem.** Any process of any user can listen on a loopback port from `net.ipv4.ip_unprivileged_port_start` (1024) up,
the development verifier's 8080 included. Plain `http://` to a loopback address was taken as safe. The root agent sent
the EK, its certificate, the AK and the firmware event log, and after a credential the IMA list, the MOK variables and
the runtime report, to whoever listened, and the TPM quoted a session that listener chose. The user of the active
session may start `tgos-attest.service` without a password. A pinned verifier key does not help: nothing is signed before
the data are sent.

**Change.**

- `src/tgos/agent/agent.py:290-383`: the agent's plain-http connections go through `_CheckedHTTPConnection` (367). After
  the TCP handshake and before the first byte of the request, `listener_problem` (345) asks `_server_end_uid` (324) who
  owns the other end of this connection. That function reads `/proc/net/tcp` and `tcp6` and takes the one entry whose
  local address is this socket's peer and whose remote address is this socket's own address, in state `ESTABLISHED` or
  `SYN_RECV`. Only root and the agent's own user are accepted (`_trusted_listener_uids`, 302). Anything else, and an end
  the kernel does not list, is refused with a message that names the uid and `--allow-insecure-http`. With SYN cookies
  the server's end appears only when the server has the last ACK, so the lookup is tried up to 20 times, 50 ms apart.
- `agent.py:383-404`: one opener, `_OPENER`, with `_CheckedHTTPHandler`; `_post(..., check_listener=True)` marks the
  request. `attest` (470) turns the check off only when plain http is allowed (`--allow-insecure-http`,
  `ALLOW_INSECURE_HTTP=yes`). `https://` is not affected (TLS checks the server).
- `src/tgos/evidence.py:41-71`: `localhost` no longer counts as a loopback address; plain `http://localhost...` is
  refused with a message that names `http://127.0.0.1:PORT` and `http://[::1]:PORT`. With the allowance, and over
  `https://`, it is accepted as before.
- `lab/suite/physical.py:115-119`: its verifier runs as the user who called sudo, so its `tgos attest` passes
  `--allow-insecure-http` now (the flag is in 0.1.5 to 0.1.7 too).

**Why the check cannot be raced.** A TCP 4-tuple has one live socket at each end. The check reads the owner of the socket
that holds this connection's 4-tuple, after the connection exists and before anything is sent; the data then go into
that socket and nowhere else. A listener that binds the port before or after the check, or a second listener in a
`SO_REUSEPORT` group, gets its own sockets with its own 4-tuples and its own uid, so it cannot take over this
connection. Each request (session, evidence) is a new connection and is checked again. The uid in `/proc/net/tcp` is the
socket's owner: the user who created the listening socket (an accepted socket inherits it). It changes only by `fchown`
on the socket, and setting it to root needs `CAP_CHOWN` over a namespace in which root is mapped; an ordinary user or a
user namespace of one cannot. Another process reads the data only if the owner passes it the descriptor. A closed
server end is printed with uid 0 whoever owned the socket, so only live states count (test below). Seen on the
container's kernel: a listener of uid 65534 that closes first leaves a `FIN_WAIT2` entry and then a `TIME_WAIT` entry,
both with uid 0, while its listening socket shows uid 65534 ([output](local-closed-ends.txt),
[script](local_closed_ends.py)).

**Tests.** `test_l1_the_agent_hands_the_tpm_identity_and_logs_to_any_loopback_listener` (the auditor's test: a real
listener of uid 65534; before, it received `ak_public`, `ek_certificate`, `ek_public`, `event_log`, `ima_log`, `runtime`
and `uefi_variables`; after, it receives no request, and the agent's error names uid 65534 and `--allow-insecure-http`),
`test_l1_the_real_proc_net_tcp_names_the_owner_of_the_answering_socket` (the kernel's own `/proc/net/tcp`: with no uid
trusted the in-process server gets nothing; with the allowance it gets the request),
`test_l1_the_answering_socket_is_judged_not_the_listening_port` (root's listening socket on the port does not make
another user's connection end trusted), `test_l1_a_closed_server_end_does_not_count_as_roots` (`TIME_WAIT` and the
orphaned `FIN_WAIT2` entry, both printed with uid 0), `test_l1_a_half_open_server_end_counts_with_its_listeners_uid`,
`test_l1_ipv6_and_ipv4_mapped_server_ends_are_found` (`::1`, and an IPv4 connection taken by a dual-stack listener,
listed in `tcp6` as `::ffff:127.0.0.1`), `test_l1_localhost_is_refused_for_plain_http` (3 URLs),
`test_l1_attest_checks_the_listener_unless_plain_http_is_allowed`. Controls:
`test_l1_control_plain_http_to_a_lan_address_is_refused`, `test_l1_control_a_verifier_of_the_agents_own_user_is_used`,
`test_l1_control_literal_loopback_addresses_are_accepted` (3 URLs).

**What is not shown, and what remains.**

- A socket that root created and handed to another process is trusted: systemd socket activation with `User=`, or a
  root-run proxy in front of a user's service. That is root's choice.
- With `--allow-insecure-http` or `ALLOW_INSECURE_HTTP=yes` the check is off, and the old exposure returns for that run.
  A verifier started as an ordinary user on the same PC needs the allowance now: the real PC's first attestation (E-064,
  [command](../../../physical/first-start-2026-12-10/verify-result.txt)) used such a verifier and would now stop with
  exit code 2 and the message above; `lab/suite/physical.py` passes the flag. `lab/suite/physical.py` also fetches the
  verifier's key from the same port before it pins it, so a listener that takes the port first would be pinned (older
  than this fix, not changed).
- An `http_proxy` in the agent's environment: the agent then connects to the proxy, and the check judges the proxy's
  socket, not the verifier's. `tgos-attest.service` sets no proxy; `sudo` normally drops it.
- A verifier in another network namespace (a container's port reached by DNAT) is not listed in the agent's
  `/proc/net/tcp`, so it is refused (fails closed); so is a port forwarder that runs as the user (rootless containers).
- IPv6: the container has IPv6 switched off, so the `tcp6` parsing is shown only with a written file, and the `[::1]`
  race of `localhost` (THEORETICAL in the audit) was not reproduced. It is closed by the URL rule, not by the check.
- `tgos-attest.service` with its sandbox (`ProtectSystem=strict`, `ProtectKernelTunables=yes`, ...) reading
  `/proc/net/tcp`: **[UNTESTED]** (no systemd here). Nothing in the unit hides `/proc/net`.
- The SYN-cookie retry path was not exercised. Not tried on a real PC or in the lab.

## L-2: answers, refusal texts and latest.json had no size limit

**Problem.** `_post` read an answer and a refusal whole; a refusal text of any size became the error message (and the
dashboard helper's run record); without a pinned key an answer of any size was saved to `latest.json`, and `tgos status`
read it back whole and embedded it in the status snapshot, which the dashboard then refused (over 16 MiB). A second way to
the same effect was found while fixing: `latest.json` is written with indent 2, and indentation grows with nesting, so a
small answer became a large file. An answer of about 90 KB nested 100 deep would have become a 6.3 MB `latest.json`; 4 MiB
nested 900 deep, gigabytes.

**Change.**

- `src/tgos/agent/agent.py:228-257`: `MAX_ANSWER` = `MAX_SAVED` = 4 MiB, `MAX_ERROR_BODY` = 64 KiB, `MAX_REASON` = 300
  characters; `_cut` ("... [N characters]", as RP-2 cuts subjects); `_bounded_json`, which writes `json.dumps(doc,
  indent=2)` piece by piece and stops as soon as it would pass the limit.
- `agent.py:395-397`: an answer is read with `read(MAX_ANSWER + 1)` and refused if it is longer. `agent.py:401-403`: a
  refusal is read up to 64 KiB, and its `error` text is cut. `agent.py:482-483`: the text of a refused session is cut.
- `agent.py:513-519`: the result, with the agent's annotations, is serialised with `_bounded_json`; over 4 MiB it is
  refused and nothing is saved, also with `save=False` (then nothing over 4 MiB is printed by `tgos attest --json`).
- `src/tgos/cli.py:49-60`: `_load_last_attestation` reads at most 4 MiB + 1 byte and reports a larger file as
  "last attestation unreadable (larger than 4194304 bytes)".

**Why 4 MiB.** A genuine signed result has 17 KB (the real PC's,
[result](../../../physical/first-start-2026-12-10/attest-protected.cleaned.json)) to 31 KB (the largest the first audit's
review could make the verifier sign after RP-2), so the limit is more than 100 times that. `tgos status --json` writes the
saved result again one level deeper: each line gains 2 spaces, and a line of an indented file has at least 4 characters,
so the snapshot's copy is at most 1.5 times 4 MiB, below the dashboard's 16 MiB.

**Unauthenticated results are still saved.** Without a pinned key the result is saved with `authenticated=false`, as
documented ([protocol §7b](../../../../docs/attestation-protocol.md#7b-result-authentication-on-the-attester), E-033).
With a key pinned nothing else is saved; without one no result is ever authenticated, so a saved one replaces nothing
that counted. `tgos status` shows it as UNAUTHENTICATED and the dashboard ignores it. With the size bound, saving it costs
at most 4 MiB, so the behaviour, its readers and its documents stay as they are.

**Tests.** `test_l2_the_agent_buffers_an_answer_of_any_size_before_any_check` (80 MiB),
`test_l2_without_a_pinned_key_a_20_mib_self_signed_answer_is_saved_and_read_back_by_tgos_status`,
`test_l2_an_error_answer_of_any_size_becomes_the_error_text_of_the_run_record` (40 MiB; the message is now "verifier
refused (503): Service Unavailable"), `test_l2_an_answer_is_read_with_a_bound`, `test_l2_a_refusal_is_read_with_a_bound`,
`test_l2_a_long_refusal_text_is_cut`, `test_l2_a_refused_session_text_is_cut`,
`test_l2_a_small_deeply_nested_answer_cannot_become_a_huge_saved_file`, `test_l2_tgos_status_reads_latest_json_with_a_bound`.
Controls: `test_l2_control_a_short_refusal_text_is_kept_whole`, `test_l2_control_a_genuine_size_answer_is_saved_and_read_back`.

**What is not shown.** The dashboard helper's run record (`src/tgos/dashboard/helper.py` was not changed; the text it
writes comes from the agent's error, which is cut now). A `latest.json` that someone other than the agent wrote compact
and deeply nested still grows when `tgos status` writes it with indent 2; only root can write that file. A verifier that
sends its answer slowly still holds the agent for up to 60 s per read (unchanged).

## L-3: a task that ended during the scan counted as a CAP_SYS_RAWIO holder

**Problem.** If a task in its own user namespace (all capabilities there, bit 17 too) ended between the read of its
status and `readlink(ns/user)`, the ENOENT became "unreadable" and the task counted as a holder in the initial
namespace: PM-2 failed (`not_met`, never a false pass).

**Change.** `src/tgos/status/collectors.py:285-290` (`rawio_holders`): on ENOENT or ESRCH the task is left out if its
`/proc` entry is gone (`os.path.lexists(task)` is false). On any other error (EACCES), or if the entry is still there, it
counts as before (fail closed).

**Tests.** `test_l3_a_user_namespace_task_that_exits_during_the_scan_is_counted_as_a_holder` (the auditor's),
`test_l3_a_task_that_is_gone_with_esrch_is_left_out`. Controls: `test_l3_control_enoent_for_a_task_that_is_still_listed_counts`,
`test_l3_control_a_live_task_whose_namespace_cannot_be_read_still_counts`, `test_l3_control_a_live_task_in_its_own_namespace_is_left_out`.

**What is not shown.** The race against a real kernel: the tests use a written `/proc`, and the auditor's
`scratch/racer.py` was not run here. If the PID is reused between the failed `readlink` and the check, the task counts
(fail closed). A thread whose entry is gone is left out while its process lives on; the process's other threads are
checked on their own.

## L-4: a failing systemd-detect-virt was read as bare metal

**Problem.** `detect_virtualization` returned `out.stdout.strip() or "none"`. A failing `systemd-detect-virt` prints
nothing and exits 1, so TGOS reported `none` and skipped the CPU hypervisor flag; in a VM that gives TPM-1 PASS and
`met` instead of `met_on_virtual_tpm`.

**Change.** `src/tgos/status/collectors.py:69-82`: the program's answer is taken only if it is `none` (bare metal: it
prints `none` and exits 1) or if it exits 0 with output (a VM or container it found). Anything else (no output, other
output with a failure code, a program that cannot run) means "cannot tell": the CPU's hypervisor flag decides,
`unknown-hypervisor` (counts as virtual) or `unknown` (counts as not virtual, as INV-03 documents).

**Tests.** `test_l4_a_failing_systemd_detect_virt_in_a_vm_is_read_as_bare_metal` (the auditor's; now
`unknown-hypervisor`, TPM-1 WARN), `test_l4_an_answer_that_is_not_one_of_its_own_falls_back_to_the_cpu_flag`,
`test_l4_a_failing_tool_on_a_cpu_without_the_flag_cannot_tell`. Controls: `test_l4_control_a_detected_vm_warns`,
`test_l4_control_bare_metal_stays_none`.

**What is not shown.** A real failing `systemd-detect-virt` (the tests use a stand-in script; how the real program fails
is the auditor's reading of systemd's `run()`, THEORETICAL). Unchanged, as INV-03 states: when the program cannot tell
and the CPU shows no hypervisor flag, `unknown` counts as not virtual, so a VM that hides the flag and makes the program
fail reads as bare metal locally. Counting `unknown` as virtual would turn a bare-metal PC whose detection fails into
`met_on_virtual_tpm`; that is a policy choice for the owner, not made here. Remote attestation decides by the EK
certificate (INV-03).

## L-5: two parsers read /etc/tgos/attestation.conf differently

**How the file is read.** No unit loads it with systemd's `EnvironmentFile=`. `tgos-attest.service` runs
`tgos-dashboard-helper attest --config /etc/tgos/attestation.conf`; the helper reads `VERIFIER_URL`,
`VERIFIER_PUBLIC_KEY` and `ALLOW_INSECURE_HTTP` with `dashboard.sources.parse_attestation_conf` and calls
`agent.attest`, which read `ONLINE_EK_CERT` (and, for `tgos attest`, the key and `ALLOW_INSECURE_HTTP`) with
`agent._config`. `tgos status` and `tgos verify-result` read `VERIFIER_PUBLIC_KEY` with `agent._config`. So the rules to
agree on are the dashboard parser's documented ones (keys in any case, `export`, quotes), not systemd's (which would take
keys case-sensitively).

**Change.**

- New `src/tgos/attestconf.py`: `parse` and `load`, the dashboard parser's rules for every key, and safe switches:
  `ALLOW_INSECURE_HTTP` is on only for `1`, `yes`, `true` or `on`; `ONLINE_EK_CERT` keeps its documented default (yes)
  while it is unset, is on for those four words, and is off for anything else, an empty value included. A file that is
  there but cannot be read (not UTF-8, unreadable) gives no key, no allowance and no lookup. Unknown keys and unclear
  switch values are listed in `problems` (for the dashboard; the agent prints none).
- `src/tgos/agent/agent.py:237-240`: `_config()` returns `attestconf.load(CONFIG)`; `agent.py:113`
  (`_online_ek_certificate`), `agent.py:466-471` (`attest`) use its fields.
- `src/tgos/cli.py:43-46`: `_pinned_verifier_key()`, used by `tgos status` (116) and `tgos verify-result` (240).

**Tests.** `test_l5_the_online_ek_certificate_opt_out_is_ignored` (the auditor's 3 spellings and `"off"`, `nope`, an empty
value, a value with a trailing comment), `test_l5_a_config_that_cannot_be_read_does_not_enable_the_lookup`,
`test_l5_the_attestation_run_and_tgos_status_pin_different_keys` (4 lines),
`test_l5_tgos_status_pins_the_key_the_service_pins`, `test_l5_allow_insecure_http_is_read_as_the_service_reads_it` (3
lines), `test_l5_the_agent_reads_what_the_dashboard_reads` (15 lines: URL, key and allowance equal to the dashboard
parser's, and every problem it reports reported too), `test_l5_unknown_keys_and_unclear_values_are_reported`. Control:
`test_l5_control_the_documented_default_and_a_clear_yes_ask_the_service` (5 cases).

**What is not shown.** The dashboard still uses its own parser until it switches (below). No real `/etc/tgos` file, no
real service run.

## Other changes in behaviour

- `http://localhost...` without the allowance is refused (write `127.0.0.1` or `[::1]`).
  `tests/test_protocol_hardening.py::test_plain_http_to_a_non_loopback_verifier_is_refused_unless_allowed` expected it to
  pass the transport rule; it now expects the refusal, and acceptance with `allow_insecure_http=True`.
- A plain-http verifier on the same PC that does not run as root needs `--allow-insecure-http`.
- `agent._post` has a keyword `check_listener`. Three older tests replace `agent._post` with a stand-in; their stand-ins
  take the keyword now (`tests/test_protocol_hardening.py`, `tests/test_review_regressions.py`,
  `tests/test_round4_protocol.py`). No assertion of theirs changed.
- `agent._config()` returns `attestconf.AttestationConf` instead of a dictionary; `agent.TRUE_WORDS` is gone (no other
  user in the repository).
- `ONLINE_EK_CERT` with a value that is not a clear yes or no, or empty, now means no (before: yes).

## Documents changed

`docs/attestation-protocol.md` (§2, §7b, §12), `docs/security-invariants.md` (INV-03, INV-10, INV-13, INV-19),
`docs/threat-model.md` (§4.5, a row for L-1), `docs/install-and-recovery.md` (remote attestation note),
`packaging/dashboard/attestation.conf.example` (syntax, loopback rule, switch values), `packaging/dashboard/README.md`
(attestation configuration), `src/tgos/cli.py` (help of `--allow-insecure-http`).

## Changes needed outside this file's scope

- **`src/tgos/dashboard/sources.py` must use `tgos.attestconf`** (not changed here: an open pull request changes that
  file). `parse_attestation_conf(text, path)` becomes `c = attestconf.parse(text, path)` and returns
  `AttestationConfig(path=c.path, present=c.present, verifier_url=c.verifier_url,
  verifier_public_key=c.verifier_public_key, allow_insecure_http=c.allow_insecure_http, problems=c.problems)`;
  `load_attestation_conf(path)` the same with `attestconf.load(path)`. The dashboard then also shows unknown keys and
  unclear switch values as problems. `test_l5_the_agent_reads_what_the_dashboard_reads` then compares the module with
  itself and can go.
- **`src/tgos/dashboard/helper.py`** `_http_error_text` reads `exc.read()` without a bound. It is not reached for
  attestation (`agent._post` turns every HTTP error into `AgentError`), but should read `exc.read(64 * 1024)` if it stays.
- `docs/known-issues.md` KI-67 says "Not changed: the agent reads a verifier's answer without a size limit" (the
  sentence is there twice); that is now fixed (KI-102).

## Checks

- `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/ bench/tests/`: **3396 passed, 61 skipped** on the fixed
  code; 3323 passed, 61 skipped on `cf58885` (a `git archive` copy).
- `python3 -I tools/linkcheck.py . <changed .md files>`: 0 broken links.
- The privacy scan of the diff (CLAUDE.md rule 4) finds nothing.

## Record rows

These rows are for the coordinator to add. The links are written for the file each row goes into, so they are kept in
code blocks here. The documents changed here name D-070 without a link; once the record is in `docs/decisions.md`,
`D-070` in `docs/attestation-protocol.md` (3 times), `docs/security-invariants.md` (2) and `docs/threat-model.md` (1)
can link to `decisions.md#d-070`.

### docs/known-issues.md

```markdown
| ID | Problem | Affects | Effect, and what to do | State |
|---|---|---|---|---|
| KI-97 | **Medium.** A plain-http loopback verifier could be answered by any local user. Any account can listen on a loopback port from 1024 up (the development verifier's 8080 too), and the user of the active session may start `tgos-attest.service` without a password. The root agent sent the EK, its certificate, the AK and the firmware event log to that listener before any signature was checked; once it answered with a credential, also the IMA list, the MOK variables and the runtime report, and the TPM quoted a session the listener chose. A pinned key does not help. With `http://localhost:8080`, `::1` was tried first, so a listener on `[::1]:8080` won while the verifier ran on `127.0.0.1` (THEORETICAL). (L-1) | 0.1.7 and `dev` before E-151: `is_loopback_host`, `verifier_url_problem` and `attest` at the tag (read, not run) | The TPM's identity and the boot log reached another user; that user chose the session the TPM quoted (UNIT, [audit](../evidence/audit-2026-12-15/second-audit/local-audit.md)). The real PC was attested to `http://127.0.0.1:8080` (E-064). | Fixed on `dev` (0.1.8), unreleased (UNIT, tests, E-151, [record](../evidence/audit-2026-12-15/second-audit/fixes/local.md)): over plain `http://` the agent sends nothing until `/proc/net/tcp` or `tcp6` shows that root or its own user owns the socket that took this very connection; `localhost` is refused for plain `http://` ([D-070](decisions.md#d-070)). A verifier run as an ordinary user on the same PC needs `--allow-insecure-http`, and then the exposure returns for that run. A root-owned socket handed to another process is trusted |
| KI-102 | **Low.** Verifier answers had no size limit. The agent (root) read an answer and a refusal whole (80 MiB in a test); a refusal text of any size became the error message and the dashboard helper's run record; without a pinned key an answer of any size was saved to `latest.json`, and every `tgos status` read it back whole and embedded it, so a 20 MiB answer made the dashboard refuse the status snapshot. Found while fixing: `latest.json` is written with indent 2, so a 90 KB answer nested 100 deep became a 6.3 MB file. (L-2) | 0.1.7 and `dev` before E-151: `_post`, `attest` and `_load_last_attestation` at the tag (read, not run) | Memory of the root agent; a dashboard without local status until the next attestation (UNIT, [audit](../evidence/audit-2026-12-15/second-audit/local-audit.md)). Whoever can answer for the verifier can do it: a local listener (KI-97), anyone on the path of an allowed `http://` URL, or the verifier. | Fixed on `dev` (0.1.8), unreleased (UNIT, tests, E-151, [record](../evidence/audit-2026-12-15/second-audit/fixes/local.md)): an answer is read up to 4 MiB (a genuine result has 17 to 31 KB), a refusal up to 64 KiB with its text cut to 300 characters, a result that would make `latest.json` larger than 4 MiB is refused and not saved, and `tgos status` reads at most 4 MiB. An unauthenticated result is still saved, as documented |
| KI-103 | **Low.** A task that ended during the PM-2 scan counted as a `CAP_SYS_RAWIO` holder. A task in its own user namespace (`unshare -U`, bwrap, browser and Steam sandboxes) has bit 17 there; if it ended between the read of its status and the read of its namespace, the ENOENT became "unreadable" and it counted as a holder in the initial namespace. (L-3) | 0.1.7 and `dev` before E-151: `rawio_holders` at the tag (read, not run) | PM-2 FAIL and `not_met`, locally and in the agent's report; never a false pass. An ordinary program that keeps starting such tasks makes it likely (UNIT, [audit](../evidence/audit-2026-12-15/second-audit/local-audit.md)). | Fixed on `dev` (0.1.8), unreleased (UNIT, tests, E-151, [record](../evidence/audit-2026-12-15/second-audit/fixes/local.md)): on ENOENT or ESRCH a task whose `/proc` entry is gone is left out; one still listed, or unreadable for another reason, counts (fail closed). Not run against a real kernel race |
| KI-104 | **Low.** A failing `systemd-detect-virt` was read as bare metal. It prints nothing and exits 1 when its detection fails; `detect_virtualization` returned `stdout or "none"` and skipped the CPU hypervisor flag. (L-4) | 0.1.7 and `dev` before E-151: `detect_virtualization` at the tag (read, not run) | In a VM: TPM-1 PASS and `met` locally instead of `met_on_virtual_tpm` (UNIT, [audit](../evidence/audit-2026-12-15/second-audit/local-audit.md)). No unprivileged trigger is known (THEORETICAL). Remote attestation was not affected (the EK certificate decides). | Fixed on `dev` (0.1.8), unreleased (UNIT, tests, E-151, [record](../evidence/audit-2026-12-15/second-audit/fixes/local.md)): only `none`, or output with exit code 0, is taken as the answer; anything else lets the CPU's hypervisor flag decide. Unchanged (INV-03): without the flag the value is `unknown`, which counts as not virtual |
| KI-105 | **Low.** Two parsers read `/etc/tgos/attestation.conf` differently: `agent._config` (keys exact, only `"` removed, no `export`) and the dashboard's `parse_attestation_conf` (keys in any case, `export`, `'` and `"` quotes), which `tgos-attest.service` uses for the URL, the key and `ALLOW_INSECURE_HTTP`. With `ONLINE_EK_CERT='no'`, `online_ek_cert=no` or `export ONLINE_EK_CERT=no` the agent still asked the TPM maker's service; a quoted, lower-case or `export` `VERIFIER_PUBLIC_KEY` was pinned by the service but not by `tgos status`, which then called the genuine result's signature invalid. (L-5) | 0.1.7 and `dev` before E-151: both parsers at the tag (read, not run) | A privacy opt-out ignored (INV-19), and a false "signature does not verify" in `tgos status` (UNIT, [audit](../evidence/audit-2026-12-15/second-audit/local-audit.md)). Not an attack: the file is root's. | Fixed on `dev` (0.1.8), unreleased (UNIT, tests, E-151, [record](../evidence/audit-2026-12-15/second-audit/fixes/local.md)) for the agent, `tgos status` and `tgos verify-result`: one parser, `src/tgos/attestconf.py`, with the dashboard's rules; `ONLINE_EK_CERT` is on only while unset or a clear yes, and off for an unreadable file. **Open:** `src/tgos/dashboard/sources.py` must call it too (how: the record, "Changes needed outside this file's scope") |
```

### DEVELOPMENT.md section 4

```markdown
| ID | Date | Experiment | Result | Root cause / resolution |
|---|---|---|---|---|
| E-151 | 2026-12-15 | **second audit, local part: fixes for L-1 to L-5 (UNIT).** An auditor read `dev` at `eb8bf1e` read-only and found five faults in the agent and the local status ([report](evidence/audit-2026-12-15/second-audit/local-audit.md), [tests](evidence/audit-2026-12-15/second-audit/proof-tests/local/)). Fixed on `dev` at `cf58885`, in a cloud container as root (Python 3.13.18, Linux 6.18, IPv6 off, no TPM): the listener check of plain-http connections, `localhost` refused for plain http, size bounds on answers, refusal texts and `latest.json`, an ended task left out of PM-2's scan, a failing `systemd-detect-virt` read as "cannot tell", and one parser for `attestation.conf`, `src/tgos/attestconf.py` ([record](evidence/audit-2026-12-15/second-audit/fixes/local.md), `tests/test_audit2_local.py`, [D-070](docs/decisions.md#d-070)) | **KI-97 and KI-102 to KI-105 fixed on `dev`.** 73 new tests: 56 fail on the old code, 17 pass (controls) ([old](evidence/audit-2026-12-15/second-audit/fixes/local-tests-on-old.txt)); 73 pass on the new ([output](evidence/audit-2026-12-15/second-audit/fixes/local-tests-on-new.txt)). A real listener of uid 65534 on a loopback port received the EK certificate, the event log and five other fields before; after, it receives nothing. 24 of 24 planted faults caught ([output](evidence/audit-2026-12-15/second-audit/fixes/local-mutants.txt)). The auditor's tests: 13 of 16 pass; the other 3 call `.get` on `agent._config()`, which now returns the parsed settings, and their adapted copies pass ([output](evidence/audit-2026-12-15/second-audit/fixes/local-proof-tests-on-new.txt)). Whole suite 3396 passed, 61 skipped (3323 on `cf58885`) | A verifier run as an ordinary user on the same PC (as on 2026-12-10, E-064) now needs `--allow-insecure-http`; `lab/suite/physical.py` passes it. Not shown: IPv6 (off in the container), `tgos-attest.service` in its sandbox, a real failing `systemd-detect-virt`, a real kernel race for L-3, any run on the real PC or in the lab. Open: the dashboard's own parser (`sources.py`, another thread's file) must switch to `attestconf`; a root-owned socket handed to another process is trusted |
```

### docs/decisions.md

Index row:

```markdown
| ID | Decision | Status | Date |
|---|---|---|---|
| [D-070](#d-070) | Plain `http://` to a loopback verifier only when root or the agent's own user owns the answering socket | accepted | 2026-12-15 |
```

Record:

```markdown
### D-070

**Plain `http://` to a loopback verifier only when root or the agent's own user owns the answering socket**

- **Status:** accepted. UNIT.
- **Decided:** 2026-12-15 (E-151, audit finding L-1).
- **Context:** the agent took plain `http://` to a loopback address as safe. Any process of any user can listen on a
  loopback port from `net.ipv4.ip_unprivileged_port_start` (1024) up, the development verifier's 8080 included, and the
  user of the active session may start `tgos-attest.service` without a password. The root agent sent the EK, its
  certificate, the AK and the event log to that listener before any signature was checked, and the TPM quoted a session
  the listener chose ([KI-97](known-issues.md)). The flows that must keep working: the lab's verifier
  (`lab/verifier-start.sh`, a root unit on `127.0.0.1:8080`, reached by guests at `http://10.0.2.2:8080` with
  `ALLOW_INSECURE_HTTP=yes`), the unit tests' in-process verifiers, and `lab/suite/physical.py`, whose verifier runs as
  the user who called sudo on a random port.
- **Decision:** over plain `http://` the agent sends nothing until it knows who owns the other end of the connection.
  After the TCP handshake and before the first byte, it reads `/proc/net/tcp` and `tcp6` and finds the one live entry
  (`ESTABLISHED` or `SYN_RECV`) whose local address is its peer and whose remote address is its own. The connection is
  used only if that socket belongs to root or to the agent's own user. Every request is a new connection and is checked
  again. `--allow-insecure-http` and `ALLOW_INSECURE_HTTP=yes` turn the check off, as they already allowed plain `http://`
  where anyone could answer. Plain `http://localhost` is refused: the address must be written out (`127.0.0.1`,
  `[::1]`).
- **Rejected alternatives and why:** (1) plain-http loopback only below `ip_unprivileged_port_start`: the development
  verifier's default 8080 and the random port of `lab/suite/physical.py` are above it, and root can lower the value
  (to 0, as some container runtimes do inside their containers), so the rule would both break the documented flow and
  depend on a setting. (2) The verifier proves its pinned key before anything is sent: it needs a key pinned (the
  service runs without one), a new step in the protocol, and a listener that relays to the real verifier passes the
  proof and still reads the plain-text evidence; only encryption to the verifier would stop that, which is `https://`. (3) Checking who owns the listening
  port, by port: raced by a listener that binds between the check and the connection, and blind to `SO_REUSEPORT` groups
  and to `[::1]` against `127.0.0.1`. The chosen check reads the socket of this very connection. (4) Plain http only
  with the allowance, also to loopback: breaks the lab's and the tests' root-run verifiers for no gain. (5) `SO_PEERCRED`:
  only for Unix sockets.
- **Consequences:** a verifier started as an ordinary user on the same PC, as on the real PC on 2026-12-10 (E-064), needs
  `--allow-insecure-http`, and then any local user who takes the port first gets the data for that run;
  `lab/suite/physical.py` passes the flag. A socket that root created and handed to another process (socket activation
  with `User=`, a root proxy in front of a user's service) is trusted. A verifier in another network namespace is not
  listed and is refused. An `http_proxy` in the agent's environment is judged instead of the verifier.
- **Evidence:** E-151; [record](../evidence/audit-2026-12-15/second-audit/fixes/local.md);
  `tests/test_audit2_local.py` (`test_l1_*`); [INV-10](security-invariants.md#inv-10), [INV-19](security-invariants.md#inv-19).
```
