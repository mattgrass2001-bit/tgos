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

- `archive_privacy.utf16_text(data)`: with a byte order mark, the whole file decoded; else every run of at least four printable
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

## Not covered

- A letter outside ASCII ends a run in a file without a byte order mark, so a name is found only up to that letter
  (`C:\Users\J` of a name that starts `J` and then has `ü` is still reported as someone else's home folder).
- UTF-16 strings shorter than four characters, UTF-32, and text in other encodings (Latin-1 is read as bytes, so ASCII names
  are still found).
- Text drawn in pictures, and compressed data inside a binary file that is not an archive (a PNG's `zTXt` chunk, say).
- Serial numbers and the names of a TPM's keys, as before.
- The UTF-16 addition was reviewed by its writer only; see the E-157 row for any later review.
