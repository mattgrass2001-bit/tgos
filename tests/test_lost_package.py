"""A package that waited for the next start and went with the version that did not start is named (KI-416).

rpm-ostree puts a new package on the version that is loaded. When that version fails, greenboot goes back to the one before, which has no such package. The
journal and the notice at the login (tgos-failed-updates, `record`; src/tgos/dashboard/notice.py) spoke of the version alone.

UNIT: greenboot's part is the boot menu and the journal lines that it leaves. The stand-in for rpm-ostree is test_failed_updates.py's.
"""
import contextlib
import io

import pytest

from test_failed_updates import BACK, BAD, GOOD, NEXT, PC, dep, desk, fu, grub_says, listed, on, told, v      # noqa: F401
from tgos.dashboard import notice, updates
from tgos.dashboard.actions import CommandResult

GRUB, ENDED = grub_says(BAD), {"boot_counter": "-1", "tgos_counted": BAD}
AGAIN = "What you changed with rpm-ostree since then is gone too: package vlc. Make the change again if you need it."


def with_packages(d, *names):
    return d | {"requested-packages": list(names)}


def came_back(fu, left, runs, journal=BACK, grubenv=None):
    """The start after the way back: RUNS is the first entry, LEFT the second. Returns the journal's warnings and the notice."""
    pc = on(fu, PC([runs, left], journal=journal))
    pc.grubenv |= grubenv or {}
    fu.logged.clear()
    assert fu.main(["x", "record"]) == 0
    return "\n".join(m for p, m in fu.logged if p == 4), notice.update_notice_for(told(fu)).body


@pytest.mark.parametrize("before, loaded, lost", [([], [], False), (["mpv"], ["mpv"], False), ([], ["vlc"], True), (["mpv"], ["mpv", "vlc"], True)],
                         ids=["no package", "the package is in both", "a package was added", "one more was added"])
@pytest.mark.parametrize("journal, grubenv, says", [(BACK, {}, "didn't pass its checks at the start"), (GRUB, ENDED, "didn't finish starting"),
                                                     (GRUB, {}, "instead of the update 0.1.10")], ids=["failed its checks", "the count ended", "GRUB chose"])
def test_a_package_that_went_with_the_update_is_named(desk, before, loaded, lost, journal, grubenv, says):
    left, runs = with_packages(dep(v("0.1.10"), BAD), *loaded), with_packages(dep(v("0.1.9"), GOOD, booted=True), *before)
    log, body = came_back(desk, left, runs, journal, grubenv)
    assert says in body and "mpv" not in log + body
    assert ("package vlc: added on this PC and not in the running version" in log and f". {AGAIN} " in body) if lost else "vlc" not in log + body, (log, body)


@pytest.mark.parametrize("journal, grubenv, says", [(BACK, {}, "didn't pass its checks at the start"), (GRUB, ENDED, "didn't finish starting, several times in a row")])
def test_a_package_that_itself_kept_the_pc_from_starting_is_no_update(desk, journal, grubenv, says):
    left, runs = with_packages(dep(v("0.1.10"), BAD), "vlc"), dep(v("0.1.10"), BAD, booted=True, checksum="a" * 64)
    log, body = came_back(desk, left, runs, journal, grubenv)
    assert desk.load() == []                                # the image works without it, so updates do not skip it
    assert "package vlc: added on this PC" in log
    assert body == f"The start with what you changed with rpm-ostree (package vlc) {says}, so this PC runs 0.1.10 without that change."


def test_an_ordinary_start_beside_a_version_with_a_package_says_nothing(desk):
    """After `ujust tgos-updates back`, whose question named the package."""
    pc = on(desk, PC([dep(v("0.1.9"), GOOD, booted=True), with_packages(dep(v("0.1.10"), BAD), "vlc")]))
    assert desk.main(["x", "record"]) == 0 and pc.deps[0]["booted"]
    assert "lost" not in told(desk) and not any("vlc" in m for _p, m in desk.logged)


