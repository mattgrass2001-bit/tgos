#!/usr/bin/env python3
"""Runs `make` of tools/update-keys.py many times with test keys and answers drawn at random, and asks one question: when it says "Done", are both copies good?

  python3 evidence/update-keys/tools/random_answers.py [RUNS [WORKERS]]     (from the repository's root; needs pytest and cryptography)

Each run has its own mixture of wrong, early, empty and repeated answers, passphrases of papers that count for nothing anymore, a passphrase cut in half or pasted, Ctrl and C, Ctrl and D, a key file that breaks on the
stick, and a `gh` that does not answer or cannot send the key. The number of the run is the seed, so every run can be repeated. Three of four take `--one-stick`. The sticks are folders, the terminal and GitHub are the
ones of tests/test_update_keys.py: no real key, stick or secret. Level: UNIT.

After "Done." the safe copy and the working stick have to open with the last paper that was shown for each, hold the private halves of the keys in update-keys.json, and nothing else, and the working stick has that file, too. After any other end there must be
no update-keys.json. In no run may TGOS_SIGNING_KEY change or the developer key stay on the PC.
"""
import builtins
import collections
import concurrent.futures
import contextlib
import hashlib
import io
import json
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tests"))
from test_update_keys import World, uk  # noqa: E402

PAPER = r"passphrase of the {} .*?\n {{6}}(\S+)\n"


