# The image build reads its new initramfs back (E-268)

**Level: UNIT** (build and static checks, and a read of two published images from the registry; nothing was booted and
nothing from the images was executed). In a cloud container on `dev` at `cb3eb86`, rebased on `a9793fa`, 2026-12-21 and 2026-12-22.

## The problem

Since [D-115](../../../docs/decisions.md#d-115) the image carries TGOS's own initramfs, built by `image/build/build.sh`
section 7c with the dracut module `99tgos-pin`. When dracut cannot install one of a module's files or links, it writes a line
to its log and goes on. So a build could make an initramfs without part of the pin, and nothing would stop it. The lab run
of a release would then list that file's digest for K-10, and a protected start would be unpinned or would not start. The
cause would show only in the lab, or on a PC.

## The change

`src/tgos/policy/initramfs.py` (new) reads an initramfs the way the kernel unpacks it: the uncompressed parts first (dracut
puts the early microcode there), then one gzip, xz or zstd part. A later entry replaces an earlier one, and hard links get
their bytes from their last name. It keeps only the bytes that it judges. `pin_problems()` then lists each of these:

- One of the module's 17 files is missing, is a link, is too large to read, or differs from the module's file in bytes or
  mode. The list is the one `module-setup.sh` installs; a test compares the two.
- One of the module's 5 start links is missing, or one of the 2 base links that the pin needs
  (`systemd-pcrphase-initrd.service` in `initrd.target`, `ostree-prepare-root.service` in `initrd-root-fs.target`). For
  each name, the entry in the highest unit directory counts, and it must be a link that leads to the unit.
- Something changes a unit the pin needs. These are the module's units, the base units it changes or needs (`emergency`,
  `rescue`, `dracut-emergency`, `systemd-pcrphase-initrd`, `ostree-prepare-root`), and the 3 targets that start them. A
  problem is any of these:
  - a unit of the same name higher in systemd v262's unit path (12 directories, from `src/shared/path-lookup.c`);
  - a base unit that is missing, empty or a link under `/usr/lib/systemd/system`;
  - any drop-in but the module's own, by the unit's name, an alias's name, a dash prefix (`dracut-.service.d`) or the
    type (`service.d`).
- A link stands where systemd reads a unit or configuration directory.
- A program is missing: the module's 7, the 3 that its scripts take from dracut's base modules (`mkdir`, `cat`, `mv`), and
  the scripts' interpreters (`bash`, `sh`). Links are followed inside the initramfs.
- `/etc/ostree/prepare-root.conf` is in the initramfs.
- The initrd's systemd would not read `CrashAction=reboot` and `CrashShell=no` (E-262). The check reads them as systemd
  v262 does: the main file, then `system.conf.d` files by name, `CrashReboot=`, empty values, spellings, continued lines and
  a byte-order mark. A link it cannot follow, or a mask to `/dev/null`, is a problem.
- Damaged data, a second archive inside the compressed part, and anything after the compressed part stop the build.

`image/build/build.sh` section 7c runs the check on the new initramfs right after dracut. On a problem it prints the
problems and dracut's errors, and the build stops. Its log names the systemd settings it read.

## What it does not do

- It reads names and bytes, and does not run systemd. Its systemd rules come from reading the v262 source, not from running
  it. One point is unsure: whether a configuration file masked with `/dev/null` makes systemd v262 drop all of them (second
  review, N4). The check refuses such a mask, and the published build has none.
- Programs that run at boot, such as generators, can add units and drop-ins under `/run`. The base's generators are not
  judged. The check guards against a build that lost part of the module. It is no proof against someone who controls the
  build. What a verifier trusts is still K-10's digest of the whole file.
- `systemd.*` options on the kernel command line override `system.conf`. Those are K-6's.

## Results

| What | Result | File |
|---|---|---|
| The published dev build `tgos-dev@sha256:9c3232d7...` (tag `g866747a`), every layer's digest checked | PASS, 0 problems. One plain part and one zstd part, 5311 entries. The real root's half (`tgos-panic-restart-end`, the fs-verity migration) is the same as `image/files` | [tgos-dev-g866747a.txt](tgos-dev-g866747a.txt) |
| The released 0.1.8 `tgos@sha256:f02beaea...`, which has no pin | FAIL, as it must: 26 problems in the initramfs (16 of the module's 17 files; the 17th, `prepare-root.conf`, is the base's own and the same; every start link; `sha256sum`, `lsattr`, `smartctl`; both crash settings), and 6 for the real root's half, which is missing | [tgos-0.1.8.txt](tgos-0.1.8.txt) |
| Size | TGOS's initramfs is 268,215,567 bytes; 0.1.8's (the base's) is 266,771,319 bytes (+0.5%) | the same two files |
| Python's own zstd reader, which the image build's Python 3.14 uses (`backports.zstd` 1.9.0 on Python 3.13 here) | the same results for both files | [zstd-module.txt](zstd-module.txt) |
| `tests/test_initramfs_contents.py` | 182 passed and 1 skipped with Python 3.13 (the zstd program); 183 passed with Python's own zstd reader | [suite.txt](suite.txt) |
| The new tests on the code before | On `dev` `cb3eb86`: the module does not exist, so none can run. On the first version (`63fcc20`), with the new names added: 75 failed, 107 passed | [old-code-new-tests.txt](old-code-new-tests.txt) |
| Planted faults ([tools/planted_faults.py](tools/planted_faults.py)) | 60 of 60 caught. With one of them (a second stream of the same kind not read) the tests never end; the runner counts that as caught after 180 s | [planted-faults.txt](planted-faults.txt) |
| Whole suite | 7257 passed, 68 skipped (on `dev` `a9793fa`) | [suite.txt](suite.txt) |

[tools/read_initramfs.py](tools/read_initramfs.py) made the two image files: it streams the image, checks each layer's
digest, saves the initramfs, and runs the check against the module files of a checkout.

## Reviews

Two independent reviews (Sonnet), each with its scripts:

- [review/](review/REPORT.md), of `63fcc20`, found 9 things. All are fixed:
  - drop-ins and masks on the base units that the module changes were not judged (HIGH);
  - type drop-ins and linked configuration files were not judged (MEDIUM);
  - `CrashReboot=` and three of the four places of the main file were missing;
  - the base units, links and shells that the pin needs were not required, and a masked start link counted;
  - several spellings and links that systemd accepts were refused;
  - the zstd program could die of SIGPIPE;
  - error types and the build's message;
  - test gaps, among them a test that runs the build's own heredoc.
- [review2/](review2/REPORT.md), of `0f94868`, found 6 things, all fixed:
  - a linked unit or configuration directory was not judged (N1, MEDIUM);
  - a continued last line and a byte-order mark (N2, N3);
  - a configuration file masked with `/dev/null` (N4, see above);
  - data after an xz part, and after a zstd part read by Python's own reader (N5). Both are now read with decompressor
    objects, so the end of the part is known;
  - empty files that act as masks (N6).
  It also named 6 test gaps, now covered, and masked targets, which are now judged.

## Not shown

- An image build with this check, on GitHub or in the lab. This change's own image builds are the first.
- A build in which dracut really lost a file. The tests plant that case.
