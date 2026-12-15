#!/usr/bin/python3
"""Planted faults for the third round of E-152 (the answers to RU2-1, RU2-2, RU2-3): each non-equivalent fault must make the update tests fail.

This is updates_mutants_round2.py with a fourth group and one more test file. The fourth group has the second review's 14 faults of group B
(review/updates/round2/mutants2.py, B3, B4, B6, B8 and B10 survived the tests of the second round) and 12 new faults for RU2-1 and RU2-2. B11
(the read loop without the stop at the limit) is equivalent here: it differs only when a file grows during the read, a race that no test makes. The
explicit link check of `writable_by_others()` is equivalent on Linux too (lstat shows a link as mode 0777, so the mode check finds it). Both are planted
and reported, and not counted as survivors.

The text below is that of round 2.

Planted faults for the review round of E-152 (RU-1, RU-2, RU-3): each must make the update tests fail.

Three groups, one fault at a time:
  * the reviewer's 28 faults (review/updates/mutants.py), with the old text adapted where this round changed the code (marked "adapted");
  * the 25 faults of the first round (updates_mutants.py), adapted in the same way; "upgrade asks too" is now the fix, so its place is
    taken by "reload-daemon asks too";
  * new faults for this round. Not planted, because they are equivalent here: the check before the open alone (O_NONBLOCK and the check
    of the open file remain), the st_size check alone (the read stops at the limit + 1 byte), O_NOFOLLOW alone (the lstat before the
    open remains; only a race differs). Not planted because the test would read a terabyte: no size limit at all.
Copies the repository's src, image, data, packaging, tests and the one evidence file the tests read into a temporary folder, plants
each fault there, and runs the three test files with -x. The repository itself is never changed.
    python3 -I evidence/audit-2026-12-15/second-audit/fixes/updates_mutants_round3.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
RULES = "image/files/usr/share/polkit-1/rules.d/49-tgos-rpm-ostree.rules"
PROG = "image/files/usr/libexec/tgos/tgos-update-rule"
UNIT = "image/files/usr/lib/systemd/system/tgos-update-rule.service"
CHECK = "image/build/polkit-check.py"
BUILD = "image/build/build.sh"
TMPFILES = "image/files/usr/lib/tmpfiles.d/tgos-uupd-lock.conf"
TESTS = ["tests/test_audit2_updates.py", "tests/test_audit2_updates_review.py", "tests/test_audit2_updates_review2.py", "tests/test_update_source.py"]
EQUIVALENT = {"B11 read loop without the stop at the limit (a file that grows during the read)",
              # lstat of a link always shows mode 0777 on Linux, so the mode check finds every link; the explicit check is for a file system that shows another mode
              "RU2-1 the link check is dropped (lstat shows it)"}
KEY_COMPARE = "            if read_file(mine, len(want), follow=False, owned=True) == want:"
MAIN_RETURN = "    return 0 if ok and not failed else 1\n"
FAILED_LOG = "            log(3, f\"{name} is not the image's key and cannot be put back ({e}): updates are checked with a key that is not TGOS's\")\n"
# (group, name, file, [(old, new), ...]); old None: a special change named by new
REVIEWER = [
    ("rule: YES instead of AUTH_ADMIN_KEEP", RULES, [("? polkit.Result.AUTH_ADMIN_KEEP :", "? polkit.Result.YES :")]),
    ("rule: YES for everybody", RULES, [("return subject.local && subject.active ? polkit.Result.AUTH_ADMIN_KEEP : polkit.Result.AUTH_ADMIN;", "return polkit.Result.YES;")]),
    ("rule: local OR active gets keep", RULES, [("subject.local && subject.active", "subject.local || subject.active")]),
    ("rule: drop bootconfig", RULES, [('        "org.projectatomic.rpmostree1.bootconfig",\n', "")]),
    ("rule: drop rebase", RULES, [('        "org.projectatomic.rpmostree1.rebase",\n', "")]),
    ("rule: drop install-uninstall-packages", RULES, [('        "org.projectatomic.rpmostree1.install-uninstall-packages",\n', "")]),
    ("rule: drop repo-modify (last item)", RULES, [('        "org.projectatomic.rpmostree1.finalize-deployment",\n        "org.projectatomic.rpmostree1.repo-modify"\n',
                                                    '        "org.projectatomic.rpmostree1.finalize-deployment"\n')]),
    ("rule: off by one (> 0 skips rollback)", RULES, [("indexOf(action.id) >= 0", "indexOf(action.id) > 0")]),
    ("rule: typo in an action id", RULES, [("rpmostree1.finalize-deployment", "rpmostree1.finalize_deployment")]),
    ("rule: ES6 let", RULES, [("    var nextStart = [", "    let nextStart = [")]),
    ("rule: ES6 includes()", RULES, [("nextStart.indexOf(action.id) >= 0", "nextStart.includes(action.id)")]),
    ("rule: renamed to sort after the base (zz-)", RULES, [(None, "rename:usr/share/polkit-1/rules.d/zz-tgos-rpm-ostree.rules")]),
    ("rule: moved to /etc/polkit-1/rules.d", RULES, [(None, "rename:etc/polkit-1/rules.d/49-tgos-rpm-ostree.rules")]),
    ("check: earlier means <= (flags itself)", CHECK, [("first = f.name < OURS or", "first = f.name <= OURS or")]),
    ("check: never stops", CHECK, [("    return 1 if found else 0", "    return 0")]),
    ("check: a link is accepted", CHECK, [("not ours.is_file() or ours.is_symlink() or", "not ours.is_file() or")]),
    ("build: check before the packaging hooks", BUILD, [(None, "move-check")]),
    ("decode: errors=ignore instead of replace", PROG, [('return data.decode("utf-8", "replace")', 'return data.decode("utf-8", "ignore")')]),
    ("decode: latin-1 fallback", PROG, [('return data.decode("utf-8", "replace")', 'return data.decode("latin-1")')]),
    ("decode: strict, read outside the guard (adapted)", PROG, [("        policy = json.loads(text)\n", "        policy = json.loads(source.read_bytes().decode())\n")]),
    ("keys: compare only the size (adapted)", PROG, [(KEY_COMPARE, "            if os.lstat(mine).st_size == len(want):")]),
    ("keys: an existing file counts as right (adapted)", PROG, [(KEY_COMPARE, "            if mine.exists():")]),
    ("keys: follow links (link to right bytes is fine) (adapted)", PROG, [(KEY_COMPARE, "            if read_file(mine, len(want)) == want:")]),
    ("keys: compare ignoring whitespace (adapted)", PROG, [(KEY_COMPARE, "            if read_file(mine, len(want) + 64, follow=False).strip() == want.strip():")]),
    ("keys: a failed write is not counted", PROG, [(FAILED_LOG + "            failed.append(name)\n", FAILED_LOG)]),
    ("keys: written in place through a link", PROG, [("            write(mine, want)\n", "            mine.write_bytes(want)\n")]),
    ("keys: only the first key checked", PROG, [("if k}):", "if k})[:1]:")]),
    ("main: a failed key is not an error (adapted)", PROG, [(MAIN_RETURN, "    return 0 if ok else 1\n")]),
]
FIRST_ROUND = [
    ("U-1 rollback left out of the rule", RULES, [('        "org.projectatomic.rpmostree1.rollback",\n', "")]),
    ("U-1 cleanup left out of the rule", RULES, [('        "org.projectatomic.rpmostree1.cleanup",\n', "")]),
    ("U-1 cancel left out of the rule", RULES, [('        "org.projectatomic.rpmostree1.cancel",\n', "")]),
    ("U-1 deploy left out of the rule", RULES, [('        "org.projectatomic.rpmostree1.deploy",\n', "")]),
    ("U-1 reload-daemon asks too (replaces 'upgrade asks too')", RULES, [('"org.projectatomic.rpmostree1.rollback",', '"org.projectatomic.rpmostree1.rollback", "org.projectatomic.rpmostree1.reload-daemon",')]),
    ("U-1 client-management asks too", RULES, [('"org.projectatomic.rpmostree1.rollback",', '"org.projectatomic.rpmostree1.rollback", "org.projectatomic.rpmostree1.client-management",')]),
    ("U-1 AUTH_SELF_KEEP instead of an administrator", RULES, [("polkit.Result.AUTH_ADMIN_KEEP :", "polkit.Result.AUTH_SELF_KEEP :")]),
    ("U-1 kept also for remote sessions", RULES, [(": polkit.Result.AUTH_ADMIN;", ": polkit.Result.AUTH_ADMIN_KEEP;")]),
    ("U-1 an arrow function (duktape cannot run it)", RULES, [("polkit.addRule(function(action, subject) {", "polkit.addRule((action, subject) => {")]),
    ("U-1 the file sorts after the base's", RULES, [(None, "rename:usr/share/polkit-1/rules.d/rpm-ostree-tgos.rules")]),
    ("U-1 build makes existing folders 0755 again", BUILD, [('  [[ -d "/$d" ]] || install -d -m 0755 "/$d"; done', '  install -d -m 0755 "/$d"; done')]),
    ("U-1 build does not run the check", BUILD, [('python3 "$CTX/image/build/polkit-check.py"\n', "")]),
    ("U-1 check ignores /etc", CHECK, [('DIRS = ("etc/polkit-1/rules.d", ', 'DIRS = (')]),
    ("U-1 check ignores a file of the same name in /etc", CHECK, [("or (f.name == OURS and d != HOME)", "")]),
    ("U-1 check ignores the mode", CHECK, [("or ours.stat().st_mode & 0o7777 != 0o644", "")]),
    ("U-2 strict decoding again", PROG, [('return data.decode("utf-8", "replace")', 'return data.decode("utf-8")')]),
    ("U-2 no word in the journal", PROG, [('        log(4, f"{path} has bytes that are not UTF-8: read as the container tools read them, as U+FFFD")\n', "")]),
    ("U-2 decoding errors make the file unreadable", PROG, [('return data.decode("utf-8", "replace")', 'raise ValueError("not UTF-8")')]),
    ("U-3 keys not checked (adapted)", PROG, [("        put, failed = keys(rules)\n", "        put, failed = [], []\n")]),
    ("U-3 a link counts as right (adapted)", PROG, [(KEY_COMPARE, "            if read_file(mine, len(want)) == want:")]),
    ("U-3 a missing image copy is ignored (adapted)", PROG, [('is not checked")\n            failed.append(name)\n            continue\n', 'is not checked")\n            continue\n')]),
    ("U-3 a failure ends with 0 (adapted)", PROG, [(MAIN_RETURN, "    return 0\n")]),
    ("U-3 'signed' said after a key was put back (adapted)", PROG, [("    if ok and not written and not put and not failed:\n", "    if ok and not written and not failed:\n")]),
    ("U-3 key written with mode 0600", PROG, [("os.fchmod(f.fileno(), 0o644)", "os.fchmod(f.fileno(), 0o600)")]),
    ("U-3 the unit may not write the key folder", UNIT, [("ReadWritePaths=/etc/containers -/etc/pki/containers", "ReadWritePaths=/etc/containers")]),
]
NEW = [
    ("RU-1 upgrade left out of the rule", RULES, [('        "org.projectatomic.rpmostree1.upgrade",\n', "")]),
    ("RU-1 repo-refresh left out of the rule", RULES, [('        "org.projectatomic.rpmostree1.repo-refresh",\n', "")]),
    ("RU-1 upgrade asks only outside an active local session", RULES, [('        "org.projectatomic.rpmostree1.upgrade",\n', ""),
                                                                      ("    if (nextStart.indexOf(action.id) >= 0) {",
                                                                       "    if (action.id == \"org.projectatomic.rpmostree1.upgrade\" && subject.local && subject.active) { return polkit.Result.YES; }\n"
                                                                       "    if (nextStart.indexOf(action.id) >= 0) {")]),
    ("RU-2 keys read as before (read_bytes, follows links, no guard)", PROG, [(KEY_COMPARE, "            if not mine.is_symlink() and mine.read_bytes() == want:")]),
    ("RU-2 the image's key copy read without the guard", PROG, [("            want = read_file(image, MAX_KEY)\n", "            want = image.read_bytes()\n")]),
    ("RU-2 the policy read without the guard", PROG, [("    data = read_file(path, MAX_POLICY)\n", "    data = path.read_bytes()\n")]),
    ("RU-2 opened blocking, no check before the open", PROG, [("    check(os.stat(path) if follow else os.lstat(path))\n", ""),
                                                             ("os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC", "os.O_RDONLY | os.O_CLOEXEC")]),
    ("RU-2 any type is read", PROG, [("        if not stat.S_ISREG(st.st_mode):\n            raise NotAFile(errno.EINVAL, f\"not a regular file ({stat.filemode(st.st_mode)})\", str(path))\n", "")]),
    ("RU-2 a policy that is not a regular file is left alone", PROG, [("            if source != POLICY:\n                raise\n", "            raise\n")]),
    ("RU-2 the policy's read limit is too small for a real file", PROG, [("MAX_POLICY = 1 << 20 ", "MAX_POLICY = 1 << 6 ")]),
    ("RU-2 the keys are checked first, with no catch", PROG, [("    ok, written = fix_policy(rules)                                # first: nothing that a key file does may keep the rule from coming back\n"
                                                              "    try:\n        put, failed = keys(rules)\n",
                                                              "    put, failed = keys(rules)\n    ok, written = fix_policy(rules)\n    try:\n        pass\n")]),
    ("RU-2 the catch around the keys takes only OSError", PROG, [("    except Exception as e:                                         # noqa", "    except OSError as e:                                         # noqa")]),
    ("RU-2 an exception from the key check is not counted", PROG, [('        put, failed = [], ["?"]\n', "        put, failed = [], []\n")]),
    ("RU-2 a failed write of the policy is not caught", PROG, [("    try:\n        write(POLICY, (json.dumps(policy, indent=4) + \"\\n\").encode())\n    except OSError as e:\n"
                                                                "        log(3, f\"{POLICY} cannot be written ({e}): the rule that updates must be signed is not put back\")\n        return False, False\n",
                                                                "    write(POLICY, (json.dumps(policy, indent=4) + \"\\n\").encode())\n")]),
    ("RU-2 the unit has no start timeout", UNIT, [("TimeoutStartSec=60\n", "")]),
    ("RU-2 the unit's start timeout is infinity", UNIT, [("TimeoutStartSec=60\n", "TimeoutStartSec=infinity\n")]),
]

ROUND3 = [
    ("B1 policy limit far too large (1<<39)", PROG, [("MAX_POLICY = 1 << 20", "MAX_POLICY = 1 << 39")]),
    ("B2 key limit far too large (1<<39)", PROG, [("MAX_KEY = 1 << 16", "MAX_KEY = 1 << 39")]),
    ("B3 no fstat check on the opened file", PROG, [("        check(os.fstat(fd))\n", "")]),
    ("B4 opened blocking (O_NONBLOCK dropped)", PROG, [("os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC", "os.O_RDONLY | os.O_CLOEXEC")]),
    ("B5 unit: Before=uupd dropped", UNIT, [("Before=uupd.service uupd-manual.service\n", "")]),
    ("B6 'signed' said after the policy was written", PROG, [("    if ok and not written and not put and not failed:", "    if ok and not put and not failed:")]),
    ("B7 policy that is not a file: left alone, unit OK", PROG, [("            if source != POLICY:\n                raise\n", "            return True, False\n")]),
    ("B8 policy read without following a link", PROG, [("    data = read_file(path, MAX_POLICY)", "    data = read_file(path, MAX_POLICY, follow=path != POLICY)")]),
    ("B9 policy write failure reported as success", PROG, [("        return False, False\n    if unsafe and not why:", "        return True, True\n    if unsafe and not why:")]),
    ("B10 AttributeError not caught (a list at transports)", PROG, [("    except (OSError, ValueError, AttributeError) as e:", "    except (OSError, ValueError) as e:")]),
    ("B11 read loop without the stop at the limit (a file that grows during the read)", PROG, [("            if size > limit:\n                raise NotAFile(errno.EFBIG, f\"more than {limit} bytes\", str(path))\n", "")]),
    ("B12 unit timeout 3600 s", UNIT, [("TimeoutStartSec=60", "TimeoutStartSec=3600")]),
    ("B13 rule: upgrade gets YES locally", RULES, [("    var nextStart = [", "    if (action.id == \"org.projectatomic.rpmostree1.upgrade\" && subject.local) return polkit.Result.YES;\n    var nextStart = [")]),
    ("B14 rule: repo-refresh YES for wheel", RULES, [("    var nextStart = [", "    if (action.id == \"org.projectatomic.rpmostree1.repo-refresh\" && subject.isInGroup(\"wheel\")) return polkit.Result.YES;\n    var nextStart = [")]),
    ("RU2-1 a link at policy.json is kept", PROG, [("    if unsafe and not why:\n        log(5,", "    if False:\n        log(5,"), ("    if not wrong and not removed and not why and not unsafe:", "    if not wrong and not removed and not why:")]),
    ("RU2-1 a policy.json that others may write is kept", PROG, [("    if st.st_mode & 0o022:\n        return f\"mode {stat.S_IMODE(st.st_mode):04o}\"\n", "")]),
    ("RU2-1 a hard-linked policy.json is kept", PROG, [("    if st.st_nlink > 1:\n        return f\"{st.st_nlink} names (a hard link)\"\n", "")]),
    ("RU2-1 a policy.json of another owner is kept", PROG, [("    if st.st_uid != ROOT_UID:\n        return \"not owned by root\"\n", "")]),
    ("RU2-1 the link check is dropped (lstat shows it)", PROG, [("    if stat.S_ISLNK(st.st_mode):\n        return \"a link\"\n", "")]),
    ("RU2-1 the policy is judged through the link (stat, not lstat)", PROG, [("os.lstat(POLICY)", "os.stat(POLICY)")]),
    ("RU2-1 a key that others may write is kept", PROG, [("follow=False, owned=True)", "follow=False)")]),
    ("RU2-1 a rewritten policy.json keeps mode 0666", PROG, [("os.fchmod(f.fileno(), 0o644)", "os.fchmod(f.fileno(), 0o666)")]),
    ("RU2-2 the tmpfiles line makes the lock 0644", TMPFILES, [("0600 root root", "0644 root root")]),
    ("RU2-2 the tmpfiles line names another file", TMPFILES, [("f /run/uupd.lock 0600", "f /run/uupd.lck 0600")]),
    ("RU2-2 the tmpfiles file is removed", TMPFILES, [(None, "remove")]),
]


def plant(base: Path, rel: str, changes) -> callable:
    f = base / rel
    text = f.read_text()
    for old, new in changes:
        if old is None and new.startswith("rename:"):
            target = base / "image/files" / new.split(":", 1)[1]
            target.parent.mkdir(parents=True, exist_ok=True)
            f.rename(target)
            return lambda: target.rename(f)
        if old is None and new == "remove":
            f.unlink()
            return lambda: f.write_text(text)
        if old is None and new == "move-check":
            line = 'python3 "$CTX/image/build/polkit-check.py"\n'
            changed = text.replace(line, "").replace("# --- 7. packaging hooks", line + "# --- 7. packaging hooks")
            assert changed != text
            f.write_text(changed)
            return lambda: f.write_text(text)
    changed = text
    for old, new in changes:
        assert changed.count(old) == 1, (rel, old)
        changed = changed.replace(old, new)
    f.write_text(changed)
    return lambda: f.write_text(text)


def main() -> int:
    survived = []
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp) / "repo"
        for d in ("src", "image", "data", "packaging", "tests", "tools", "lab", ".github", "release", "docs"):
            if (REPO / d).exists():
                shutil.copytree(REPO / d, base / d, ignore=shutil.ignore_patterns("__pycache__"))
        ev = "evidence/fixes/round3/review/image/r1_actors_in_image.txt"
        (base / ev).parent.mkdir(parents=True)
        shutil.copy(REPO / ev, base / ev)
        env = dict(os.environ, PYTHONPATH="src")
        clean = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *TESTS], cwd=base, env=env, capture_output=True, text=True)
        print(f"without a fault: {clean.stdout.strip().splitlines()[-1]}")
        total = 0
        for group, faults in (("the reviewer's faults", REVIEWER), ("the first round's faults", FIRST_ROUND), ("new faults of this round", NEW), ("round 3: the second review's group B, and new faults for RU2-1 and RU2-2", ROUND3)):
            print(f"--- {group} ({len(faults)})")
            for name, rel, changes in faults:
                total += 1
                undo = plant(base, rel, changes)
                r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *TESTS], cwd=base, env=env,
                                   capture_output=True, text=True)
                undo()
                first = next((line for line in r.stdout.splitlines() if line.startswith("FAILED")), "")
                caught = r.returncode != 0
                print(f"{'caught  ' if caught else 'SURVIVED'} {name}: {first.split(' - ')[0][7:] if first else ''}")
                if not caught:
                    survived.append(name)
                    if name in EQUIVALENT:
                        print("         (equivalent here, see the header of this script; not counted)")
    real = [s for s in survived if s not in EQUIVALENT]
    print(f"{total - len(survived)} of {total} planted faults caught; survived: {survived}; not counted as equivalent: {len(survived) - len(real)}")
    return 1 if real else 0


if __name__ == "__main__":
    raise SystemExit(main())
