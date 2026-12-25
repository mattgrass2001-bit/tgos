"""An update that was loaded and could not be written into the boot menu at the shutdown is told (KI-250): /boot or the disk was full, for example.

ostree writes a loaded version into /boot at the very end of the shutdown. When that fails, the PC starts the version it had, the next daily update loads the same version
again and ends "successfully", and that repeats every day. ostree's words below are those of ostree 2025.6 on a soft PC (evidence/update-recovery-edges/)."""
from __future__ import annotations

import errno
import json
import os
import subprocess

import pytest
from test_failed_updates import BACK, BAD, DESK_BOOT, GOOD, GRUB, NEXT, PC, TIMER_ON, dep, desk, fu, listed, on, page, told, v  # noqa: F401 (fixtures)

from tgos.dashboard import notice
from tgos.dashboard import updates as upd
from tgos.dashboard.actions import CommandResult

UNIT = "ostree-boot-complete.service"
REASON = "error: ostree-finalize-staged.service failed on previous boot: {}\n"
ASKED = ["journalctl", "-q", "-b", "0", "-u", UNIT, "-o", "cat", "--no-pager"]
FULL = "Starting ostree-boot-complete.service - OSTree Complete Boot...\nerror: ostree-finalize-staged.service failed on previous boot: Installing kernel: regfile copy: No space left on device\n"


class Lost(PC):
    """A PC whose last shutdown could not write the loaded version: ostree's unit failed in this start, and its journal says why."""

    def __init__(self, deps, said=FULL, state="failed", **kw):
        super().__init__(deps, **kw)
        self.said, self.shows = said, {UNIT: {"ActiveState": state}}

    def ask(self, cmd, timeout=10):
        if cmd == ASKED:
            self.calls.append(cmd)
            if isinstance(self.said, Exception):
                raise self.said
            return self.said
        return super().ask(cmd, timeout)


