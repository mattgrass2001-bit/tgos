# E-375: independent review of `ima_policy=critical_data` on the protected entry

An independent reviewer (a separate agent that had not written the change) read the first version (commit `0ef2191`) with
the brief "review this change", read Linux v7.3's IMA, device-mapper and SELinux code, and wrote
[test_review_e375.py](test_review_e375.py): on the first version 6 of its tests failed and 4 passed. On the final version
all 10 pass. Each point was taken.

| Point | What the reviewer found | What was done |
|---|---|---|
| RV75-1 | Without IMA's architecture policy (the firmware's Secure Boot off, or shim's validation off, which the kernel reads as off) no rule records module files. With the word the list then holds `boot_aggregate` and `kernel_version` only, and K-12 said `pass` | K-12 judges nothing unless the firmware measured Secure Boot as on, and says `unknown` when IMA recorded no module file (`test_rv75_1_*` in `tests/test_ima_critical_data.py`; two planted faults) |
| RV75-2 | Device-mapper records each mapping's name and UUID in plain text (Linux v7.3 `dm-ima.c` l.144): an encrypted volume's LUKS UUID, LVM names the owner chose, disks unlocked later. The IMA list goes to the verifier, which stores it; the protocol page said "nothing new is sent", and the privacy section did not name it | The protocol page, threat model §4.7 (a new row), TGOS-PRIV-1, D-133's consequences, the mode table and the comment in `data/protected-kargs.conf` now say what is sent. No key material is recorded. A record cannot be left out, because PCR 10's replay needs every entry's whole data |
| RV75-3 | Status, the trust-gap list and the vendor page still said no start sets the word; D-133 part 3 said "proposed"; the new table row had no **[UNTESTED]** mark; no E-375 row | All corrected |
| RV75-4 | `ima_policy_written` cannot appear on this kernel (the architecture policy makes the kernel refuse an unsigned policy before it is recorded); the case that matters is a signed policy, which records itself only if its own rules say so | The opener stays (it costs nothing); K-12's `pass` text now names the signed-policy limit |
| RV75-5 | A real kexec records the kernel file before `kexec_load`, so K-12 says `fail` (an unlisted file), not `unknown` | Noted; no change |
| RV75-6 | The test that the word weakens nothing passed for any IMA word | Replaced: every check but K-12 gives the same result on the 0.1.8 recording with and without the word, and `ima_policy=tcb` leaves K-12 open |

Checked and found fine by the reviewer: the word adds one `measure func=CRITICAL_DATA` rule, no `dont_measure` rules, and
keeps the Secure Boot rules; `ima_init` writes `kernel_version` right after `boot_aggregate`; on a normal start only
SELinux and device-mapper add critical data; records root appends cannot turn `fail` into `pass` or `warn`; the General
entry drops the word and keeps a user's own IMA word; the update adds the word to a 0.1.8 entry.
