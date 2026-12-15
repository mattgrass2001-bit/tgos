# Second audit, local part: findings L-1 to L-5 (the auditor's report)

This is the auditor's report, as the auditor gave it. The fixes are in a separate record: [fixes/local.md](fixes/local.md).

- **What was read:** `dev` at `eb8bf1e` (0.1.8, unreleased). The audit was read-only: nothing in the repository was
  changed.
- **Level: UNIT.** A cloud container without a TPM, a VM or the lab. The proof tests replace every TPM step below the
  agent's network exchange; the sockets, the HTTP exchange and the processes are real.
- **Proof tests:** [proof-tests/local/](proof-tests/local/) (`test_l1_loopback_squatter.py`,
  `test_l2_unbounded_answer.py`, `test_l3_rawio_race.py`, `test_l4_detect_virt_error.py`, `test_l5_config_parsers.py`,
  and `scratch/racer.py`). Their run on `eb8bf1e`: [run-on-dev.txt](proof-tests/local/run-on-dev.txt), 12 failed and 4
  passed (the 4 are controls).

| ID | Severity | Where (at `eb8bf1e`) | Known issue (number given by the coordinator) |
|---|---|---|---|
| L-1 | medium | `src/tgos/evidence.py:41-72`, `src/tgos/agent/agent.py:352-383` | KI-97 |
| L-2 | low | `src/tgos/agent/agent.py:276-291`, `agent.py:391-394`, `src/tgos/cli.py:43-54` | KI-102 |
| L-3 | low | `src/tgos/status/collectors.py:271-283` | KI-103 |
| L-4 | low | `src/tgos/status/collectors.py:68-74` | KI-104 |
| L-5 | low | `src/tgos/agent/agent.py:228-239`, `src/tgos/dashboard/sources.py:99-129` | KI-105 |

## L-1 (medium): a plain-http loopback verifier can be answered by any local user

`is_loopback_host` and `verifier_url_problem` (`src/tgos/evidence.py:41-72`) accept plain `http://` to 127.0.0.0/8, `::1`
and the name `localhost` as safe, and `attest` (`src/tgos/agent/agent.py:352-383`) uses such a URL without more checks.
Any process of any user can bind a loopback port at or above `net.ipv4.ip_unprivileged_port_start` (1024 by default).
The real PC was attested to `http://127.0.0.1:8080`
([verify-result.txt](../../physical/first-start-2026-12-10/verify-result.txt)). The user of the active local session can
start `tgos-attest.service` without a password (`packaging/dashboard/50-tgos-dashboard.rules`).

The root agent then sends the EK public key, the EK certificate, the AK and the firmware event log to that listener
before any signature is checked. Once the listener answers with a credential for that EK and AK (MakeCredential needs only
the public parts), the agent also sends the IMA list, the MOK variables and the runtime report, and the TPM signs a quote
over a session that the listener chose. A pinned verifier key does not help: nothing is signed yet. This breaks INV-19
and threat model §4.5, which treat loopback as safe.

THEORETICAL: with `http://localhost:8080`, `::1` is tried first, so a listener on `[::1]:8080` wins even while the real
verifier runs on `127.0.0.1:8080`.

Suggested fixes: accept plain-http loopback only below `ip_unprivileged_port_start` and only literal IP addresses; or check
that the listening socket belongs to root (the uid in `/proc/net/tcp`, `tcp6`); or have the verifier prove its pinned key
before anything is sent.

Proof: `test_l1_the_agent_hands_the_tpm_identity_and_logs_to_any_loopback_listener` (a listener running as uid 65534
received `ek_public`, `ek_certificate`, `ak_public`, `event_log`, `ima_log`, `uefi_variables` and `runtime`).

## L-2 (low): verifier answers have no size limit

`_post` (`src/tgos/agent/agent.py:276-291`) reads an answer with `resp.read()` and a refusal with `exc.read()`, without a
bound. Without a pinned key, `attest` (`agent.py:391-394`) saves an answer of any size to
`/var/lib/tgos/attestation/latest.json`, and `_load_last_attestation` (`src/tgos/cli.py:43-54`) reads it back without a
bound.

