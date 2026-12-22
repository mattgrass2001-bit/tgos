# E-379: `tgos attest` sends no firmware data that names the PC (D-181, TGOS-PRIV-1)

UNIT, in a cloud container on `dev` after E-377, 2026-12-22. The logs are the eight test vectors of `tests/vectors/`,
taken in lab VMs with a virtual TPM. Nothing here ran on a PC or in a VM.

## Question

Up to now `tgos attest` sent the whole firmware log, and the development verifier stores every evidence body. Which data
in it names the PC, does any check need that data, and can the agent and the verifier stop handing it on without
changing a result?

## What the old code gave away

- PCR 5's `EV_EFI_GPT_EVENT` holds the disk's GUID and each partition's GUID, type and name. PCR 1's boot variables hold
  the firmware's boot entries with their device paths. Real firmware also puts SMBIOS-style tables and handoff tables
  there.
- PCR 4's image load events (shim, GRUB) carry the device path of the file they loaded, with the ESP's partition GUID.
  `tcg.without_private_data()` alone would not take that out; the 0.1.8 vectors still had it.
- A signed result showed `boot.measured_kernel_cmdline` with `root=UUID=...` and `boot=UUID=...` of the PC's file
  systems (the 0.1.8 protected vector).
- `uefi.describe_device_path` read a hard drive node's GUID 4 bytes too late and printed `?`, so no text named it; the
  new code prints `HD(n,GPT)` without a GUID.

## What was built

- `src/tgos/eventlog/tcg.py` `without_private_data()`: the log rebuilt from its parsed events, every PCR, type and
  digest in order. `withheld(ev)`: a type of `PRIVATE_TYPES` (GPT, boot variables, handoff tables, platform
  configuration flags, table of devices, non-host records) in any PCR, or any type in `PRIVATE_PCRS` (1, 3, 5, 6) that
  is not in `DATA_KEPT` (separators, action strings, configuration variables and authorities, SPDM records: the parser
  binds their data to the digest, and MB-2 fails a mismatch). `_without_device_ids()` keeps an image load event's header
  and, of its device path, only PCI, ACPI, file path and firmware-volume nodes, and of a hard drive node only the
  partition number and the partition table type. Everything else, and anything after a broken node or the end node,
  is zeros. The firmware's padding is not sent.
- `src/tgos/agent/agent.py` `firmware_log_to_send()`: called after the TPM key step and before the first request. A log
  that the parser refuses ends `tgos attest` with "cannot be read (...); nothing was sent".
- `src/tgos/verifier/service.py` `without_file_system_ids(result, grub_text(log, mb))`: before signing, every UUID,
  every value of `UUID=`, `PARTUUID=` and `machine_id=`, and the volume of a GRUB `search --fs-uuid` line, found in
  any of PCR 8's texts or the measured kernel line, is written `<uuid>` wherever it stands in the result, also where a
  check cut it short (its first 8 characters and what follows).

## Results

- `tests/test_firmware_log_privacy.py`: 120 tests pass. On the old code (dev `aea7f0f`) all 120 fail; with only the new
  `tcg.py` copied in, 14 still fail, those of the agent, the result and the device path text
  ([old-code.txt](old-code.txt)).
- No check reads the withheld data: `test_no_check_reads_the_data_of_those_events` evaluates every check of the eight
  vectors, locally and remotely, with that data gone, random, reversed or taken from another event, and every check
  gives the same result. The real verifier gives the same signed result on the sent log (`met_on_virtual_tpm` for the
  protected vectors, as before).
- The sent log replays to the same PCRs. No GPT GUID, partition name or boot entry is left in it, in any vector.
- In the eight vectors the only data still sent in PCR 1, 3, 5 and 6 is separators and PCR 5's action strings. A
  configuration variable in PCR 1 is sent whole (a written test event shows it).
- [planted-faults.txt](planted-faults.txt): 27 of 27 planted faults caught ([tools/planted_faults.py](tools/planted_faults.py);
  some faults make several edits, for example reading the log after the session started).
- `tests/test_audit2_local.py` and `tests/test_deployment_pin.py::test_the_agent_sends_the_log_read_after_the_quote` gave
  the agent bytes that were no event log; they now give it the `fc45-generic` vector's log, because the agent parses the
  log before it sends anything.
- The whole unit suite: 8496 passed, 112 skipped ([suite.txt](suite.txt)).

## Review

An independent reviewer (Sonnet, "review this change") read the first version. Six points, all taken:

- **RE79-1:** `EV_NO_ACTION` was kept in the private PCRs. Only the types whose data the parser binds stay now. A
  configuration variable must stay for MB-2; that is written down in D-181 as a limit.
- **RE79-2:** the naming types were withheld only in PCR 1 and 5. They are now withheld in every PCR, and PCR 3 and 6
  joined the private PCRs.
- **RE79-3:** the device path was cleaned by removing known identifiers. It is now an allowlist of the parts the checks
  show.
- **RE79-4:** only the kernel line's `UUID=` values were hidden. Now every PCR 8 text, GRUB's volume ids, the machine id
  and cut values are covered. `LABEL=`, `/dev/disk/by-id/...` and `ifname=` are a recorded limit.
- **RE79-5:** a test allowed a partial request when the log could not be read (now `posted == []`), the fault tool could
  not plant an ordering fault (now several edits per fault), some cases were skipped (now none), and no test had a bound
  configuration variable (now one has).
- **RE79-6:** the records: INV-19, protocol §12, threat model §4.7, the requirement's status. `TGOS-PRIV-1` stays
  "partly"; it must not be recorded as met.

## Not shown

- No real firmware's log: real PCs put more types into PCR 1 (SMBIOS tables, configuration variables) than OVMF does.
  The withheld types are named from the TCG PC Client specification, not from a real PC's log. **[UNTESTED]**
- No `tgos attest` run against a verifier from a lab VM or a PC with this code.
- The stored evidence still holds GRUB's text and the kernel's line with their UUIDs (PCR 8's digest is the text's
  digest, and K-6 and K-10 read it), IMA's critical data with device-mapper names and UUIDs, the MOK lists and PCR 7's
  certificates, and the EK certificate. One AK serves every verifier.
