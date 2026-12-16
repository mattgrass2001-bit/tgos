# Review of tools/deployments.py (commit 3e6a3f9)

Tests: /tmp/e259/review/test_review.py (7 tests, all fail on the change). The 43 tests of the change pass.

RD-1 (medium) tools/deployments.py:157. The developer-build check is `build_id.startswith("dev")`. Docs and docstring say a release build has build id `release`. Any other id is accepted: lab/image-build.sh `--build-id ID` takes any text, so `lab-x` or `test1` is listed as a release deployment. Fix: require `== "release"`. Test: test_rd1_non_dev_non_release_build_id_is_accepted.

RD-2 (medium) :99 (also :97). `json.loads` of an image-info.json of 64 KiB made of `[` raises RecursionError, which is not caught (only ValueError, UnicodeDecodeError). `read`, `add --sysroot` and the K-11 listing die with a traceback, and one hostile deployment hides all others. Fix: also catch RecursionError. Test: test_rd2_deeply_nested_image_info_crashes_read.

RD-3 (low) :91, :134. Only the last path part is checked for links. `usr/share/tgos` as a link to another directory is followed, and an absolute link is resolved against the lab host's root, not the mounted disk. Image, version and build id are then read from a file outside the deployment, while the digest comes from the deployment. The docstring and the tests claim links are refused. Fix: open with openat2 RESOLVE_NO_SYMLINKS, or compare `os.path.realpath` to the deployment root. Test: test_rd3_image_info_reached_through_a_directory_link.

RD-4 (low) :156 (and :154). The untrusted `tgos_version` is printed unescaped to stderr (up to 64 KiB, ESC sequences reach the lab terminal). Print it with `repr` or through `shown()`. Test: test_rd4_tgos_version_with_escape_codes_reaches_the_terminal.

RD-5 (low) :185. An existing entry with `"releases": null` (the loader skips such an entry, `add` still finds it by digest) gives a TypeError traceback (`setdefault` returns None). Nothing is written. Same if `releases` is not a list but supports `in` and no `append`. Fix: validate `e.get("releases")` is a list, or refuse. Test: test_rd5_entry_with_null_releases_crashes_add.

RD-6 (low) :40-43, docs step 4 ("a copy of tools/deployments.py"). ROOT is `parents[1]` of the copy and `ROOT/src/tgos` wins over `/usr/lib/tgos/src`. A copy at `/tmp/x/deployments.py` runs as root whatever `/tmp/src/tgos` holds (printed PLANTED), though `-I` is used. `/tmp` is world-writable. Fix: with a non-checkout copy prefer `/usr/lib/tgos/src`, or require `ROOT/.git`/`ROOT/data` too. Test: test_rd7_copy_prefers_src_next_to_parent_dir.

RD-7 (low) :185-187. Adding a release to an entry that has `withdrawn` set exits 0 and prints "listed already; release added". Nothing warns that the entry stays refused. The existing test asserts this on purpose. The message also says "added" when the release was already listed. Test: test_rd6_add_to_withdrawn_entry_is_silent.

RD-8 (low, not shown) :63-65, :91. Device nodes in an untrusted disk are opened (O_RDONLY, O_NONBLOCK, no O_NOCTTY) before the type check. A tty node can become the controlling terminal. A needs-root mknod; I did not try it. Add O_NOCTTY, or lstat first.

RD-9 (low, not shown) :123-127, :115. `booted` compares only the directory name, so the same `<commit>.<serial>` in two state roots would both be marked booted. Docstring line 24 says "Writes nothing but the file given with --file", but a `.new` file is staged next to it. It is left behind if `_verify` or the write raises. No fsync before `os.replace`.

## Checked and found sound
- `cfs_digest`: O_NOFOLLOW, regular-file check by fstat on the open descriptor (no race), FIFO opens without blocking, short files refused, magics at 0 and 1024 are little-endian, the head bytes are hashed once with the rest, chunked.
- `_DEPLOYMENT` regex excludes `.origin` files and odd names. Links and non-directories are skipped.
- Non-string `variant`, `tgos_version`, etc. are handled. Huge integers give ValueError.
- `add` writes `.new`, verifies it through the real loader and replaces atomically. A bad list or a bad entry leaves the file unchanged (tests exist and pass). The digest regex is lower-case only. `--deployment` without `--sysroot` is refused. A digest listed for another image is refused. Duplicate counting and MAX_ENTRIES overflow are covered by `lst.skipped`.
- `booted_deployment`: refuses sysroots other than /sysroot, refuses zero or two `ostree=` words, and symlink loops are caught. Marking only informs `read`. `add` does not use it.
- Tests check what they say (K-11 `judge` runs on the added digest). Docs match the code except RD-1 (build id) and RD-6.
