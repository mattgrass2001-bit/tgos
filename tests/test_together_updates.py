"""Updates, ways back and a person's own changes on one PC, step after step (cases 01, 04, 10 and 12 of evidence/together/README.md).

tests/test_failed_updates.py, tests/test_ask_first.py and tests/test_edge_recovery.py show each part by itself. Here the parts follow one another as they do on a PC, and each test reads what starts next from the
deployments, never from a message. The program is the real tgos-failed-updates with every step of a daily update and of a healthy start; ostree, rpm-ostree, bootc, GRUB, greenboot and the registry are the
stand-ins of those three files. UNIT: no image is loaded and nothing starts.
"""
from __future__ import annotations

import contextlib
import io
import json
import re
import subprocess

import pytest

import softboot
from test_ask_first import Net, day
from test_failed_updates import BACK, BAD, GOOD, NEXT, NORMAL, PC, REF, REPO, TIMER_ON, ask, dep, desk, fu, listed, on, page, told, v         # noqa: F401
from tgos.dashboard import notice, updates
from tgos.dashboard.actions import CommandResult


def shown(printed: str) -> updates.UpdatesView:
    """The dashboard's page Updates from what `tgos-failed-updates status --json` printed."""
    return updates.view(CommandResult(updates.STATUS_COMMAND, 0, printed, ""))


def loaded(pc) -> list[str]:
    return [d["container-image-reference-digest"] for d in pc.deps if d["staged"]]


# --- case 01: two installations with one version number, while the question is open -------------------------------------------------------------------------------------------

A, B, C, D = (x * 64 for x in "1234")                                                    # commits


def installation(number, image, commit, packages=(), **kw):
    """A deployment with the name that ostree gives it. Nothing else tells two installations of one version apart for certain."""
    return dep(v(number), image, checksum=commit) | {"serial": 0, "id": f"default-{commit}.0", "requested-packages": list(packages)} | kw


@pytest.mark.parametrize("change", ["nothing", "the two change places", "the approved one is gone", "the approved one is made anew with a package"])
def test_of_two_installations_of_one_version_only_the_approved_one_is_taken(fu, monkeypatch, capsys, change):                                                    # noqa: F811
    """0.1.10 runs. The boot menu has 0.1.9 twice, from one image, and only one of the two has the package "vlc". The page asks about the first of them. Whatever happens to the two before the
    password is typed, either that very installation starts next or nothing changes; then the page asks again, about what is there now, and that answer works."""
    with_vlc, plain = installation("0.1.9", GOOD, B, ["vlc"]), installation("0.1.9", GOOD, C, pinned=True)
    runs = installation("0.1.10", BAD, A, ["vlc"], booted=True)
    pc = on(fu, PC([runs, with_vlc, plain]))
    monkeypatch.setattr(fu.os, "geteuid", lambda: 0)

    def question():
        seen = shown(json.dumps(page(fu, capsys, None, pc=pc)))
        assert (seen.back, seen.keep, seen.leave) == ("possible", "0.1.9", "0.1.10")
        return updates.back_command(seen)[2:]

    def approve(args):
        return fu.main(["x", *args]), capsys.readouterr().out
    approved = question()
    pc.deps = {"nothing": pc.deps, "the two change places": [runs, plain, with_vlc], "the approved one is gone": [runs, plain],
               "the approved one is made anew with a package": [runs, installation("0.1.9", GOOD, D, ["vlc", "htop"]), plain]}[change]
    before = [d["id"] for d in pc.deps]
    if change != "nothing":
        rc, said = approve(approved)
        assert rc == 1 and "changed since the question" in said and "Nothing changed" in said, said
        assert [d["id"] for d in pc.deps] == before and listed(fu) == [] and not [c for c in pc.calls if c[0] == "ostree"]
        approved = question()
    first = pc.deps[1]["id"]
    rc, said = approve(approved)
    assert rc == 0 and pc.deps[0]["id"] == first and listed(fu) == [BAD], said


# --- case 04: the PC came back by itself, and what it says about that --------------------------------------------------------------------------------------------------------

