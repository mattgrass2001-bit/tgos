"""An update that was loaded and could not be written into the boot menu at the shutdown is told (KI-250): /boot or the disk was full, for example.

ostree writes a loaded version into /boot at the very end of the shutdown. When that fails, the PC starts the version it had, the next daily update loads the same version
again and ends "successfully", and that repeats every day. ostree's words below are those of ostree 2025.6 on a soft PC (evidence/update-recovery-edges/)."""
from __future__ import annotations

import json

import pytest
from test_failed_updates import BACK, BAD, DESK_BOOT, GOOD, GRUB, PC, TIMER_ON, dep, desk, fu, listed, on, page, told, v  # noqa: F401 (fixtures)

from tgos.dashboard import notice
from tgos.dashboard import updates as upd
from tgos.dashboard.actions import CommandResult

UNIT = "ostree-boot-complete.service"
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
            return self.said
        return super().ask(cmd, timeout)


@pytest.fixture
def room(desk, monkeypatch):  # noqa: F811
    """How many bytes are free, by folder."""
    free = {"/boot": 1 << 40, "/sysroot": 1 << 40}
    monkeypatch.setattr(desk.os, "statvfs", lambda f: type("S", (), {"f_bavail": free[f] // 4096, "f_frsize": 4096}))
    return free


ONE = [dep("0.1.8", GOOD, booted=True)]


@pytest.mark.parametrize("full, why", [("/boot", "the boot partition (/boot) is full"), ("/sysroot", "the disk is full"), (None, "there was no room for it")])
def test_a_full_partition_that_keeps_the_update_out_is_told_at_the_login(desk, room, full, why):  # noqa: F811
    if full:
        room[full] = 20 << 20
    on(desk, Lost(ONE))
    assert desk.main(["x", "record"]) == 0 and listed(desk) == []
    assert told(desk) == {"format": "tgos-update-notice/1", "boot_id": DESK_BOOT, "kind": "not_written", "left": "", "now": "0.1.8", "why": why}
    assert any(p == 4 and "No space left on device" in m and "could not be written into the boot menu" in m for p, m in desk.logged)
    n = notice.update_notice_for(told(desk))
    assert n.title == "TGOS could not install the last update" and n.page == "updates"
    assert n.body.startswith(f"This PC still runs 0.1.8, and the update that was loaded at the last shutdown did not get into the boot menu: {why}. ")


def test_another_reason_is_told_in_ostrees_words(desk, room):  # noqa: F811
    on(desk, Lost(ONE, said="error: ostree-finalize-staged.service failed on previous boot: fsync: Input/output error\x1b[0m\n"))
    desk.main(["x", "record"])
    assert (told(desk)["kind"], told(desk)["why"]) == ("not_written", "fsync: Input/output error[0m")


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


def test_status_and_the_page_say_it_for_the_rest_of_this_start(desk, room, capsys):  # noqa: F811
    room["/boot"] = 0
    pc = on(desk, Lost(ONE))
    desk.main(["x", "record"])
    pc.shows = TIMER_ON | pc.shows
    desk.SOURCE = desk.SOURCE.parent / "none"
    assert desk.main(["x", "status"]) == 0
    words = "The update that was loaded at the last shutdown did not get into the boot menu: the boot partition (/boot) is full. Until that works, this PC stays on its version."
    assert words in capsys.readouterr().out
    assert desk.main(["x", "status", "--json"]) == 0
    out = capsys.readouterr().out
    assert upd.view(CommandResult(argv=[], returncode=0, stdout=out, stderr="")).not_written == words
    desk.BOOT_ID.write_text("another-start\n")                             # the note of an earlier start counts no more
    assert desk.last_not_written() == ""


@pytest.mark.parametrize("bad", ["{", "[]", '{"boot_id": "%s", "why": 3}' % DESK_BOOT, '{"boot_id": "%s"}' % DESK_BOOT])
def test_a_note_that_says_something_else_says_nothing(desk, bad):  # noqa: F811
    desk.note_file().parent.mkdir(parents=True)
    desk.note_file().write_text(bad)
    assert desk.last_not_written() == ""


@pytest.mark.parametrize("why", [None, 3, "", "a\nb", "x" * 301])
def test_a_reason_that_is_no_short_line_of_text_is_not_shown(why):
    n = notice.update_notice_for(json.loads(json.dumps({"format": notice.UPDATE_FORMAT, "kind": "not_written", "now": "0.1.8", "why": why})))
    assert "did not get into the boot menu: the journal says why. " in n.body
