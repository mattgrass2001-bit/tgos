# `tgos-tweak`: a folder that cannot be searched counted as "no file" (2026-12-15)

Found by the release run of candidate 3 (`3e08846`) in the lab, step 1: the unit tests stopped at
`tests/test_everyday_tweaks.py::test_a_folder_that_cannot_be_searched_is_reported_not_a_traceback[args3]`
(`sound-idle off` as user `nobody`, with `~/.config/wireplumber` at mode 000): exit 0 and "sound-idle is off already. Nothing changed."
where the test expects exit 1 ([record of the old helper](tests-on-the-old-helper.txt)).

**Cause.** In the Python of the lab and of the image (3.15.2, Fedora 45), `Path.is_symlink()` and `Path.exists()` answer `False` when a
folder on the way cannot be searched; `os.lstat()` raises `PermissionError`. Seen in the lab container as user `nobody`:
`is_symlink: False`, `exists: False`, `lstat: PermissionError`. So `state()` in `image/files/usr/libexec/tgos/tgos-tweak` returned
"off" for a file that may be there, and `off` reported success without looking. The test passes where `Path.exists()` raises instead
(it was written there); GitHub's unit tests do not run it (no root).

**Fix.** `state()` walks the path with `os.lstat()`: a missing part or a part that is not a folder means "off", a link "foreign", and
any other error (a folder that cannot be searched) "foreign", so `on` and `off` refuse with exit 1 and change nothing.

**Tests** (lab container, as root, Python 3.15.2): the test file on the old helper 1 failed, 54 passed; on the fixed helper 55 passed
([record](tests-on-the-fixed-helper.txt)); the whole suite on the fixed tree 3388 passed, 14 skipped. UNIT level.

**Independent review** (the same day, read-only, Python 3.15.2 as the normal user): verdict good. Old and new `state()` agree on a
missing settings folder or middle folder, a file where a folder should be, links at any depth below the settings folder, a dangling
link, a pipe, a socket, a folder and an unreadable file as the final path, and a settings folder that is itself a link (still allowed).
They differ only for a folder that cannot be searched, where the new answer is right. Its findings and what was done:

- *medium, older than this change:* the root test `os.chown`s before its skip, so on a PC without root its four cases fail with
  `PermissionError`. Now it skips first; and `test_an_own_folder_that_cannot_be_searched_is_not_off` covers the case as the user
  without root (fails on the old helper, passes on the new one: [record](tests-after-the-review.txt)).
- *low:* the refusal said only "is there, and this program did not write it", which is not true for a folder that cannot be
  searched. The text and the docstring of `state()` now name that case too.
- *low, accepted:* a settings folder that is a link loop now gives "foreign" (refused, nothing changed) where it gave "off".
- *low, older than this change, left open:* the file is read again by its path after the `lstat()`; a swap in between to a link to
  the program's own text would count as "on". An `O_NOFOLLOW` read with an `fstat()` check would close it.

After the review: in the lab as root 55 passed, 3 skipped; on the development PC as the user 52 passed, 6 skipped, and with the old
helper 1 failed (the new test) ([record](tests-after-the-review.txt)).
