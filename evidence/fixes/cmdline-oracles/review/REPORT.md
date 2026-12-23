# Review of E-244 (commit 985bd64): systemd_split() against a real systemd

Reviewer: independent, read-only. We ran the tool (300 lines, seed 5: 1,884 conditions, 0 mismatches, 7 s), probed
`systemd-analyze condition` by hand, and compared the v255 sources of proc-cmdline.c, condition.c and extract-word.c with
v262.1 (extract-word.c).

## Verdict
The core claim holds: the oracle is sound for the characters it generates, and "0 mismatches on 5,000 lines" is true and
not vacuous. The overclaims are small, and one filter hides a class that could be tested. Nothing blocks merging.

## Fine (checked)
- Oracle path: v255 `proc_cmdline_strv_internal()` (proc-cmdline.c:143-145) uses `secure_getenv("SYSTEMD_PROC_CMDLINE")` and
  calls `strv_split_full(..., EXTRACT_UNQUOTE|EXTRACT_RELAX|EXTRACT_RETAIN_ESCAPE)`. This is the same call as for the file
  (line 167). `condition_test_kernel_command_line()` (condition.c:110-141) calls `proc_cmdline_strv()`.
- `expected()` is exactly the condition's rule: `strchr(param,'=')` selects `streq`. Otherwise it is `startswith` followed by
  `\0` or `=`. The two forms are equivalent.
- No distortion of the parameter by the unit parser for normal words. By hand we checked: embedded quotes, backslashes, `\r`,
  `\t`, a trailing newline, a trailing space (not stripped, so `"a b "` is distinguished from `a b`), raw bytes 0xFF/0x85/0xA0
  and 0x01 (all passed through unchanged), and a word with an embedded newline. Only a leading space is stripped.
- Not vacuous: We reran the generator, and 8,538 of the 32,172 conditions (27%) are true. So "always false" cannot pass.
- The v255 to v262.1 comparison is accurate. The one differing line is in the `if (backslash)` branch (v255 line 91). We read
  the context: that branch is only entered through `backslash = true`, which the code guards with
  `!(flags & EXTRACT_RETAIN_ESCAPE)`. The same holds for the quote branch.
- Planted-fault numbers are plausible. The oracle does detect faults.
- The test: `" 0 mismatches"` cannot match `" 10 mismatches"`, and the exit code is also checked. The seed is fixed, so it is
  deterministic. It takes about 4 s. Skip logic is correct. `systemd-analyze condition` only evaluates, and the line comes
  from the env var, so the PC's real /proc/cmdline and system are untouched. It needs no root and no bus.
- Generator reach: unclosed quote at end of line, quote mid-word, backslash then quote, `""` and `''` empty words, `\r`,
  `\n` mid-line, and U+00A0 and é are all reachable (a quote weight of 5/~60 per piece, 1 to 24 pieces).

## Findings

