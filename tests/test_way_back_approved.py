"""Going back, and `ujust tgos-updates`, do what the person approved and nothing else, also while the boot menu changes meanwhile (KI-416, D-376).

Between the question and `ostree admin set-default` an update can be loaded, a package can be added, and an entry can move. The question is the real one
(`status --json`, updates.view, updates.back_command), and so are the root part and the recipe of 60-custom.just. The stand-in for rpm-ostree and ostree
is test_failed_updates.py's. What starts next is judged by ostree's own name of a deployment, CHECKSUM.SERIAL: a kernel parameter loads the same commit
once more, with the next serial (evidence/fixes/keep-version/rehearsal.txt, case 3).

UNIT: no ostree, no rpm-ostree and no password window run here.
"""
import json
import os
import subprocess
import sys

import pytest

from test_failed_updates import BAD, FILES, GOOD, NEXT, PC, REPO, SCRIPT, ask, dep, fu, listed, on, page, v      # noqa: F401
from tgos.dashboard import updates
from tgos.dashboard.actions import CommandResult

A, B, C, D = (x * 64 for x in "1234")                       # commits
SKIPS = "Until then this PC doesn't have the fixes in 0.1.10."
GONE = "What was loaded at that moment isn't loaded anymore: the next daily update loads an update again, and a package has to be added again."


def entry(number, image, commit, serial=0, **more):
    return dep(v(number), image, checksum=commit) | {"serial": serial, "id": f"default-{commit}.{serial}"} | {k.replace("_", "-"): x for k, x in more.items()}


def runs_110(*others):
    return PC([entry("0.1.10", BAD, A, booted=True), entry("0.1.9", GOOD, B), *others])


def question(fu, capsys, pc):
    """What the person approves: the page's view, and the arguments that its button hands to the root part."""
    seen = updates.view(CommandResult(updates.STATUS_COMMAND, 0, json.dumps(page(fu, capsys, None, pc=pc)), ""))
    assert seen.back == "possible", seen
    return seen, updates.back_command(seen)[2:]


def approve(fu, monkeypatch, capsys, args):
    """The password was right: the root part runs."""
    monkeypatch.setattr(fu.os, "geteuid", lambda: 0)
    rc = fu.main(["x", *args])
    return rc, capsys.readouterr().out


def ids(pc):
    return [d["id"] for d in pc.deps]


# --- going back ---------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("running_first", [True, False], ids=["the running one comes first", "the other one comes first"])
def test_the_running_one_of_two_entries_of_one_commit_is_kept(fu, monkeypatch, capsys, running_first):
    """0.1.9 was pinned and got a kernel parameter, then 0.1.10 came. Both have trouble, so the person starts the third entry and keeps "TGOS 0.1.9, which runs now"."""
    runs, parameter = entry("0.1.9", GOOD, B, booted=True, pinned=True), entry("0.1.9", GOOD, B, serial=1)
    pc = on(fu, PC([entry("0.1.10", BAD, A), *([runs, parameter] if running_first else [parameter, runs])]))
    seen, args = question(fu, capsys, pc)
    assert updates.question(seen)[1].startswith("TGOS 0.1.9 is running now, and this PC keeps starting with it. Updates skip")
    rc, out = approve(fu, monkeypatch, capsys, args)
    assert rc == 0 and "no restart is needed" in out and listed(fu) == [BAD], out
    assert ids(pc)[0] == runs["id"], f"{ids(pc)[0]} starts next, not {runs['id']}"


@pytest.mark.parametrize("swapped", [False, True], ids=["nothing changed", "they changed places"])
def test_two_entries_of_one_commit_change_places_after_the_question(fu, monkeypatch, capsys, swapped):
    """0.1.9 is there twice, once with a kernel parameter, and the yes is for the first of them. When the other one comes first meanwhile
    (`sudo ostree admin set-default`, or `bootc rollback` twice), the old yes must not start that one: the commit alone is the same (E-737)."""
    parameter, plain = entry("0.1.9", GOOD, B, serial=1), entry("0.1.9", GOOD, B)
    runs = entry("0.1.10", BAD, A, booted=True)
    pc = on(fu, PC([runs, parameter, plain]))
    _seen, args = question(fu, capsys, pc)
    if swapped:
        pc.deps = [runs, plain, parameter]
    was = ids(pc)
    rc, out = approve(fu, monkeypatch, capsys, args)
    if not swapped:                                         # the control: the entry of the question starts next
        assert rc == 0 and ids(pc)[0] == parameter["id"] and listed(fu) == [BAD], out
        return
    assert rc == 1 and "changed since the question" in out and "Nothing changed" in out and ids(pc) == was and listed(fu) == [], out
    _seen, args = question(fu, capsys, pc)                  # and a new question, with its own yes, works
    rc, out = approve(fu, monkeypatch, capsys, args)
    assert rc == 0 and ids(pc)[0] == plain["id"] and listed(fu) == [BAD], out


