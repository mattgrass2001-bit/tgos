# The link check stops on a broken link (KI-43, E-221, UNIT)

`tools/linkcheck.py` checks relative links and heading anchors in Markdown files. Until E-221 it always exited with 0, so a
script, a hook or the unit tests could not stop on a broken link; everyone had to read its last line (KI-43).

**Level: UNIT.** In a cloud container (Python 3.13.18). The tool itself needs nothing else.

## What changed

- `tools/linkcheck.py`: exit status 0 when nothing is broken, 1 when a link or an anchor is broken or a named file cannot be read
  (it says so, without a traceback), 2 without a root folder or without a file (it prints its usage; a shell glob that matched
  nothing no longer passes). A link that starts with `/` is taken from the root folder, as GitHub does, instead of the file
  system's root. The output is the same as before: each broken link, then "N broken links". Its docstring names what it does
  not check.
- `tests/test_linkcheck.py` (24 tests): good and broken links of each kind (duplicate headings, a heading with letters beyond
  ASCII, a link from `/`), several files, code blocks, inline code and links with a scheme left alone, an unreadable file, the usage. The last test runs the tool over the main documents (`README.md`, `CLAUDE.md`,
  `DEVELOPMENT.md`, `SECURITY.md`, the hand-off files, `docs/*.md`, `docs/upstream/README.md`, `evidence/README.md`,
  `image/README.md`), so a pull request that breaks a link there fails its unit tests. Other evidence files are not in that
  list: some keep reports word for word, broken links included (roadmap task 2, the status part's report).
- `CLAUDE.md`, `docs/build-and-test.md` and KI-43 say so.

## Results

| What | Result | Output |
|---|---|---|
| `tests/test_linkcheck.py` | 24 passed | |
| The same tests on `dev` 8836690's tool | 12 failed, 12 passed; the 12 check good links and the main documents, which the old tool also did | [old-code.txt](old-code.txt) |
| Planted faults ([mutants.py](mutants.py)), each caught by the tests' own small files (the test over the main documents is left out of these runs) | 14 of 14 caught | [mutants.txt](mutants.txt) |
| The main documents on `dev` 8836690 | 0 broken links | |

## The review's points

[review.md](review.md), verdict "ready", one medium point and five low ones:

| | What changed |
|---|---|
| 1 (medium) | DEVELOPMENT.md E-221 |
| 2 (low) | The tests' small files have duplicate headings and a heading with letters beyond ASCII; two planted faults for them |
| 3 (low) | The planted faults run without the test over the main documents, so the small files must catch each one |
| 4 (low) | A link from `/` is taken from the root folder (a test and a planted fault). The other limits (reference-style links, angle brackets, query strings, %-encoding, upper-case anchors) are named in the docstring and not changed |
| 5 (low) | A root without a file exits with 2 (a test and a planted fault) |
| 6 (low) | CLAUDE.md names every file the test reads |
| Also | The copy of the review itself showed that links inside `inline code` were checked: they are skipped now, as GitHub does not make them links (a test and a planted fault) |