@pytest.fixture
def room(desk, monkeypatch):  # noqa: F811
    """How many bytes are free, by folder; two file systems, or one when "one" is set."""
    free = {"/boot": 1 << 40, "/sysroot": 1 << 40}
    stat = os.stat
    monkeypatch.setattr(desk.os, "statvfs", lambda f: type("S", (), {"f_bavail": free[f] // 4096, "f_frsize": 4096}))
    monkeypatch.setattr(desk.os, "stat", lambda f, *a, **k: type("S", (), {"st_dev": 0 if "one" in free else list(free).index(f)}) if f in ("/boot", "/sysroot") else stat(f, *a, **k))
    return free


ONE = [dep("0.1.8", GOOD, booted=True)]


MIB = 1 << 20


@pytest.mark.parametrize("boot, disk, why", [
    (20, 1 << 20, "the boot partition (/boot) was full"), (1 << 20, 20, "the disk was full"), (1 << 20, 1 << 20, "there was no room for it"),
    (420, 0, "the disk was full"),                                           # a /boot of 1 GB has no more room than that in the normal state
    (511, 1 << 20, "the boot partition (/boot) was full"), (513, 1 << 20, "there was no room for it"),
])
def test_a_full_partition_that_keeps_the_update_out_is_told_at_the_login(desk, room, boot, disk, why):  # noqa: F811
    room |= {"/boot": boot * MIB, "/sysroot": disk * MIB}
    on(desk, Lost(ONE))
    assert desk.main(["x", "record"]) == 0 and listed(desk) == []
    assert told(desk) == {"format": "tgos-update-notice/1", "boot_id": DESK_BOOT, "kind": "not_written", "left": "", "now": "0.1.8", "why": why}
    assert any(p == 4 and "No space left on device" in m and "could not be written into the boot menu" in m for p, m in desk.logged)
    n = notice.update_notice_for(told(desk))
    assert n.title == "TGOS couldn't install the last update" and n.page == "updates"
    assert "Updates try it again every day" not in n.body                      # not with the daily update off, and not a change made by hand
    assert n.body.startswith(f"This PC still runs 0.1.8. The update couldn't be saved at the last shutdown: {why}. " + (
        "Delete a game that you don't play" if why == "the disk was full" else "The help page on the Updates page of the TGOS Security Dashboard says what to do."))


def test_a_boot_folder_on_the_disk_is_no_partition(desk, room):  # noqa: F811
    room |= {"/boot": 0, "/sysroot": 0, "one": 1}
    on(desk, Lost(ONE))
    desk.main(["x", "record"])
    assert told(desk)["why"] == "the disk was full"


def test_a_full_partition_is_known_in_the_systems_language(desk, room, monkeypatch):  # noqa: F811
    """ostree takes "No space left on device" from the C library, which translates it."""
    german = "Auf dem Gerät ist kein Speicherplatz mehr verfügbar"
    now, set_to = ["C"], []
    monkeypatch.setattr(desk.locale, "setlocale", lambda what, to=None: (set_to.append(to), now.__setitem__(0, to))[0] if to is not None else now[0])
    monkeypatch.setattr(desk.os, "strerror", lambda n: {errno.ENOSPC: german if now[0] == "" else "No space left on device"}[n])
    room["/boot"] = 0
    on(desk, Lost(ONE, said=REASON.format(f"Installing kernel: regfile copy: {german}")))
    desk.main(["x", "record"])
    assert told(desk)["why"] == "the boot partition (/boot) was full" and set_to == ["", "C"]


@pytest.mark.parametrize("said, why", [("fsync: Input/output error\x1b[0m", "fsync: Input/output error[0m"), ("x" * 5000, "x" * 197 + "..."), ("x" * 200, "x" * 200)])
def test_another_reason_is_told_in_ostrees_words(desk, room, said, why):  # noqa: F811
    room["/boot"] = 0                                                         # full, but that is not what ostree says
    on(desk, Lost(ONE, said=REASON.format(said)))
    desk.main(["x", "record"])
    assert (told(desk)["kind"], told(desk)["why"]) == ("not_written", why)


@pytest.mark.parametrize("said", ["Cleaning bootversions: x", "Cleaning bootfs: No space left on device", "Cleaning deployments: x", "Generating deployment refs: No space left on device",
                                  "Reloading deployments after commit: x"])
def test_an_error_after_the_boot_menu_was_written_is_not_told(desk, room, said):  # noqa: F811
    """ostree leaves its mark for these too, and the new version runs."""
    on(desk, Lost(ONE, said=REASON.format(said)))
    desk.main(["x", "record"])
    assert told(desk)["kind"] == "none" and "why" not in told(desk)
    assert any(p == 5 and "after the boot menu was written" in m for p, m in desk.logged)


def test_a_version_that_runs_was_written(desk, room):  # noqa: F811
    """Whatever ostree says: the version of the last healthy start was another one, so the update arrived. A developer build is not told as new either."""
    on(desk, Lost(ONE))
    desk.main(["x", "record"])
    assert told(desk)["kind"] == "not_written"
    on(desk, Lost([dep("0.1.8", BAD, booted=True), dep("0.1.8", GOOD)]))
    desk.main(["x", "record"])
    assert told(desk)["kind"] == "none" and "why" not in told(desk)


@pytest.mark.parametrize("error", [subprocess.TimeoutExpired("journalctl", 30), OSError("no journal"), UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid"), RuntimeError("anything")])
def test_no_error_here_stops_the_older_notices(desk, room, error):  # noqa: F811
    on(desk, Lost([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], said=error, journal=BACK))
    assert desk.main(["x", "record"]) == 0
    assert told(desk)["kind"] == "went_back" and "why" not in told(desk) and listed(desk) == [BAD]
    assert any(p == 4 and repr(error) in m for p, m in desk.logged)


@pytest.mark.parametrize("pc", [
    PC(ONE), Lost(ONE, state="inactive"), Lost(ONE, state="active"),        # nothing failed, or the unit had something else to do
    Lost(ONE, said="error: Something else\n"),                               # the unit failed for a reason of its own
])
def test_nothing_is_told_when_ostree_says_nothing_of_the_kind(desk, room, pc):  # noqa: F811
    on(desk, pc)
    desk.main(["x", "record"])
    assert told(desk) == {"format": "tgos-update-notice/1", "boot_id": DESK_BOOT, "kind": "none", "left": "", "now": "0.1.8"}


@pytest.mark.parametrize("journal, kind", [(BACK, "went_back"), (GRUB, "not_started")])
def test_a_way_back_is_told_before_it(desk, room, journal, kind):  # noqa: F811
    """Both at once: the way back is the greater news, and `status` and the page still say the other."""
    on(desk, Lost([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=journal))
    desk.main(["x", "record"])
    assert told(desk)["kind"] == kind and told(desk)["why"] == "there was no room for it"


GUIDE = "Section 7 of TGOS's guide \"Installing, updating and recovering TGOS\" says how to make room."


@pytest.mark.parametrize("full, said, again, pinned, words", [
    ("/sysroot", None, False, False, ", because the disk was full. Delete something big, a game for example, then run `ujust update` in Terminal and restart the PC."),
    ("/sysroot", None, True, False, ", because the disk was full. Delete something big, a game for example, then restart the PC."),
    ("/boot", None, False, False, ", because the boot partition (/boot) was full. " + GUIDE),
    ("/boot", None, False, True, ", because the boot partition (/boot) was full. TGOS 0.1.7 is pinned, so it stays there and takes up room. If you don't need it, run `sudo "
                                 "ostree admin pin --unpin 1` and then `ujust update` in Terminal, and restart the PC."),
    ("/boot", None, True, True, ", because the boot partition (/boot) was full. TGOS 0.1.7 is pinned, so it stays there and takes up room. If you don't need it, run `sudo "
                                "ostree admin pin --unpin 2` in Terminal, then restart the PC."),
    ("", None, False, False, ", because there was no room for it. " + GUIDE),
    ("", "fsync: Input/output error", False, False, ": fsync: Input/output error. This PC stays on its version until that works. To try again now, run `ujust update` in Terminal, then "
                                                      "restart the PC."),
    ("", "fsync: Input/output error", True, False, ": fsync: Input/output error. The next restart tries what's loaded now."),
])
def test_status_and_the_page_say_it_for_the_rest_of_this_start_and_what_to_do(desk, room, capsys, full, said, again, pinned, words):  # noqa: F811
    if full:
        room[full] = 0
    one = [*ONE, dep(v("0.1.7"), NEXT) | {"pinned": True}] if pinned else ONE
    pc = on(desk, Lost(one, **({"said": REASON.format(said)} if said else {})))
    desk.main(["x", "record"])
    pc.shows = TIMER_ON | pc.shows
    if again:                                                               # the daily update has loaded it once more
        pc.deps = [dep("0.1.9", BAD) | {"staged": True}, *one]
    desk.SOURCE = desk.SOURCE.parent / "none"
    assert desk.main(["x", "status"]) == 0
    words = "The last update couldn't be installed" + words
    assert words in capsys.readouterr().out.splitlines() and told(desk)["why"] in words
    assert desk.main(["x", "status", "--json"]) == 0
    out = capsys.readouterr().out
    u = upd.view(CommandResult(argv=[], returncode=0, stdout=out, stderr=""))
    assert u.not_written == words and u.news() == [words, *([u.ready] if again else [])] and bool(u.ready) == again
    desk.BOOT_ID.write_text("another-start\n")                             # the note of an earlier start counts no more
    assert desk.in_note("why") == ""


@pytest.mark.parametrize("bad", ["{", "[]", '{"boot_id": "%s", "why": 3}' % DESK_BOOT, '{"boot_id": "%s"}' % DESK_BOOT])
def test_a_note_that_says_something_else_says_nothing(desk, bad):  # noqa: F811
    desk.note_file().parent.mkdir(parents=True)
    desk.note_file().write_text(bad)
    assert desk.in_note("why") == ""


@pytest.mark.parametrize("why", [None, 3, "", "a\nb", "x" * 301])
def test_a_reason_that_is_no_short_line_of_text_is_not_shown(why):
    n = notice.update_notice_for(json.loads(json.dumps({"format": notice.UPDATE_FORMAT, "kind": "not_written", "now": "0.1.8", "why": why})))
    assert "The update couldn't be saved at the last shutdown. The help page " in n.body


def test_nothing_is_waiting_is_said_only_when_nothing_is():
    nothing = ["No newer version is waiting for a restart."]
    assert upd.UpdatesView(state="ok").news() == nothing and upd.UpdatesView(state="ok", updating_text="An update is running.").news() == []
    assert upd.UpdatesView(state="ok", not_written="a", next_start="b").news() == ["a", "b"] and upd.UpdatesView(state="ok", ready="c", restart="d").news() == ["c"]
