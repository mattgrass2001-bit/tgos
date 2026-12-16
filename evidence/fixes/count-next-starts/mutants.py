#!/usr/bin/env python3
"""Planted faults in E-273 (KI-151, D-135: `tgos-failed-updates arm-next` at every shutdown, what `unfinalized` and `record` do with its
count, the login notice, tgos-count-next-starts.service and the build's link): each one in a copy of the repository, then the tests below,
which must fail. A copy without a fault runs first and must pass. A fault that does not compile proves nothing and is reported as VOID.
Usage, from the repository's root: python3 evidence/fixes/count-next-starts/mutants.py > evidence/fixes/count-next-starts/mutants.txt"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
F = "image/files/usr/libexec/tgos/tgos-failed-updates"
U = "image/files/usr/lib/systemd/system/tgos-count-next-starts.service"
N, B = "src/tgos/dashboard/notice.py", "image/build/build.sh"
TESTS = ["tests/test_failed_updates.py", "tests/test_unfinalized_trigger.py", "tests/test_login_notice.py"]
MUTANTS = [
    ('arm-next is not a word of the program', F, '"arm", "arm-next")', '"arm")'),
    ('arm-next runs arm', F, '            return arm_next()', '            return arm()'),
    ("counted with an update loaded (arm's case)", F, '    if STAGED.exists():\n        return 0                                            # an update is loaded', '    if False:\n        return 0                                            # an update is loaded'),
    ('counted on a system that is not ostree', F, '    if not OSTREE_BOOTED.exists():\n        return 0\n    if STAGED.exists():', '    if False:\n        return 0\n    if STAGED.exists():'),
    ('counted without a passing check in this start', F, '    if not checked_now():\n        log(5, "greenboot\'s check has not passed in this start (no note of `record` for it): the next starts', '    if False:\n        log(5, "greenboot\'s check has not passed in this start (no note of `record` for it): the next starts'),
    ('a running count overwritten', F, '    if env.get(COUNT[0], "") != "" or env.get(TRIGGER[0], ""):', '    if env.get(TRIGGER[0], ""):'),
    ("greenboot's trigger overwritten", F, '    if env.get(COUNT[0], "") != "" or env.get(TRIGGER[0], ""):', '    if env.get(COUNT[0], "") != "":'),
    ('a version that is not the next start counted', F, '    if default is not True:\n        log(5, f"{ident[:19]} runs but', '    if default is False:\n        log(5, f"{ident[:19]} runs but'),
    ("bootc's 'cannot tell' taken for the default", F, '    return ident, (not queued) if isinstance(queued, bool) else None', '    return ident, not queued'),
    ('the count one start shorter', F, '    n = attempts() + 1\n    edit_env("set", f"{TRIGGER[0]}', '    n = attempts()\n    edit_env("set", f"{TRIGGER[0]}'),
    ('no trigger written', F, 'edit_env("set", f"{TRIGGER[0]}={ident}", f"{COUNT[0]}={n}"', 'edit_env("set", f"{COUNT[0]}={n}"'),
    ('no boot_success=0 (GRUB of fact 2 then never counts)', F, 'f"{COUNT[0]}={n}", f"{COUNT[1]}=0", f"{COUNTED}={RUNNING}{ident}")', 'f"{COUNT[0]}={n}", f"{COUNTED}={RUNNING}{ident}")'),
    ("the name without running: (taken for arm's count)", F, 'f"{COUNTED}={RUNNING}{ident}")', 'f"{COUNTED}={ident}")'),
    ('the checksum taken where bootc names an image', F, '    if image is not None:\n        ident = image.get("imageDigest")', '    if False:\n        ident = image.get("imageDigest")'),
    ('nothing named on the rpm-ostree path', F, '        ident = tree.get("checksum") if isinstance(tree, dict) else None', '        ident = None'),
    ('rpm-ostree asked at the shutdown', F, '    now = booted_by_bootc()\n    if now is None:\n        log(4, "the running deployment cannot be named from bootc\'s status', '    now = running()[1:] if running() else None\n    if now is None:\n        log(4, "the running deployment cannot be named from bootc\'s status'),
    ("arm-next's count not recognized at the start", F, '    if counting and counted == RUNNING + expected:\n', '    if False:\n'),
    ('any running: name taken for this count at the start', F, '    if counting and counted == RUNNING + expected:\n', '    if counting and counted.startswith(RUNNING):\n'),
    ('the end of the count taken for a menu choice', F, '    if counting == "-1":\n        return 0\n    try:', '    if False:\n        return 0\n    try:'),
    ('a menu choice left to greenboot', F, '    clear_trigger(True)\n    log(5, f"{ident[:19]} runs while', '    log(5, f"{ident[:19]} runs while'),
    ('only the trigger cleared at a menu choice', F, '    clear_trigger(True)\n    log(5, f"{ident[:19]} runs while', '    clear_trigger(False)\n    log(5, f"{ident[:19]} runs while'),
    ('an unnamed running version taken for a choice', F, '    if now is None:\n        log(4, f"greenboot\'s trigger names {expected[:19]} for a count', '    if False:\n        log(4, f"greenboot\'s trigger names {expected[:19]} for a count'),
    ('a failing bootc at the start stops unfinalized', F, '    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:\n        now = None', '    except KeyError as exc:\n        now = None'),
    ("the end of arm-next's count not seen", F, '    return "running" if counted.startswith(RUNNING) and counted[len(RUNNING):] in names else ""', '    return ""'),
    ('any running: name taken for an end', F, '    return "running" if counted.startswith(RUNNING) and counted[len(RUNNING):] in names else ""', '    return "running" if counted.startswith(RUNNING) else ""'),
    ("arm-next's count listed like an update's", F, '    ended = which == "update"', '    ended = which in ("update", "running")'),
    ('a count that has not ended taken for its end', F, '    if env.get(COUNT[0]) != "-1":\n        return ""', '    if env.get(COUNT[0], "") == "":\n        return ""'),
    ('the person not told', F, '    elif stopped:\n        kind, left = "start_count_ended", failed_one(deps)', '    elif False:\n        kind, left = "start_count_ended", failed_one(deps)'),
    ("told as GRUB's choice", F, '        kind, left = "start_count_ended", failed_one(deps)', '        kind, left = "not_started", failed_one(deps)'),
    ('the journal not told', F, '    if stopped:\n        log(4, f"version {name(failed_one(deps) or {})} did not finish', '    if False:\n        log(4, f"version {name(failed_one(deps) or {})} did not finish'),
    ('the notice says that updates skip it', N, 'Gaming Mode cannot check or measure the system\'s files. Updates can load "', 'Gaming Mode cannot check or measure the system\'s files. Updates skip "'),
    ("the notice's kind not shown", N, '    if kind == "start_count_ended":', '    if kind == "start_count_ended_":'),
    ('the unit fails the shutdown', U, 'ExecStop=-/usr/libexec/tgos/tgos-failed-updates arm-next', 'ExecStop=/usr/libexec/tgos/tgos-failed-updates arm-next'),
    ('the unit runs at the start', U, 'ExecStop=-/usr/libexec/tgos/tgos-failed-updates arm-next', 'ExecStartPost=-/usr/libexec/tgos/tgos-failed-updates arm-next'),
    ('the unit stops after the finalization', U, 'After=ostree-finalize-staged.service bootc-finalize-staged.service', 'Before=ostree-finalize-staged.service bootc-finalize-staged.service'),
    ('no mount namespace of its own', U, 'PrivateMounts=yes\n', ''),
    ('ordered after a unit with default dependencies (a cycle)', U, 'After=local-fs.target systemd-journal-flush.service\n', 'After=local-fs.target systemd-journal-flush.service\nAfter=rpm-ostreed.service\n'),
    ('/boot not kept mounted', U, 'RequiresMountsFor=/sysroot /boot', 'RequiresMountsFor=/sysroot'),
    ('the unit not linked by the build', B, 'tgos-count-next-starts.service tgos-mok-check.service', 'tgos-mok-check.service'),
]


def run(w: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *TESTS], cwd=w, capture_output=True, text=True,
                          timeout=900, env={"PYTHONPATH": "src", "PATH": "/usr/bin:/bin"})


def copy(tmp: str) -> Path:
    """The repository without its history and its evidence, apart from the records that the tests read."""
    w = Path(tmp) / "w"
    shutil.copytree(REPO, w, ignore=lambda d, names: [n for n in names if n == "__pycache__" or (Path(d) == REPO and n in (".git", "evidence"))])
    for keep in ("evidence/fixes/failed-updates/greenboot-source.txt", "evidence/fixes/boot-counting/sources",
                 "evidence/fixes/count-starts/sources", "evidence/fixes/count-next-starts/sources"):
        (w / keep).parent.mkdir(parents=True, exist_ok=True)
        (shutil.copytree if (REPO / keep).is_dir() else shutil.copy2)(REPO / keep, w / keep)
    return w


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="tgos-mutant-") as tmp:
        r = run(copy(tmp))
        last = (r.stdout.strip().splitlines() or ["?"])[-1]
        print(f"without a fault: {last}")
        if r.returncode:
            print("the copy without a fault fails: no planted fault can be judged")
            return 1
    caught = 0
    for name, f, a, b in MUTANTS:
        with tempfile.TemporaryDirectory(prefix="tgos-mutant-") as tmp:
            w = copy(tmp)
            p = w / f
            s = p.read_text()
            if s.count(a) != 1:
                print(f"NOT APPLIED  {name} ({s.count(a)} matches)")
                continue
            p.write_text(s.replace(a, b))
            if p.suffix == ".py" or f == F:
                if subprocess.run([sys.executable, "-m", "py_compile", str(p)], capture_output=True).returncode:
                    print(f"VOID         {name}: the planted fault does not compile, so it proves nothing")
                    continue
                for c in (p.parent / "__pycache__").glob("*"):
                    c.unlink()
            elif f == B and subprocess.run(["bash", "-n", "/dev/stdin"], input=s.replace(a, b), capture_output=True, text=True).returncode:
                print(f"VOID         {name}: the planted fault is not valid shell, so it proves nothing")
                continue
            r = run(w)
            last = (r.stdout.strip().splitlines() or ["?"])[-1]
            ok = r.returncode != 0
            caught += ok
            print(f"{'caught' if ok else 'MISSED'}  {name}: {last}")
    print(f"{caught} of {len(MUTANTS)} caught")
    return 0 if caught == len(MUTANTS) else 1


if __name__ == "__main__":
    sys.exit(main())