### RV44-1 (medium): the "!"/"|"/"%" filters hide a class that can be tested, and the generator never produces it
tools/systemd_oracle.py:51 (`testable`), PIECES at :37-38. PIECES has no `%`, `!` or `|`. We counted over the 5,000 lines:
the skipped candidates are only "empty" (181) and "leading white space" (939; 234 of them are the port's own words).
The `%`, `!` and `|` filters never fire. So the README sentence "A candidate ... with `%`, starting with `!`, `|`" describes a
filter that is dead code, and words with those characters are not covered at all. The security relevance is real: kernel
words like `!x`, `|x` or `a%b` are ordinary words to the splitter. They are rare, but a port bug keyed on them would be missed.
Probes show the parameter can be escaped, so they are testable:
- `%` becomes `%%` (line `a%b`, param `a%%b`: true).
- A leading `|` becomes `||` (line `|a`, param `||a`: true).
- A leading `!` becomes `!!` and the result is inverted (line `!a`, param `!!a`: exit 1, as the negation of a true match).
Fix: add `%`, `!` and `|` to PIECES. Escape the parameter (`%` to `%%`, a leading `|` to `||`, a leading `!` to `!!` with
inverted expectation), and drop those filters. Until then, say in the README that these characters are not tested, not
that they are filtered.

### RV44-2 (low): "0xA0" and "UTF-8" overstate the byte coverage
README "The check" lists `0xA0`. PIECES contains the str `"\xa0"` (U+00A0), which `.encode("utf-8")` turns into the two bytes
c2 a0. A lone byte 0xA0, lone 0x85, 0x0B, 0x0C or invalid UTF-8 are never generated. Real /proc/cmdline can hold any byte,
and the port reads it as latin-1 (the tool even says so). By hand, systemd 255 treats these bytes as ordinary
(`a\xa0b`, `a\x85b`, `a\x0bb` are single words), so we expect agreement, but the run does not show it. Fix: add raw
bytes (`b"\xa0"`, `b"\x85"`, `b"\x0b"`, `b"\x0c"`, `b"\xff"`) to the generator (build the line from bytes, not str) or
reword the README to "U+00A0 as UTF-8".

### RV44-3 (low): candidate set can miss an extra word that only systemd makes
:73-77. A word that systemd produces and the port lacks is found only if some candidate string equals it or has it as a
`k=`-prefix. Candidates come from the port's words, the three other readings and variants. A systemd word that none of these
readings produces (for example a different split point inside a quote) is never queried. The planted faults were found, but
those faults also changed the port's own words. The README says the readings "also test that systemd makes no word the port
lacks", which is stronger than what is shown. Fix: also query every substring of the line that begins and ends at a
whitespace/quote boundary, or at least all unquoted-stripped fragments. Or soften the sentence to "words that some other
reading produces".

### RV44-4 (low): planted-faults.txt cannot be reproduced
evidence/fixes/cmdline-oracles/planted-faults.txt. The four mutants (retain, cr, midquote, nonewline) and the harness that
planted them are not in the commit. The numbers (68, 15, 145, 131) cannot be rechecked, and the "newline dropped inside an
open quote" mutant is described only in words. Fix: commit the mutant patches or a small `--plant NAME` script, or label the
file "as run in the session, harness not kept". A better option is a test that monkeypatches `kcmd.systemd_split` with one
fault and asserts the tool exits 1, which would also show that the test fails on old code (CLAUDE.md "show that each new
test fails on the old code").

### RV44-5 (low): the test can pass with a degenerate run
tests/test_systemd_oracle.py:21. It checks only the exit code and " 0 mismatches". There is no minimum for the number of
conditions or for true results. If systemd-analyze ever ignored the env var (a patched or older build; the oracle then reads
the host's real command line), the expected-true cases would mismatch and fail, so this is not a false pass. A tool that
printed "0 conditions" would pass. Fix: parse the count and assert more than 500 conditions. Also pass a timeout to
`subprocess.run` inside the tool for hangs (it has 60 s per call, so the test has up to 600 s). The `systemd_says` function
also inherits the caller's environment, so a stray `SYSTEMD_*` variable such as SYSTEMD_LOG_LEVEL could add stderr noise,
which is harmless. Set `SYSTEMD_LOG_LEVEL=info` explicitly if you want stability.

### RV44-6 (info): scope of the oracle
It tests the env-var path only. In a container the real path would read PID 1's argv (proc-cmdline.c:147), not /proc/cmdline.
On a host both end in the same `strv_split_full` flags, so this is fine. The README's "the same `strv_split_full()` call as
for `/proc/cmdline`" is accurate. The README correctly says Fedora's and Ubuntu's patches were not read. A pre-existing
note: README line "Level: UNIT" matches the project's levels, no overclaim.

### RV44-7 (info): wording
- The E-244 row and README correctly say systemd 255, not 262, and that dracut and kmod are not checked.
- The README says the condition's candidates include "three variants of each word". The code makes `strip`, `+"\n"` and
  backslash-removed. This is accurate.
- The README "Not covered" does not list the words with `%`, `!`, `|` (see RV44-1) or raw non-UTF-8 bytes (RV44-2). Add them.

## Safety on the development PC
Safe. `systemd-analyze condition` evaluates one condition in-process, with no bus, no writes, no TPM and no network. The test
spawns about 900 short processes in about 4 s (about 1,000 conditions per 4 s). It does not touch other programs or
Windows. On a gaming PC the CPU load is small and brief.
