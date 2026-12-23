# Review of E-476 / D-219: the measured state counts in K-2 to K-5 and IO-1

Reviewed: `git diff origin/dev...HEAD -- src tests` at `933dc6b1`, against `6525fdd9`. Everything here is UNIT: the test helpers of the
checkout, the initrd's script on a made-up `/sys`, and the real `Verifier` with a software TPM. No PC and no lab VM was used.
The programs are in `/tmp/review476/`; `h.py` runs the same input through the new code, or the old one with
`RS_SRC=/tmp/review476/old/src`. `test_rs476.py` has findings 1 to 4 and 6 as tests: 9 fail on the checkout, and all 17 pass on a copy
with the small changes in `apply_fix.py`. On that copy 980 tests of five files pass (test_measured_state, test_posture,
test_policy_honesty, test_baseline, test_firmware_log_gap).

**Result: no blocker.** No input was found that gives a better status or a better verdict than before. The claim "it changes nothing where
K-13 reads nothing" is not true in one case (RS476-1), and some of the new words and labels are not true (RS476-3, -4, -5).

## Findings

### RS476-1 (should fix): a measured failure from a log whose seal does not hold
`count_measured_state()` runs before the rules at the end of `evaluate()` that turn measured rows into `UNVERIFIED` / unknown (an unbound log, a
seal that is missing or wrong). It reads K-13 while K-10 still says `pass`. Later K-10 becomes unknown, so PCR 11 proves nothing, but
only pass, warn and n/a are downgraded: the new failure stays.
- Shown by `e_unverified.py` through the real `Verifier` (quote valid, IMA seal `mismatch`, or PCR 10 not in the quote) with
  `kexec_load_disabled=0`: K-10 unknown, K-4 **fail, basis `measured`**. The old code says K-4 unknown. INV-06 says every other measured
  row becomes UNKNOWN there. `test_rs476.py::test_1`; 533 cases of this kind in 8000 random inputs.
- With a healthy word the check is unknown, yet its text ends "the pass does not rest on the attester's report", its basis is `measured` and
  IO-1's `hardware_state_basis` is `measured` (`test_1b`).
- The verdict is `not_met` either way (MB-1 or MB-2 fails), so nobody is let in or shut out by it. The list of failing checks is wrong.
- K-13 itself already kept such a failure before this change. It was not counted then.
- Do: call it after those rules, before the BitLocker note is added, and only where K-10 is still `pass` and K-6 `pass` or `warn`.

### RS476-2 (should fix): a handheld that the verifier exempts fails, depending on what it reports
The verifier's policy (`treat_as_handheld=True`) takes a handheld out of the IOMMU rule. IO-1 is `n/a` only if the *report* names a fault. With
the IOMMU off in the word: report "0 groups" gives n/a and `met`; report "healthy", or no IOMMU facts at all, gives IO-1 fail and `not_met`. The old
code gave `met` in all three. The guard `c.status == NA` is not the exemption.
- Shown by `a_probe.py` part 2, `test_rs476.py::test_2`. An honest current agent reports the 0 groups, so it is not hit.
  The same path exists locally through the chassis type.
- Do: for IO-1 also look at `c.evidence["handheld"]`, and give `n/a` with the measured reason. (`apply_fix.py` only skips the check.)

### RS476-3 (should fix): K-3 "measured" on a state that K-3 does not accept
`judge()` takes `lockdown=confidentiality` as locked down, so the state "shows" K-3. K-3 asks for integrity, and says unknown when the line or the
report says confidentiality. With a word that says confidentiality and a report that says integrity, K-3 passes and says "The published
initrd measured this state into PCR 11". With an honest report it is unknown, and its evidence says `measured_state: shown`.
- Shown by `a_probe.py` part 1, `test_rs476.py::test_3`. The status is not better than before; the statement is new and false.
- I know no published kernel that does this with `lockdown=integrity` on the line, so it is a gap in the rule and not a hole today.
- Do: put it in `open["K-3"]` at least. Better: make K-3 unknown, as its own rule does. K-2 is right as it is.

### RS476-4 (should fix): texts, a label and one advice that are wrong
1. IO-1 failing by the measurement says in one breath "no TPM measurement records the IOMMU state. [measured by the initrd, K-13] no IOMMU was
   running." The sentence is only taken out of a pass (`test_4`). `hardware_state_basis` also stays `attester-reported` there.
2. K-5 passing on `measured` still says that the attester's report is not proof, and "A measured lsm= proves the request only". IO-1's sentence of
   that kind is removed, K-5's is not (`a_probe.py` part 5).
3. K-5's advice: "Restart into Protected Gaming Mode". K-13 only reads a protected start, so the PC is already in it, and if the kernel has no
   BPF LSM a restart changes nothing. Use `REMEDIATION["bpf"]`, as K-5 does for a reported failure. For K-2 to K-4 the new
   text sends people to the mode they are in too, but the old texts do the same.
4. IO-1's advice for an identity group is "Enable VT-d / AMD-Vi", although the same word shows running IOMMUs. The reported path says the same
   today, so this is not new.
5. Two blanks before "The published initrd measured" in IO-1.