@pytest.mark.parametrize("left", ["", BAD])
def test_a_third_version_chosen_in_the_boot_menu_is_not_called_this_one_without_the_package(desk, left):
    """greenboot had gone back to 0.1.9, and the person then took 0.1.8, which never had to do with the package. Said only when it is noted what was left (LEFT), and of 0.1.9."""
    pc = on(desk, PC([dep(v("0.1.9"), GOOD), with_packages(dep(v("0.1.10"), BAD), "vlc"), dep(v("0.1.8"), NEXT, booted=True)], journal=BACK))
    pc.grubenv |= {"tgos_left": left} if left else {}
    assert desk.main(["x", "record"]) == 0
    if not left:
        assert notice.update_notice_for(told(desk)) is None and desk.load() == []
        return
    body = notice.update_notice_for(told(desk)).body
    assert "0.1.8" not in body and "0.1.9" in body and AGAIN in body and "without that change" not in body, body
    assert [e["digest"] for e in desk.load()] == [BAD]


def test_the_page_names_what_the_notice_has_no_room_for_until_something_is_loaded(desk):
    """The notice has room for the first ones only (tell() keeps 300 characters)."""
    many = [f"package-number-{n}" for n in range(8)]
    left, runs = with_packages(dep(v("0.1.10"), BAD), *many), dep(v("0.1.9"), GOOD, booted=True)
    came_back(desk, left, runs)
    page = shown_by(desk)
    assert len(page.news()) == 1 and page.lost.startswith("This start runs without what you changed with rpm-ostree: package package-number-0, ")
    assert all(name in page.lost for name in many) and page.lost.endswith(". If you still need it, make the change again.")
    on(desk, PC([with_packages(dep(v("0.1.9"), GOOD, staged=True, checksum="e" * 64), *many), runs, left]))              # made again
    assert "without what you changed" not in " ".join(shown_by(desk).news())


def shown_by(fu):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        assert fu.main(["x", "status", "--json"]) == 0
    return updates.view(CommandResult(updates.STATUS_COMMAND, 0, out.getvalue(), ""))


@pytest.mark.parametrize("package", ["vlc", "x" * 400, None], ids=["a package", "a long list", "a kernel parameter"])
def test_an_own_change_that_did_not_start_is_not_called_an_update(desk, package):
    """E-760: "instead of the update that was loaded ... The daily update can load it again". No update was loaded, and none brings the package back."""
    new = dep(v("0.1.10"), BAD, checksum="c" * 64) | {"requested-packages": [package] if package else []}
    on(desk, PC([dep(v("0.1.10"), BAD, booted=True, checksum="a" * 64), new], journal=grub_says("c" * 64)))
    assert desk.main(["x", "record"]) == 0 and listed(desk) == [] and told(desk)["kind"] == "change_not_started"
    n = notice.update_notice_for(told(desk))
    assert n.title == "TGOS started without your last change to it" and "update" not in n.body and len(n.body) <= 326        # " Click to see more." comes after it
    assert n.body.startswith("This start runs 0.1.10 without " + ("what you changed with rpm-ostree: package " + package[:9] if package else "that change (a kernel setting"))
    assert n.body.endswith("If you still need the change, make it again.")


def test_after_the_checks_of_a_version_that_had_run_the_package_is_named_too():
    say = notice.update_notice_for({"format": notice.UPDATE_FORMAT, "kind": "start_count_ended", "left": "0.1.10", "now": "0.1.9", "lost": "package vlc"})
    assert f"so this PC now runs 0.1.9. {AGAIN} Updates can load 0.1.10 again." in say.body


@pytest.mark.parametrize("bad", [None, 7, ["vlc"], "", "a\nb", "x" * 301])
def test_a_note_with_something_else_there_is_the_notice_without_it(bad):
    note = {"format": notice.UPDATE_FORMAT, "kind": "went_back", "left": "0.1.10", "now": "0.1.9"}
    assert notice.update_notice_for(note | {"lost": bad}) == notice.update_notice_for(note)


def test_a_long_list_of_packages_still_reaches_the_notice(desk):
    _log, body = came_back(desk, with_packages(dep(v("0.1.10"), BAD), *(f"package-number-{n}" for n in range(40))), dep(v("0.1.9"), GOOD, booted=True))
    assert "too: package package-number-0, package package-number-1 and more. Make the change again if you need it. Updates skip" in body and len(body) <= notice.BODY
