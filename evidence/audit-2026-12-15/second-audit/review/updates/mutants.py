#!/usr/bin/python3
"""Reviewer's planted faults for local/fix-updates (b8e9f8d), on a COPY of the worktree. Each must make the branch's tests fail.
    python3 -I <review>/mutants.py <worktree>
"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

SRC = Path(sys.argv[1])
RULES = "image/files/usr/share/polkit-1/rules.d/49-tgos-rpm-ostree.rules"
PROG = "image/files/usr/libexec/tgos/tgos-update-rule"
CHECK = "image/build/polkit-check.py"
BUILD = "image/build/build.sh"
MUTANTS = [
    ("rule: YES instead of AUTH_ADMIN_KEEP", RULES, "? polkit.Result.AUTH_ADMIN_KEEP :", "? polkit.Result.YES :"),
    ("rule: YES for everybody", RULES, "return subject.local && subject.active ? polkit.Result.AUTH_ADMIN_KEEP : polkit.Result.AUTH_ADMIN;", "return polkit.Result.YES;"),
    ("rule: local OR active gets keep", RULES, "subject.local && subject.active", "subject.local || subject.active"),
    ("rule: drop bootconfig", RULES, '        "org.projectatomic.rpmostree1.bootconfig",\n', ""),
    ("rule: drop rebase", RULES, '        "org.projectatomic.rpmostree1.rebase",\n', ""),
    ("rule: drop install-uninstall-packages", RULES, '        "org.projectatomic.rpmostree1.install-uninstall-packages",\n', ""),
    ("rule: drop repo-modify (last item)", RULES, '        "org.projectatomic.rpmostree1.finalize-deployment",\n        "org.projectatomic.rpmostree1.repo-modify"\n', '        "org.projectatomic.rpmostree1.finalize-deployment"\n'),
    ("rule: off by one (> 0 skips rollback)", RULES, "indexOf(action.id) >= 0", "indexOf(action.id) > 0"),
    ("rule: typo in an action id", RULES, "rpmostree1.finalize-deployment", "rpmostree1.finalize_deployment"),
    ("rule: ES6 let", RULES, "    var nextStart = [", "    let nextStart = ["),
    ("rule: ES6 includes()", RULES, "nextStart.indexOf(action.id) >= 0", "nextStart.includes(action.id)"),
    ("rule: renamed to sort after the base (zz-)", RULES, None, "rename:usr/share/polkit-1/rules.d/zz-tgos-rpm-ostree.rules"),
    ("rule: moved to /etc/polkit-1/rules.d", RULES, None, "rename:etc/polkit-1/rules.d/49-tgos-rpm-ostree.rules"),
    ("check: earlier means <= (flags itself)", CHECK, "first = f.name < OURS or", "first = f.name <= OURS or"),
    ("check: never stops", CHECK, "    return 1 if found else 0", "    return 0"),
    ("check: a link is accepted", CHECK, "not ours.is_file() or ours.is_symlink() or", "not ours.is_file() or"),
    ("build: check before the packaging hooks", BUILD, None, "move-check"),
    ("decode: errors=ignore instead of replace", PROG, 'return data.decode("utf-8", "replace")', 'return data.decode("utf-8", "ignore")'),
    ("decode: latin-1 fallback", PROG, 'return data.decode("utf-8", "replace")', 'return data.decode("latin-1")'),
    ("decode: strict, read_text outside the try", PROG, "        policy = json.loads(text_of(source))\n", "        policy = json.loads(source.read_bytes().decode())\n"),
    ("keys: compare only the size", PROG, "mine.read_bytes() == want:", "mine.stat().st_size == len(want):"),
    ("keys: an existing file counts as right", PROG, "if not mine.is_symlink() and mine.read_bytes() == want:", "if mine.exists():"),
    ("keys: follow links (link to right bytes is fine)", PROG, "if not mine.is_symlink() and mine.read_bytes() == want:", "if mine.read_bytes() == want:"),
    ("keys: compare ignoring whitespace", PROG, "mine.read_bytes() == want:", "mine.read_bytes().strip() == want.strip():"),
    ("keys: a failed write is not counted", PROG, "            log(3, f\"{name} is not the image's key and cannot be put back ({e}): updates are checked with a key that is not TGOS's\")\n            failed.append(name)\n", "            log(3, f\"{name} is not the image's key and cannot be put back ({e}): updates are checked with a key that is not TGOS's\")\n"),
    ("keys: written in place through a link", PROG, "            write(mine, want)\n", "            mine.write_bytes(want)\n"),
    ("keys: only the first key checked", PROG, "    for name in sorted({k for rule", "    for name in sorted({k for rule"),  # placeholder, replaced below
    ("main: a failed key is not an error", PROG, "        return 1 if failed else 0\n    write(POLICY", "        return 0\n    write(POLICY"),
]
TESTS = ["tests/test_audit2_updates.py", "tests/test_update_source.py"]


def plant(base, name, rel, old, new):
    f = base / rel
    text = f.read_text()
    if new.startswith("rename:"):
        target = base / "image/files" / new.split(":", 1)[1]
        target.parent.mkdir(parents=True, exist_ok=True)
        f.rename(target)
        return lambda: target.rename(f)
    if new == "move-check":
        line = 'python3 "$CTX/image/build/polkit-check.py"\n'
        t2 = text.replace(line, "").replace("# --- 7. packaging hooks", line + "# --- 7. packaging hooks")
        assert t2 != text
        f.write_text(t2)
    elif name == "keys: only the first key checked":
        old2 = 'if k}):'
        assert text.count(old2) == 1
        f.write_text(text.replace(old2, 'if k})[:1]:'))
    else:
        assert text.count(old) == 1, (name, old)
        f.write_text(text.replace(old, new))
    return lambda: f.write_text(text)


def main():
    survived = []
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp) / "repo"
        for d in ("src", "image", "data", "packaging", "tests", "tools", "lab", ".github", "release"):
            if (SRC / d).exists():
                shutil.copytree(SRC / d, base / d, ignore=shutil.ignore_patterns("__pycache__"))
        ev = "evidence/fixes/round3/review/image/r1_actors_in_image.txt"
        (base / ev).parent.mkdir(parents=True); shutil.copy(SRC / ev, base / ev)
        env = dict(os.environ, PYTHONPATH="src")
        clean = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *TESTS], cwd=base, env=env, capture_output=True, text=True)
        print("without a fault:", clean.stdout.strip().splitlines()[-1])
        for name, rel, old, new in MUTANTS:
            undo = plant(base, name, rel, old, new)
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *TESTS], cwd=base, env=env, capture_output=True, text=True)
            first = next((l for l in r.stdout.splitlines() if l.startswith("FAILED")), "")
            caught = r.returncode != 0
            print(f"{'caught  ' if caught else 'SURVIVED'} {name}: {first.split(' - ')[0][7:] if first else ''}")
            if not caught:
                survived.append(name)
            undo()
    print(f"{len(MUTANTS) - len(survived)} of {len(MUTANTS)} caught; survived: {survived}")


main()
