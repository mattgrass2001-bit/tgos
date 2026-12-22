#!/usr/bin/env python3
"""Planted faults in E-273 (KI-151, D-135: `tgos-failed-updates arm-next` at every shutdown, what `unfinalized` and `record` do with its
count (also after greenboot's own way back, review R-1), the login notice, tgos-count-next-starts.service and the build's link): each one in a copy of the repository, then the tests below,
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
N, B, R = "src/tgos/dashboard/notice.py", "image/build/build.sh", "lab/suite/physical_restarts.py"
TESTS = ["tests/test_failed_updates.py", "tests/test_unfinalized_trigger.py", "tests/test_login_notice.py", "tests/test_physical_restarts.py"]
MUTANTS = [
    ('arm-next is not a word of the program', F, '"arm", "arm-next")', '"arm")'),
    ('arm-next runs arm', F, '            return arm_next()', '            return arm()'),
    ("counted with an update loaded (arm's case)", F, '    if STAGED.exists():\n        return 0                                            # an update is loaded', '    if False:\n        return 0                                            # an update is loaded'),
    ('counted on a system that is not ostree', F, '    if not OSTREE_BOOTED.exists():\n        return 0\n    if STAGED.exists():', '    if False:\n        return 0\n    if STAGED.exists():'),
    ('counted without a passing check in this start', F, '    if not checked_now():\n        log(5, "greenboot\'s check has not passed in this start (no note of `record` for it): the next starts', '    if False:\n        log(5, "greenboot\'s check has not passed in this start (no note of `record` for it): the next starts'),
    ('a running count overwritten', F, '    if env.get(COUNT[0], "") != "" or env.get(TRIGGER[0], ""):', '    if env.get(TRIGGER[0], ""):'),
    ("greenboot's trigger overwritten", F, '    if env.get(COUNT[0], "") != "" or env.get(TRIGGER[0], ""):', '    if env.get(COUNT[0], "") != "":'),
    ('the running version counted when another one starts next', F, '    first = ident if default is True else bootc_id(host.get("rollback")) if default is False else None', '    first = ident if default is not None else None'),
    ("the first entry not counted when another one runs (release thread's point 1)", F, '    first = ident if default is True else bootc_id(host.get("rollback")) if default is False else None', '    first = ident if default is True else None'),
    ('the trigger names the running version, not the first entry', F, 'edit_env("set", f"{TRIGGER[0]}={first}"', 'edit_env("set", f"{TRIGGER[0]}={ident}"'),
    ('a deployment of another stateroot ignored', F, '    if not isinstance(others, list) or others and (not isinstance(root, str)', '    if not isinstance(others, list) or False and (not isinstance(root, str)'),
    ("bootc's 'cannot tell' taken for the default", F, '    default = (not queued) if isinstance(queued, bool) else None', '    default = not queued'),
    ('the count one start shorter', F, '    n = attempts() + 1\n    edit_env("set", f"{TRIGGER[0]}', '    n = attempts()\n    edit_env("set", f"{TRIGGER[0]}'),
    ('no trigger written', F, 'edit_env("set", f"{TRIGGER[0]}={first}", f"{COUNT[0]}={n}"', 'edit_env("set", f"{COUNT[0]}={n}"'),
    ('no boot_success=0 (GRUB of fact 2 then never counts)', F, 'f"{COUNT[0]}={n}", f"{COUNT[1]}=0", f"{COUNTED}={RUNNING}{first}")', 'f"{COUNT[0]}={n}", f"{COUNTED}={RUNNING}{first}")'),
    ("the name without running: (taken for arm's count)", F, 'f"{COUNTED}={RUNNING}{first}")', 'f"{COUNTED}={first}")'),
    ('the checksum taken where bootc names an image', F, '    if image is not None:\n        ident = image.get("imageDigest")', '    if False:\n        ident = image.get("imageDigest")'),
    ('nothing named on the rpm-ostree path', F, '        ident = tree.get("checksum") if isinstance(tree, dict) else None', '        ident = None'),
    ('rpm-ostree asked at the shutdown', F, '    now = booted_by_bootc()\n    if now is None:\n        log(4, "the running deployment cannot be named from bootc\'s status', '    now = (running()[1:] + (running()[1],)) if running() else None\n    if now is None:\n        log(4, "the running deployment cannot be named from bootc\'s status'),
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
    ('the journal not told', F, '    if stopped and not said:\n        log(4, f"version {name(failed_one(deps) or {})} did not finish', '    if False:\n        log(4, f"version {name(failed_one(deps) or {})} did not finish'),
    # review R-1: greenboot's own way back after failed checks at the end of arm-next's count
    ("greenboot's way back from arm-next's count not seen", F, '    if said and next_starts_counted(failed_one(deps)):\n        which = "running"', '    if False:\n        which = "running"'),
    ("arm-next's name removed at the start", F, '    if counted and not counting and not counted.startswith(RUNNING):', '    if counted and not counting:'),
    ("listed after greenboot's way back from arm-next's count", F, '    other = failed_one(deps) if (said and not stopped) or ended else None', '    other = failed_one(deps) if said or ended else None'),
    ("told as greenboot's way back without the list", F, '    elif stopped:\n        kind, left = "start_count_ended", failed_one(deps)\n    elif said or ended:\n        kind, left = ("count_ended_unlisted" if ended else "went_back_unlisted"), other\n', '    elif said or ended:\n        kind, left = ("count_ended_unlisted" if ended else "went_back_unlisted"), other\n    elif stopped:\n        kind, left = "start_count_ended", failed_one(deps)\n'),
    ("any running: name taken after greenboot's way back", F, '    return counted.startswith(RUNNING) and counted[len(RUNNING):] in names', '    return counted.startswith(RUNNING)'),
    ("an unreadable environment taken for arm-next's count", F, 'ended a count of next starts is not known")\n        return False', 'ended a count of next starts is not known")\n        return True'),
    ('the journal not told of the failed checks', F, '    elif stopped:\n        log(4, f"version {name(failed_one(deps) or {})} failed', '    elif False:\n        log(4, f"version {name(failed_one(deps) or {})} failed'),
    ("the notice leaves out the failed checks", N, 'did not finish starting, or did not pass its "\n', 'did not finish starting, "\n'),
    ('the notice says that updates skip it', N, 'Gaming Mode cannot check or measure the system\'s files. Updates can load "', 'Gaming Mode cannot check or measure the system\'s files. Updates skip "'),
    ("the notice's kind not shown", N, '    if kind == "start_count_ended":', '    if kind == "start_count_ended_":'),
    ('the unit fails the shutdown', U, 'ExecStop=-/usr/libexec/tgos/tgos-failed-updates arm-next', 'ExecStop=/usr/libexec/tgos/tgos-failed-updates arm-next'),
    ('the unit runs at the start', U, 'ExecStop=-/usr/libexec/tgos/tgos-failed-updates arm-next', 'ExecStartPost=-/usr/libexec/tgos/tgos-failed-updates arm-next'),
    ('the unit stops after the finalization', U, 'After=ostree-finalize-staged.service bootc-finalize-staged.service', 'Before=ostree-finalize-staged.service bootc-finalize-staged.service'),
    ('no mount namespace of its own', U, 'PrivateMounts=yes\n', ''),
    ('ordered after a unit with default dependencies (a cycle)', U, 'After=local-fs.target systemd-journal-flush.service\n', 'After=local-fs.target systemd-journal-flush.service\nAfter=rpm-ostreed.service\n'),
    ('/boot not kept mounted', U, 'RequiresMountsFor=/sysroot /boot', 'RequiresMountsFor=/sysroot'),
    ('a drop-in of the unit not stopped by the build', B, '[[ ! -e "/usr/lib/systemd/system/$n.d" && ! -e "/etc/systemd/system/$n.d" ]] || { echo "a drop-in changes $n: read it for D-135" >&2; exit 1; }\n', ''),
    ('the restart tests do not wait for greenboot (release thread\'s point 2)', R, 'tgos-bootentries.service greenboot-healthcheck.service\n', 'tgos-bootentries.service\n'),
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
