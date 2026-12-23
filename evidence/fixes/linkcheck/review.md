# Independent review of E-221 (UNIT)

A reviewer that did not write the change read it and tried to break it, on 2026-12-15, in a cloud container. Its report follows as written, with scratch paths removed and words about who did the work changed. How each point was handled: [README.md](README.md#the-reviews-points).

---

# Review of E-221 (KI-43, tools/linkcheck.py exit codes)

Verdict: ready, with one medium and a few low findings. No blocker.

## Findings

1. medium. DEVELOPMENT.md section 4 has no E-221 row. `grep E-221 DEVELOPMENT.md` gives nothing. The docs and the record README cite E-221, but CLAUDE.md ("Record it") requires a row. Fix: add the row linking evidence/fixes/linkcheck/README.md. This may be intended for the merge.

2. low. The slug logic is tested by the unit tests only weakly. We planted two faults in a copy and ran tests/test_linkcheck.py:
   - Duplicate-heading suffix removed (`out.add(a)`): only the main-documents test failed (1 failed, 15 passed).
   - Unicode slug broken (`\w` replaced by `[a-z0-9]`): only the main-documents test failed.
   So the faults are caught only while the real docs happen to use duplicate headings and non-ASCII headings. The fixture has neither. Fix: add `# Dup` twice and a non-ASCII heading to the `docs` fixture, and a good-link case for `#dup-1` and one for the non-ASCII anchor. Add the two faults to mutants.py.

3. low. mutants.py runs each fault against the full repository copy, so the main-documents test can be the one that catches it. That is why 9 of 9 caught overstates the unit tests' strength (see 2). Fix: set an env var or copy only the fixture-based tests for the mutant run, or say so in the README.

4. low. Checker gaps that were there before (not made worse by the change), found with a scratch file. Each gives a wrong result, and none gives a traceback:
   - Reference-style links (`[r]: nowhere.md`) are not checked and give 0.
   - `[x](<sub/u.md>)` is reported as "missing file <sub/u.md>", a false positive. Links with spaces are skipped, and a title (`"t"`) is fine.
   - `sub/u.md?x=1` and `%75`-encoded paths are reported as missing.
   - Anchors are case-sensitive (`#Dup` is reported as missing).
   - A link that begins with `/` is resolved against the filesystem root, so `/etc/passwd` passes.
   - `[img](![x](missing.png))` gives a garbled message.
   Fix, if wanted: record them as limits in the docstring. None is needed for this change.

5. low. `linkcheck.py ROOT` with no FILE exits 0 and prints "0 broken links". A glob that expands to nothing therefore passes silently. Fix: exit 2 when no file is given. The main-documents test is not affected, because it always passes files.

6. low. Docs. The CLAUDE.md sentence lists "README, CLAUDE.md, DEVELOPMENT.md, `docs/`". The test also covers SECURITY.md, evidence/README.md, image/README.md, docs/upstream/README.md and the HANDOFF-*.md files. This is accurate but incomplete. The record README lists them all.

## Checked and fine

- Exit codes, run in a scratch tree with `python -I`:
  - A broken link gives 1. Several broken links are counted.
  - A good tree gives 0.
  - No arguments gives 2 with usage on stderr.
  - A missing file, a directory passed as FILE, and a symlink loop each give "cannot be read (...)" and 1. They give no traceback.
  - A non-UTF-8 file is read with replace and gives 0.
  - A link to a directory passes (exists). Duplicate headings (`dup-1`, `dup-2`) and a unicode anchor pass. `dup-3` is correctly missing.
  - A nonexistent ROOT only gives "cannot be read" and 1.
- Reliance on exit status 0: grep for linkcheck across the repo (.github, lab, tools, packaging, bench, tests, docs, evidence) finds no script, workflow or lab script that calls it. The only users are docs and old evidence text, which describe it. Nothing breaks.
- Main-documents test:
  - `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_linkcheck.py` gives 16 passed in 1.1 s.
  - The tool also gives 0 broken links over the build-and-test command's file list plus the record README.
  - Paths are absolute, via `Path(__file__)`, and the subprocess has a timeout, so the working directory does not matter.
  - CI (.github/workflows/tests.yml) does a full checkout and runs `pytest bench/tests tests` in python:3.13-bookworm. Docs are present, so it finds the same files.
  - It uses `sys.executable -I`. It needs no extra dependency.
  - The list is sensible: it covers the documents CLAUDE.md names. The HANDOFF-*.md glob is a slight risk. A wip branch whose HANDOFF file has a broken link would fail its own tests. That seems intended.
  - Broken-by-design old evidence is left out, and the README says so.
- The other tests for exit code and output (good links, missing file, missing anchor, `#anchor` in the same file, `../` outside the root, code blocks, schemes, mailto) match the tool.
- The tool's own faults: we ran mutants.py's list by reading it, and the recorded output shows 9 of 9 caught. Our own fault "lowercase removed" was caught by 4 tests.
- Doc changes in CLAUDE.md, docs/build-and-test.md and docs/known-issues.md match the behaviour (1 on a broken link or an unreadable file, 2 without a ROOT, "0 broken links" last line). The KI-43 row says "Fixed on dev", which fits the dev-first rule. The build-and-test note about the 14 broken links in old records is still true.
- git status shows only the expected files. We changed nothing in the worktree.