@pytest.fixture
def pc_of(tmp_path, monkeypatch):
    """softboot's PC (GRUB, greenboot and ostree in memory) with the program's own list and note, in files."""
    def make(kinds, menu, numbers):
        monkeypatch.setattr(softboot, "NUMBER", numbers)
        real = softboot.program()                                                        # the functions that softboot replaces
        pc = softboot.PC(kinds, menu)
        pc.fu.STATE, pc.fu.BEFORE, pc.fu.BOOT_ID = tmp_path / "lib/failed-updates.json", tmp_path / "run", tmp_path / "boot_id"
        pc.fu.SOURCE = REPO / "data/update-source.json"
        pc.fu.BOOT_ID.write_text("6d1a7c58-0b7e-4f5e-9a35-2f1c0e8b9d41\n")
        for name in ("load", "save", "tell"):
            setattr(pc.fu, name, type(real.tell)(getattr(real, name).__code__, pc.fu.__dict__, name, getattr(real, name).__defaults__))
        return pc
    return make


def on_the_screen(pc):
    """(the login notice, the page Updates) of the start that runs now."""
    said = notice.update_notice_for(json.loads(pc.fu.note_file().read_text()))
    with contextlib.redirect_stdout(io.StringIO()) as out:
        assert pc.fu.main(["x", "status", "--json"]) == 0
    return said, shown(out.getvalue())


@pytest.mark.parametrize("numbers", [{"A": 9, "N": 10}, {"A": 10, "N": 10}], ids=["0.1.9 and 0.1.10", "two builds of 0.1.10"])
@pytest.mark.parametrize("kind", ["dies", "fails", "noload"])
def test_the_notice_and_the_page_name_the_version_that_the_pc_came_back_to(pc_of, kind, numbers):
    """A runs, and the update N is loaded. N never finishes a start, fails greenboot's check, or cannot be loaded by GRUB. Which version runs is asked of the simulation; the login notice and the page Updates have
    to name that one, and nothing on the page leads away from it. The start before the update and the one after the way back are ordinary ones."""
    pc = pc_of({"A": "ok", "N": kind}, ["A"], numbers)
    assert pc.start() == "healthy" and pc.booted == "A"
    pc.shut_down("N")
    assert "healthy" in (pc.start() for _ in range(8)), "the PC does not come back by itself"
    assert pc.booted == "A" and pc.menu == ["A", "N"]                                    # A runs, and it starts again
    said, seen = on_the_screen(pc)
    a, n = f"0.1.{numbers['A']}", f"0.1.{numbers['N']}"
    if a == n:                                                                           # one number: only the build tells them apart
        a, n = f"{a} (build {softboot.digest('A')[7:19]})", f"{n} (build {softboot.digest('N')[7:19]})"
    runs = re.search(r"this PC runs (.+?) again\.|This start runs (.+?) instead of the update", said.body)
    assert (runs[1] or runs[2]) == a and re.search(r"[Tt]he update (.+?)( did not|\. )", said.body)[1] == n, said.body
    assert seen.running == f"TGOS 0.1.{numbers['A']}" and seen.next_start == seen.restart == seen.ready == ""
    if numbers["A"] == numbers["N"]:
        assert seen.back == "none"
    else:
        assert (seen.keep, seen.leave, seen.back_restart, seen.back) == (a, n, False, "possible" if kind == "noload" else "done"), seen.back_text
    # N is skipped from now on, except where GRUB's choice cannot be told from the person's (D-036); and all this is said once
    assert [e["digest"] for e in pc.fu.load()] == ([] if kind == "noload" else [softboot.digest("N")])
    pc.shut_down()
    assert pc.start() == "healthy" and pc.booted == "A" and on_the_screen(pc)[0] is None


# --- case 10: a backup from before the project took a release back -----------------------------------------------------------------------------------------------------------
# 0.1.10 turned out to be bad. The project moved the address back to 0.1.9 and later publishes 0.1.9's content once more as 0.1.11 (D-304). The PC was restored from a backup, so its files in /var/lib/tgos know
# nothing of that, or something old.

