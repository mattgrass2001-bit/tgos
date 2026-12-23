# Independent review of "wip E-174" (29a4ce6, parent cc5b42f), KI-52 / D-087

Read: Anaconda `main` (raw.githubusercontent.com) flags.py, core/util.py, ui/common.py, ui/__init__.py, ui/tui/__init__.py, ui/gui/__init__.py.

## 1. Is the fault real? Yes, with one imprecision in the wording
- `Flags` is `@dataclass(slots=True)` with `automatedInstall` and `ksprompt` (flags.py:27-40). A renamed one gives AttributeError on read. `getattr(..., default)` is the right tool (slots: no instance dict, AttributeError, so getattr default works).
- `collect()` (core/util.py ~706-785): `__import__` and `exec_module` sit in a `try` with `except ImportError` (re-raised for paths containing "pyanaconda", logged and skipped otherwise) and `RemovedModuleError`. Any other exception, so the GUI page's class-body `flags.automatedInstall`, escapes `collect`. Real.
- `_orderActionClasses` (ui/__init__.py:170-207) keeps only spokes whose `postForHub`/`preForHub` equal a hub, so `postForHub = None` drops the GUI page cleanly (same state the code already had for automatic installs).
- TUI `setup` (ui/tui/__init__.py:181-193) and GUI `_instantiateAction` (ui/gui/__init__.py:~660-676) call `obj.completed` with no try at all; AttributeError there is fatal too. Real.

Finding L-1 (low, docs): README.md (anaconda-flags, "The fault"), KI-52 and D-087 say Anaconda "catches only ImportError ... while it loads the pages" and file the `completed` reads under that. `completed` is not read in `collect()`; it is read later in TUI `setup()` / GUI `_instantiateAction()`, where nothing is caught. Result is the same (installer stops) but the sentence is wrong for the two `completed` properties. Fix: say "the class body runs inside collect(), which catches only ImportError; `completed` runs in setup/_instantiateAction, which catch nothing".

Other places that fail the same way and are missed:
- None other that reads a flag. Only 3 files import `flags` (grep over whole addons/ tree); `org_tgos_kernel_key/kernel_key.py` (facts module) imports only `os`, its `read()` catches OSError, and has no Anaconda reads. Its `secure_boot()` runs in TUI `__init__`, safe.
- L-2 (low/info): `gui/spokes/kernel_key.py` top: `gi.require_version("Gdk", "3.0")` / `("Gtk","3.0")` raises ValueError (not ImportError) if that namespace version is absent. A GTK4 Anaconda GUI would stop the installer at page load, the same class as KI-52. Not fixed or recorded. Fix: wrap in try/except (ValueError, ImportError) and raise ImportError, or record as a known issue. Other import-time lookups (`from pyanaconda... import X`) give ImportError, which is caught but, for names inside "pyanaconda" paths... the add-on path has no "pyanaconda" in it, so they are logged and skipped. OK.
- Info: runtime reads (`self.window`, `input_required`, `no_separator`, `PasswordDialog.username`, `get_user_list`) can also break under a rename, but only inside `refresh`/`input`; the password page's TUI `refresh()` has no try (KI/test F6 already says only the GUI refresh is guarded). Out of scope for this change but the README's "a renamed flag costs a page, not the installer" is only about flags.

## 2. Defaults
- Kernel-key pages: missing => "nobody there" (left out). Safe: pure convenience page; the real Anaconda has both flags, so no change today.
- Password page: `getattr(automatedInstall, False) or not getattr(ksprompt, True)`. With both flags present the expression is identical to before: no change on 45.30. With a flag missing the page stays in the list.
- Can it wait where it did not? Only under a renamed flag in an automatic install, where the page shows only if some named user has no password. In that case the old code crashed, so nothing regresses. Note `_without_password` counts every named user without a password (also a locked or non-admin user, e.g. kickstart `user --lock`), so an unattended install with such a user would hang at a prompt. README/D-087 say "administrator without a password"; the code is broader. Low (L-3): word it as "a user", or accept explicitly.
- Does refresh close itself when nobody lacks a password? Code: yes (`self.close()` and `show_all` guarded by `input_required`). The test shows it with the stand-in; the real `close()` of simpleline in `refresh()` has VIRTUAL history from the 0.1.7 ISO work only for the interactive path, and no real Anaconda ran with the flag missing. README marks UNIT; fine.
- Could the defaults hide the password page when a person is there? No: the only path to "hidden" is a present flag, as before. A missing flag never hides it. One residual: if `automatedInstall` were renamed AND `ksprompt` still present False... same as before.
- Cases: automatedInstall missing but the install is in fact kickstart-automatic: password page shown, and if a user lacks a password it waits (D-087 accepts). Good and documented.

