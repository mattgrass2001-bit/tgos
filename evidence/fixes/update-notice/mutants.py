#!/usr/bin/env python3
"""Planted faults in E-222 (the note for the desktop in tgos-failed-updates, `tgos-dashboard --update-notice`, its autostart entry): each
one in a copy of the repository, then tests/test_failed_updates.py and tests/test_login_notice.py, which must fail. A copy without a fault
runs first and must pass. Usage, from the repository's root:
python3 evidence/fixes/update-notice/mutants.py > evidence/fixes/update-notice/mutants.txt (about ten minutes)"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
F, N = "image/files/usr/libexec/tgos/tgos-failed-updates", "src/tgos/dashboard/notice.py"
M, I, D = "src/tgos/dashboard/__main__.py", "packaging/dashboard/install.sh", "packaging/dashboard/org.tgos.UpdateNotice.desktop"
TESTS = ["tests/test_failed_updates.py", "tests/test_login_notice.py"]
MUTANTS = [
    # the note, in tgos-failed-updates record
    ("no note at all", F, "    try:\n        tell(kind, left, running)\n", "    try:\n        pass\n"),
    ("no note for a normal start", F, "        tell(kind, left, running)\n", "        if kind != \"none\":\n            tell(kind, left, running)\n"),
    ("a way back told although nothing was listed", F, "    if other is not None and (unsaved is None or digest(other) in on_disk):\n        kind, left = \"went_back\", other\n",
     "    if said:\n        kind, left = \"went_back\", other\n"),
    ("GRUB's choice not told", F, "    elif grub:\n", "    elif False:\n"),
    # the review's findings F-1, F-2 and F-4
    ("a list that cannot be saved stops the note (F-1)", F,
     "        try:\n            save(entries)\n        except OSError as exc:                              # the desktop is still told, below, and then the error counts as before\n            unsaved = exc\n",
     "        save(entries)\n"),
    ("an unsaved version said to be skipped (F-1)", F, "    if other is not None and (unsaved is None or digest(other) in on_disk):\n", "    if other is not None:\n"),
    ("a version on disk not counted when the save fails (F-1)", F, "(unsaved is None or digest(other) in on_disk)", "(unsaved is None)"),
    ("the error of a failed save swallowed (F-1)", F, "    if unsaved is not None:\n        raise unsaved\n", ""),
    ("a way back with nothing listed not told (F-2)", F, "    elif said:\n        kind, left = \"went_back_unlisted\", other\n", ""),
    ("two builds of one version not told apart (F-4)", F, "    if other is not None and short(d) == short(other) and digest(d) != digest(other):\n", "    if False:\n"),
    ("a way back with nothing listed said to be skipped (F-2)", N, "    if kind == \"went_back\":", "    if kind in (\"went_back\", \"went_back_unlisted\"):"),
    ("a boot id compared by its start (F-6)", N, "        if isinstance(data, dict) and of_boot(data) == me:\n",
     "        if isinstance(data, dict) and str(of_boot(data))[:8] == me[:8]:\n"),
    ("GRUB's choice names the running version as the update", F, "        kind, left = \"not_started\", failed_one(deps)\n",
     "        kind, left = \"not_started\", running\n"),
    ("rpm-ostree's whole version, not TGOS's number", F, "\"left\": label(left, now) if left else \"\"", "\"left\": str(left.get(\"version\")) if left else \"\""),
    ("the boot id with its newline", F, "\"boot_id\": BOOT_ID.read_text().strip(),", "\"boot_id\": BOOT_ID.read_text(),"),
    ("the note only root can read", F, "        os.chmod(tmp, 0o644)\n        os.replace(tmp, note_file())\n", "        os.replace(tmp, note_file())\n"),
    ("the folder only root can read", F, "    note_file().parent.mkdir(mode=0o755, parents=True, exist_ok=True)\n",
     "    note_file().parent.mkdir(mode=0o700, parents=True, exist_ok=True)\n"),
    ("a temporary file left when the note fails", F, "    except BaseException:\n        Path(tmp).unlink(missing_ok=True)\n        raise\n",
     "    except BaseException:\n        raise\n"),
    ("a note that cannot be written stops record", F, "    except OSError as exc:\n        log(4, f\"the note for the desktop", "    except ValueError as exc:\n        log(4, f\"the note for the desktop"),
    ("another format", F, "NOTE_FORMAT = \"tgos-update-notice/1\"", "NOTE_FORMAT = \"tgos-update-notice/2\""),
    ("another file", F, "    return BEFORE / \"update-notice.json\"\n", "    return BEFORE / \"update-note.json\"\n"),
    # what the notice says
    ("no word that updates skip the version", N, "f\"{went} Updates skip {left or 'that version'}; the next version comes as usual.\", opens_dashboard=False)",
     "went, opens_dashboard=False)"),
    ("no word of the boot menu", N, "or the previous version was chosen in the boot menu. ", ""),
    ("`hold` instead of `back`", N, "run: ujust tgos-updates back (it says", "run: ujust tgos-updates hold (it says"),
    ("a note of another format shown", N, "    if note.get(\"format\") != UPDATE_FORMAT:\n        return None\n", "    if False:\n        return None\n"),
    ("a version with a line break shown", N, " and value.isprintable()", ""),
    ("a long version shown", N, "0 < len(value) <= 64", "0 < len(value) <= 640"),
    ("a version that is no text used", N, "return value if isinstance(value, str) and 0 < len(value)", "return value if 0 < len(value)"),
    # whose note, and when
    ("a note of another start shown", N, "        if isinstance(data, dict) and of_boot(data) == me:\n", "        if isinstance(data, dict):\n"),
    ("the status file read for the note", N, "    return _wait(UPDATE_NOTE,", "    return _wait(sources.STATUS_SNAPSHOT,"),
    ("no longer wait for the note than for the status", N, "                         wait: float = UPDATE_WAIT,", "                         wait: float = WAIT,"),
    ("a note that others could write is waited for", N, "        if refused:\n            print(", "        if False:\n            print("),
    # how it is shown
    ("buttons on the update notice", N, "\"Open the dashboard\"] if notice.opens_dashboard else []", "\"Open the dashboard\"] if True else []"),
    ("the update notice waits for a click", N, "    if not notice.opens_dashboard:\n        return True\n", ""),
    ("signals subscribed for the update notice", N, "if notice.opens_dashboard else ():", "if True else ():"),
    ("the status notice without its button", N, "    opens_dashboard: bool = True\n", "    opens_dashboard: bool = False\n"),
    ("the update notice opens the dashboard", N, "comes as usual.\", opens_dashboard=False)", "comes as usual.\")"),
    ("one mark for both notices", N, "mark_path(sources.local_boot_id(), env, \"update-notice\")", "mark_path(sources.local_boot_id(), env)"),
    ("a mark kept although the desktop never answered", N, "    if mark is not None:\n        mark.unlink(missing_ok=True)\n", "    pass\n"),
    ("--update-notice runs the status notice", M, "from .notice import update_main as update_notice", "from .notice import main as update_notice"),
    ("the autostart entry not installed", I, "install -D -m 0644 \"$HERE/org.tgos.UpdateNotice.desktop\"", "true \"$HERE/org.tgos.UpdateNotice.desktop\""),
    ("the autostart entry starts the status notice", D, "Exec=tgos-dashboard --update-notice", "Exec=tgos-dashboard --login-notice"),
]


def run(w: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *TESTS], cwd=w, capture_output=True, text=True,
                          timeout=900, env={"PYTHONPATH": "src", "PATH": "/usr/bin:/bin"})


def copy(tmp: str) -> Path:
    """The repository without its history and its evidence (300 MB), apart from the one record that the tests read."""
    w = Path(tmp) / "w"
    shutil.copytree(REPO, w, ignore=lambda d, names: [n for n in names if n == "__pycache__" or (Path(d) == REPO and n in (".git", "evidence"))])
    keep = "evidence/fixes/failed-updates/greenboot-source.txt"
    (w / keep).parent.mkdir(parents=True)
    shutil.copy2(REPO / keep, w / keep)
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
            elif f == I and subprocess.run(["bash", "-n", str(p)], capture_output=True).returncode:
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
