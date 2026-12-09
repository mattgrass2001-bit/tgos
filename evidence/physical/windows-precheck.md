# Physical firmware and TPM: the measurement log of the development PC (2026-12-08, E-053)

**Scope.** The development PC runs Windows, so this is not an attestation of TGOS on physical hardware. It shows one thing that no virtual machine can: that TGOS's own code
(`src/tgos/eventlog`, and the part of `src/tgos/policy/measured.py` that reads the firmware's events) handles the log of a real firmware, and that the replay of that log gives exactly the values
in the real TPM. This is the base of check MB-1 on Linux, where the kernel hands over the same log of the same firmware.

Platform: the same PC as in [intel-ptt-ek-chain.md](intel-ptt-ek-chain.md) (Intel Core Ultra 7 270K Plus, Gigabyte Z890 board, Intel PTT). Windows 11, Secure Boot on.

Everything was read-only and without administrator rights: the log of the current start (`Tbsi_Get_TCG_Log_Ex`), the PCR values (`TPM2_PCR_Read`), and the logs of earlier starts that Windows
keeps. The logs themselves are not in this repository.

## The current start

`python tools/check-windows-pc.py`, the check that anybody can run on Windows before installing TGOS:

```text
Is this PC ready for TGOS? (read-only check of the firmware and the TPM)

[ OK ] Firmware mode: UEFI
[ OK ] TPM 2.0: present, SHA-256 registers in use
[ OK ] Measurement log: 48 entries; TGOS's parser arrives at exactly the TPM's values in PCR 0 to 7
[ OK ] Secure Boot: on
[ OK ] Secure Boot keys: the firmware accepts Microsoft's key for other systems, which signed TGOS's first boot program
[ OK ] Programs before the boot manager: none
[ OK ] IOMMU: switched on (Intel VT-d)
[INFO] Graphics: (names removed here). No real graphics card has run TGOS yet.

Nothing found that speaks against trying TGOS on this PC. That is no promise: only a start of TGOS itself shows whether it works here.
```

A separate comparison of all registers that the log covers, not only the firmware's: the replay equals the TPM's value in PCR 0 to 14 (48 entries; Windows' own boot manager and loader measure into PCR 11 to 14).

## Every start that Windows has stored

[stored-logs-check.py](stored-logs-check.py) on the 101 logs in `C:/Windows/Logs/MeasuredBoot`:

```text
logs read: 101, not readable: 0, 46 to 51 entries each
entries whose data does not match their digest: 0
(Secure Boot on, all four key databases set): {(True, True): 95, (False, True): 6}
separators in PCR 0 to 7 per log: {8: 101}
anomalies by TGOS's rules: {'in PCR 14, which Windows uses in its own way and shim in another': 707}
```

In the firmware's registers (PCR 0 to 7) TGOS's rules find nothing strange in any of the 101 starts. Six older starts had Secure Boot off, and TGOS's parser says so. For these logs there is no TPM value to compare with,
because the TPM only holds those of the current start.

## What this does not show

- That TGOS starts on this PC, that its drivers work, or that the verdict is MET: nothing of TGOS was started.
- Other firmware. Some PCs are known to write an incomplete log, for example in PCR 0 or PCR 5; on those TGOS says NOT MET (MB-1), and `check-windows-pc.py` finds them beforehand.
