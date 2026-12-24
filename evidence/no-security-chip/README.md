# A security chip that the firmware names and Linux cannot use (E-900 to E-902)

For version 0.9. Decision: [D-460](../../docs/decisions.md#d-460). Known issue: [KI-535](../../docs/known-issues.md#platform-limitations). Everything here is VIRTUAL or UNIT. No PC with such a chip was at hand.

Since 0.1.9 a Protected Gaming Mode start goes on only when its system was measured into the TPM. A firmware can name a TPM 2.0 in its tables (ACPI `TPM2`) that Linux finds no device for: a chip that has failed or was taken out, or one that the board only lists. Two questions:
what does TGOS do on such a PC, and what should it do?

**The PC of these tests** is a VM without a TPM whose firmware has the table and the device all the same (`chip_that_does_not_answer` in [`lab/edge-cases.py`](../../lab/edge-cases.py)). Linux's driver finds the device, gets no sense out of it and gives up, as it does with a chip that has failed.

## 1. Before: the PC restarts without end (E-900)

The case `a-security-chip-that-linux-cannot-use`, on machines of GitHub with KVM, on a PC with one version:

| Version | The starts began after | Output | Picture |
|---|---|---|---|
| 0.1.10 | 0, 108, 217, 325, 433 and 542 s, then the case gave up | [before-0.1.10.txt](before-0.1.10.txt) | [picture](before-0.1.10.png) |
| the developer build of 2026-12-24 (`ae80e48`) | 0, 108, 217, 319, 427 and 536 s, then the case gave up | [before-dev.txt](before-dev.txt) | [picture](before-dev.png) |

Each start waits 90 seconds for `/dev/tpm0` and `/dev/tpmrm0`. systemd's own barrier then passes, because it measures nothing where Linux lists no TPM. `tgos-measure-deployment.service` fails, and its `FailureAction=reboot-force` restarts the PC five seconds later.
GRUB starts the same entry again. No start reached the login. The screen showed systemd's lines only (a time-out for `/dev/tpm0`, a failed unit), and nothing about what to do.

