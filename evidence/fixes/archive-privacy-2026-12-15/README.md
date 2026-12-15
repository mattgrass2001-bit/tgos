# Privacy checks look inside archives and UTF-16 text (E-157)

2026-12-15, **UNIT**, in a cloud container (Python 3.13.18). Nothing here ran on the development PC.

## Why

Twice an evidence push carried personal data that the checks did not see. The last time, a local account name was in the tar
headers (`uname`, `gname`) of `evidence/fixes/gameperf-harness/captures/raw-logs.tar.xz`. `tools/redact.py` read every file as
bytes, and the diff grep of [CLAUDE.md](../../../CLAUDE.md) rule 4 does not open archives.

## Round 1: archives (`f37c6be`)

`tools/archive_privacy.py` reads tar, zip and single `.gz`, `.xz` and `.bz2` files, and `tools/redact.py` uses it. What it
reads and what it does not: [build-and-test.md](../../../docs/build-and-test.md#recording-results) and the E-157 row of
[DEVELOPMENT.md](../../../DEVELOPMENT.md). 50 tests; the 8 that run `tools/redact.py` fail on `d8b5cbf`.

## Round 2: UTF-16

A review of round 1 by a session that did not write it put crafted archives through the checker. A uid of 1001 with no name, a
home path in a member, a disk id, a pax comment, an e-mail address in a `.gz`, and a tar inside a zip were all reported.
`C:\Users\<name>\...` written as UTF-16 was not: 0 hits. Windows tools write UTF-16 (Windows PowerShell 5.1's `>`, `.reg`
exports, event logs, UEFI variable names), and read byte by byte a zero byte stands between the letters, so no pattern and no
name matches. Plain files had the same gap in `tools/redact.py`, and a name in a binary file was printed as
`BINARY, not changed:` with exit status 0.

The change:

- `archive_privacy.utf16_text(data)`: with a byte order mark, the whole file decoded; else every run of at least four (three since AP-9 below) printable
  ASCII characters (spaces, tabs and line ends included), little and big endian, joined by newlines. Every member's content,
  and a single stream's, is also checked in that form (`member content read as UTF-16: ...`).
- `tools/redact.py`: a name in a file's UTF-16 text prints `UTF-16 TEXT, not changed:`. That line and `BINARY, not changed:`
  now make the exit status 1, like an archive hit. Neither file is changed: a byte-wise replacement would break UTF-16 text.
- `tests/test_archive_privacy.py`: 41 new tests. One reads the UTF-16 strings of every file in the repository that has a zero
  byte in its first MiB (159 files today: event logs, UEFI variables, pictures) with the generic rules; none has a hit.

**Before:** on the tools of `f37c6be` the new tests give
[34 failed, 6 passed](utf16-tests-on-f37c6be.txt); the 6 that pass are the controls (placeholders such as `C:\Users\user`
pass, and a UTF-16 file without a name exits 0). **After:** 91 passed.
**Planted faults:** [9 of 9 caught](planted-faults.txt), one of them only after a test was added for it.

## Round 3: an independent review

A reviewer that wrote none of this code (a separate agent, told only what the tools are for) built crafted inputs against
round 2 and found 12 faults. No crash or write in `tools/archive_privacy.py`; one crash and one write in `tools/redact.py`.

| Id | What was missed | Now |
|---|---|---|
| AP-1 | A second tar after the first one's end (`cat a.tar b.tar`, then compressed): `tarfile` stops at the first two zero blocks | Read whole: `tarfile` with `ignore_zeros` |
| AP-2 | A zip behind a stub (a self-extracting zip, `#!` plus zip), and 7z, rar, cpio, ar, lz4 and cab files: treated as plain files | A zip is also found by its end record; the other kinds are reported "not read" (exit 3) |
| AP-3 | A member that starts like an archive but is damaged ended the scan of the whole outer archive | That member is reported "not read", its own bytes are checked, and the scan goes on |
| AP-4 | The e-mail and USB patterns took quadratic time on a long run of letters (100,000 letters: 7.9 s) | Every repetition is bounded; 300,000 letters well under 3 s |
| AP-5 | Home folders written JSON-escaped, in lower case, as `\Device\HarddiskVolume3\Users\...`, under `/run/media/`, or whose name starts outside ASCII; `nvme-` and `scsi-` ids with serial numbers; private keys and PGP blocks | All found. Windows' and macOS's own folders (`Public`, `Default`, `Shared`) and placeholders (`$USER`, `%USERNAME%`, `<user>`) pass, and so do QEMU's own disks |
| AP-6 | The kinds of data were not looked for in a member with a zero byte in its first 8000 bytes | Looked for in its runs of printable ASCII. Red Hat's address in its Secure Boot certificates, which every event log holds, is allowed by name |
| AP-7 | `tools/redact.py` stopped with a traceback on a dangling link, and `--write` changed a file outside the folder through a link | Links are reported (`LINK, not followed:`) and never followed; a FIFO or other file that is not regular is not opened |
| AP-8 | `tools/redact.py` printed a name when it was part of a path | Printed paths have the names replaced |
| AP-9 | A three-letter name alone in UTF-16 (`tools/redact.py` accepts names of three letters, runs needed four) | Runs of three |
| AP-10 | The gzip header of every member after the first, and a header past its first 4096 bytes | Every member's header, wherever its name ends |
| AP-11 | Zip extra fields; a zip entry whose size says 0; bytes after a zero byte in a tar header's name; UTF-32 | Extra fields are read; the rest is listed below |
| AP-12 | `tools/redact.py` reads each plain file whole | Not changed; listed below |

**Before:** on the tools of `1c735e8` the new tests give [37 failed, 99 passed](review-tests-on-1c735e8.txt), and the
long-run and link tests do not finish in 90 s (the old patterns are slow; the old `tools/redact.py` blocks on the FIFO).
**After:** 141 passed. **Planted faults:** [17 of 17 caught](planted-faults-review.txt). A first run of the planted faults
used stale bytecode for a fault that kept the file's size, so it was run again with `PYTHONDONTWRITEBYTECODE=1`.

## Not covered

- A letter outside ASCII ends a run in a UTF-16 file without a byte order mark, so a name is found only up to that letter.
  A home folder is still reported, because any name but the placeholders is someone else's.
- UTF-16 strings shorter than three characters, UTF-32, and text in other encodings (Latin-1 is read as bytes, so ASCII names
  are still found).
- Text drawn in pictures, and compressed data inside a binary file that is not an archive (a PNG's `zTXt` chunk, say).
- A zip entry whose recorded size is 0 but which holds data, and bytes after a zero byte in a tar header's name field: the
  standard library does not hand them over.
- Bytes after the end of a tar that are not another tar: skipped block by block, not read.
- Archive kinds other than those named: they are plain files to the check. A text file that starts like an archive
  (`BZh`, say) is reported "not read", never changed.
- `tools/redact.py` reads each plain file whole, with no size limit.
- Serial numbers in free text and the names of a TPM's keys, as before; disk ids only in the forms `ata-`, `wwn-`, `nvme-`,
  `scsi-` and `usb-...-0:0`.