### RS476-5 (should fix): IO-1's `measured` pass does not say what the word leaves out
The word covers the devices that were there when the initrd looked. D-180 names what it misses: Thunderbolt and USB4 tunnels, children of Intel's VMD
whose driver loads later, SR-IOV functions, and a device that gives a false class (`0600`, `0806`) to hide without a group. K-13's
text says that later devices are not covered. IO-1 loses its "Not provable remotely" sentence and gets nothing in its place, so a relying party that reads
only IO-1 sees more than was measured (`i_more.py`; CLAUDE.md rule 2).
- Do: one sentence in IO-1's pass: it holds for the devices present in the initrd, and later ones are only in the attester's report.

### RS476-6 (should fix): rules that no test holds
`f_mutants.py`: 15 changes that are not in `planted_faults.py`, 10 missed by `test_measured_state.py` and `test_posture.py`. The ones that matter:
- In `_identity()`, each of the four "IO-1" of `not_read()` (GPU without a card, unread kernel, unread memory encryption, more devices than the word
  names) can be given to another check. IO-1 then passes on `measured` for a device that only claims to be AMD's GPU. This is the wrong
  basis that question 1 asks about, and nothing would notice it.
- "whether module signatures are enforced" given to K-3 instead of K-2.
- `if c.status != FAIL` changed to `== PASS`: an unknown check that the word contradicts stays unknown.
- The place of the call relative to the downgrades (RS476-1).
The other three change only evidence or words (an extra id in `requirements`, K-13's closing sentence, the reasons of an unknown state).
- Do: take `test_5`, `test_5b`, `test_5c` and `test_1` from `test_rs476.py`. They pass on the code as it is, except `test_1`.

### RS476-7 (note): `evidence["requirements"]` holds tuples
`to_dict()` keeps them, so the verifier's result in memory is not equal to its own JSON (`d_e2e.py`), and `without_file_system_ids()` does not look into a
tuple (`g_shared.py`: a UUID in a list is hidden, in a tuple not). Today the tuples hold only fixed text and counts, so nothing leaks. Use lists.

### RS476-8 (note): the word contradicts IO-2 too, and IO-2 does not hear of it
`groups=DMA-FQ:6` means that `iommu.strict=1` was not in effect. K-13 fails on it, IO-2 passes with "strict invalidation", and TGOS baseline 1
counts IO-2 as met (`i_more.py`). Leaving IO-1 alone there is right. D-219 should say that IO-2 is left out, and why, or include it.

### RS476-9 (note): how far it reaches
- No entry of `data/reference/boot-files.json` has `pins_deployment`, so on every released TGOS the change does nothing yet. No start has
  measured a version 2 word (D-216).
- Once it works, root can still start an older published kernel and initrd that measure version 1 or nothing. IO-1 then passes on the
  report as before, with `measured+attester-reported` (`i_more.py`). `--require-pass IO-1` and baseline 1 take both bases. KI-30
  is therefore closed only for a relying party that looks at the basis or uses `--require-min-release`.

### RS476-10 (note): places that still tell the old story
D-219 is not in docs/decisions.md. To change with it: KI-30, INV-04, INV-06 (K-13 "not counted"), INV-15, requirements-matrix (TGOS-MB-4), the comments
above K-5 and IO-1 in `checks.py` ("No TPM measurement shows that the hardware IOMMU is active"), and the dashboard's explanation of MEASURED
("Derived from the TCG event log"; this state comes from systemd's log of PCR 11). A check that failed on the report and is also
contradicted by the word keeps the basis `runtime`; only `measured_state` tells that the TPM shows it too.

## The five questions

1. **Better than before without support?** No status and no verdict got better in 8000 random inputs (`c_fuzz.py`, `c_cmp.py`: words of version 1 and 2 and
   broken ones, wrong order, emergency shell, cut logs, weakened command lines, lying reports, unbound logs, bad seals, both modes, virtual
   and untrusted TPMs). No check outside the five changed, K-13's status did not change, and nothing changed where `requirements` is
   absent. No check became `measured` unless the word shows its state. A word after the initrd, a second word, an unread version, an initrd without
   `pins_deployment`, a failing K-6 and a PCR 11 outside the quote decide nothing. Exceptions: RS476-1 (labels), -3, -5.
2. **Honest PCs?** `b_honest.py`: 21 PCs, the word from the initrd's own script and the report from the agent's own collector on the same `/sys`. Intel, AMD with an ungrouped
   IOMMU function and host bridge, AMD APU on 7.3 and 7.4 (card registered; no driver yet; sharing a group), handheld, Thunderbolt and VMD
   devices without a group, VM without an IOMMU: the verdict is the same before and after, locally and remotely. Two made-up cases change
   from `met` to `not_met`, both only because the state differs between the initrd and later: another driver holds the APU's GPU
   in the initrd, and an IOMMU without groups that appear later. I know no real PC that does either. Not shown on hardware.
3. **Other readers?** `d_e2e.py`: results of the old and the new verifier, read by the old and the new `verify-result` (`--require-met`,
   `--require-pass`, `--require-baseline`) and the dashboard's `check_rows`: all as expected in both directions. Results without the new fields are read as
   before. 1235 tests of eleven files for these readers pass on the checkout.
4. **Shared state?** `g_shared.py`: the inputs and the remedy table are unchanged, a second run gives the same, and no two checks share an evidence object.
5. **Tests?** Good on the main rules; the gaps are in RS476-6. The three test files named in the task pass (484 tests).

Not checked: the whole test suite, a lab start, a real AMD APU on Linux 7.4, and the planted faults of `planted_faults.py` (I read the list, I did not run it again).