@pytest.mark.parametrize("serial", [9, 10, 123456])
def test_the_serial_may_have_more_than_one_digit(fu, monkeypatch, capsys, serial):
    """Each kernel parameter that is tried counts one further."""
    stays = entry("0.1.9", GOOD, B, serial=serial)
    pc = on(fu, PC([entry("0.1.10", BAD, A, booted=True), stays]))
    _seen, args = question(fu, capsys, pc)
    rc, out = approve(fu, monkeypatch, capsys, args)
    assert rc == 0 and ids(pc)[0] == stays["id"] and listed(fu) == [BAD], out


def test_a_loaded_copy_of_the_same_commit_with_another_serial_is_another_one(fu, monkeypatch, capsys):
    """A kernel parameter for the running version loads its own commit once more; the yes names the copy that goes by its serial too."""
    pc = on(fu, runs_110())
    alone, copy = pc.deps, [entry("0.1.10", BAD, A, serial=n, staged=True) for n in (1, 2)]
    pc.deps = [copy[0], *alone]
    _seen, args = question(fu, capsys, pc)
    assert args[-1] == f"{A}.1"
    pc.deps = [copy[1], *alone]
    rc, out = approve(fu, monkeypatch, capsys, args)
    assert rc == 1 and "changed since the question" in out and ids(pc)[0] == copy[1]["id"] and listed(fu) == [], out


@pytest.mark.parametrize("before, after", [(["vlc"], ["vlc"]), ([], ["vlc"]), (["vlc"], ["vlc", "htop"])], ids=["the one of the question", "it came after the question", "another one since"])
def test_a_loaded_copy_goes_only_if_the_question_named_it(fu, monkeypatch, capsys, before, after):
    """`rpm-ostree install` in 0.1.10 loads a copy of 0.1.10, and going back drops it."""
    pc = on(fu, runs_110())
    alone = pc.deps
    loaded = {n: entry("0.1.10", BAD, x, staged=True, requested_packages=["vlc", "htop"][:n]) for n, x in ((1, C), (2, D))}
    pc.deps = [loaded[len(p)] for p in [before] if p] + alone
    seen, args = question(fu, capsys, pc)
    assert ("package vlc" in updates.question(seen)[1]) is bool(before)
    pc.deps = [loaded[len(after)]] + alone
    was = ids(pc)
    rc, out = approve(fu, monkeypatch, capsys, args)
    if before == after:                                     # the control: what was named may go
        assert rc == 0 and ids(pc) == [alone[1]["id"], alone[0]["id"]] and listed(fu) == [BAD], out
    else:
        assert rc == 1 and "changed since the question" in out and "Nothing changed" in out and ids(pc) == was and listed(fu) == [], out


def test_the_terminal_hands_the_loaded_copy_over_too(fu, monkeypatch):
    on(fu, runs_110()).deps.insert(0, entry("0.1.10", BAD, C, staged=True))
    ask(fu, monkeypatch, "y", root=False)
    ran = []
    monkeypatch.setattr(fu.subprocess, "run", lambda cmd, **_: ran.append(cmd) or subprocess.CompletedProcess(cmd, 0))
    assert fu.main(["x", "back"]) == 0 and ran == [["pkexec", fu.SELF, "back-now", BAD, f"{B}.0", f"{C}.0"]]