def one_run(seed):
    """(how it ended, what was wrong with it or None)"""
    rnd = random.Random(seed)
    with tempfile.TemporaryDirectory() as folder, pytest.MonkeyPatch.context() as patch, contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        place = Path(folder)
        world = World(place, patch)
        one = rnd.random() < .75
        if one:
            world.sticks[:] = [world.sticks[1]]
        world.choices = list(world.sticks) * 40
        wrong, gh_sends, gh_answers = rnd.choice([0, .1, .25, .4]), rnd.random() < .5, rnd.random() < .7
        if rnd.random() < .3:
            world.secrets["TGOS_DEV_SIGNING_KEY"] = "2026-12-20T10:00:00Z"
        sent, untrue, asked = [], [], [0]
        program_of_the_tests = world.program

        def program(args, **more):
            if args[:3] == ["gh", "secret", "list"] and (rnd.random() < .85) != gh_answers:
                return subprocess.CompletedProcess(args, 1, "", "no answer")
            if args[:3] == ["gh", "secret", "set"]:
                if not gh_sends:
                    return subprocess.CompletedProcess(args, 1, b"", b"no")
                sent.append(more["input"])
            return program_of_the_tests(args, **more)

        def said():
            return "\n".join(world.said)

        def answer(question):
            asked[0] += 1
            if asked[0] > 260:
                raise EOFError
            if rnd.random() < wrong:
                papers = [p for p in re.findall(r"\n {6}(\S+)\n", said()) if len(p) == 24]
                text = rnd.choice(["", "", "new", "yes", "no", "1", "2", "9", "y", "n", "skip", "replace", "Ctrl and C", "Ctrl and D", "a paper", "a paper", "half a paper", "pasted"])
                if text.startswith("Ctrl"):
                    if rnd.random() < .15:
                        raise KeyboardInterrupt if text.endswith("C") else EOFError
                    text = ""
                if text.endswith("a paper"):
                    text = rnd.choice(papers or [""])[:11 if text.startswith("half") else 24]
                if text == "pasted":
                    text = f"\033[200~{papers[-1] if papers else ''}\033[201~"
                if "Look at the page" in question and text in ("yes", "y"):
                    untrue.append(question)
                return text
            if "when GitHub has it" in question or "The file is then deleted" in question:
                if rnd.random() < .8:       # by hand, from the file that the program names
                    page = [t for t in world.said if "By hand" in t][-1]
                    sent.append(Path(re.search(r"\n\s+(/\S+developer-key-for-github-\S+\.txt)", page)[1]).read_bytes())
                    world.secrets["TGOS_DEV_SIGNING_KEY"] = f"2026-12-29T10:{asked[0] // 60:02d}:{asked[0] % 60:02d}Z"
                return ""
            if "Look at the page" in question:
                return "yes" if sent else "no"
            if "Do you see the name" in question or "not in the list" in question:
                return "yes"
            if "Type it from" in question and rnd.random() < wrong / 2:
                return "0000-1111-2222-3333-4444"
            if which := re.search(r"Passphrase of the (?:NEW )?(\w+) (?:stick|copy)", question):
                world.papers[which[1]] = re.findall(PAPER.format(which[1].upper()), said(), re.S)[-1]
            return world.answer(question)

        def sleep(seconds):
            clock[0] += seconds * 20
            world.time_passes(seconds)

        clock = [1000.0]
        patch.setattr(uk.subprocess, "run", program)
        patch.setattr(builtins, "input", answer)
        patch.setattr(uk.time, "sleep", sleep)
        patch.setattr(uk.time, "monotonic", lambda: clock[0])
        if rnd.random() < .2:
            world.damage = lambda d: (d / "main.key").write_bytes(b"") if (d / "main.key").exists() and rnd.random() < .5 else None
        first = world.secrets["TGOS_SIGNING_KEY"]
        ended = uk.main(["make", "--out", str(place), *(["--one-stick"] if one else [])])
        public, done = place / "update-keys.json", "Done." in said()
        if world.secrets["TGOS_SIGNING_KEY"] != first:
            return "?", "TGOS_SIGNING_KEY changed"
        if list(place.glob("**/developer-key*")):
            return "?", "the developer key stayed on the PC"
        if ended:
            return "stopped", "it stopped, and update-keys.json is there" if public.exists() or done else None
        if not done:
            return "?", "it ended well without saying so"
        doc = json.loads(public.read_text())["public"]
        papers = {name: uk.as_written(re.findall(PAPER.format(name.upper()), said(), re.S)[-1]) for name in ("safe", "working")}
        working = uk.Stick(world.sticks[-1] / uk.FOLDER)
        if one:
            file = place / uk.file_name(working.about["safe_file"])
            file.write_bytes(world.cloud)
            safe = uk.safe_file(file, working.about["safe_file"])
        else:
            safe = uk.Stick(world.sticks[0] / uk.FOLDER)
        for copy, name, holds in ((working, "working", ("main",)), (safe, "safe", ("main", "spare"))):
            if copy.public != doc or {n: uk.public_text(k) for n, k in copy.open(papers[name]).items()} != {n: doc[n] for n in holds}:
                return "done", f"the {name} copy is not good"
            if copy is working and json.loads((copy.folder / public.name).read_text()) != json.loads(public.read_text()):
                return "done", "the stick does not have the public halves"
        if not sent:
            return "done, and GitHub has no developer key, because a wrong \"yes\" said so", None if untrue else "GitHub has no developer key, and nobody said that it has one"
        passphrase, key = sent[-1].decode().split("\n", 1)
        key = uk.open_cosign("\n".join(line for line in key.splitlines() if "-----" not in line).encode(), passphrase.encode())
        if uk.public_text(key) == doc["developer"]:
            return "done", None
        return "done, and GitHub has an earlier developer key, because a wrong \"yes\" said so", None if untrue else "GitHub's developer key is not the published one"


def tried(seed):
    try:
        return seed, *one_run(seed)
    except BaseException as e:  # noqa: BLE001 - whatever it is, the run and its number belong on the list
        return seed, "?", f"{type(e).__name__}: {e}"


if __name__ == "__main__":
    runs, workers = int((sys.argv[1:2] or ["1000"])[0]), int((sys.argv[2:3] or ["4"])[0])
    with concurrent.futures.ProcessPoolExecutor(workers) as pool:
        results = list(pool.map(tried, range(runs), chunksize=10))
    print(f"tools/update-keys.py, SHA-256 {hashlib.sha256((ROOT / 'tools/update-keys.py').read_bytes()).hexdigest()}, `make` with test keys, runs 0 to {runs - 1}")
    for how, number in collections.Counter(how for _, how, _ in results).most_common():
        print(f"{number:6} {how}")
    bad = [(seed, wrong) for seed, _, wrong in results if wrong]
    for seed, wrong in bad[:20]:
        print(f"NOT AS IT SHOULD BE, run {seed}: {wrong}")
    print(f"\nTHE END: {len(bad)} runs are not as they should be" if bad else "\nTHE END: after every \"Done\" both copies are good")
    sys.exit(bool(bad))
