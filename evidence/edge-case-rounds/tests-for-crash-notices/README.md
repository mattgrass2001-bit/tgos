# Tests for the notices about crashes

Two files of tests that were written while the notices about crashes were attacked at 4e318810 (pull request 358). They belong beside `tests/test_why_program.py` and `tests/test_why_game.py`, and stand here
until they are taken over.

- `test_x5.py`: 29 cases. They pass at 4e318810, and fail on 26 faults that were planted one at a time and that no other test finds (UNIT).
- `test_r10.py`: `test_kde_wired` looks for the words "ended from outside" in the output, so it fails when the check for KDE's own record is taken out. The other tests in it print what happens over several days, and check nothing.
