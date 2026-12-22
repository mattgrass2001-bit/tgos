# E-240: K-11, the deployment the initrd reported in PCR 11 (shown, not counted)

Level: UNIT, in a cloud container, 2026-12-16. Decision: [D-121](../../../docs/decisions.md#d-121). Design:
[D-115](../../../docs/decisions.md#d-115) (proposed) and [the note](../../../research/deployment-pinning.md), item 6.

## The gap

D-115's prototype initrd module (lab case E-231, not shipped) measures one word into PCR 11 between systemd's
`enter-initrd` and `leave-initrd`: `tgos-deployment:composefs-verity:cfs-sha256:<hex>`, the SHA-256 of the deployment's
`.ostree.cfs`. Nothing read it: neither the agent nor the verifier looked at PCR 11, and no list named a deployment.

## The change

- `src/tgos/eventlog/systemd_log.py`: reads systemd's `/run/log/systemd/tpm2-measure.log` (RFC 7464 JSON text sequences,
  as systemd's `tpm2_userspace_log()` writes them) and keeps PCR 11's records only, each as its SHA-256 digest and its
  word. Boot ID, time stamp, event type and every other PCR's records (PCR 15 names the machine ID and the file systems)
  are dropped. It never follows a symbolic link, never blocks on a FIFO, reads at most 1 MiB, keeps at most 64 records,
  and reports systemd's sticky bit (a writer died before it logged).
- `src/tgos/evidence.py`: the optional field `pcr11_log`; a malformed one refuses the evidence with the session left open.
- `src/tgos/agent/agent.py` reads the log after the quote; `src/tgos/status/collectors.py` after reading the PCRs. The log
  only grows, so the shortest prefix that reproduces PCR 11 counts.
- `src/tgos/verifier/service.py` `quoted_pcr11()`: PCR 11 counts only from a verified quote whose selection covers it.
- `src/tgos/policy/deployment.py` `judge()`: the replay, every counted record the SHA-256 of its word, the words exactly
  `enter-initrd`, one TGOS word, `leave-initrd`, then `sysinit`, `ready` or a prefix; `composefs-verity` only; the digest
  in `data/reference/deployments.json` (new, empty) and not withdrawn in any list.
- `src/tgos/policy/checks.py` `deployment_check()` (K-11): n/a off TGOS protected boots; needs K-10 to match an initrd
  whose `boot-files.json` entry says `pins_deployment: true` (new field in `src/tgos/policy/bootfiles.py`, false
  everywhere), K-6 to pass, and `systemd.tpm2_measured_os` on in every reading of the measured line. Not in
  `VERDICT_CHECKS`. Locally, a digest that no list names is `unknown` (a release cannot list its own deployment).
- `src/tgos/dashboard/model.py`: K-11 among the informational checks ("System hardening"), so that its failure does not
  colour the counted kernel checks.

## Checks

- `tests/test_deployment_pin.py`: 122 tests. Log records built as systemd 262 writes them (with PCR 15 and NvPCR records
  between them); the rule; the lists; K-11 in `evaluate()` on the genuine Fedora 45 GRUB boot with TGOS's protected
  parameters; a simulated TPM through the real `Verifier`; the agent and `tgos status` reading order.
- On the code before (`f53acfc`) the file cannot be imported. With only the two new modules added, 64 of the 122 tests
  fail or cannot start, every test of the wiring; the 58 that pass test those two modules themselves
  ([output](tests-on-old-code.txt)).
- Planted faults: 42 of 42 caught ([output](planted-faults.txt), [runner](tools/planted_faults.py)).
- Whole suite, link check and privacy scan: see the pull request.

## Independent review (Sonnet)

The full report is [review/REPORT.md](review/REPORT.md). No way was found to make K-11 pass without a quote that binds
PCR 11 and a log that replays to it. Findings and what was done:

- **RV40-1 (high, conditional):** K-11 took a K-10 pass as proof that the initrd measures. K-10 checks digests only: an
  older published initrd that measures nothing, booted with `systemd.tpm2_measured_os=1` added, leaves PCR 11 at zero,
  and root can extend the whole sequence after the boot. Fixed: `pins_deployment` in `boot-files.json`, set by hand only
  after a lab run showed that the initrd measures the deployment and stops a protected boot when it cannot. The D-115
  module must therefore not measure with `--graceful` on protected boots (written into the note and D-121).
- **RV40-2 (medium):** K-11 did not need K-6: `SYSTEMD_FORCE_MEASURE=0`, `systemd.mask=` of the pcrphase unit and others
  switch measuring off while `systemd.tpm2_measured_os=1` stays on the line. Fixed: K-6 must pass.
- **RV40-3 (low):** K-10 was taken as the check made last. Fixed: K-6 and K-10 are found by id.
- **RV40-4 (low):** a local pass reads this PC's own lists, which root can change. The local pass now says so; this is the
  same trust as K-10's local lists (threat model, the new row next to K-10's).
- **RV40-5 (low):** a lone surrogate would raise in `judge()`. Unreachable through the strict JSON readers; now treated as
  "not a plain word".
- **RV40-6 (wording):** the pass now says the initrd *reported* the deployment, and that nothing after the boot checks
  that the running root is still that deployment.
- **RV40-7 (note):** systemd imports credentials from SMBIOS type 11 OEM strings on every PC; `systemd.extra-unit.*` and
  `systemd.unit-dropin.*` change units without a command-line word. Recorded as [KI-146](../../../docs/known-issues.md).
  The emergency cap (`tgos-emergency`) comes from the prototype and is [UNTESTED].
- **RV40-8 (note):** a K-11 pass becomes `unknown` when the firmware log is not bound; a failure stays a failure.

## Not shown

- No initrd measures a deployment in any release, so K-11 has never passed on a boot, VIRTUAL or PHYSICAL. It fails on
  every protected boot today and changes no verdict.
- The record format was read from systemd's source (main branch, 2026-12-16), not from a log of a real TGOS boot.
- Whether `.ostree.cfs` digests are the same on two PCs that deploy one image is the lab's question 2 (E-231). Later note: step 6 (VIRTUAL) found them byte-identical for a fresh `bootc install-to-filesystem` (never started) and an updated VM of one image ([records](../../pinning/E-231/README.md), [D-115](../../../docs/decisions.md#d-115)); for the built change, an ISO install (Anaconda) and an update gave the same file, the ISO install without fs-verity until `tgos-verity-migrate` ran on its first start (E-231 steps 8b and 9, VIRTUAL, one run each).
