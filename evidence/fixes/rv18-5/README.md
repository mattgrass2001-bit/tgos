# The older attack tests on 0.1.8's genuine protected boot (review RV18-5, E-248)

UNIT on VIRTUAL vectors, in a cloud container, on `dev` at `33f947a`. Tests only; no source change.

## Why

E-214 copied the two boots that 0.1.8's release run captured in the lab VM into `tests/vectors/tgos-0.1.8-protected` and
`-general`. Its review found one gap it did not close ([RV18-5](../vectors-0.1.8/review/REPORT.md)): the older tests that
build an attack, or an honest variant, from one changed event of the genuine protected boot still started from 0.1.1's
vector (`tests/vectors/tgos-dev-protected`) only. A rule that breaks only on 0.1.8's boot (8 more PCR 8 lines, kernel 7.3.6
at PCR 4 #97 instead of #89, more protected parameters) would not have shown in them.

## What changed

Every test in these five files that builds a case from the protected vector now runs on both genuine protected boots
(pytest ids `0.1.1` and `0.1.8`). The 0.1.1 cases assert what they asserted before; no 0.1.8 case needed an expected
value of its own. Event numbers that differ between the boots are found by content (for example GRUB is
`interp(raw).boot_apps[1].index`).

| File | Before | After | Run on both now |
|---|---|---|---|
| `tests/test_bootpath_r4.py` | 48 passed | 86 passed (4 of them the new test below) | 12 test functions: FF3-1 (GRUB after a rollback, `/etc` drop-in, union only on ostree, the remote verifier's text), FF3-3 (harmless and still-failing parameters), FF3-6 (firmware applications and boot-manager markers before shim, guards), FF3-8 (SPDM device policy and authority, guards) |
| `tests/test_audit_policy.py` | 87 passed | 152 passed | 38 test functions: SB-1 to SB-4, the LOG-1 and `test_holds_*` tests that read the genuine log, RP-1, RP-2, the genuine control |
| `tests/test_round4c.py` | 95 passed, 2 skipped | 98 passed, 2 skipped | `microcode.amd_sha_check=off` (D4BP-1) and `systemd.pull=` (D4BP-6) through the real verifier, and the genuine protected verdict |
| `tests/test_verdict_r4b.py` | 221 passed | 252 passed | 11 test functions: DV-R02, DV-R04, DV-R04b, DV-R05, P-MM's ordinary boot, FF3-6 and FF3-8 rest, P-MUT V23 |
| `tests/test_image_runtime.py` | 13 passed, 1 skipped | 20 passed, 1 skipped | every `tgos-protected-sysctl` test, on each boot's genuine protected `/proc/cmdline` |

How: `test_bootpath_r4.py` has `PROTECTED` (both names) and an optional `vm` argument for `_preshim()` and `_spdm_boot()`;
`test_audit_policy.py` has a `vector` fixture that points the module's `PROT`, `VECTOR`, `GENUINE` and `GENUINE_MOKLIST`
at one boot for the test (its helpers' default arguments are now resolved when called, because a default is fixed at
import); `test_round4c.py` and `test_verdict_r4b.py` have a `vector` fixture that points `test_verdict_r4`'s `VM` and `VEC`
at one boot; `test_image_runtime.py` reads both genuine command lines.

Not run on 0.1.8, because they do not start from the protected vector: the tests on `fc45-mokmanager`, `fc45-generic` and
`fc45-uki`, the parameter tables built on `fc45-generic` (`test_cmdline_semantics`), the parser, allowlist, remediation-text
and word-list tests. `tests/pm2_support.py` holds no vector and is unchanged.

## Results

- For every case tested, a rule that catches the attack on 0.1.1 catches it on 0.1.8 too; no 0.1.8 case needed an expected
  value of its own.
- Whole suite on `dev` `33f947a` with this change: 6028 passed, 66 skipped.
- [Planted faults](planted-faults.txt) ([tool](tools/planted_faults.py)): seven faults in `src/` (SB-3 signature list header, K-6
  `microcode.amd_sha_check=off`, SB-1 configuration after the separator, SB-1 odd separator, SB-2/K-1 firmware CA after shim,
  K-1/MB-2 every GRUB allowlisted, K-6 `nopti`, and the two layers against two GRUB kernel loads below), each run against
  only the cases whose id contains `0.1.8` (143 selected: the 142 new ones and one older kernel-fixture case). Nine of nine are
  caught; the control run passes. F2 and F7 (the two K-6
  words) do not depend on the boot's shape: they show that the 0.1.8 case goes through K-6, not that a rule tied to 0.1.8's
  layout is guarded.
- The 0.1.8 data is really read (reviewer's runs on a copy): with one byte of 0.1.8's `eventlog.bin` changed, 63 cases fail,
  all with id `0.1.8` ([output](review/corrupt-eventlog.txt)); with line 2 of 0.1.8's `runtime.txt` replaced, the 4 sysctl
  cases of `0.1.8` fail ([output](review/corrupt-runtime.txt)). The other 77 new cases still pass on the damaged log, because
  they expect a failure anyway (`not_met`, or a FAIL row): they guard against a rule that lets an attack through on 0.1.8,
  not against a damaged vector.

## What it does not show

- Everything is VIRTUAL: lab VM boots with a software TPM. No physical boot of 0.1.8 is in the tests.
- The tests re-sign each boot's PCRs with the test's software TPM (as in E-214); the genuine quote's signature is checked by the
  tests that walk `tests/vectors`.
- A rule that only a third boot shape (a later release's) would break is still not covered: each new release's captured boot
  needs to be added to these lists (`PROTECTED` in `test_bootpath_r4.py`, the `vector` fixtures, `PROTECTED_LINES`).

## Review

An independent reviewer who did not write the change ([report](review/REPORT.md), [its faults](review/myfaults.py)): the claim
holds, no high or medium finding. It mapped every `0.1.1` test id back to the old tree and found exactly the old set (467
ids before, 607 after), no assertion removed or loosened, no fixed event number left in a 0.1.8 case, and the planted-fault
output reproduced. Its own faults: a PCR 4 marker after the kernel (G1) and the pre-shim branch (G2) are caught on both boots;
`iommu_weakening` (G3) only by tests without a vector, as expected. Lows: RR-1 (a placeholder in the E-248 row) and RR-2
(two runs of the author's without saved output, replaced above by the reviewer's saved runs) are fixed; RR-3 (wording) is
applied above; RR-4 (the hand-built parameter list of `test_ff3_6_guards` is hard to read) is left as it is, since it is
correct. RR-5: G4, the boot path's "exactly one GRUB `linux` command" condition, removed, was caught by none of the five
files on either boot; see the next section.

## Two GRUB kernel loads: the second guard had no test (review RR-5)

Two `linux` commands in PCR 8 leave the booted kernel and its command line ambiguous (GRUB boots the last one). Two layers
refuse that: `interpret()` makes it an anomaly (MB-2 fails, and K-1 through it), and `tgos_boot_path()` refuses the path on
its own (`P_NOT_GRUB_LOADED`, the condition `mb.kernel_loads != 1`). With that condition removed, the verdict does not change:
MB-2, K-1 and K-10 still fail through the anomaly; only K-1's text loses the boot-path reason. The whole suite passed with the
condition removed ([output](two-kernel-loads.txt), [probe](tools/two_kernel_loads_probe.py)). So this was a missing test of
defense in depth, not a hole in the verdict.

New: `test_two_grub_kernel_loads_fail_in_the_log_and_on_the_boot_path` in `tests/test_bootpath_r4.py`, on both protected boots,
with the same line twice and with a weaker second line (`nopti`). It asserts both layers, the local checks and the real
verifier's `not_met`. Planted faults F8 (the condition removed) and F9 (the anomaly removed) each fail it.