OLD, WITHDRAWN, AGAIN = (GOOD, v("0.1.9")), (BAD, v("0.1.10")), (NEXT, v("0.1.11"))      # the address names one of these, as (digest, version)
FAILED = {"digest": BAD, "image": REF, "version": v("0.1.10"), "failed_at": "2026-12-20T04:00:00Z", "came_back_to": v("0.1.9")}
LEFT, OFFERED = FAILED | {"by": "user"}, {**FAILED, "digest": GOOD, "version": v("0.1.9"), "came_back_to": v("0.1.10"), "by": "older", "told": True}


def restored(fu, runs, *others, entries=None, text=None):                                # noqa: F811
    """The PC as its backup had it: RUNS and OTHERS in the boot menu, and the list of that day (None: no file yet)."""
    if entries is not None or text is not None:
        fu.STATE.parent.mkdir(parents=True, exist_ok=True)
        fu.STATE.write_text(text if text is not None else json.dumps({"format": fu.FORMAT, "entries": entries}))
    fu.write_json(fu.last_file(), {"format": fu.LAST_FORMAT, "digest": runs[0], "version": runs[1]})      # it started this version before the backup was made
    pc = on(fu, Net([dep(runs[1], runs[0], booted=True), *(dep(o[1], o[0]) for o in others)]))
    pc.shows = TIMER_ON
    return pc


def restarts(pc) -> None:
    """ostree writes the loaded version into the boot menu, keeps the running one behind it and removes the others; then the first entry starts."""
    if pc.deps[0]["staged"]:
        pc.deps = [d for d in pc.deps if d["staged"] or d["booted"]]
    pc.deps = [d | {"staged": False, "booted": n == 0} for n, d in enumerate(pc.deps)]


BACKUPS = {
    "knows nothing of 0.1.10": ((OLD,), {}),
    "0.1.10 failed here": ((OLD, WITHDRAWN), {"entries": [FAILED]}),
    "a person left 0.1.10": ((OLD, WITHDRAWN), {"entries": [LEFT]}),
    "runs 0.1.10": ((WITHDRAWN, OLD), {}),
    "runs 0.1.10, with an old offer on the list": ((WITHDRAWN, OLD), {"entries": [OFFERED]}),
    "a list of a later format": ((OLD,), {"text": json.dumps({"format": "tgos-failed-updates/2", "entries": [FAILED]})}),
}


@pytest.mark.parametrize("backup", BACKUPS)
def test_a_restored_pc_follows_what_the_project_offers_now(desk, backup):                # noqa: F811
    """While 0.1.10 was the current version, a PC that knows nothing of it took it: the normal update. After the address went back no PC loads 0.1.10 any more, whatever its old list says, and one that runs it
    keeps running, is told why nothing came, and can go back to 0.1.9. The new number then reaches every one of them, and stays."""
    versions, holds = BACKUPS[backup]
    runs = versions[0]
    if runs is OLD:                                                                      # the control: the day before the withdrawal
        pc = restored(desk, *versions, **holds)
        pc.names = WITHDRAWN
        day(desk, pc)
        assert loaded(pc) == ([] if "entries" in holds else [BAD]), "a PC skips 0.1.10 only for a reason of its own"

    pc = restored(desk, *versions, **holds)                                              # the backup is put back, and the PC meets the address of today
    pc.names = OLD
    before = json.dumps(pc.deps)
    for unit in ("uupd", "uupd-manual", "uupd"):
        day(desk, pc, unit)
        assert json.dumps(pc.deps) == before, "nothing is loaded, and the boot menu is as it was"
    if runs is WITHDRAWN:
        assert desk.main(["x", "record"]) == 0                                           # the next healthy start
        note = told(desk)
        if "entries" in holds:                                                           # it was told of this offer before the backup was made
            assert note["kind"] == "none"
        else:
            assert (note["kind"], note["left"], note["now"]) == ("older_offered", "0.1.9", "0.1.10")
        back = desk.facts()["back"]
        assert back["possible"] is True and (back["leave"], back["keep"], back["digest"]) == ("0.1.10", "0.1.9", BAD)

    pc.names = AGAIN                                                                     # the project publishes the good content with a higher number
    assert day(desk, pc) and loaded(pc) == [NEXT]
    restarts(pc)
    assert desk.main(["x", "record"]) == 0 and pc.next_start() == NEXT
    day(desk, pc)                                                                        # and the day after brings nothing more
    assert loaded(pc) == [] and pc.next_start() == NEXT


