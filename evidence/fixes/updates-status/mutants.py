#!/usr/bin/env python3
"""Planted faults in E-223 (`ujust tgos-updates status`: the recipe's word and `tgos-failed-updates status`): each one in a copy of the
repository, then tests/test_failed_updates.py and tests/test_update_source.py, which must fail. A copy without a fault runs first and must
pass. Usage, from the repository's root: python3 evidence/fixes/updates-status/mutants.py > evidence/fixes/updates-status/mutants.txt
(about fifteen minutes)"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
F, J = "image/files/usr/libexec/tgos/tgos-failed-updates", "image/files/usr/share/ublue-os/just/60-custom.just"
TESTS = ["tests/test_failed_updates.py", "tests/test_update_source.py"]
MUTANTS = [
    # read only
    ("status writes the list", F, "    print(daily())\n", "    print(daily())\n    save([])\n"),
    ("status is not a word of the program", F, "(\"record\", \"back\", \"unfinalized\", \"status\")", "(\"record\", \"back\", \"unfinalized\")"),
    ("status runs back", F, "        if argv[1] == \"status\":\n            return show_status()", "        if argv[1] == \"status\":\n            return back()"),
    ("no running version counts as success", F, "        print(\"rpm-ostree names no running version.\")\n        return 1", "        print(\"rpm-ostree names no running version.\")\n        return 0"),
    ("rpm-ostree's silence counts as success", F, "`rpm-ostree status` shows the same.\")\n        return 1", "`rpm-ostree status` shows the same.\")\n        return 0"),
    ("rpm-ostree's failure shown as an exception", F, "    except (OSError, subprocess.SubprocessError, ValueError) as exc:\n        why", "    except KeyError as exc:\n        why"),
    ("a timeout called an error", F, "\"it took too long\" if isinstance(exc, subprocess.TimeoutExpired) else", "\"it took too long\" if False else"),
    # the address in words
    ("a held version taken for the tested ones", F, "            if channel == \"tested\" and tag == kinds.get(\"tag\"):", "            if channel == \"tested\":"),
    ("any tag taken for a held version", F, "            if channel == \"tested\" and re.fullmatch(r\"\\d+\\.\\d+\\.\\d+\", tag):", "            if channel == \"tested\" and tag:"),
    ("any developer tag taken for the developer builds", F, "            if channel == \"dev\" and tag == kinds.get(\"tag\"):", "            if channel == \"dev\":"),
    ("a digest pin not seen", F, "            if DIGEST.fullmatch(pin):", "            if False:"),
    ("any pin taken for a digest", F, "            if DIGEST.fullmatch(pin):", "            if pin:"),
    ("a pin that is no digest ignored", F, "            if pin:\n                break\n", ""),
    ("a developer build called a build", F, "kind = \"developer build\" if channel == \"dev\" else \"build\"", "kind = \"build\""),
    ("the NVIDIA image called desktop", F, "((\"desktop\", \"desktop\"), (\"nvidia-open\", \"NVIDIA\"))", "((\"desktop\", \"desktop\"), (\"nvidia-open\", \"desktop\"))"),
    ("an address that only starts like TGOS's taken for it", F, "if not kinds.get(key) or repo != kinds.get(key):", "if not kinds.get(key) or not repo.startswith(kinds.get(key)):"),
    ("a digest not split off", F, "    repo, pin = at.split(\"@\", 1) if \"@\" in at else (at, \"\")\n", "    repo, pin = at, \"\"\n"),
    ("a registry's port taken for a tag", F, "if \":\" in repo.rsplit(\"/\", 1)[-1] else", "if \":\" in repo else"),
    ("an address without the signature check said to be checked", F, "signed = \"\" if str(d.get(\"container-image-reference\") or \"\").startswith(\"ostree-image-signed:\") else",
     "signed = \"\" if True else"),
    # the running version and the next start
    ("a version that is not TGOS's called TGOS", F, "    if tgos_version(d) is None:", "    if False:"),
    ("a developer build without its digest", F, " + (f\" (build {digest(d)[7:19]})\" if \"-dev\" in address(d) and digest(d) else \"\")", ""),
    ("a loaded update not named", F, "    if staged is not None:\n        print(f\"Loaded", "    if False:\n        print(f\"Loaded"),
    ("another next start not named", F, "    elif nxt is not None and nxt is not running:", "    elif False:"),
    ("the next start told by its version number", F, "    elif nxt is not None and nxt is not running:", "    elif nxt is not None and nxt.get(\"version\") != running.get(\"version\"):"),
    ("the same build not seen", F, "    return bool(digest(d)) and digest(d) == digest(running)", "    return False"),
    ("two builds without a digest taken for the same", F, "    return bool(digest(d)) and digest(d) == digest(running)", "    return digest(d) == digest(running)"),
    # an update that runs now
    ("a running update not said", F, "    if doc.get(\"transaction\") or busy:", "    if doc.get(\"transaction\"):"),
    ("rpm-ostree's own work not seen", F, "    if doc.get(\"transaction\") or busy:", "    if busy:"),
    ("an update in its last step not seen", F, "busy = any(s in (\"active\", \"activating\", \"deactivating\", \"reloading\", \"refreshing\")", "busy = any(s in (\"active\", \"activating\")"),
    ("systemctl's silence taken for a running update (review M1)", F, "        busy = None\n", "        busy = True\n"),
    ("systemctl's silence not said", F, "    elif busy is None:\n", "    elif False:\n"),
    # the list
    ("a list it cannot read said to be empty", F, "    except OSError:\n        doc_list, entries = None, None\n", "    except OSError:\n        doc_list, entries = None, []\n"),
    ("a list that is no JSON said to be empty", F, "    except ValueError:\n        doc_list, entries = None, \"damaged\"\n", "    except ValueError:\n        doc_list, entries = None, []\n"),
    ("a list of another format said to be empty", F, " or (doc_list is not None and not (isinstance(doc_list, dict) and doc_list.get(\"format\") == FORMAT))", ""),
    ("a version left with back said to have failed", F, "    why = \"left with `ujust tgos-updates back`\" if e.get(\"by\") == \"user\" else", "    why = \"left with `ujust tgos-updates back`\" if False else"),
    ("no date", F, "{' on ' + when if when else ''}", "{''}"),
    ("an entry without a version not called unknown", F, "{short(e) if e.get('version') else 'an unknown version'}", "{short(e)}"),
    # the daily update (review M3)
    ("a masked timer not seen", F, "    if load == \"masked\" or state.startswith(\"masked\"):\n", "    if False:\n"),
    ("a missing timer not seen", F, "    if load != \"loaded\":\n", "    if False:\n"),
    ("a running timer said to be on after a restart", F, "    if state in (\"enabled\", \"enabled-runtime\", \"static\", \"alias\", \"indirect\", \"generated\") and active:\n",
     "    if active:\n"),
    ("an enabled timer that is stopped said to be off", F, "    elif state in (\"enabled\", \"enabled-runtime\", \"static\", \"alias\", \"indirect\", \"generated\"):\n", "    elif False:\n"),
    ("a disabled timer that runs said to be off", F, "    elif active:\n", "    elif False:\n"),
    ("the next run not named", F, "    nxt = f\", next run {timer['NextElapseUSecRealtime']}\" if active and timer.get(\"NextElapseUSecRealtime\") else \"\"\n", "    nxt = \"\"\n"),
    ("a failed run said to be successful", F, "(\"successfully\" if run.get(\"Result\") == \"success\"", "(\"successfully\" if True"),
    ("a run under way not said", F, "    elif run.get(\"ActiveState\") in (\"activating\", \"active\", \"deactivating\", \"reloading\", \"refreshing\"):\n",
     "    elif run.get(\"ActiveState\") in (\"activating\",):\n"),
    ("a wait before another try said to be a run", F, "    if run.get(\"SubState\") == \"auto-restart\":", "    if False:"),
    ("no run since the start not seen", F, "    elif run.get(\"ExecMainExitTimestamp\"):\n", "    elif True:\n"),
    # the recipe
    ("the recipe has no status", J, "    [[ $what != status ]] || exec /usr/libexec/tgos/tgos-failed-updates status\n", ""),
    ("status asks for a password", J, "exec /usr/libexec/tgos/tgos-failed-updates status", "exec pkexec /usr/libexec/tgos/tgos-failed-updates status"),
    ("status after the image's data is read", J, "    [[ $what != status ]] || exec /usr/libexec/tgos/tgos-failed-updates status\n    info=/usr/share/tgos/image-info.json\n"
     "    data=/usr/lib/tgos/data/update-source.json\n    image=$(jq -er .variant \"$info\")\n",
     "    info=/usr/share/tgos/image-info.json\n    data=/usr/lib/tgos/data/update-source.json\n    image=$(jq -er .variant \"$info\")\n"
     "    [[ $what != status ]] || exec /usr/libexec/tgos/tgos-failed-updates status\n"),
    ("the usage line without status", J, "usage: ujust tgos-updates [status|back|hold|dev|nvidia|desktop]", "usage: ujust tgos-updates [back|hold|dev|nvidia|desktop]"),
]


def recipe(text: str) -> str:
    """The body of `tgos-updates` alone, as bash reads it (the test cuts it the same way): the rest of the file is just's own language."""
    body = text.split('\ntgos-updates WHAT="":\n', 1)[1].split("\n\n", 1)[0]
    return "\n".join(line.removeprefix("    ") for line in body.splitlines()) + "\n"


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
            elif f == J and subprocess.run(["bash", "-n", "/dev/stdin"], input=recipe(s.replace(a, b)), capture_output=True, text=True).returncode:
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
