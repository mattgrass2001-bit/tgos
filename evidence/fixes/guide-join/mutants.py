#!/usr/bin/env python3
"""Planted faults for E-271: in .github/scripts/guide-join.py and .github/workflows/guide-join.yml. Each fault goes into a copy of
those files, of tests/test_guide_join.py, of the guide and of release/, then the tests run and must fail. A copy without a fault
runs first and must pass; a fault that does not compile counts as void, not as caught. Usage, from the repository's root:
python3 evidence/fixes/guide-join/mutants.py > evidence/fixes/guide-join/mutants.txt"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
TEST = "tests/test_guide_join.py"
TOOL = ".github/scripts/guide-join.py"
WF = ".github/workflows/guide-join.yml"
COPY = (TEST, TOOL, WF, "docs/install-and-recovery.md", "release")
MUTANTS = [
    # reading the step
    (TOOL, "the parts of a join line are not compared", "        if got != parts:\n", "        if False:\n"),
    (TOOL, "the parts are compared as a set, not in order", "        if got != parts:\n", "        if sorted(got) != parts:\n"),
    (TOOL, "the join line may end with another name", "        if not tokens or tokens[-1] != iso:", "        if not tokens:"),
    (TOOL, "the check line's SHA-256 is not compared", "        if sha.group(1) not in check.lower() or iso not in check:", "        if iso not in check:"),
    (TOOL, "the number words are not compared", "        if word != WORDS[n]:", "        if False:"),
    (TOOL, "a gap in the list of parts passes", "    if [1, *middle, n] != list(range(1, n + 1)):", "    if False:"),
    (TOOL, "the release link may name another version", '    if tag != f"v{version}":', "    if False:"),
    (TOOL, "a block may have more lines", "        if len(lines) != 2:", "        if len(lines) < 2:"),
    (TOOL, "what the check must print is not compared", "        if must and must[0] != want:", "        if False:"),
    (TOOL, "a missing bullet passes", "        if len(mine) != 1:\n            bad.append", "        if len(mine) > 1:\n            bad.append"),
    (TOOL, "release/ is not compared", "            if fields != [step.sha, step.iso]:", "            if False:"),
    (TOOL, "a missing release/ file passes", '            bad.append(f"release/{step.iso}.sha256 is missing")', "            pass"),
    # the run
    (TOOL, "the release may serve other parts", "    if sorted(step.parts) != served:", "    if False:"),
    (TOOL, "the ISO's size in the prose is not compared", "    if not size or not within(size.group(1), total / 1e9):", "    if not size:"),
    (TOOL, "a size as printed is compared to the byte", "    return abs(float(text) - value) <= 0.5 * 10**-decimals + 1e-9", "    return abs(float(text) - value) <= 1e-9"),
    (TOOL, "a size as printed is compared to the whole number", "    return abs(float(text) - value) <= 0.5 * 10**-decimals + 1e-9", "    return abs(float(text) - value) <= 0.5"),
    (TOOL, "the space the prose asks for is not compared", "    if not room or float(room.group(1)) * 1e9 < 2 * total:", "    if not room:"),
    (TOOL, "GitHub's digest is not compared", '        if digest and digest != f"sha256:{got}":', "        if False:"),
    (TOOL, "the swapped run is left out", '            runs.append((f"{name} {ver}, parts 1 and 2 swapped", cmd, wrong, fail_word, False))\n', ""),
    (TOOL, "the swapped run swaps nothing", "    wrong = [swapped(lines[0], step.parts[0], step.parts[1]), lines[1]]", "    wrong = list(lines)"),
    (TOOL, "the exit code is not judged", "    return got == want and rc_fine and joined == total", "    return got == want and joined == total"),
    (TOOL, "the last line is not judged", "    return got == want and rc_fine and joined == total", "    return rc_fine and joined == total"),
    (TOOL, "the size of the joined file is not judged", "    return got == want and rc_fine and joined == total", "    return got == want and rc_fine"),
    (TOOL, "Windows' swapped run must end with an error (review 1)", '    rc_fine = rc == 0 if good or system == "windows" else rc != 0', "    rc_fine = rc == 0 if good else rc != 0"),
    (TOOL, "the summary is not written when the run cannot be done", '            report.append(f"could not run: {e}")\n', ""),
    (TOOL, "the parts stay when the run stops early (review 6)", "    finally:  # the parts and the ISO go also when the run stops early\n", "    except ZeroDivisionError:\n"),
    (TOOL, "a failure of the guide's prose is forgotten", "        ok = ok and fine", "        ok = fine"),
    (TOOL, "the parts are left on the disk", "            (work / p).unlink(missing_ok=True)", "            pass"),
    (TOOL, "the home folder is not a candidate on macOS", '        cands.append(Path.home() / "guide-join")', "        pass"),
    (TOOL, "a CRLF guide is not read", '        step, bad = parse(path.read_text(encoding="utf-8"))', '        step, bad = parse(path.read_bytes().decode("utf-8"))'),
    (TOOL, "swapped() swaps inside longer names", r'    return re.sub(r"(?<!\S)(" + re.escape(a) + "|" + re.escape(b) + r")(?!\S)"', r'    return re.sub(r"(" + re.escape(a) + "|" + re.escape(b) + r")"'),
    (TOOL, "PowerShell 7 is not tried", '            ("PowerShell 7", ["pwsh", "-NoLogo", "-NoProfile", "-Command", "-"], ["pwsh", *ver]),\n', ""),
    (TOOL, "the Mac's lines run in bash, not zsh", '    return [("zsh", ["zsh", "-s"]', '    return [("zsh", ["bash", "-s"]'),
    (TOOL, "a failed run exits 0", "            rc = 0 if run(argv[1], root, argv[2] if len(argv) == 3 else None, report) else 1", "            rc = 0 if run(argv[1], root, argv[2] if len(argv) == 3 else None, report) else 0"),
    # the workflow
    (WF, "pull requests into dev run it too", "    branches: [main]\n", ""),
    (WF, "a change of the guide does not run it", "      - docs/install-and-recovery.md\n", ""),
    (WF, "one failing system cancels the others", "      fail-fast: false", "      fail-fast: true"),
    (WF, "macOS is left out", "          - system: macos\n            runner: macos-latest\n            python: python3\n", ""),
    (WF, "the workflow may write to the repository", "permissions:\n  contents: read", "permissions:\n  contents: write"),
]


def copy(tmp: str) -> Path:
    w = Path(tmp) / "w"
    for f in COPY:
        (w / f).parent.mkdir(parents=True, exist_ok=True)
        (shutil.copytree if (REPO / f).is_dir() else shutil.copy2)(REPO / f, w / f)
    return w


def run(w: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", TEST], cwd=w, capture_output=True,
                          text=True, timeout=600)


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="tgos-mutant-") as tmp:
        r = run(copy(tmp))
        print(f"without a fault: {(r.stdout.strip().splitlines() or ['?'])[-1]}")
        if r.returncode:
            print("the copy without a fault fails: no planted fault can be judged")
            return 1
    caught = void = 0
    for f, name, a, b in MUTANTS:
        with tempfile.TemporaryDirectory(prefix="tgos-mutant-") as tmp:
            w = copy(tmp)
            p = w / f
            s = p.read_text()
            if s.count(a) != 1:
                print(f"NOT APPLIED  {name} ({s.count(a)} matches)")
                continue
            p.write_text(s.replace(a, b))
            check = [sys.executable, "-m", "py_compile", str(p)] if f.endswith(".py") else ["bash", "-n", str(p)] if f.endswith(".sh") else ["true"]
            if subprocess.run(check, capture_output=True).returncode != 0:
                void += 1
                print(f"VOID         {name} (does not compile)")
                continue
            r = run(w)
            if r.returncode:
                caught += 1
                failed = next((ln for ln in r.stdout.splitlines() if ln.startswith(("FAILED", "ERROR"))), "?")
                print(f"caught       {f}: {name}: {failed.split(' - ')[0]}")
            else:
                print(f"NOT CAUGHT   {f}: {name}")
    print(f"{caught} of {len(MUTANTS)} planted faults caught, {void} void")
    return 0 if caught == len(MUTANTS) else 1


if __name__ == "__main__":
    sys.exit(main())
