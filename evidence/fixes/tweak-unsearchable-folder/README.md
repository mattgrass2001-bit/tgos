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
