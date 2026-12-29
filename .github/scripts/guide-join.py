#!/usr/bin/env python3
"""guide-join.py - runs the guide's own lines that join and check the published installer ISO, on the system they are for (E-271).

The guide (docs/install-and-recovery.md, section 2, step 1 "Download, join and check the file") tells people on Windows, Linux and
macOS how to join the parts of the ISO that a release serves and how to check the result against the SHA-256 written in the guide.
This script reads that step, not a copy of it: the release from the step's link, the ISO's name and SHA-256 from its prose, each
system's two lines from the fenced block under "**On Windows:**", "**On Linux:**" or "**On macOS:**", and what the second line
"must print". .github/workflows/guide-join.yml runs it on GitHub's Windows, Linux and macOS machines.

  guide-join.py check [ROOT]              read the step and release/ only, no network: are they consistent?
  guide-join.py run windows|linux|macos [DIR]
                                          download the release's parts (without signing in) into DIR, or into the candidate
                                          folder with the most free space, and type that system's lines there into its shell's
                                          standard input (not an interactive window): Windows PowerShell 5.1 and PowerShell 7 on
                                          Windows, bash on Linux, zsh (macOS's own shell) on macOS. Each shell gets them once more
                                          with parts 1 and 2 swapped, and then the check must fail.

It never runs anything from the ISO. Exit codes: 0 as the guide says, 1 not as the guide says (or the step is inconsistent),
2 wrong use, or the run could not be done (download, free space, a missing program).
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

GUIDE = "docs/install-and-recovery.md"
STEP = re.compile(r"^1\. \*\*Download, join and check the file\.\*\*.*?(?=^2\. \*\*)", re.M | re.S)
SYSTEMS = {"windows": "Windows", "linux": "Linux", "macos": "macOS"}
WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
UA = {"User-Agent": "tgos-guide-join"}


class Unusable(Exception):
    """The run could not be done; says nothing about the guide (exit 2)."""


@dataclasses.dataclass
class Step:
    text: str
    version: str
    iso: str
    repo: str
    tag: str
    sha: str
    parts: list[str]
    blocks: dict[str, list[str]]  # system -> its lines
    expect: dict[str, str]  # system -> what the last line must print


def parse(guide: str) -> tuple[Step | None, list[str]]:
    """Read the step. Returns it and its problems; the step is None when it cannot be read at all."""
    m = STEP.search(guide)
    if not m:
        return None, [f'{GUIDE} has no step "1. **Download, join and check the file.**" followed by a step 2']
    text = m.group(0)
    bad: list[str] = []

    def one(pattern: str, what: str, flags: int = 0) -> re.Match[str] | None:
        found = list(re.finditer(pattern, text, flags))
        if len(found) != 1:
            bad.append(f"the step names {what} {len(found)} times, not once")
            return None
        return found[0]

    name = one(r"The ISO of (\d+\.\d+\.\d+) is `([^`\s]+\.iso)`", "the ISO")
    link = one(r"\]\(https://github\.com/([\w.-]+/[\w.-]+)/releases/tag/(v[\w.-]+)\)", "a release")
    sha = one(r"SHA-256 written here, `([0-9a-f]{64})`", "the SHA-256")
    if not (name and link and sha):
        return None, bad
    version, iso = name.groups()
    repo, tag = link.groups()
    if tag != f"v{version}":
        bad.append(f"the step is about {version}, but links the release {tag}")

    # The parts the prose lists: `NAME.part1`, `.part2` and `.part3`; every "<number word> parts" must say as many.
    listed = re.search(r"`" + re.escape(iso) + r"\.part1`((?:, `\.part\d+`)*) and `\.part(\d+)`", text)
    if not listed:
        bad.append(f"the step does not list the parts as `{iso}.part1`, ... and `.partN`")
        return None, bad
    middle = [int(x) for x in re.findall(r"\.part(\d+)", listed.group(1))]
    n = int(listed.group(2))
    if [1, *middle, n] != list(range(1, n + 1)):
        bad.append(f"the step lists the parts 1, {', '.join(map(str, middle))} and {n}, not 1 to {n} in order")
    parts = [f"{iso}.part{i}" for i in range(1, n + 1)]
    for word in re.findall(r"\b(" + "|".join(WORDS) + r") parts\b", text) if n < len(WORDS) else []:
        if word != WORDS[n]:
            bad.append(f'the step says "{word} parts" but lists {n}')

    blocks: dict[str, list[str]] = {}
    expect: dict[str, str] = {}
    heads = list(re.finditer(r"^ *- \*\*On (Windows|Linux|macOS):\*\*", text, re.M))
    for system, label in SYSTEMS.items():
        mine = [h for h in heads if h.group(1) == label]
        if len(mine) != 1:
            bad.append(f'the step has {len(mine)} bullets "**On {label}:**", not one')
            continue
        start = mine[0].start()
        later = [h.start() for h in heads if h.start() > start]
        bullet = text[start : later[0] if later else len(text)]
        fence = re.search(r"^( *)```(\w+)\n(.*?)^\1```", bullet, re.M | re.S)
        if not fence:
            bad.append(f"the bullet for {label} has no fenced block")
            continue
        lines = [ln[len(fence.group(1)) :] if ln.startswith(fence.group(1)) else ln for ln in fence.group(3).splitlines()]
        lines = [ln for ln in lines if ln.strip()]
        blocks[system] = lines
        must = re.findall(r"must print `([^`]+)`", bullet[: fence.start()] + bullet[fence.end() :])
        if len(must) != 1:
            bad.append(f'the bullet for {label} says {len(must)} times what the check "must print", not once')
        else:
            expect[system] = must[0]
        want = "True" if system == "windows" else f"{iso}: OK"
        if must and must[0] != want:
            bad.append(f"the bullet for {label} says the check must print `{must[0]}`; it prints `{want}` when all is well")
        if len(lines) != 2:
            bad.append(f"the block for {label} has {len(lines)} lines, not two (join, then check)")
            continue
        join, check = lines
        tokens = join.split()
        got = [t for t in tokens if re.fullmatch(re.escape(iso) + r"\.part\d+", t)]
        if got != parts:
            bad.append(f"the join line for {label} names the parts {got}, not {parts} in this order")
        if not tokens or tokens[-1] != iso:
            bad.append(f"the join line for {label} does not end with the ISO's name {iso}")
        if sha.group(1) not in check.lower() or iso not in check:
            bad.append(f"the check line for {label} does not compare {iso} with the SHA-256 of the step")
    return Step(text, version, iso, repo, tag, sha.group(1), parts, blocks, expect), bad


def check(root: Path) -> tuple[Step | None, list[str]]:
    """The step, and its problems, release/'s checksum file included."""
    path = root / GUIDE
    try:
        step, bad = parse(path.read_text(encoding="utf-8"))
    except OSError as e:
        raise Unusable(f"cannot read {path}: {e}") from e
    if step:
        rel = root / "release" / f"{step.iso}.sha256"
        try:
            fields = rel.read_text(encoding="utf-8").split()
        except OSError:
            bad.append(f"release/{step.iso}.sha256 is missing")
        else:
            if fields != [step.sha, step.iso]:
                bad.append(f"release/{step.iso}.sha256 says {' '.join(fields)!r}, the step says {step.sha} for {step.iso}")
    return step, bad