def test_a_restored_pc_with_the_withdrawn_version_can_go_back_today(desk, monkeypatch):  # noqa: F811
    """The way that needs no new version: `ujust tgos-updates back`. 0.1.10 is then skipped because the person left it, no daily update brings it again, and 0.1.11 comes as usual."""
    pc = restored(desk, WITHDRAWN, OLD)
    pc.names = OLD
    day(desk, pc)
    ask(desk, monkeypatch, "y")
    assert desk.main(["x", "back"]) == 0 and pc.next_start() == GOOD
    restarts(pc)
    assert desk.main(["x", "record"]) == 0
    assert {e["digest"]: e.get("by") for e in desk.load()} == {BAD: "user"}
    day(desk, pc)
    assert loaded(pc) == [] and pc.next_start() == GOOD
    pc.names = AGAIN
    assert day(desk, pc) and loaded(pc) == [NEXT]


@pytest.mark.parametrize("runs", [OLD, WITHDRAWN], ids=["runs 0.1.9", "runs 0.1.10"])
def test_without_the_internet_nothing_changes_and_nothing_is_forgotten(desk, runs):      # noqa: F811
    """The restored PC is offline for three days: neither the question nor the update gets an answer. Its boot menu and its list stay byte for byte. An offer that came before is still told at the next start,
    without one nothing is told, and the first day with a connection counts like any other."""
    pc = restored(desk, runs, WITHDRAWN if runs is OLD else OLD, entries=[FAILED if runs is OLD else {k: x for k, x in OFFERED.items() if k != "told"}])
    pc.names, pc.loads = OLD, runs                                                       # the tool finds nothing new, because it reaches nothing
    pc.broken = subprocess.CalledProcessError(1, ["skopeo"], "", "dial tcp: lookup ghcr.io: no such host")
    menu, list_ = json.dumps(pc.deps), desk.STATE.read_bytes()
    for _ in range(3):
        day(desk, pc)
        assert json.dumps(pc.deps) == menu and desk.STATE.read_bytes() == list_
    assert desk.main(["x", "record"]) == 0 and told(desk)["kind"] == ("none" if runs is OLD else "older_offered")
    pc.broken = pc.loads = None
    day(desk, pc)
    assert json.dumps(pc.deps) == menu
    pc.names = AGAIN
    assert day(desk, pc) and loaded(pc) == [NEXT]


def test_the_three_reasons_to_skip_a_version_are_told_apart(desk):                       # noqa: F811
    """On one PC: a version that failed here, one that a person left, and one that the address offered although it is older. The page Updates and the journal each give the reason of that very version. Only the
    offer of an older one speaks of what the project publishes."""
    left, failed = "sha256:" + "d" * 64, "sha256:" + "e" * 64
    pc = restored(desk, WITHDRAWN, entries=[FAILED | {"digest": failed, "version": v("0.1.7")}, LEFT | {"digest": left, "version": v("0.1.8")}])
    pc.names = OLD
    day(desk, pc)
    a, b, c = sorted(shown(json.dumps(desk.facts())).skipped)
    assert a.startswith("0.1.7 (") and "failed its start-up checks here" in a and " left " not in a
    assert b.startswith("0.1.8 (") and " left " in b and "failed" not in b
    assert c.startswith("0.1.9 (") and "older than 0.1.10" in c and "failed" not in c and " left " not in c
    journal = {}
    for digest, version in ((failed, v("0.1.7")), (left, v("0.1.8")), OLD):
        desk.logged.clear()
        pc.names = (digest, version)
        assert not day(desk, pc)
        journal[digest] = next(m for _, m in desk.logged if "It was not loaded" in m)
    withdrawn = "If the version that runs was taken back"
    assert "failed its start-up health check on this PC" in journal[failed] and withdrawn not in journal[failed]
    assert "was left with `ujust tgos-updates back`" in journal[left] and withdrawn not in journal[left]
    assert "is older than the running version" in journal[GOOD] and withdrawn in journal[GOOD] and "failed" not in journal[GOOD]


# --- case 12: a failed update and a package of the person's own --------------------------------------------------------------------------------------------------------------

COMMITS = iter(f"{n:064x}" for n in range(1, 10 ** 6))