@pytest.mark.parametrize("loads", [False, True], ids=["nothing is loaded", "0.1.11 is loaded"])
def test_an_update_loaded_while_the_starts_are_counted_is_not_lost(fu, monkeypatch, capsys, tmp_path, loads):
    """Counting the next starts (D-176) asks bootc, which can take 30 seconds, and `sudo bootc upgrade` typed by hand is in no unit that `back` waits for."""
    (tmp_path / "ostree-booted").touch()
    monkeypatch.setattr(fu, "OSTREE_BOOTED", tmp_path / "ostree-booted")
    monkeypatch.setattr(fu, "checked_now", lambda: True)
    monkeypatch.setattr(fu, "edit_env", lambda *args: None)
    counts, count = [], fu.arm_next
    monkeypatch.setattr(fu, "arm_next", lambda to=None: counts.append(to and to["checksum"]) or count(to))
    pc = on(fu, runs_110())
    _seen, args = question(fu, capsys, pc)
    new, asked = entry("0.1.11", NEXT, C, staged=True), []

    def run(cmd, timeout=120):
        if cmd[0] == "bootc" and not asked:
            asked.append(cmd)
            pc.deps = [new] * loads + pc.deps
        return pc.run(cmd, timeout)
    fu.run = run
    rc, out = approve(fu, monkeypatch, capsys, args)
    assert asked and counts == [B, None], "the count is for 0.1.9, and then again for what really starts next, also when nothing was changed"
    if loads:
        assert rc == 1 and ids(pc)[0] == new["id"] and listed(fu) == [], out
    else:
        assert rc == 0 and ids(pc)[0] == f"default-{B}.0" and listed(fu) == [BAD], out


@pytest.mark.parametrize("menu, left", [
    ([entry("0.1.10", BAD, A, booted=True), entry("0.1.9", GOOD, B)], [f"default-{A}.0", f"default-{B}.0"]),
    ([entry("0.1.10", BAD, A), entry("0.1.9", GOOD, B, serial=1), entry("0.1.9", GOOD, B, booted=True)], [f"default-{B}.1", f"default-{A}.0", f"default-{B}.0"]),
], ids=["0.1.10 stays first", "the same commit with a kernel parameter comes first"])
def test_an_update_that_goes_while_ostree_waits_for_its_lock_is_told(fu, monkeypatch, capsys, menu, left):
    """The gap that stays: ostree counts its list after the wait, and the index is from before it."""
    pc = on(fu, PC(menu))
    _seen, args = question(fu, capsys, pc)

    def run(cmd, timeout=120):
        if cmd[0] == "ostree":
            pc.deps = [entry("0.1.11", NEXT, C, staged=True)] + pc.deps
        return pc.run(cmd, timeout)
    fu.run = run
    rc, out = approve(fu, monkeypatch, capsys, args)
    assert rc == 1 and ids(pc) == left and listed(fu) == [], out
    assert "couldn't be made the next start" in out and GONE in out, out


def test_the_question_says_what_the_older_version_lacks(fu, monkeypatch, capsys):
    pc = on(fu, runs_110())
    assert SKIPS in updates.question(question(fu, capsys, pc)[0])[1]
    ask(fu, monkeypatch, "n")
    assert fu.main(["x", "back"]) == 1 and SKIPS in capsys.readouterr().out


# --- `ujust tgos-updates` and its `hold` ----------------------------------------------------------------------------------------------------------------------
STAND_INS = {
    "rpm-ostree": "#!/bin/sh\nexec jq '{deployments: ., transaction: WORKS}' STATE\n",
    "systemctl": "#!/bin/sh\necho UPDATER\n",
    "pkexec": "#!/bin/sh\ncp MEANWHILE STATE                      # the time that the password takes\np=$1; shift\n"
              "case $p in */tgos-failed-updates) exec PYTHON -I SCRIPT \"$@\" ;; *) exec $p \"$@\" ;; esac\n",
    "ostree": "#!PYTHON\nimport json, os, sys\nif os.path.exists('BROKEN'):\n    sys.exit('error: Remounting /sysroot read-write: Permission denied')\nif os.path.exists('LATE'):\n    os.replace('LATE', 'STATE')           # ostree waited for its lock\ndeps, i = json.load(open('STATE')), int(sys.argv[3])\n"
              "assert sys.argv[1:3] == ['admin', 'set-default']\njson.dump([deps[i]] + [d for n, d in enumerate(deps) if n != i and not d['staged']], open('STATE', 'w'))\n",
}


