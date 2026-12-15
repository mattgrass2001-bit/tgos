# E-205: the first-start report on the development PC before its first start of 0.1.8 (PHYSICAL, a baseline)

The first run of `tools/first-start-report.py` (E-225, [record](../README.md)) on a real PC. The development PC ran TGOS 0.1.7
(`45.20261125-tgos.0.1.7`), with 0.1.8 (`45.20261207-tgos.0.1.8`, `sha256:f02beaea5abb...`) loaded for its next start (E-148). The
PC was not restarted. This is not a first start: it is the state before one, kept to compare with the report after the restart.
Level: **PHYSICAL**, one run.

## How it ran

On 2026-12-15 at 22:46 UTC, about 32 hours after the PC's start, from a checkout of `dev` at 723e853:

```
sudo python3 -I tools/first-start-report.py /tmp/first-start-baseline
```

- It ran to the end without a traceback, in about one second, with a peak of about 250 MB of memory. Exit status 1, which the tool
  gives when a row is FAIL or NOT SEEN.
- **It changed nothing.** Before and after the run, [state-check.sh](state-check.sh) read the TPM's persistent, transient and
  loaded-session handles, its lockout counter and two more of its variable properties (through `/dev/tpmrm0`), the checksums of
  the boot entries, `grubenv` and `grub.cfg`, and `efibootmgr`'s output. The two outputs were the same
  ([state-check.txt](state-check.txt)). The tool did not attest.
- **The EK certificate was not read.** The tool loads TGOS's installed package before the copy next to it, and 0.1.7's
  package has no `ekroca` module (it came with E-103 and is in 0.1.8). The TPM row says `EK certificate not read (ImportError ...)`.
  So the removal of the certificate from the output was not tried on real data.
- The same command ran four minutes earlier into another folder, with the same rows. That folder was deleted.

## The rows

| Row | Result | Why |
|---|---|---|
| A new version started | NOT SEEN | Both boot entries are 0.1.7, and 0.1.8 is loaded for the next start ([versions.txt](raw/versions.txt)). Expected before the restart. |
| First start of this version | NOT SEEN | The same boot files as the previous start. Expected. |
| Status check during the start | FAIL | **KI-01**, as in 0.1.7. The first run, 11.7 s into the start, said `not_met`, because PM-2 failed: `plymouthd` still held CAP_SYS_RAWIO ([status-file.json](raw/status-file.json), [journal](raw/tgos-status-journal.txt)). The fix is in 0.1.8. |
| No CryptographyDeprecationWarning (KI-02) | FAIL | **KI-02**, as in 0.1.7: one line in this start's journal ([journal](raw/tgos-status-journal.txt), line 2). The fix is in 0.1.8. |
| sudo tgos status now | PASS | `met`. |
| Graphics card kept powered | NOT SEEN | **KI-80**: 0.1.7 has no rule, so there is no line of it. The card's `power/control` is `on` from the PC's workaround (KI-80's record), and `amdgpu.runpm=0` is not on the command line ([gpu.txt](raw/gpu.txt)). The rule is in 0.1.8. |
| greenboot's health check | PASS | `boot_success=1` and no count ([greenboot.txt](raw/greenboot.txt)). See the next section for `grub.cfg`. |
| Boot entries and key file | FAIL | **KI-04**: 0.1.7's `tgos bootentries status --json` has no `key_entry` or `key_file` field ([bootentries.json](raw/bootentries.json)). The key entry and the key file come with 0.1.8. The General block is up to date. |
| Event log fits the firmware's log area | PASS | 52,432 bytes against a LAML of 65,536: 13,104 bytes left. The key entry of 0.1.8 adds about 1,422 bytes to every start (E-076), so about 11,700 should be left after the restart. |
| TPM (shown only) | INFO | Manufacturer `INTC`; the EK certificate not read (above). |
| Start of the system | PASS | 0 failed units; the clock chip is set to local time; the daily update's timer is on. |

So the FAIL and NOT SEEN rows are the two rows that need the restart, and four rows that show what 0.1.8 changes: KI-01, KI-02,
KI-80 and KI-04. After the restart into 0.1.8 they should all say PASS. Nothing else looked wrong.

## greenboot's fragment in this PC's `grub.cfg` (PHYSICAL)

The greenboot row names, and [grub-cfg-greenboot-lines.txt](grub-cfg-greenboot-lines.txt) shows, lines 72 to 92 of the PC's
`/boot/grub2/grub.cfg` (read separately, read-only, after the report). This PC has greenboot's counting lines (`insmod increment`, the
`boot_counter` block, `set default=1` at the end of a count). Its last line is glued to the end marker,
`save_env boot_success### END 08_greenboot.cfg ###`: E-177's fact 2 ([record](../../boot-counting/README.md)). The same lines, at the
same line numbers, were in E-204's lab VM ([record](../../count-starts/vm-e204/README.md)). So on this PC GRUB never writes
`boot_success=0` itself. A count works only because greenboot (after a failed check) or TGOS's `arm` (D-112, at the shutdown that
writes an update) writes it. The file was last changed on 2026-12-10, and the PC's greenboot is 0.16.4.

## What is kept, and the check for private data

Kept: [report.md](report.md) as the tool wrote it, and the six files under `raw/` that the rows above cite. Left out: `cmdline.txt`
(the same command line is in report.md), `cryptography-warning.txt` (the same line is in the journal file), `system.txt` and
`tgos-status-now.json` (their rows are in report.md), and `tpm-properties-fixed.txt` (the TPM's fixed properties are not needed).

Before anything was kept, every file of the folder was read, and searched twice:

- **The tool's own search** (CLAUDE.md rule 4's kinds and the PC's names) found nothing: report.md says "Ready to commit? Yes".
- **A second search** ([privacy-search.py](privacy-search.py), run as root, [output](privacy-search.txt)) collected
  this PC's own values of these kinds and looked for each in every file:
  - host names;
  - local account names, their home folders and real-name fields;
  - machine-id and boot id;
  - the firmware's (DMI) serial number, UUID and model names;
  - MAC addresses in three spellings, and IP addresses;
  - disk ids of every `/dev/disk/by-*` kind, and disk serials, WWNs, models, UUIDs, partition UUIDs, partition-table UUIDs, labels
    and partition labels;
  - network connection names (Wi-Fi names);
  - the monitor's serial number and name (no EDID could be read at the time).

  It also looked for rule 4's pattern, UUIDs, IPv4 addresses, MAC addresses with dashes, and base64 blocks of 64 characters or more.
  Four partition labels that are the standard names of Windows' and the EFI partitions were not searched.
- **No value was found.** There were two kinds of false hit:
  - 64-hex checksums: the ostree checksum of the image's kernel and initramfs, and the Authenticode hashes of shim and the
    kernel. They are the same on every PC with this image.
  - In the earlier dry run, a disk's partition label that is a common English word matched a row's title.

Left in because they are not rule 4's kinds, and the same values are in committed evidence of this PC already:
- GRUB's disk and partition of `/boot` in the command line;
- the boot disk's PCI path, with the partition's GUID replaced by `?`;
- the clock chip's local time.

The local rpm-ostree changes are given as counts, not names, as the tool is built to do.

## Not shown

- A first start: that is the run after the restart into 0.1.8 (roadmap task 3).
- The EK certificate's issuer, and its removal from the output (0.1.7 has no `ekroca`).
- The rows' FAIL-to-PASS changes in 0.1.8. They are expected, not seen.
