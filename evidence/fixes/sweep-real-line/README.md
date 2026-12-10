# The parameter sweep of E-044 again, on TGOS's real protected line (2026-12-10, VIRTUAL; DEVELOPMENT.md E-058)

**Why.** While the move to a newer Bazzite base was planned, a reading found that the sweep of E-044
(`evidence/fixes/round4c/lead/param_sweep.py`) had booted every kernel word on a protected line typed in by hand, not on the line that
TGOS boots. The typed line left IPE off, `kptr_restrict` at 0 and `unprivileged_bpf_disabled` at 2, had another LSM list, no
`efi=disable_early_pci_dma`, and the probe did not read the five sysctls of the real line. So E-044 measured each word against another
state than TGOS's.

**What.** `param_sweep.py` here is a copy of E-044's sweep with three changes, explained in its header: the baseline is the line that
`image/build/gen-kargs.py` makes from `data/protected-kargs.conf` for this kernel (the same 15 words in the same order as `/proc/cmdline`
of the installed 0.1.6); the probe also reads the five sysctls, IPE, EVM and the IMA count; and 38 words were added (the real line's
own sysctl words with other values, its `lsm=` list with one entry left out, E-044's `lsm=` word). Same kernel as 0.1.6 and 0.1.7
(7.3.5-ogc3.1.fc45), each word booted once in QEMU with SeaBIOS (no EFI, no Secure Boot, no TPM: `efi=` words and the boot chain are not
covered here, as in E-044). `compare.py` compares the result with E-044's, word by word.

**Run.** 4,509 words for each IOMMU type, 6 at a time: Intel 10:36 to 10:52, AMD 10:52 to 11:09 (CST), while the lab had 16 GB.
Results: `real-line-sweep-intel.{json,txt}`, `real-line-sweep-amd.{json,txt}`, comparison `compare.txt`; the short trial before the run
in `trial/`.

**Result: no new gap in the verdict.**
- Every word that loses a protection of Epic's list on the real line and still gets `met` had already been judged in E-044, with the
  same decision on record (`tests/fixtures/kernel/param-effects-7.3.5-ogc3.1.fc45.x86_64.tsv`): mostly words that fill the kernel log so
  that the probe's lines fall out of its buffer (nothing is lost), and `pci=off` / `pci=conf2`, with which the kernel finds no disk and
  no graphics, so TGOS does not start.
- New `met` rows touch only TGOS's own hardening, which the verdict reports but does not count (D-006, D-009; K-9 informational,
  round 4 DV-R01): an `lsm=` list without Yama, SELinux, Landlock or IPE; lower values of `ptrace_scope`, `kptr_restrict`,
  `dmesg_restrict` and `perf_event_paranoid`; `ipe.enforce=0` (IPE has no policy on TGOS, so it allows everything either way).
- An `lsm=` list without `bpf` is `not_met` (K-5), as it must be.
- `sysctl.kernel.kptr_restrict=2` shows as "kaslr: on -> ?0000000000000000": a probe effect (the kernel hides its addresses from the
  probe too), not a loss.
- Words that lose a protection on both lines but not the same one, and words on which K-6/IO-1 decide differently on the two lines,
  are listed in `compare.txt`; none of them is `met` while losing a protection of Epic's list.

**Not done here:** the test fixture still comes from E-044; it is to be made from this run with the next kernel (0.1.8, kernel
7.3.6), together with the tables of that kernel. Whether TGOS's own hardening should count in the verdict is the project lead's
decision (DEVELOPMENT.md section 6).
