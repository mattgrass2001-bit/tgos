# Review of tools/bootfiles.py own-layer reader

Tests: [test_review_registry.py](test_review_registry.py) (3 fail, as intended; the 40 others are the imported existing tests, all pass).

## Findings
- RR-1 (medium): a symlink made inside an own layer is not examined unless it sits on a boot path. An own layer that adds `usr/lib/alias -> modules` and then `usr/lib/alias/<kver>/initramfs.img` is applied through the link by a normal tar extractor. The reader sees a path that is not a boot path, skips it, and returns the base's initramfs digest with no refusal. Test: test_rr1_symlink_made_in_own_layer_then_boot_file_written_through_it. Fix: in own layers, refuse any member whose path has a symlink or hard link made earlier in the same layer as a prefix, or refuse any own-layer link whose target resolves into usr/lib/modules or above it.
- RR-2 (medium/low): symlinks that already exist in lower layers are not considered. Fedora's usr-merge has `/lib -> usr/lib`. An own layer holding `lib/modules/<kver>/initramfs.img` is applied through that link on a pull, so the file replaces the boot file. `_over_boot_files` only matches `usr/lib/modules/...`, so the reader ignores it and returns the base's digest. Test: test_rr2_usrmerge_lib_symlink_in_base_path_lib_modules. Fix: refuse own-layer members under `lib/`, `lib64/`, `bin/`, `sbin/` or any path whose first component is a known usr-merge link. The simplest rule is to refuse any own-layer path that normalises to `lib/modules...`.
- RR-3 (low): `config.Labels` of a non-dict type (a list here) raises AttributeError in `_own_layers` instead of a clean SystemExit. It does not return wrong digests; it is a crash. A string-typed `Labels` or non-str keys would crash the same way. Test: test_rr3_labels_of_odd_type_exit_cleanly.
- RR-4 (low, no test): an image that was built by TGOS but has none of the `io.tgos.*` labels is treated as a plain image, and its unlabelled layers are not read. This is the old RG-1 gap. It cannot be detected from the config, and the build's check_image_root is the backstop.
- RR-5 (low, no test): the tool does not check that the blobs in the image's base prefix match `diff_ids`. It hashes the compressed blobs against the manifest only. A pull would catch a mismatch, and the manifest is pinned by digest, so I do not count it as a real hole. A tampered prefix layer would simply be treated as "not own", so it would get none of the whiteout checks. The prefix check is therefore only as strong as the config.

## Checked and found sound
- Whiteouts (`.wh.NAME`), opaque markers and a whiteout of a parent directory (`modules`, `<kver>`, `lib`, `usr`, root) in own layers are all refused.
- Names with `./`, `/`, `//` or `..` are normalised before the checks. Long PAX/GNU names are resolved by tarfile before the checks.
- A hard link, symlink or directory at a boot-file path is refused, as is a non-directory at a directory above one.
- Within an own layer, a duplicate member means the last one wins, which matches tar semantics. Any non-regular duplicate is refused anyway. The own-over-labelled ordering is right, because own layers are always after the base.
- Base equal to the image, no layer above the base, a short `diff_ids` list, a count mismatch, and a base label that is missing or not pinned by digest all refuse.
- A manifest list given as the base is refused in `_open_image`.
- Plain Bazzite images behave as before. `_member_name` equals the old `lstrip("./")` for ordinary names, and the "two labelled layers" refusal still fires. The only visible differences are changed error wording and the stricter `..` normalisation.
- Over-refusal exists but is harmless: a `.wh.` member with an empty name under `usr/lib/modules` is refused.
