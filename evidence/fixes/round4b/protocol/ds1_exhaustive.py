r"""Round 4b, protocol engineer (second run), DS-1: an EXHAUSTIVE check of the token regex, independent of the skeptic's and of
ds1_verify_candidate.py's corpora.

Every byte string up to length N over the alphabet that matters to the scan - '"', '\', '[', ']', a newline (DOTALL) and
one ordinary byte - is checked:
  1. LINEARITY: at every '"' of every string, the loaded regex's string token matches (the attempt cannot fail), and it
     ends at the next unescaped '"' or at the end of the body. finditer therefore never scans a byte twice: the round-4
     regex failed at the opening quote and at every escaped quote of an unterminated string and rescanned the rest each
     time.
  2. SEMANTICS: json_body_problem() with only the depth limit active equals a byte state machine written here.
  3. SAFETY: when it returns None, json.loads raises or builds nothing deeper than max_depth.
  4. The round-4 (pre-r4b) regex on the same strings, as the control: it must show failing attempts.
The alphabet without '{', '}' is enough: the scan treats both bracket kinds alike (checked separately on '{' / '}').

usage (tgos-lab): PYTHONPATH=/srv/tgos-lab/repo/src python3 -B ds1_exhaustive.py [N]      (default 8: 2,015,539 strings)
"""
import hashlib
import itertools
import json
import re
import sys
import time
from pathlib import Path

from tgos.verifier import service as svc

N = int(sys.argv[1]) if len(sys.argv) > 1 else 8
OLD = re.compile(rb'"[^"\]*(?:\.[^"\]*)*"|[\[\]{}]', re.DOTALL)
NEW = svc._JSON_TOKEN
ALPHABET = (b'"', b"\\", b"[", b"]", b"\n", b"a")
MAX_DEPTH = 1
LIM = svc.JsonLimits("exhaustive", 1 << 30, MAX_DEPTH, 1 << 30, 1 << 30, 1 << 30, 1 << 30)      # only the depth decides
src = Path(svc.__file__).resolve()
print(f"# {src} sha256 {hashlib.sha256(src.read_bytes()).hexdigest()[:16]}; python {sys.version.split()[0]}")
print(f"# loaded _JSON_TOKEN: {NEW.pattern!r} flags {NEW.flags}")


def machine(raw: bytes) -> tuple[bool, dict[int, int]]:
    """(deeper than MAX_DEPTH?, {offset of a string's opening quote: offset just after the string})."""
    depth, deep, i, strings = 0, False, 0, {}
    while i < len(raw):
        c = raw[i]
        if c == 0x22:
            j = i + 1
            while j < len(raw) and raw[j] != 0x22:
                j += 2 if raw[j] == 0x5C else 1
            end = min(j + 1, len(raw))                          # one past the closing quote, or the end of the body
            strings[i] = end
            i = end
            continue
        if c == 0x5B:
            depth += 1
            deep |= depth > MAX_DEPTH
        elif c == 0x5D:
            depth -= 1
        i += 1
    return deep, strings


def json_depth(o) -> int:
    return 1 + max(map(json_depth, o), default=0) if isinstance(o, list) else 0


t0 = time.perf_counter()
total = quotes = new_fail = old_fail = wrong_end = different = unsafe = valid = deep_valid = 0
for n in range(N + 1):
    for tup in itertools.product(ALPHABET, repeat=n):
        raw = b"".join(tup)
        total += 1
        deep, strings = machine(raw)
        for p in range(len(raw)):
            if raw[p] != 0x22:
                continue
            quotes += 1
            m = NEW.match(raw, p)
            if m is None:
                new_fail += 1
            elif p in strings and m.end() != strings[p]:
                wrong_end += 1
            old_fail += OLD.match(raw, p) is None
        answer = svc.json_body_problem(raw, LIM)
        different += (answer is not None) != deep
        if answer is None or deep:
            try:
                obj = json.loads(raw)
            except ValueError:
                continue
            valid += 1
            if json_depth(obj) > MAX_DEPTH:
                deep_valid += 1
                unsafe += answer is None
print(f"   {total} strings (all up to length {N} over {b''.join(ALPHABET)!r}), {quotes} quote positions, "
      f"{time.perf_counter() - t0:.0f} s")
print(f"1. token attempts that fail at a quote: new regex {new_fail}, round-4 regex {old_fail} (control, must be > 0); "
      f"new tokens ending anywhere but at the string's end: {wrong_end}")
print(f"2. json_body_problem() differs from the state machine: {different}")
print(f"3. valid JSON reached: {valid}; deeper than {MAX_DEPTH}: {deep_valid}; of those let through: {unsafe}")
curly = [b"".join(t) for n in range(7) for t in itertools.product((b'"', b"\\", b"{", b"}", b"a"), repeat=n)]
diff = sum((svc.json_body_problem(r, LIM) is None) != (svc.json_body_problem(r.translate(bytes.maketrans(b"{}", b"[]")), LIM)
                                                       is None) for r in curly)
print(f"   curly brackets behave like square ones: {diff} differences in {len(curly)} strings")
ok = not (new_fail or wrong_end or different or unsafe or diff) and old_fail and deep_valid
print("RESULT:", "PASS" if ok else "FAIL")
sys.exit(not ok)
