# What Epic's launcher checks on a PC, one change at a time (VIRTUAL, 2026-12-11, E-068)

Epic's launcher for Linux looks at the PC when it starts and writes into its log what is missing for Easy Anti-Cheat Linux v2. On the first real PC with TGOS it wrote "0 failing"
([E-065](../../../physical/games-2026-12-11.md)). A check that never complains would write the same, so the same launcher was now started on systems that do lack something, with one setting
changed at a time and TGOS's own local check (`tgos status`) next to it.

**The launcher does complain, and it names the right thing.** So "0 failing" on the real PC is a result. Launcher and TGOS agree in 17 of 19 cases on whether the PC passes. In the other two TGOS is the
stricter one: a foreign key, and a TPM that has only the old SHA-1 registers.

## Stock Fedora 45 in a lab VM

"The four" are the kernel parameters that Epic's guide gives for Bazzite: `lockdown=integrity`, `sysctl.kernel.kexec_load_disabled=1`, `intel_iommu=on`, `iommu.passthrough=0`.

| Different from Fedora as installed | Epic's launcher names | Checks of TGOS that fail |
|---|---|---|
| nothing: Fedora as it is installed | Lockdown, KexecEnabled, IommuDisabled, IommuPassthrough | K-3, K-4, IO-1 |
| `lockdown=integrity` | KexecEnabled, IommuDisabled, IommuPassthrough | K-4, IO-1 |
| `sysctl.kernel.kexec_load_disabled=1` | Lockdown, IommuDisabled, IommuPassthrough | K-3, IO-1 |
| no parameter; kexec switched off after the start | Lockdown, KexecEnabled, IommuDisabled, IommuPassthrough | K-3, K-4, IO-1 |
| `intel_iommu=on` | Lockdown, KexecEnabled, IommuPassthrough | K-3, K-4, IO-1 |
| `iommu.passthrough=0` | Lockdown, KexecEnabled, IommuDisabled | K-3, K-4, IO-1 |
| both IOMMU parameters | Lockdown, KexecEnabled | K-3, K-4 |
| **the four** | **nothing** | **none** (`met_on_virtual_tpm`) |
| the four, but `lockdown=confidentiality` | Lockdown | undecided: K-3 |
| the four, then `iommu=pt` | IommuPassthrough | IO-1, K-6 |
| the four, and an `lsm=` list without `bpf` | BpfLsm | K-5 |
| the four; the kernel does not show its type information (BTF) | Btf | K-6 |
| the four; no TPM | Tpm2 | TPM-1, MB-1, K-2, K-3, K-4; undecided: K-6, MB-2, SB-2, SB-3, K-1 |
| the four; Secure Boot off | SecureBoot, SetupMode | MB-2, SB-1, SB-2, K-1 |
| the four; no IOMMU | IommuDisabled | IO-1 |
| Fedora as it is installed; Secure Boot off | SecureBoot, SetupMode, Lockdown, KexecEnabled, IommuDisabled, IommuPassthrough | MB-2, SB-1, SB-2, K-1, K-2, K-3, K-4, IO-1 |
| the same, with an unsigned kernel module loaded | SecureBoot, SetupMode, Lockdown, ModuleSignatures, KexecEnabled, IommuDisabled, IommuPassthrough | MB-2, SB-1, SB-2, K-1, K-2, K-3, K-4, IO-1 |
| **the four; a key enrolled that is on nobody's list** | **nothing** | SB-3 |
| **the four; a TPM with SHA-1 registers only** | **nothing** | MB-1, K-2, K-3, K-4; undecided: K-6, MB-2, SB-2, SB-3, K-1 |

## TGOS 0.1.7 in a lab VM

| Mode | Epic's launcher names | Checks of TGOS that fail |
|---|---|---|
| Protected Gaming Mode | **nothing** | **none** (`met_on_virtual_tpm`) |
| General mode | Lockdown, KexecEnabled, IommuDisabled, IommuPassthrough | K-3, K-4, IO-1 |

## What follows

- **The launcher reads the kernel's command line, not only the state.** Three things work and still do not count for it: the lockdown that Fedora's kernel switches on by itself under Secure Boot, kexec switched
  off while the system runs, and an IOMMU that translates without `iommu.passthrough=0`. Each has to be written on the command line. TGOS's checks K-3, K-4 and IO-1 ask for the same, because only the command line is
  measured into the TPM.
- **`lockdown=confidentiality`, the stronger level, does not count.** TGOS uses `integrity` ([why](../../../../docs/protected-gaming-mode.md#11-why-integrity-not-confidentiality)).
- **The launcher does not look at the enrolled keys.** With a Machine Owner Key enrolled that is on nobody's list it finds nothing missing, although Epic's own FAQ says that every such key has to be well known, because the
  kernel also trusts it for modules. TGOS says `not_met` (SB-3). Anyone who only looks at the launcher does not learn about such a key. Whether the anti-cheat's service or Epic's servers look at it is not known.
- **It does not look at the measured start.** It asks whether a TPM 2.0 with registers is there, not which registers and not what is in them: a TPM with SHA-1 registers only passes. TGOS counts SHA-256 registers only. Epic has not
  published which ones its service reads.

## What this does not show

- What Easy Anti-Cheat's own service and Epic's servers check when a game starts. The launcher's check runs on the PC, and its program text has a way to continue in spite of a warning.
- Other versions of the launcher. Version 0.127.0 still named its check of the registers `TpmSha256Bank`; here it is `TpmPcr`. That is the one name of its list that no case produced: every TPM 2.0 has some registers.

## How it was done

`lab/games/epic-launcher-check.sh` ([script](../../../../lab/games/epic-launcher-check.sh)) did all of it: `matrix` for Fedora (kernel 7.2.11-300, with TGOS 0.1.7's status check copied in), `look` for TGOS. The launcher is version 0.133.0, the
same file as on the real PC (SHA-256 `cce8768fe50531b6c9d3232e099bf8ffca05497970fa6a28c15235b31f1a03da`, from Epic's own address, not part of this repository). Each time it ran for 20 seconds with an empty home folder on a
screen that nobody sees. Nobody signed in, nothing was accepted or installed, and the program was not changed.

The TPM without SHA-256 registers was set up with the software TPM's own tool, the foreign key was written into the stopped VM's list of enrolled keys, the unsigned module is the security suite's, and the kernel without
type information was told with `initcall_blacklist=btf_vmlinux_init` not to show it.

[table.txt](table.txt) is the script's own table; each case has a file with the system's facts and the line from the launcher's log.