def release_assets(repo: str, tag: str) -> list[dict]:
    """The release's files as GitHub's API lists them (name, size, digest, browser_download_url)."""
    head = dict(UA, Accept="application/vnd.github+json")
    if os.environ.get("GITHUB_TOKEN"):  # only against the API's limit for anonymous calls; the downloads are anonymous
        head["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    req = urllib.request.Request(f"https://api.github.com/repos/{repo}/releases/tags/{tag}", headers=head)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)["assets"]
    except Exception as e:  # noqa: BLE001 - any failure here means the run cannot be done
        raise Unusable(f"cannot read the release {tag} of {repo}: {e}") from e


TRIES, PAUSE = 3, 20  # on 2026-12-23 one download on Linux stood still for two minutes, and the run ended without a second try


def download(asset: dict, dest: Path) -> str:
    """Download one file as anybody would, without signing in. Returns its SHA-256. Each new try begins from the start of the file."""
    for left in reversed(range(TRIES)):
        h, size = hashlib.sha256(), 0
        req = urllib.request.Request(asset["browser_download_url"], headers=UA)
        try:
            with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:
                while chunk := r.read(8 << 20):
                    f.write(chunk)
                    h.update(chunk)
                    size += len(chunk)
            if size == asset["size"]:
                return h.hexdigest()
            why = f"{asset['name']}: {size} bytes downloaded, the release says {asset['size']}"
        except Exception as e:  # noqa: BLE001
            why = f"cannot download {asset['name']}: {e}"
        if left:
            print(f"{why}; tried again in {PAUSE} s", flush=True)
            time.sleep(PAUSE)
    raise Unusable(why)


def shells(system: str) -> list[tuple[str, list[str], list[str]]]:
    """(name, command that reads typed lines from stdin, command that prints its version) for each shell to try."""
    if system == "windows":
        ver = ["-NoLogo", "-NoProfile", "-Command", "$PSVersionTable.PSVersion.ToString()"]
        return [
            ("Windows PowerShell", ["powershell", "-NoLogo", "-NoProfile", "-Command", "-"], ["powershell", *ver]),
            ("PowerShell 7", ["pwsh", "-NoLogo", "-NoProfile", "-Command", "-"], ["pwsh", *ver]),
        ]
    if system == "linux":
        return [("bash", ["bash", "-s"], ["bash", "-c", "echo $BASH_VERSION"])]
    return [("zsh", ["zsh", "-s"], ["zsh", "-c", "echo $ZSH_VERSION"])]


def type_lines(cmd: list[str], lines: list[str], cwd: Path) -> tuple[int, str, str]:
    try:
        p = subprocess.run(cmd, input="\n".join(lines) + "\n\n", cwd=cwd, capture_output=True, text=True, timeout=1200)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Unusable(f"cannot run {cmd[0]}: {e}") from e
    return p.returncode, p.stdout, p.stderr


def last_line(out: str) -> str:
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    return lines[-1] if lines else ""


def as_expected(system: str, good: bool, want: str, got: str, rc: int, joined: int, total: int) -> bool:
    """Judge one run. The lines must have joined the whole file and printed what was wanted last. The exit code: 0 for the guide's
    lines; for swapped parts not 0 on Linux and macOS (sha256sum -c and shasum -c fail), but 0 on Windows, where `-eq` prints
    False and PowerShell ends well (its exit code follows $?, which a False value leaves true)."""
    rc_fine = rc == 0 if good or system == "windows" else rc != 0
    return got == want and rc_fine and joined == total


def within(text: str, value: float) -> bool:
    """Does a number as printed (6.21, 6.3, 7) round from value? Half a unit of its last digit either way."""
    decimals = len(text.split(".")[1]) if "." in text else 0
    return abs(float(text) - value) <= 0.5 * 10**-decimals + 1e-9


def swapped(line: str, a: str, b: str) -> str:
    """The line with the whole words a and b exchanged."""
    return re.sub(r"(?<!\S)(" + re.escape(a) + "|" + re.escape(b) + r")(?!\S)", lambda m: b if m.group(1) == a else a, line)


def pick_folder(given: str | None, system: str) -> Path:
    if given:
        Path(given).mkdir(parents=True, exist_ok=True)
        return Path(given)
    cands = [Path(os.environ.get("RUNNER_TEMP") or tempfile.gettempdir()) / "guide-join"]
    if system == "windows":  # RUNNER_TEMP is on GitHub's temporary drive D:, which can be the smaller one
        cands += [Path(f"{d}:\\guide-join") for d in "CD" if os.path.isdir(f"{d}:\\")]
    if system == "macos":
        cands.append(Path.home() / "guide-join")
    if system == "linux":
        cands.append(Path("/mnt/guide-join"))
    usable = []
    for c in cands:
        try:
            c.mkdir(parents=True, exist_ok=True)
            usable.append((shutil.disk_usage(c).free, c))
        except OSError:
            continue
    if not usable:
        raise Unusable("no folder to download into")
    for free, c in usable:
        print(f"folder {c}: {free / 1e9:.1f} GB free")
    return max(usable)[1]


def run(system: str, root: Path, folder: str | None, report: list[str]) -> bool:
    def say(s: str) -> None:
        print(s, flush=True)
        report.append(s)

    step, bad = check(root)
    for b in bad:
        say(f"NOT AS THE GUIDE SAYS: {b}")
    if not step or bad or system not in step.blocks:
        return False
    say(f"guide: {GUIDE} at this checkout, step 1 of section 2; release {step.repo} {step.tag}; {step.iso}, "
        f"{len(step.parts)} parts, SHA-256 {step.sha}")
    say(f"system: {platform.platform()} ({platform.machine()})")

    # The release must serve exactly these parts; their sizes must fit the step's prose.
    assets = {a["name"]: a for a in release_assets(step.repo, step.tag)}
    served = sorted(a for a in assets if a.startswith(step.iso + ".part"))
    if sorted(step.parts) != served:
        say(f"NOT AS THE GUIDE SAYS: the release serves the parts {served}, the step names {step.parts}")
        return False
    total = sum(assets[p]["size"] for p in step.parts)
    ok = True
    size = re.search(r"`" + re.escape(step.iso) + r"` \(([\d.]+) GB;", step.text)
    if not size or not within(size.group(1), total / 1e9):
        say(f"NOT AS THE GUIDE SAYS: the parts hold {total:,} bytes ({total / 1e9:.2f} GB); the step says "
            f"{size.group(1) + ' GB' if size else 'no size'}")
        ok = False
    room = re.search(r"Joining needs about ([\d.]+) GB", step.text)
    if not room or float(room.group(1)) * 1e9 < 2 * total:
        say(f"NOT AS THE GUIDE SAYS: joining needs {2 * total / 1e9:.2f} GB (parts and ISO); the step says "
            f"{room.group(1) + ' GB' if room else 'nothing'}")
        ok = False

    work = pick_folder(folder, system)
    free = shutil.disk_usage(work).free
    if free < 2 * total + (512 << 20):
        raise Unusable(f"{work} has {free / 1e9:.1f} GB free; the parts and the ISO need {2 * total / 1e9:.1f} GB")
    say(f"folder: {work} (lines typed into each shell's standard input, not an interactive window)")
    iso = work / step.iso
    lines = step.blocks[system]
    wrong = [swapped(lines[0], step.parts[0], step.parts[1]), lines[1]]
    fail_word = "False" if system == "windows" else f"{step.iso}: FAILED"
    try:
        for p in step.parts:
            got = download(assets[p], work / p)
            digest = assets[p].get("digest") or ""
            if digest and digest != f"sha256:{got}":
                raise Unusable(f"{p}: downloaded SHA-256 {got}, GitHub's digest {digest}")
            say(f"downloaded {p}: {assets[p]['size']:,} bytes, SHA-256 {got}" + (" (equal to GitHub's digest)" if digest else ""))
        runs = []
        for name, cmd, vcmd in shells(system):
            if not shutil.which(cmd[0]):
                raise Unusable(f"{cmd[0]} is not installed here")
            ver = last_line(subprocess.run(vcmd, capture_output=True, text=True, timeout=120).stdout)
            runs.append((f"{name} {ver}", cmd, lines, step.expect[system], True))
            runs.append((f"{name} {ver}, parts 1 and 2 swapped", cmd, wrong, fail_word, False))
        for label, cmd, typed, want, good in runs:
            iso.unlink(missing_ok=True)
            rc, out, err = type_lines(cmd, typed, work)
            got = last_line(out)
            joined = iso.stat().st_size if iso.exists() else -1
            fine = as_expected(system, good, want, got, rc, joined, total)
            say(f"{'as expected' if fine else 'NOT AS EXPECTED'}: {label}: last line {got!r} (expected {want!r}), "
                f"exit {rc}, joined file {joined:,} bytes")
            for ln in (out + err).splitlines():
                print(f"    | {ln}")
            ok = ok and fine
    finally:  # the parts and the ISO go also when the run stops early
        iso.unlink(missing_ok=True)
        for p in step.parts:
            (work / p).unlink(missing_ok=True)
    say(f"result: {'AS THE GUIDE SAYS' if ok else 'NOT AS THE GUIDE SAYS'} on {SYSTEMS[system]}")
    return ok


def main(argv: list[str], root: Path | None = None) -> int:
    root = root or Path(__file__).resolve().parents[2]
    if len(argv) >= 1 and argv[0] == "check" and len(argv) <= 2:
        try:
            step, bad = check(Path(argv[1]) if len(argv) == 2 else root)
        except Unusable as e:
            print(f"cannot check: {e}", file=sys.stderr)
            return 2
        for b in bad:
            print(f"NOT CONSISTENT: {b}")
        if step and not bad:
            print(f"consistent: {step.iso}, {len(step.parts)} parts, release {step.tag}, lines for {', '.join(SYSTEMS.values())}")
        return 1 if bad else 0
    if len(argv) in (2, 3) and argv[0] == "run" and argv[1] in SYSTEMS:
        report: list[str] = []
        try:
            rc = 0 if run(argv[1], root, argv[2] if len(argv) == 3 else None, report) else 1
        except Unusable as e:
            print(f"cannot run: {e}", file=sys.stderr)
            report.append(f"could not run: {e}")
            rc = 2
        summary = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary:
            with open(summary, "a", encoding="utf-8") as f:
                f.write("\n".join(f"- {r}" for r in report) + "\n")
        return rc
    print(__doc__.split("\n\n")[2], file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
