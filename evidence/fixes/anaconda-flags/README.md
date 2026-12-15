# A later Anaconda that renames a flag loses a page, not the installer (KI-52, E-174, D-087)

**Level: UNIT**, with the same Anaconda stand-ins as the other installer tests. No ISO was built and no VM installed with it.

## The fault

Anaconda catches only `ImportError` while it loads the add-ons' pages (`pyanaconda/core/util.py`, `collect()`; line 772 in 45.30), and
nothing while it reads a page's `completed` to make its list (the text mode's `setup()`, the graphical mode's `_instantiateAction()`; the
review read them). Three places in TGOS's add-ons read Anaconda's flags while a page is loaded or put into the list:

- `org_tgos_kernel_key/gui/spokes/kernel_key.py`: `postForHub = None if flags.automatedInstall else SummaryHub` (class body, read on load);
- `org_tgos_kernel_key/tui/spokes/kernel_key.py` and `org_tgos_user_password/tui/spokes/user_password.py`: `completed`, which reads
  `flags.automatedInstall` and `flags.ksprompt`.

Anaconda's `Flags` is a dataclass with slots (`pyanaconda/flags.py`, main, read on 2026-12-15): a flag that a later Anaconda renames
raises `AttributeError` there, and the installer would stop at its start instead of losing one page (installer prover, F6; THEORETICAL).
The ISO's Anaconda comes from Fedora's current updates when the ISO is built (KI-40), so a newer Anaconda can arrive without a change in
TGOS. The same holds for the graphical page's `gi.require_version("Gtk", "3.0")`: without GTK 3 it raises `ValueError` (review, L-2).

## The fix

The flags are read with `getattr` and a default:

- the pages about the kernel key: a missing flag counts as "nobody there", so the page is left out (the graphical page is not put into
  Anaconda's list, the text page counts as done). The installation goes on without it, as with any other fault in these pages.
- the page for a missing password (text mode, KI-07): a missing flag keeps the page in the list (D-087). It leaves by itself, unseen, when
  every user has a password, and otherwise asks for one, so a renamed flag cannot let a user without a password through.
- the graphical kernel-key page: a missing GTK 3 is turned into `ImportError`, which Anaconda catches: the page is lost, not the installer.

Tests: `tests/test_installer.py::test_a_renamed_anaconda_flag_loses_a_page_not_the_installer` (each flag missing, and both; with a user
without a password the page asks), `test_an_anaconda_without_gtk_3_loses_the_graphical_page_only`.

## Review

An independent review (Sonnet) read Anaconda's source, confirmed the fault and found no other place in the add-ons that reads
Anaconda at load time; its 12 planted faults were all caught. Its low points are handled ([review.md](review.md)).

## Evidence

- [old-code.txt](old-code.txt): the new tests fail on the code before (cc5b42f) in all their cases and pass after; the whole file passes.
- [mutants.py](mutants.py), [mutants.txt](mutants.txt): ten planted faults (wrong defaults, a flag read directly again, the GTK check);
  every one is caught.
- `HANDOFF-0.1.8.md` still lists KI-52 as open: it describes 0.1.8, which does not have this fix.

## Not shown

- An installation in a VM with these pages (VIRTUAL): `lab/image-install-test.sh` would show that nothing else changed. With Anaconda
  45.30 both flags exist, so the defaults are never used there.
- An Anaconda that really renamed a flag: none is known. The fix only makes such a change cost a page instead of the installer.
- In an automatic installation under such an Anaconda, a user without a password (any user with a name) makes the text page wait for an
  answer that nobody gives (D-087 accepts that: TGOS is not installed with a user without a password).
