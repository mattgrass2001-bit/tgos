"""E-244: K-6's systemd reading of the command line (src/tgos/policy/cmdline.py systemd_split(), as KernelCmdline.userspace_tokens
uses it) compared with a real systemd on random lines.

The oracle is systemd's own ConditionKernelCommandLine=, evaluated by `systemd-analyze condition`. systemd takes the command line
from $SYSTEMD_PROC_CMDLINE when it is set (src/basic/proc-cmdline.c proc_cmdline_strv_internal()) and splits it with
strv_split_full(..., EXTRACT_UNQUOTE|EXTRACT_RELAX|EXTRACT_RETAIN_ESCAPE), the same call as for /proc/cmdline. The condition is
true when a word equals the parameter (a parameter with '='), or when a word is the parameter or starts with the parameter and
'=' (src/shared/condition.c condition_test_kernel_command_line()). The line is given with the newline that /proc/cmdline ends
with (review RC-4).

For each random line, every candidate parameter is judged twice: by the rule above over systemd_split(line + "\\n"), and by the
real systemd. Candidates are systemd_split()'s own words and the words of the other readings (the kernel's, dracut's, a shell's),
which differ exactly where the quoting rules differ. A candidate that systemd's unit parser would read differently is left out:
an empty one, one with '%' (specifiers), one starting with '!' or '|' (negation, trigger) or with white space (stripped).

Usage: python3 -I systemd_oracle.py REPO [N_LINES] [SEED] [SYSTEMD_ANALYZE...]
  SYSTEMD_ANALYZE defaults to `systemd-analyze`; in the lab it can be the image's own, e.g.
  `podman run --rm --env SYSTEMD_PROC_CMDLINE localhost/tgos:dev systemd-analyze` (the variable is passed through).
Prints a summary and every mismatch; exits 1 when there is one."""
import os
import random
import subprocess
import sys
from pathlib import Path

REPO = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(REPO / "src"))
from tgos.policy import cmdline as kcmd  # noqa: E402

N = int(sys.argv[2]) if len(sys.argv) > 2 else 2000
SEED = int(sys.argv[3]) if len(sys.argv) > 3 else 20261216
ANALYZE = sys.argv[4:] or ["systemd-analyze"]

# Weighted pieces: the characters whose handling differs between the readers, and ordinary word material.
PIECES = (["a", "b", "k", "rd.", "systemd.", "x-y", "x_y", "1", "0", "="] * 6 + [" "] * 10 + ["  ", "\t", "\r", "\n"]
          + ['"'] * 5 + ["'"] * 5 + ["\\"] * 4 + ["\xa0", "--", "é"])


def random_line(rng: random.Random) -> bytes:
    text = "".join(rng.choice(PIECES) for _ in range(rng.randint(1, 24)))
    return text.encode("utf-8")


def expected(words: list[str], param: str) -> bool:
    if "=" in param:
        return param in words
    return any(w == param or w.startswith(param + "=") for w in words)


def testable(p: str) -> bool:
    return bool(p) and "%" not in p and p[0] not in "!|" and p[0] not in " \t\n\r" and "\x00" not in p


def systemd_says(line: bytes, param: str) -> bool:
    env = dict(os.environb)
    env[b"SYSTEMD_PROC_CMDLINE"] = line
    arg = ("ConditionKernelCommandLine=" + param).encode("latin-1")
    r = subprocess.run([*ANALYZE, "condition", arg], env=env, capture_output=True, timeout=60)
    if r.returncode not in (0, 1):
        raise RuntimeError(f"systemd-analyze: exit {r.returncode}: {r.stderr[-300:]!r}")
    return r.returncode == 0


def main() -> int:
    rng = random.Random(SEED)
    version = subprocess.run([*ANALYZE, "--version"], capture_output=True, text=True).stdout.splitlines()[:1]
    print(f"oracle: {' '.join(ANALYZE)} ({version[0] if version else '?'}); {N} lines, seed {SEED}")
    queries = mismatches = 0
    for _ in range(N):
        raw = random_line(rng)
        line = raw.decode("latin-1")                     # KernelCmdline reads /proc/cmdline bytes as latin-1
        ours = kcmd.systemd_split(line + "\n")
        cmd = kcmd.parse(raw, strip_image=False)
        others = [w for _, _, w in cmd.tokens] + kcmd.shell_split(line)
        others += [k if v is None else f"{k}={v}" for k, v in kcmd.dracut_getarg_split(line)]
        others += [w.strip(" \t\r\n") for w in ours] + [w + "\n" for w in ours] + [w.replace("\\", "") for w in ours]
        for p in dict.fromkeys(ours + others):
            if not testable(p):
                continue
            want, got = expected(ours, p), systemd_says(raw + b"\n", p)
            queries += 1
            if want != got:
                mismatches += 1
                print(f"MISMATCH line={raw!r} param={p!r} systemd_split={ours!r} expected={want} systemd={got}", flush=True)
    print(f"{queries} conditions on {N} lines: {mismatches} mismatches")
    return 1 if mismatches else 0


if __name__ == "__main__":
    sys.exit(main())
