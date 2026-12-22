# E-375: the protected entry records modules loaded from memory (`ima_policy=critical_data`; UNIT, source read)

In a cloud container on `dev` after `f8f373b` (E-374), 2026-12-22. Decision [D-133](../../../docs/decisions.md#d-133)
part 3. No start with the word has run: **[UNTESTED]** in a lab VM and on a PC.

## The change

- `data/protected-kargs.conf` gains `ima_policy=critical_data`, before `tgos.mode=protected`. The image build writes it
  into bootc's kargs.d, and `tgos-update-kargs` adds it to the protected entry of a PC installed with 0.1.8 at the update.
  The General entry drops it with the other protected words.
- Check K-12 (`src/tgos/policy/checks.py`, `src/tgos/policy/kernelmodules.py`):
  - it judges nothing unless the firmware measured Secure Boot as on, and says `unknown` when IMA recorded no module
    file (review RV75-1);
  - a written IMA policy (`ima_policy_written`) and a kexec record (`kexec_load`, `kexec_execute`) leave its result open;
  - its `pass` text names what it cannot see.

## What was read (Linux v7.3, [sources.txt](sources.txt))

- `ima_policy=critical_data` sets one flag. IMA then adds one rule, `measure func=CRITICAL_DATA`, after the Secure Boot
  architecture rules. It adds no `dont_measure` rules, appraises nothing and refuses nothing.
- `ima_init` writes `boot_aggregate` first, installs the rules, and then records `kernel_version` (the kernel's release
  text): entry 1. The project's earlier parameter sweep saw the list grow from 1 to 2 entries at boot with the word on
  7.3.6 (VIRTUAL, `tests/fixtures/kernel/param-effects-7.3.6-ogc4.1.fc45.x86_64.tsv`).
- `init_module()` records the SHA-256 of the module it was given (`modules`/`init_module`).
- On a normal start two other parts record critical data: SELinux (its state as text, and its policy's hash, at each
  policy load) and device-mapper (each mapping's name, UUID, size and target settings, as text, at each table load,
  resume, clear or removal). For dm-crypt no key material is recorded. A kexec writes `kexec_load`/`kexec_execute`, but
  the protected entry turns kexec off.
- A policy loaded later is recorded (`ima_policy_loaded`) only under its own rules; the critical-data rule of the
  kernel's default policy does not cover it. D-133 already names this limit.

## What was shown (UNIT)

- Tests: `tests/test_ima_critical_data.py` (8), and additions to `tests/test_kernel_modules.py`,
  `tests/test_update_kargs.py` and `tests/test_honest_machines.py`. With the word on the 0.1.8 recording's command line,
  every check but K-12 gives the same result, and the verdict stays `met`. K-12 passes on a list built as the kernel would
  write it (entry 1 the kernel's version, a module loaded from memory, a LUKS mapping, SELinux's state), also through the
  real verifier, and its result never shows a record's contents.
- On `dev` before the change (`f8f373b`) 10 of these tests fail ([old-code.txt](old-code.txt)).
- Planted faults: 11 of 11 caught ([planted-faults.txt](planted-faults.txt), [tools/planted_faults.py](tools/planted_faults.py)).
- `image/build/gen-kargs.py` was run on a stand-in kernel folder: it writes the word into kargs.d and accepts the list.
- An independent review found six points, all taken ([review/REPORT.md](review/REPORT.md)).
- The whole unit suite: [suite.txt](suite.txt).

## Privacy

With the word, the IMA list that `tgos attest` sends to a verifier also names each device-mapper mapping set up after IMA
started: an encrypted volume's LUKS UUID, LVM names the owner chose, disks unlocked later. The EK and `root=UUID=` on the
measured command line already identify the PC to a verifier, and a record cannot be left out without breaking PCR 10's
replay ([threat model §4.7](../../../docs/threat-model.md#47-privacy-a6)). An IMA list from a real PC with the word must be
read for these names before it is committed here; the scan in CLAUDE.md rule 4 does not look for them.

## Not shown

- A start with the word: that entry 1 is `kernel_version` on 7.3.6 with the distribution's patches, which records SELinux
  and device-mapper write on a TGOS start, and K-12's `pass` on a real list. *Later:* lab case G showed entry 1, SELinux's records and K-12's `pass` in a lab VM
  (VIRTUAL, [records](../vm/README.md)); device-mapper's record was not shown, since the VM had no such volume.
- Whether the base's own files remove or change the word (`image/build/rollback-check.py` judges that in the image build).