@pytest.mark.skipif(sys.platform != "linux", reason="needs bash and jq")
@pytest.mark.parametrize("word", ["", "hold"])
@pytest.mark.parametrize("arrives", ["nothing", "an update", "an update is still loading", "a package is still being added", "an update while ostree waits", "ostree's error"])
def test_the_recipe_puts_the_running_version_first_or_says_what_happened(tmp_path, word, arrives):
    """0.1.9 was started from the boot menu, where it is the third entry; 0.1.10 is the next start, and a pinned 0.1.8 stands between them. While the password is
    typed, or while ostree waits for its lock, the daily update loads 0.1.11."""
    at = "ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/"
    runs = dep(v("0.1.9"), GOOD, booted=True) | {"container-image-reference": at + ("tgos:0.1.9" if word else "tgos:stable")}
    other = dep(v("0.1.10"), BAD) | {"container-image-reference": at + ("tgos:stable" if word else "tgos-dev:latest")}
    pinned, new = dep(v("0.1.8"), "sha256:" + D) | {"pinned": True}, dep(v("0.1.11"), NEXT, staged=True)
    deps = [other, pinned, runs]
    files = {"STATE": deps, "MEANWHILE": [new] * (arrives == "an update") + deps, "INFO": {"variant": "desktop", "tgos_version": "0.1.9"}}
    if arrives == "an update while ostree waits":
        files["LATE"] = [new] + deps
    if arrives == "a package is still being added":         # `rpm-ostree install` by hand: it holds ostree's lock until the package is loaded
        files["LATE"] = [runs | {"booted": False, "staged": True, "checksum": C, "requested-packages": ["vlc"]}] + deps
    if arrives == "ostree's error":
        files["BROKEN"] = []
    for name, doc in files.items():
        (tmp_path / name).write_text(json.dumps(doc))
    program, notes = SCRIPT.read_text(), 'Path("/var/lib/tgos/failed-updates.json")'
    assert program.count(notes) == 1
    (tmp_path / "program").write_text(program.replace(notes, f'Path("{tmp_path}/notes.json")'))               # not into the folder of the machine that runs the tests
    words = {name: str(tmp_path / name) for name in ("STATE", "MEANWHILE", "LATE", "BROKEN")} | {"PYTHON": sys.executable, "SCRIPT": str(tmp_path / "program")}
    words["UPDATER"] = "activating" if arrives == "an update is still loading" else "inactive"
    words["WORKS"] = '["PkgChange", ":1.42", "/"]' if arrives == "a package is still being added" else "null"
    (tmp_path / "bin").mkdir()
    for name, text in STAND_INS.items():
        for a, b in words.items():
            text = text.replace(a, b)
        (tmp_path / "bin" / name).write_text(text)
        (tmp_path / "bin" / name).chmod(0o755)
    recipe = (FILES / "usr/share/ublue-os/just/60-custom.just").read_text().split('\ntgos-updates WHAT="":\n', 1)[1].split("\n\n", 1)[0]
    for a, b in (("{{ WHAT }}", word), ("/usr/share/tgos/image-info.json", f"{tmp_path}/INFO"), ("/usr/lib/tgos/data/update-source.json", f"{REPO}/data/update-source.json")):
        assert recipe.count(a) == 1
        recipe = recipe.replace(a, b)
    (tmp_path / "recipe").write_text("\n".join(line.removeprefix("    ") for line in recipe.splitlines()) + "\n")
    r = subprocess.run(["bash", str(tmp_path / "recipe")], input="y\n", capture_output=True, text=True, timeout=60, env=dict(os.environ, PATH=f"{tmp_path}/bin:{os.environ['PATH']}"))
    out, after = r.stdout + r.stderr, json.loads((tmp_path / "STATE").read_text())
    assert f"The next start would run version {v('0.1.10')}" in out, out
    if arrives == "nothing":                                # the control
        assert r.returncode == 0 and after == [runs, other, pinned] and f"{v('0.1.9')}" in out and GONE not in out, out
    elif arrives == "an update":
        assert r.returncode == 1 and after == [new] + deps and f"{v('0.1.11')} (" in out and "is loaded for the next start already" in out and "Run this again" in out, out
    elif arrives in ("an update is still loading", "a package is still being added"):
        assert r.returncode == 1 and after == deps and "An update is running right now" in out, out
    elif arrives == "ostree's error":
        assert r.returncode == 1 and after == deps and "Permission denied" in out and "The order did not change (see the message above)" in out, out
    else:                                                   # the second look finds the running version's new place
        assert r.returncode == 0 and after[0] == runs and new not in after and GONE in out, out
