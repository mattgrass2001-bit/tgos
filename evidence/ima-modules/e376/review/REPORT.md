# Review of E-376 (bdae974..HEAD)

Tests: [test_review.py](test_review.py) (written in a scratch folder). All 6 fail on the first version (each asserts the wanted behaviour). `test_module_withdrawal.py` + `test_kernel_modules.py`: 117 pass.

**RW76-1 (high) A fixed rebuild under the same kernel stays withdrawn.** `kernelmodules.py:338,352` (path lookup), `tools/kernelmodules.py:275` (`add`). `add` merges by kernel version, so a later release's fixed `kernel/x.ko` gets a new digest at the same path, and the path withdrawal covers it. K-12 fails the fix forever, although the remediation says "update to a release that replaces it".
Test: `test_fixed_module_at_the_same_path_is_not_withdrawn`.
Fix: have `withdraw` record the SHA-256s (file and contents) that the path has then, and match withdrawals by digest; keep the path for display. Make `add` warn when it adds a new digest under a withdrawn path (it may still be flawed). Revisit D-134 rejected alternative 2.

**RW76-2 (medium) A withdrawn module can count as known after the union.** `kernelmodules.py:188-189`. `files.update` lets a later list rename a digest. If another list for this kernel has fuse.ko's bytes as `extra/fuse.ko`, the lookup returns that path: `warn`, `withdrawn_count` 0. So "a withdrawal in any list wins" is not true. Deployment lists come after the verifier's own, so they override it.
Test: `test_alias_path_in_a_later_list_hides_the_withdrawal`.
Fix: in `for_kernel`, first collect withdrawn paths from all lists, then every digest that *any* list maps to such a path, and judge by that digest set. Combine this with RW76-1's recorded digests.

**RW76-3 (medium) The FAIL text calls non-firm entries firm.** `checks.py:938`. `f.withdrawn[:3]` ignores `n`. With one firm and one post-opener withdrawal it says "1 measured entry is ... under the kernel's own IMA rules" and lists both.
Test: `test_fail_text_lists_only_firm_withdrawals_as_firm`.
Fix: slice `[:min(3, n)]` (firm ones come first) and base `...` on `n`. `unknown_text` (933) has the same older fault.

**RW76-4 (low) A non-firm withdrawn module is not named when K-12 fails for another reason** (unknown module, version mismatch, withdrawn kernel list, including with an IMA word). `checks.py:942-947`. The counts say "has not withdrawn", but the text names none. D-134 says it is named.
Test: `test_fail_for_another_reason_still_names_a_non_firm_withdrawn_module`.
Fix: append the remaining `withdrawn_count - firm_withdrawn` entries as "after the first opener".

**RW76-5 (low) Reasons of 81-300 characters are cut.** `kernelmodules.py:262`. The tool and D-134 accept 300 as what "a result shows", but `shown()` keeps 80. Module paths are cut too (3 listed paths exceed 80).
Test: `test_reason_accepted_by_the_tool_is_shown_whole`.
Fix: clean with a 300 limit for reasons (and a longer one for paths), or limit `--reason` to 80 and say so.

**RW76-6 (low) `add` deletes a misspelled withdrawal.** `canonical()` keeps only known keys, and the reader ignores `withdrawn_module` silently. `verify` only says "run add again", which removes it. It also drops `"withdrawn_modules": []`.
Test: `test_add_does_not_silently_delete_a_misspelled_withdrawal`.
Fix: refuse unknown keys in `_load_raw`, and preferably in `_kernel` (skip, so K-12 judges nothing).

**RW76-7 (medium, docs) Broken link.** `evidence/ima-modules/e376/README.md` links `suite.txt`, which does not exist; `tools/linkcheck.py` reports 1 broken link. Add the file when the full run ends, or drop the line.

**RW76-8 (low, docs) D-134 alternative 3.**
- The three v7.3 claims hold: I checked `modsig_verify` (`.ima` keyring; platform keyring only for kexec) and `verify_pkcs7_message_sig`. But `sources.txt` has no excerpt for the `.ima` keyring claim; add `modsig_verify()` from `ima_appraise.c`.
- It omits `module_blacklist=` (`kernel/module/main.c`), by which the kernel *can* refuse a module by name, from a measured command line. Add it as considered.
- The kernel reads, and IMA records, the file before that refusal, so it would not clear K-12. The remediation "keep it from loading" should mean "keep user space from loading it".

Otherwise: malformed withdrawals skip the entry and K-12 judges nothing; `add` keeps valid withdrawals; the firm/open flags are right; evidence is capped and cleaned.
