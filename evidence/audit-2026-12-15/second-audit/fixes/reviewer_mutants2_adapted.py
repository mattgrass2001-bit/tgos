#!/usr/bin/python3
"""Reviewer's planted faults, round 2 (local/fix-updates at 528ce63), on a COPY of the worktree. The repository is never changed.
    python3 -I review/updates/round2/mutants2.py <repo>
Group A: the first round's 28 faults (mutants.py), with the old text adapted where 528ce63 changed it.
Group B: new faults aimed at what changed in 528ce63."""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

SRC = Path(sys.argv[1])
RULES = "image/files/usr/share/polkit-1/rules.d/49-tgos-rpm-ostree.rules"
PROG = "image/files/usr/libexec/tgos/tgos-update-rule"
UNIT = "image/files/usr/lib/systemd/system/tgos-update-rule.service"
CHECK = "image/build/polkit-check.py"
BUILD = "image/build/build.sh"
CMP = "            if read_file(mine, len(want), follow=False, owned=True) == want:"
A = [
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
    ("decode: strict (adapted)", PROG, "        return data.decode(\"utf-8\")\n    except UnicodeDecodeError:", "        return data.decode(\"utf-8\")\n    except ZeroDivisionError:"),
    ("keys: compare only the size (adapted)", PROG, CMP, "            if mine.lstat().st_size == len(want) and not mine.is_symlink():"),
    ("keys: an existing file counts as right (adapted)", PROG, CMP, "            if mine.exists():"),
    ("keys: follow links (adapted)", PROG, CMP, "            if read_file(mine.resolve(), len(want)) == want:"),
    ("keys: compare ignoring whitespace (adapted)", PROG, CMP, "            if read_file(mine, MAX_KEY, follow=False).strip() == want.strip():"),
    ("keys: a failed write is not counted", PROG, "updates are checked with a key that is not TGOS's\")\n            failed.append(name)\n", "updates are checked with a key that is not TGOS's\")\n"),
    ("keys: written in place through a link", PROG, "            write(mine, want)\n", "            mine.write_bytes(want)\n"),
    ("keys: only the first key checked", PROG, 'if k}):', 'if k})[:1]:'),
    ("main: a failed key is not an error (adapted)", PROG, "    return 0 if ok and not failed else 1", "    return 0 if ok else 1"),
]
B = [
    ("B1 policy limit far too large (1<<39: a 100 GiB sparse file is read whole)", PROG, "MAX_POLICY = 1 << 20", "MAX_POLICY = 1 << 39"),
    ("B2 key limit far too large (1<<39)", PROG, "MAX_KEY = 1 << 16", "MAX_KEY = 1 << 39"),
    ("B3 no fstat check on the opened file (TOCTOU)", PROG, "        check(os.fstat(fd))\n", ""),
    ("B4 opened blocking (O_NONBLOCK dropped)", PROG, "os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC", "os.O_RDONLY | os.O_CLOEXEC"),
    ("B5 unit: Before=uupd dropped", UNIT, "Before=uupd.service uupd-manual.service\n", ""),
    ("B6 'signed' said after the policy was written", PROG, "    if ok and not written and not put and not failed:", "    if ok and not put and not failed:"),
    ("B7 policy that is not a file: left alone, unit OK", PROG, "            if source != POLICY:\n                raise\n", "            return True, False\n"),
    ("B8 policy read without following a link (a link replaced by the image's copy, other rules lost)", PROG, "    data = read_file(path, MAX_POLICY)", "    data = read_file(path, MAX_POLICY, follow=path != POLICY)"),
    ("B9 policy write failure reported as success", PROG, "        return False, False\n    if unsafe and not why:", "        return True, True\n    if unsafe and not why:"),
    ("B10 AttributeError not caught (a list at transports)", PROG, "    except (OSError, ValueError, AttributeError) as e:", "    except (OSError, ValueError) as e:"),
    ("B11 read loop: no stop at the limit (a growing file)", PROG, "            if size > limit:\n                raise NotAFile(errno.EFBIG, f\"more than {limit} bytes\", str(path))\n", ""),
    ("B12 unit timeout 3600 s", UNIT, "TimeoutStartSec=60", "TimeoutStartSec=3600"),
    ("B13 rule: upgrade gets AUTH_ADMIN only for remote, YES locally", RULES, "    var nextStart = [", "    if (action.id == \"org.projectatomic.rpmostree1.upgrade\" && subject.local) return polkit.Result.YES;\n    var nextStart = ["),
    ("B14 rule: repo-refresh YES for wheel", RULES, "    var nextStart = [", "    if (action.id == \"org.projectatomic.rpmostree1.repo-refresh\" && subject.isInGroup(\"wheel\")) return polkit.Result.YES;\n    var nextStart = ["),
]
TESTS = ["tests/test_audit2_updates.py", "tests/test_update_source.py", "tests/test_audit2_updates_review.py", "tests/test_audit2_updates_review2.py"]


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
    else:
        assert text.count(old) == 1, (name, old)
        f.write_text(text.replace(old, new))
    return lambda: f.write_text(text)


def main():
    survived = []
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp) / "repo"
        for d in ("src", "image", "data", "packaging", "tests", "tools", "lab", ".github", "release", "docs"):
            if (SRC / d).exists():
                shutil.copytree(SRC / d, base / d, ignore=shutil.ignore_patterns("__pycache__"), symlinks=True)
        ev = "evidence/fixes/round3/review/image/r1_actors_in_image.txt"
        (base / ev).parent.mkdir(parents=True); shutil.copy(SRC / ev, base / ev)
        env = dict(os.environ, PYTHONPATH="src")
        clean = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *TESTS], cwd=base, env=env, capture_output=True, text=True)
        print("without a fault:", clean.stdout.strip().splitlines()[-1])
        for group, items in (("A (first round, adapted)", A), ("B (new, aimed at 528ce63)", B)):
            print("---", group)
            for name, rel, old, new in items:
                undo = plant(base, name, rel, old, new)
                r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *TESTS], cwd=base, env=env, capture_output=True, text=True, timeout=600)
                first = next((l for l in r.stdout.splitlines() if l.startswith("FAILED")), "")
                caught = r.returncode != 0
                print(f"{'caught  ' if caught else 'SURVIVED'} {name}: {first.split(' - ')[0][7:] if first else ''}", flush=True)
                if not caught:
                    survived.append(name)
                undo()
    n = len(A) + len(B)
    print(f"{n - len(survived)} of {n} caught; survived: {survived}")


main()