Effects: root buffers an answer of any size (80 MiB in the test). A refusal text of any size becomes the error message
(the dashboard helper writes it to `/run/tgos/attest-last.json`). Without a pinned key a 20 MiB self-signed answer is
saved and embedded in every later `tgos status`, and the dashboard then refuses the status snapshot as too large (its limit
is 16 MiB). Whoever can answer for the verifier can do this: anyone on a loopback port (L-1), anyone on the path of an
`http://` URL that `ALLOW_INSECURE_HTTP` allows, or the verifier itself.

Proof: `test_l2_the_agent_buffers_an_answer_of_any_size_before_any_check`,
`test_l2_without_a_pinned_key_a_20_mib_self_signed_answer_is_saved_and_read_back_by_tgos_status`,
`test_l2_an_error_answer_of_any_size_becomes_the_error_text_of_the_run_record`.

## L-3 (low): a task that exits during the PM-2 scan counts as a CAP_SYS_RAWIO holder

`rawio_holders` (`src/tgos/status/collectors.py:271-283`) reads a task's status first and its user namespace after. A
short-lived task in its own user namespace (`unshare -U`, bwrap, browser and Steam sandboxes) has every capability, bit 17
included, in that namespace. If it exits between the status read and `readlink(ns/user)`, the ENOENT becomes "unreadable"
and the task is counted as a holder in the initial namespace. PM-2 then fails: `not_met`, never a false pass. An
unprivileged program that keeps starting and ending such tasks (`scratch/racer.py`) makes this likely on every run.

Proof: `test_l3_a_user_namespace_task_that_exits_during_the_scan_is_counted_as_a_holder` (a fake `/proc` in which the
task's directory is gone when `readlink` runs).

## L-4 (low): a failing systemd-detect-virt is read as bare metal

`detect_virtualization` (`src/tgos/status/collectors.py:68-74`) returns `out.stdout.strip() or "none"`. When
`systemd-detect-virt` fails, it exits non-zero with no output; TGOS then reports `none` and skips the CPU hypervisor-flag
fallback that INV-03 describes, which runs only when the program cannot be started. In a VM that would give `met` instead
of `met_on_virtual_tpm`. No unprivileged trigger is known (THEORETICAL trigger). Note: on bare metal
`systemd-detect-virt` prints `none` and exits 1, so a fix must look at empty or unknown output, not at the exit code
alone.

Proof: `test_l4_a_failing_systemd_detect_virt_in_a_vm_is_read_as_bare_metal`.

## L-5 (low): two parsers read /etc/tgos/attestation.conf differently

`agent._config` (`src/tgos/agent/agent.py:228-239`: keys exact, only `"` stripped, no `export`) and
`dashboard.sources.parse_attestation_conf` (`src/tgos/dashboard/sources.py:99-129`: keys in any case, `export`, `'...'`
or `"..."` quotes) disagree. `tgos-attest.service` takes the URL, the pinned key and `ALLOW_INSECURE_HTTP` from the
dashboard's parser; the agent itself reads `ONLINE_EK_CERT`, and `tgos status` and `tgos verify-result` read
`VERIFIER_PUBLIC_KEY`, with `agent._config`.

Effects: with `ONLINE_EK_CERT='no'`, `online_ek_cert=no` or `export ONLINE_EK_CERT=no` the agent still asks the TPM
maker's service (INV-19). A quoted, lower-case or `export`-prefixed `VERIFIER_PUBLIC_KEY` is pinned by the service but not
by `tgos status`, which then calls the genuine, pinned result's signature invalid. Not an attack by another user (the file
is root's); a fault in how a privacy setting is read.

Proof: `test_l5_the_online_ek_certificate_opt_out_is_ignored` (3 cases),
`test_l5_the_attestation_run_and_tgos_status_pin_different_keys` (3 cases).
