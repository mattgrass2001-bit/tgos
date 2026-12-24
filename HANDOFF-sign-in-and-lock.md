# The sign-in, lock and restart pages: what is left

Pull request 384. **It must not be merged yet:** a mistake here can lock somebody out, no virtual PC has run these pages, and the review is not finished.
Until then the pages of 0.9 stay as they are.

## State

- Paused on 2026-12-24, 23:45 UTC. Everything below was tried with KDE's real programs on a virtual screen, not in a VM and not on a PC (level UNIT).
- The commits up to "a list that scrolls shows it" passed `tests/test_look_signin.py` (139) and `tests/test_look.py` (333). 20 of the 22 newest tests fail on `5b76a203`, as they should.
- The last commit, "first repairs after the review", is **written and not tried**. Five tests in `tests/test_look_signin.py` still describe the older code and fail:
  `kdes_page_at_the_sign_in_goes_out_of_sight`, `does_not_work_goes_too` (2), `ctrl_alt_del_marks`, `every_page_stands_goes_on` (its made-up programs need the folder `org/tgos/signin` and a
  second answer, "KDE's own page").

## The review

- Two parts are done: use by keyboard, languages and screen readers (18 finds), and the build and its tests (12 finds). Nobody has yet tried to refute them.
- Two parts were stopped by the pause: the lock itself, and whether everybody always gets in at the sign-in.
- The security of the sign-in part has no independent review. That is open, and it is the maintainer's decision whether the developer branch may have the pages without one.

## Next steps

1. Bring the five tests up to date, and write tests for the last commit: the menu starts at its first line, Escape in the lock's menu forgets the password, Tab wakes the page, a second Enter while the
   first is looked at sends nothing, a held Enter is one press, arrows between people, the three odd day formats, Hong Kong, the service's exact line, a missing role or signal, the second start without our pages.
2. Try the last commit with the programs: the same steps as above, and the contrast on a white picture (4.5 to 1; the picture is now darkened by 0.64).
3. Run the whole `install.sh` with `check.py pages` on the real base.
4. The lab cases (`lab/edge-cases.py`): compare KWin's process number before and after its crash, count the crashes, look for KDE's page after one (no `QML_IMPORT_PATH`), keep both `Monitor` objects, empty the
   password field of `lab-open` in `/etc/passwd`, a tenth account, and a restart from TGOS's page by Return.
5. In the shared module, for whoever works on it: `Push` and `Line` press again at every repeat of a held key, and the ring on a filled button cannot be seen.
6. Finish the review, run both lab cases, look at the pictures, the speed test with a limit, and the evidence page `evidence/the-look/ways-in.md` (decisions D-510 to D-512 link to it, so the link check fails until it is there).
   The records are from before the last repairs. Then empty `lab/github/request.txt` and delete this file.