def adds(pc, package: str) -> None:
    """`sudo rpm-ostree install PACKAGE`: the loaded version, or else the first one of the boot menu, once more with the package."""
    first = pc.deps[0]
    new = dict(first, booted=False, staged=True, checksum=next(COMMITS)) | {"requested-packages": [*first["requested-packages"], package]}
    pc.deps = [new, *(d for d in pc.deps if not d["staged"])]


def fails_and_comes_back(fu, pc) -> None:                                                # noqa: F811
    """The loaded version starts, fails greenboot's check at each of its starts, and greenboot makes the one before the first entry again."""
    restarts(pc)
    bad, good, *rest = pc.deps
    pc.deps = [good | {"booted": True}, bad | {"booted": False}, *rest]
    pc.journal = BACK
    assert fu.main(["x", "record"]) == 0
    pc.journal = NORMAL


def runs_now(pc):
    d = next(d for d in pc.deps if d["booted"])
    return d["container-image-reference-digest"], d["requested-packages"]


def test_a_queued_package_survives_the_daily_update_and_three_more_failures(desk):       # noqa: F811
    """After each way back the person adds one more package. The daily update leaves it where it is, the restart brings it, and it is still there after the failed version was tried again by hand and failed again.
    The failed version is on the list once, and the next version comes with all packages."""
    pc = on(desk, Net([dep(v("0.1.9"), GOOD, booted=True)]))
    pc.names = WITHDRAWN
    assert day(desk, pc) and pc.next_start() == BAD                                      # the control: an update that nobody knows as bad is loaded
    fails_and_comes_back(desk, pc)
    have = []
    for package in ("vlc", "mpv", "cowsay"):
        adds(pc, package)
        have.append(package)
        queued = pc.deps[0]
        for unit in ("uupd", "uupd-manual"):
            assert not day(desk, pc, unit, tool="rpm-ostree") and pc.deps[0] == queued, "what waits for the next start is untouched"
        restarts(pc)
        assert desk.main(["x", "record"]) == 0 and runs_now(pc) == (GOOD, have)
        pc.deps = [dep(WITHDRAWN[1], BAD, staged=True, checksum=next(COMMITS)) | {"requested-packages": list(have)}, *pc.deps]        # `sudo rpm-ostree upgrade`, by hand
        assert day(desk, pc, tool="rpm-ostree") and pc.next_start() == BAD               # the update leaves what a person loaded
        fails_and_comes_back(desk, pc)
        assert runs_now(pc) == (GOOD, have) and pc.next_start() == GOOD and listed(desk) == [BAD]
        assert (told(desk)["kind"], told(desk)["left"], told(desk)["now"]) == ("went_back", "0.1.10", "0.1.9")
    pc.names = AGAIN
    assert day(desk, pc, tool="rpm-ostree")
    restarts(pc)
    assert desk.main(["x", "record"]) == 0
    assert runs_now(pc) == (NEXT, ["vlc", "mpv", "cowsay"]) and told(desk)["kind"] == "updated"


@pytest.mark.parametrize("answer", ["the address names it only after the question", "nobody answers the question"])
def test_when_the_failed_version_comes_all_the_same_the_lost_package_is_named(desk, answer):         # noqa: F811
    """The one way in which the daily update still takes a queued package away. The rejected version goes again, the healthy one starts next, and the journal names the package and the command."""
    pc = on(desk, Net([dep(v("0.1.9"), GOOD, booted=True), dep(v("0.1.10"), BAD)]))
    desk.save([{"digest": BAD, "version": v("0.1.10"), "failed_at": "2026-12-20T04:00:00Z"}])
    adds(pc, "vlc")
    if answer.startswith("nobody"):
        pc.broken, pc.names = "", WITHDRAWN
    else:
        pc.names, pc.loads = AGAIN, WITHDRAWN
    assert day(desk, pc, tool="rpm-ostree")
    assert [d["container-image-reference-digest"] for d in pc.deps] == [GOOD, BAD] and pc.next_start() == GOOD
    said = [m for p, m in desk.logged if p == 4]
    assert any("package vlc" in m and "`sudo rpm-ostree install NAME`" in m for m in said), said
