# Security

TGOS is a development version. Only the newest version that `tgos:stable` gives out gets fixes.

**Please report a weakness in private:** [Report a vulnerability](https://github.com/mattgrass2001-bit/tgos/security/advisories/new) (GitHub, "Security" tab), not in a public issue. Say which version (`tgos --version`),
what you did and what happened. Leave out your TPM's certificate and serial numbers: they identify your PC.

These matter most:

- `tgos status` or the verifier says `met` for a PC that does not meet the requirements.
- A PC accepts an image that was not signed for the address it follows.
- An ordinary user or program gets root's rights through something that TGOS adds, or switches a protection of Protected Gaming Mode off without a restart.

What TGOS protects against and what it does not: [threat model](docs/threat-model.md). What its code must always keep
true, and which tests check it: [security invariants](docs/security-invariants.md). A weakness in Bazzite, Fedora or the Linux kernel belongs to those projects, one in an anti-cheat to its maker. TGOS does not help to get around an anti-cheat.