## 3. Test quality
- `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_installer.py`: 52 passed.
- New test on the parent's add-ons (extracted `git archive HEAD~1`): 3 failed (automatedInstall, ksprompt, both), 49 passed. Matches old-code.txt.
- `python3 -I evidence/fixes/anaconda-flags/mutants.py`: none = 52 passed; P1-P8 each fail at least 1 test. Matches mutants.txt.
- Our own 12 mutants (in copies, a scratch script): gui inverted; kernel TUI `or`->`and`; kernel TUI Secure Boot clause dropped; password `or`->`and`; password automatedInstall default True; refresh never closes; refresh always closes; show_all always draws; password automatic with present flag no longer completes; kernel TUI ksprompt ignored; GUI also reads ksprompt directly; password extra direct read of `flags.eject`. All 12 killed (1-5 failures each). No survivors.
- L-4 (low, test): stand-in `flags` is a SimpleNamespace, not a slots dataclass. Behaviour on missing attribute is the same (AttributeError), so fine; but nothing asserts the class body does not raise for a flags object that also lacks everything else. Optional.
- L-5 (low, test): the test only drives the missing-flag case with every user having a password; the case "flag missing, a user has no password, page is drawn and asks" (the point of D-087) is not asserted in this test. Mutant "password page closes always when flag missing" would only be caught by other pre-existing tests (Q7 was caught, by one test), so it is covered indirectly, but a direct case would pin D-087. Suggest adding `a.users=[SimpleNamespace(name="anna", password="")]` before the refresh and asserting `input_required` and `drawn == 1`.
- The parametrised `missing` expression `missing not in (k, "both")` is correct.

## 4. Documents
- DEVELOPMENT.md E-174 row: marks UNIT, lists "Not shown". Says "installer prover, F6" correct. States "eight planted faults are caught": true. Number order: placed after E-173 and before E-151: OK given blocks. It says "stand-ins' Anaconda" fine.
- M-1 (medium-low, stale text, `grep`): HANDOFF-0.1.8.md lines 217, 430 and 484 still say KI-52 is an open item ("add-on import faults with another Anaconda (KI-52)", "`getattr` for Anaconda's flags. Both change installer code that only a VM can ..."). CLAUDE.md demands searching other documents for the old wording. Also `evidence/fixes/real-pc/installer/FIXES.md` (lines 15, 85-103, 115) says "F6 left open"; that file is a historic record, but line 115 "F2, F3 and F6 open" is a present-tense status; add a pointer to E-174. Fix: update HANDOFF-0.1.8.md and add "later fixed in E-174" to FIXES.md.
- L-6 (low): known-issues.md KI-52 row keeps the original proposal ("`getattr(flags, "ksprompt", False)`" for both pages) in the "A fix" cell while the status cell says the password page uses another default. Not contradictory on its face but a reader sees the fix as not what was done. Suggest rewording the proposal in the issue cell or "(see D-087 for the password page's opposite default)".
- L-7 (low): D-087 Consequences: "under such an Anaconda, an automatic installation with a user without a password waits at the password page" correct; "an installation by a person shows no blue-screen answers (the guide still has them, §7.2)": correct for the GUI with automatedInstall renamed (page dropped) ; for the TUI with both flags present the page still shows. Fine. D-087 rejected alternative (2) says "a `try` around one name is no clearer than getattr": acceptable. Neither mentions that the state "wip" commit message / heading numbering: D-087 sits before D-095 in decisions.md, ok.
- README claims "(installer prover, F6; THEORETICAL)" and "With Anaconda 45.30 both flags exist, so the defaults are never used there": true for 45.30 only from the repo's earlier reading; we verified only `main`, where both flags still exist (flags.py, read 2026-12-15) so even current main does not trigger it. Good to say; the README says "none is known".
- Wording plain; no overclaim of VIRTUAL; [UNTESTED] not used but "Not shown" lists VM install. OK.
- Privacy scan not requested; the diff has no paths or addresses seen.

## Verdict
ready with low findings. The fault is real, defaults are right and safe, and 12 of our own mutants plus the 8 provided are all killed. Fix before merge: M-1 (stale HANDOFF-0.1.8.md / FIXES.md status lines), L-1 (`completed` is not inside collect's try), and optionally L-2 (gi.require_version ValueError, same class, unrecorded), L-3 and L-5.

## How each finding was handled

The report above is the reviewer's, as written apart from words about who did the work. The fixes are in the same PR.

| Finding | Handled |
|---|---|
| M-1 | `evidence/fixes/real-pc/installer/FIXES.md` says that F6 was fixed later on `dev` (E-174). `HANDOFF-0.1.8.md` is left as it is: it describes 0.1.8, which does not have the fix; the record says so. |
| L-1 | Fixed: the README and D-087 say that Anaconda catches only `ImportError` while it loads the pages, and nothing while it reads `completed`. |
| L-2 | Fixed: the graphical page turns a missing GTK 3 (`ValueError` from `gi.require_version`) into `ImportError`, so only the page is lost. Test and planted faults P9, P10. |
| L-3 | Reworded: D-087 and the README say "a user without a password" (any user with a name), not "an administrator". The page's rule is unchanged. |
| L-5 | Test added: with a flag missing and a user without a password, the page is drawn and asks. |
| L-6 | Fixed: the KI-52 row no longer proposes the same default for every page; the state names D-087. |
