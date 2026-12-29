"""Broken versions, power losses and choices in the boot menu, in every order (E-352, D-176, KI-207 to KI-209).

The list of edge cases for 1.0 puts it so: test combinations of failures. The automatic way back is made of three parts that do
not know of each other (GRUB's count, greenboot's check, `tgos-failed-updates`), each with several writes to the disk, and the power can
go between any two of them. `walk` (tests/softboot.py) goes through every state that they can leave behind. UNIT: a simulation of GRUB
and greenboot by their sources around the real `tgos-failed-updates`.
"""
import os
import re
import shutil
import stat
import subprocess

import pytest

from softboot import AFTER_CHECK, COUNT, FILES, ID, PC, REPO, SUCCESS, PowerLoss, checksum, chosen_by_hand, digest, program, walk

BROKEN = ("dies", "fails", "noload")


def told(bad):
    """The shortest way to a state that the PC does not leave by itself."""
    steps, state, said = min(bad, key=lambda b: len(b[0]))
    return "\n".join(["a first healthy start", *steps, f"-> {state[0][0]} {dict(state[0][1])}", f"-> {said[:6]} ..."])


# --- every order ------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("saves_success", [True, False])
@pytest.mark.parametrize("kind", BROKEN)
def test_a_broken_update_never_keeps_the_pc_from_a_working_version(kind, saves_success):
    states, bad, worst = walk({"A": "ok", "O": "ok", "N": kind}, ["A", "O"], ["N"], saves_success=saves_success)
    assert not bad, told(bad)
    assert len(states) > 150 and worst <= 6


@pytest.mark.parametrize("saves_success", [True, False])
@pytest.mark.parametrize("kind", BROKEN)
def test_a_version_that_stops_working_later_never_keeps_the_pc_from_the_previous_one(kind, saves_success):
    states, bad, worst = walk({"N": "ok", "A": "ok"}, ["N", "A"], turns={"N": kind}, saves_success=saves_success)
    assert not bad, told(bad)
    assert len(states) > 80 and worst <= 6


@pytest.mark.parametrize("kind", BROKEN)
def test_a_broken_update_followed_by_a_good_one(kind):
    states, bad, worst = walk({"A": "ok", "O": "ok", "N": kind, "M": "ok"}, ["A", "O"], ["N", "M"], cuts=1, failing_writes=False)
    bad = [b for b in bad if not chosen_by_hand(b, "M")]
    assert not bad, told(bad)
    assert len(states) > 300 and worst <= 6


# --- the boot menu's third line, which a pinned version makes (KI-490, D-430) --------------------------------------------------------------------------------------------
@pytest.mark.parametrize("how", [{}, {"saves_success": False}, {"names_updates": False}, {"bootc_silent": True}, {"back": True}, {"keep": True}, {"failing_writes": True}], ids=lambda how: next(iter(how), "as usual"))
@pytest.mark.parametrize("kind", ["ok", *BROKEN, "unchecked"])
def test_a_third_line_leaves_no_trace(kind, how):
    """A person may pick each of the three lines, and the power may go before any write. `walk` compares what is there before and after a whole start of the third line."""
    states, bad, worst = walk({"A": "ok", "O": "ok", "N": kind}, ["A", "O"], ["N"], **{"pins": ("O",), "cuts": 1, "failing_writes": False} | how)
    assert not bad, told(bad)
    assert len(states) > 100 and worst <= 5


@pytest.mark.parametrize("kind", ["ok", *BROKEN])
def test_the_moment_after_the_check_of_a_third_line(kind):
    """The limit of D-430: greenboot clears its count when the check has passed, and `arm-next` puts it back about a second later. When the power goes in between, the first line starts without a count."""
    states, bad, worst = walk({"A": "ok", "O": "ok", "N": kind}, ["A", "O"], ["N"], pins=("O",), cuts=1, failing_writes=False, window=True)
    assert bool(bad) == (kind in ("dies", "noload"))
    for steps, state, said in bad:
        assert state[0][0][0] == "N" and "boot_counter" not in dict(state[0][1])
        assert any(re.match("start, the third version chosen in the menu: power loss in O before write [78]$", x) for x in steps), steps


@pytest.mark.parametrize("asks_rpm_ostree", [True, False])
@pytest.mark.parametrize("picks", [0, 1, 3])
@pytest.mark.parametrize("place", ["ostree's files", "rpm-ostree"])
def test_starts_of_a_third_line_do_not_count_for_the_first(picks, place, asks_rpm_ostree):
    """N never gets to its check, and the pinned O is picked PICKS times before each of its starts. N has its four, then the second line A starts, and N is on the list."""
    pc = PC({"A": "ok", "O": "ok", "N": "dies"}, ["A", "O"], pins=("O",))
    pc.names_updates, pc.entries_misses = asks_rpm_ostree, place == "rpm-ostree"
    assert pc.start() == "healthy"
    pc.shut_down("N")
    said = []
    for _ in range(5):
        for _ in range(picks):
            assert pc.start(2) == "healthy" and pc.booted == "O" and pc.menu == ["N", "A", "O"] and pc.listed == [] and pc.told == ["none"]
            pc.shut_down()
        said.append((pc.start(), pc.booted))
    assert said == [("dies", "N")] * 4 + [("healthy", "A")] and pc.menu == ["A", "N", "O"] and [e["digest"] for e in pc.listed] == [digest("N")] and pc.told == ["count_ended"]


@pytest.mark.parametrize("load", [None, "M"])
def test_a_third_line_after_greenboot_went_back(load):
    """N fails its check, greenboot goes back to A, and O is picked at that restart. greenboot says in this start alone that it went back: N is what goes on the list, and the person hears of N and A."""
    pc = PC({"A": "ok", "O": "ok", "N": "fails", "M": "ok"}, ["A", "O"], pins=("O",))
    assert pc.start() == "healthy"
    pc.shut_down("N")
    assert [pc.start() for _ in range(4)] == ["again"] * 3 + ["back"] and pc.menu == ["A", "N", "O"]
    heard = []
    pc.fu.tell = lambda kind, left, now, why="", lost="", late=None: heard.append((kind, left and left["version"][-2:], now["version"][-2:]))
    assert pc.start(2) == "healthy" and pc.booted == "O"
    assert heard == [("went_back", "12", "11")] and [e["digest"] for e in pc.listed] == [digest("N")] and pc.menu == ["A", "N", "O"]
    pc.shut_down(load)
    assert pc.start() == "healthy" and pc.booted == (load or "A") and [e["digest"] for e in pc.listed] == [digest("N")]


def test_a_third_line_after_greenboot_went_back_from_a_version_that_worked():
    """N worked here before, so it is told, and updates may load it again."""
    pc = PC({"A": "ok", "O": "ok", "N": "ok"}, ["A", "O"], pins=("O",))
    assert pc.start() == "healthy"
    pc.shut_down("N")
    assert pc.start() == "healthy" and pc.booted == "N"
    pc.shut_down()
    pc.kinds["N"] = "fails"
    while pc.start() != "back":
        pass
    assert pc.menu == ["A", "N", "O"] and pc.start(2) == "healthy" and pc.booted == "O" and pc.told == ["start_count_ended"] and pc.listed == []


def test_the_first_line_is_never_counted_into_the_version_that_was_left():
    """The menu is A, N, O after N used up its starts. At the end of a count GRUB would start N, which never works, for good. So the starts of A are not counted, also not from a start of O."""
    pc = PC({"A": "ok", "O": "ok", "N": "dies"}, ["A", "O"], pins=("O",))
    assert pc.start() == "healthy"
    pc.shut_down("N")
    assert [pc.start() for _ in range(5)] == ["dies"] * 4 + ["healthy"] and pc.menu == ["A", "N", "O"]
    pc.shut_down()
    assert pc.start(2) == "healthy" and pc.booted == "O" and COUNT not in pc.env
    pc.shut_down()
    pc.kinds["A"] = "dies"                                                                  # four starts that are switched off early
    assert [pc.start() for _ in range(4)] == ["dies"] * 4
    pc.kinds["A"] = "ok"
    assert pc.start() == "healthy" and pc.booted == "A"


def test_no_program_answers_when_the_third_line_starts():
    """Another program holds ostree's lock for a while after the start. ostree's files in the boot menu say which line runs."""
    pc = PC({"A": "ok", "O": "ok", "N": "ok"}, ["A", "O"], pins=("O",))
    assert pc.start() == "healthy"
    pc.shut_down("N")
    was, real = dict(pc.env), pc.run
    pc.fu.run = lambda cmd, timeout=30: real(cmd, timeout) if cmd[0] not in ("bootc", "rpm-ostree") else (_ for _ in ()).throw(subprocess.TimeoutExpired(cmd, timeout))
    assert pc.start(2) == "healthy" and pc.booted == "O" and pc.menu == ["N", "A", "O"]
    assert {k: v for k, v in pc.env.items() if k != "tgos_picked"} == was


def test_a_third_line_when_the_updates_starts_are_not_counted():
    """The update was written in a start without a passed check, so only greenboot's trigger names it."""
    pc = PC({"A": "ok", "O": "ok", "N": "ok"}, ["A", "O"], pins=("O",))
    assert pc.start() == "healthy"
    pc.checked, pc.env = False, {}
    pc.shut_down("N")
    assert COUNT not in pc.env and pc.env[ID] == digest("N")
    assert pc.start(2) == "healthy" and pc.menu == ["N", "A", "O"] and pc.env["tgos_counted"] == "running:" + digest("N")
    pc.shut_down()
    assert pc.start() == "healthy" and pc.booted == "N"


def test_a_third_line_beside_a_version_that_grub_cannot_load():
    """The first start falls back to A at once, as without the pick."""
    pc = PC({"A": "ok", "O": "ok", "N": "noload"}, ["A", "O"], pins=("O",))
    assert pc.start() == "healthy"
    pc.shut_down("N")
    assert pc.start(2) == "healthy" and pc.booted == "O"
    pc.shut_down()
    assert pc.start() == "healthy" and pc.booted == "A" and pc.menu[0] == "A"


@pytest.mark.parametrize("menu, choice", [(["N", "A", "W", "O"], 3), (["N", "W", "O"], 2)])
def test_a_third_line_beside_another_system(menu, choice):
    """W belongs to another system on this PC, whose lines count as the others do, and for which bootc says little."""
    pc = PC({"A": "ok", "O": "ok", "N": "ok", "W": "ok"}, menu, env={COUNT: "4", SUCCESS: "0", ID: digest("N"), "fallback": "1", "tgos_counted": digest("N")})
    pc.elsewhere = ("W",)
    assert pc.start(choice) == "healthy" and pc.booted == "O" and pc.menu == menu and pc.env[COUNT] == "4" and pc.env[ID] == digest("N")


def test_a_hibernation_in_the_third_line_takes_no_start_from_the_first():
    pc = PC({"A": "ok", "O": "ok", "N": "ok"}, ["A", "O"], pins=("O",))
    assert pc.start() == "healthy"
    pc.shut_down("N")
    assert pc.start(2) == "healthy"
    was = dict(pc.env)
    for loaded in (None, "M", None):
        pc.grub()                                                                           # the wake-up passes GRUB
        assert pc.env[COUNT] == "3"
        pc.staged, pc.fu.STAGED.there = loaded, loaded is not None
        pc.tgos("arm-next")
        assert pc.env == was
    pc.staged, pc.fu.STAGED.there = None, False


@pytest.mark.parametrize("silent", [False, True])
@pytest.mark.parametrize("asks_rpm_ostree", [True, False])
def test_an_update_that_is_loaded_by_hand_in_the_third_line(asks_rpm_ostree, silent):
    """Its starts are counted, not those of the version that it takes the place of."""
    pc = PC({"A": "ok", "O": "ok", "N": "ok", "M": "dies"}, ["A", "O"], pins=("O",))
    pc.names_updates, pc.bootc_silent = asks_rpm_ostree, silent
    assert pc.start() == "healthy"
    pc.shut_down("N")
    assert pc.start(2) == "healthy"
    pc.shut_down("M")
    assert pc.menu == ["M", "O"] and "tgos_picked" not in pc.env and pc.env[COUNT] == "4"
    assert [pc.start() for _ in range(5)] == ["dies"] * 4 + ["healthy"] and pc.booted == "O" and [e["digest"] for e in pc.listed] == [digest("M")]


def test_a_third_line_that_is_kept():
    """`ujust tgos-updates` makes the running version the first line: its starts are counted from then on."""
    pc = PC({"A": "ok", "O": "ok", "N": "dies"}, ["A", "O"], pins=("O",))
    assert pc.start() == "healthy"
    pc.shut_down("N")
    assert pc.start(2) == "healthy"
    pc.menu = ["O", "N", "A"]
    pc.shut_down()
    assert pc.env["tgos_counted"] == "running:" + digest("O") and pc.env[ID] == digest("O") and "tgos_picked" not in pc.env
    assert pc.start() == "healthy" and pc.booted == "O"


@pytest.mark.parametrize("silent", [False, True], ids=["reset", "bootc is silent at the restart"])
@pytest.mark.parametrize("starts", [1, 2, 4, 5])
def test_a_third_line_that_is_kept_at_the_end_of_a_count(starts, silent):
    """N used up its starts, or some of them. O is picked and made the first line, and the session ends without a clean restart. GRUB must not go on with the old count: at its end it starts the second line,
    which is N now, and N never gets as far as to end it."""
    pc = PC({"A": "ok", "O": "ok", "N": "dies"}, ["A", "O"], pins=("O",))
    assert pc.start() == "healthy"
    pc.shut_down("N")
    if starts == 5:
        pc.kinds["A"] = "dies"
    assert [pc.start() for _ in range(starts)] == ["dies"] * starts
    assert pc.start(2) == "healthy" and pc.booted == "O" and pc.keep() and pc.menu == ["O", "N", "A"]
    if silent:
        pc.bootc_silent = True
        pc.shut_down()
    assert [(pc.start(), pc.booted) for _ in range(3)] == [("healthy", "O")] * 3


@pytest.mark.parametrize("ends", ["reset", "restart", "hibernation"])
def test_a_third_line_whose_check_nobody_noted(ends):
    """greenboot's check passed and cleared the count, and `record` got no answer. The starts of N go on from where they were all the same."""
    pc = PC({"A": "ok", "O": "ok", "N": "dies"}, ["A", "O"], pins=("O",))
    assert pc.start() == "healthy"
    pc.shut_down("N")
    assert pc.start() == "dies"
    was, pc.record_silent = dict(pc.env), True
    assert pc.start(2) == "healthy" and pc.booted == "O" and not pc.checked and {k: pc.env.get(k) for k in was} == was
    if ends == "hibernation":
        assert pc.grub() == 0 and pc.env != was
        pc.tgos("arm-next")
        assert {k: pc.env.get(k) for k in was} == was
    elif ends == "restart":
        pc.shut_down()
    pc.record_silent = False
    assert [pc.start() for _ in range(4)] == ["dies"] * 3 + ["healthy"] and pc.booted == "A" and [e["digest"] for e in pc.listed] == [digest("N")]


def test_the_second_line_picked_beside_an_update_that_was_not_written():
    """Two lines. The count was the update's, which never came into the menu, and O is picked at that restart. From here on the starts are A's: A never gets as far as its check anymore, and O fails it. The PC
    comes to rest in O. When the count was cleared alone, it went on between the two."""
    pc = PC({"A": "ok", "O": "ok", "N": "ok"}, ["A", "O"])
    assert pc.start() == "healthy"
    pc.shut_down("N", written=False)
    pc.kinds.update(A="dies", O="fails")
    assert pc.start(1) == "again" and pc.booted == "O" and pc.menu == ["A", "O"] and pc.env["tgos_counted"] == "running:" + digest("A")
    said = [(pc.start(), pc.booted) for _ in range(12)]
    assert said[-4:] == [("stays", "O")] * 4 and said.count(("dies", "A")) <= 4, said


@pytest.mark.parametrize("text, place", [("TGOS 45.20261224-tgos.0.1.10 (ostree:0)", "0"), ("TGOS (Bazzite-based) (ostree:12)", "12"), ("Fedora (ostree:default:2)", "2"), ("Fedora (ostree:2:default)", "2"),
                                         ("TGOS (ostree:2) - General (developer) mode", None), ("TGOS", None)])
def test_the_place_in_a_title(text, place):
    found = PC({"A": "ok"}, ["A"]).fu.PLACE.search(text)
    assert (found and found[1]) == place


def test_bootc_gives_no_answer_once_when_the_second_line_is_picked():
    """Another program holds ostree's lock at that moment. Without an answer greenboot takes the pick for a way back of GRUB's and makes that version the default (KI-490)."""
    pc = PC({"A": "ok", "O": "ok"}, ["A", "O"])
    assert pc.start() == "healthy"
    pc.shut_down()
    pc.bootc_misses = 1
    assert pc.start(1) == "healthy" and pc.booted == "O" and pc.menu == ["A", "O"]


@pytest.mark.parametrize("kind", BROKEN)
def test_a_boot_menu_that_cannot_be_written_does_not_end_the_way_back(kind):
    """/boot is full: bootc's way back fails every time, so the broken version stays the first entry. Each count ends in the working one."""
    states, bad, worst = walk({"A": "ok", "O": "ok", "N": kind}, ["A", "O"], ["N"], rollback_fails=True, failing_writes=False)
    assert not bad, told(bad)
    assert len(states) > 80 and worst <= 6


@pytest.mark.parametrize("kind", BROKEN)
def test_the_same_version_with_another_kernel_parameter_that_never_starts(kind):
    """`rpm-ostree kargs` makes a second deployment of the running image, A'. greenboot names both alike, so its way back does nothing, and A'
    stays the boot menu's first entry. Each count ends in A: no order of power losses makes A' start for good (second review of D-176, 1)."""
    states, bad, worst = walk({"A": "ok", "O": "ok", "A'": kind}, ["A", "O"], ["A'"])
    assert not bad, told(bad)
    assert len(states) > 300 and worst <= 6


@pytest.mark.parametrize("kind", BROKEN)
def test_an_older_version_that_a_person_went_back_to_and_that_stops_working(kind):
    """`ujust tgos-updates back` turns the boot menu around. The older version is counted right before that, and not from the shutdown only, so no
    power loss leaves it uncounted."""
    states, bad, worst = walk({"N": "ok", "A": "ok"}, ["N", "A"], turns={"A": kind}, back=True)
    assert len(states) > 250 and worst <= 6
    assert not bad, told(bad)


@pytest.mark.parametrize("kind", BROKEN)
def test_a_broken_update_while_the_person_goes_back_by_hand_too(kind):
    states, bad, worst = walk({"A": "ok", "O": "ok", "N": kind}, ["A", "O"], ["N"], back=True, cuts=2, failing_writes=False)
    assert not bad, told(bad)
    assert len(states) > 150 and worst <= 6


@pytest.mark.parametrize("saves_success", [True, False])
def test_a_pc_with_a_single_version_always_starts_it(saves_success):
    """After an install there is one version, and GRUB's second entry is "UEFI Firmware Settings" (evidence/M5/0.1.7/iso/, the serial log).
    A count that ended there would open the firmware's settings at every start (KI-209). Six starts cut off in a row change nothing."""
    states, bad, worst = walk({"A": "ok"}, ["A"], saves_success=saves_success, cuts=6)
    assert not bad, told(bad)
    assert worst == 1


@pytest.mark.parametrize("kind", ["ok", *BROKEN])
def test_an_installed_pc_whose_check_fails_from_the_start_can_always_be_used(kind):
    """The only version fails greenboot's check, but its desktop works. Before, the count ended in the firmware's settings, at every start from
    then on, and an update that never starts held the PC (KI-227). Now the PC starts that version each time, and the next update is
    counted: a good one stays, and after any other the PC comes to rest in a version that can be used."""
    states, bad, worst = walk({"A": "fails", "N": kind}, ["A"], ["N"])
    bad = [b for b in bad if kind != "ok" or not chosen_by_hand(b, "N")]
    assert not bad, told(bad)
    assert len(states) > 80 and worst <= 15


@pytest.mark.parametrize("kind", ["ok", *BROKEN])
def test_two_versions_that_fail_the_check_and_an_update(kind):
    """The same with an older version that fails the check too: a fault of the PC, for example."""
    states, bad, worst = walk({"A": "fails", "O": "fails", "N": kind}, ["A", "O"], ["N"], cuts=2, failing_writes=False)
    bad = [b for b in bad if kind != "ok" or not chosen_by_hand(b, "N")]
    assert not bad, told(bad)
    assert len(states) > 80 and worst <= 15


@pytest.mark.parametrize("kind", ["ok", *BROKEN])
def test_an_update_that_turns_bad_and_another_one_after_it(kind):
    """The release review's finding W-1 (review of PR 216): the older version is gone, the running one never passed the check, and the update
    after it never starts. The PC comes to rest in the one that can be used."""
    states, bad, worst = walk({"A": "ok", "O": "ok", "N": "dies", "M": kind}, ["A", "O"], ["N", "M"], turns={"N": "dies"}, cuts=2, failing_writes=False)
    assert not bad, told(bad)
    assert len(states) > 500 and worst <= 6


@pytest.mark.parametrize("kinds, menu, updates", [
    *[({"A": "ok", "O": "ok", "N": a, "M": b}, ["A", "O"], ["N", "M"]) for a, b in (("dies", "ok"), ("dies", "fails"), ("fails", "ok"), ("fails", "fails"), ("noload", "ok"))],
    *[({"A": "fails", "N": k}, ["A"], ["N"]) for k in ("ok", *BROKEN)]])
def test_without_a_choice_in_the_boot_menu_there_is_no_exception(kinds, menu, updates):
    """`chosen_by_hand` excuses a PC that stays with a person's choice. Here nobody chooses anything, so nothing is excused."""
    states, bad, _ = walk(kinds, menu, updates, cuts=2, by_hand=False)
    assert not bad, told(bad)
    assert len(states) > 30


@pytest.mark.parametrize("bootc_silent", [False, True])
@pytest.mark.parametrize("first", ["ok", *BROKEN])
def test_the_first_entry_gets_its_turn_when_nothing_says_that_it_does_not_work(first, bootc_silent):
    """The release review's finding R219-1: the boot menu was turned around, and the power went out before the ended count was cleared. GRUB then
    started the second entry at every start. When that one fails the check, the working version never ran again."""
    pc = PC({"A": first, "N": "fails"}, ["A", "N"], {COUNT: "-1", SUCCESS: "0"})
    pc.bootc_silent = bootc_silent
    said = [(pc.start(), pc.booted) for _ in range(16)]
    assert said[-1] == (("healthy", "A") if first == "ok" else ("stays", "N")), said
    if first == "ok":
        assert said[:2] == [("again", "N"), ("healthy", "A")]


@pytest.mark.parametrize("told_before", [False, True])
@pytest.mark.parametrize("kind", ["dies", "noload"])
def test_a_version_that_worked_and_never_starts_again_does_not_hold_a_pc_whose_older_one_fails_the_check(kind, told_before):
    """Two failures that one damaged disk can cause. Before, the older version gave the other one its turn, because it had passed here
    once, and GRUB then started that one at every start, for good."""
    pc = PC({"A": "ok", "O": "ok" if told_before else "fails"}, ["A", "O"])
    assert pc.start() == "healthy"
    pc.shut_down()
    pc.kinds["A"] = kind
    said = [(pc.start(), pc.booted) for _ in range(5)]
    if told_before:                                         # the older version passes at first, and the end of the count is told
        assert said[-1] == ("healthy", "O") and pc.env["tgos_left"] == "told:running:" + digest("A")
        pc.kinds["O"] = "fails"
    said = [(pc.start(), pc.booted) for _ in range(12)]
    assert {b for _, b in said} == {"O"} and [r for r, _ in said[4:]] == ["stays"] * 8, said


@pytest.mark.parametrize("by_hand", [True, False])
@pytest.mark.parametrize("kind", BROKEN)
def test_the_running_version_later_breaks_and_the_older_one_fails_the_check(kind, by_hand):
    """The same from every state that power losses and choices in the boot menu lead to."""
    states, bad, worst = walk({"N": "ok", "A": "fails"}, ["N", "A"], turns={"N": kind}, by_hand=by_hand)
    assert not bad, told(bad)
    assert len(states) > 30 and worst <= 15


def test_a_choice_in_the_boot_menu_does_not_end_the_count_of_the_other_version():
    """Three starts of the running version were cut off, and at the fourth a person takes the older one, which fails the check. The running
    version works: it gets a start again, and only when that ends too the PC stays with the older one."""
    for kind, end in (("ok", ("healthy", "A")), ("dies", ("stays", "O"))):
        pc = PC({"A": "ok", "O": "fails"}, ["A", "O"])
        assert pc.start() == "healthy"
        pc.shut_down()
        for _ in range(3):
            pc.writes_left = 1
            with pytest.raises(PowerLoss):
                pc.start()
            pc.off()
        pc.writes_left, pc.kinds["A"] = None, kind
        assert pc.start(1) == "again" and pc.booted == "O" and pc.env[COUNT] == "1"
        said = [(pc.start(), pc.booted) for _ in range(10)]
        assert said[-1] == end and said[0][1] == "A", said


def test_a_version_that_worked_and_fails_the_check_now_keeps_its_turn():
    """It reaches the check, so it can be used, and it may pass again: a fault of the network at the time, for example."""
    pc = PC({"A": "ok", "O": "fails"}, ["A", "O"])
    assert pc.start() == "healthy"
    pc.shut_down()
    pc.kinds["A"] = "fails"
    said = [pc.start() for _ in range(9)]
    assert said[-1] == "stays" and pc.booted == "O" and pc.env["tgos_left"] == "running:" + digest("A")
    pc.kinds["A"] = "ok"
    assert pc.start() == "healthy" and pc.booted == "A"


@pytest.mark.parametrize("kind", ["ok", *BROKEN])
@pytest.mark.parametrize("a, older", [("ok", "ok"), ("fails", "ok"), ("fails", None), ("fails", "fails")])
def test_an_update_that_nothing_can_name_at_the_shutdown_is_counted_all_the_same(a, older, kind):
    """R219-2: greenboot cannot ask rpm-ostree, and bootc does not answer. An update that never starts then held the PC until a person chose
    the other version in the boot menu."""
    kinds = {"A": a, "N": kind} | ({"O": older} if older else {})
    _, bad, worst = walk(kinds, ["A", "O"] if older else ["A"], ["N"], names_updates=False, bootc_silent=True, by_hand=False)
    assert not bad, told(bad)
    assert worst <= 9
    pc = PC({"A": "ok", "O": "ok", "N": kind}, ["A", "O"])
    assert pc.start() == "healthy"
    pc.names_updates, pc.bootc_silent = False, True
    pc.shut_down("N")
    assert pc.env[COUNT] == "4" and pc.env["tgos_counted"] == "unnamed" and ID not in pc.env
    said = [(pc.start(), pc.booted) for _ in range(5)]
    assert said[-1] == ("healthy", "N" if kind == "ok" else "A") and pc.menu[0] == said[-1][1]
    assert [e["digest"] for e in pc.listed] == ([] if kind == "ok" else [digest("N")])


def test_a_boot_menu_that_back_cannot_turn_round_leaves_the_running_version_counted():
    """The older version was counted before the attempt; afterward the count is the running version's again."""
    pc = PC({"N": "ok", "A": "ok"}, ["N", "A"])
    assert pc.start() == "healthy"
    before, pc.rollback_fails = dict(pc.env), True
    assert before["tgos_counted"] == "running:" + digest("N") and not pc.back()
    assert pc.menu == ["N", "A"] and pc.env == before


def test_a_choice_in_the_boot_menu_does_not_end_a_count_without_a_name():
    """Only the end of such a count says that the first entry did not work. The older version, chosen by hand before that, stays a choice."""
    pc = PC({"A": "ok", "O": "ok", "N": "ok"}, ["A", "O"])
    assert pc.start() == "healthy"
    pc.names_updates, pc.bootc_silent = False, True
    pc.shut_down("N")
    assert pc.start(1) == "healthy" and pc.booted == "A" and pc.menu == ["N", "A"]
    assert "tgos_left" not in pc.env and not pc.listed
    pc.shut_down()
    assert pc.start() == "healthy" and pc.booted == "N"


def test_the_moment_without_a_count_is_the_only_gap_left():
    """greenboot clears the count when its check has passed, and `arm-next` starts it again a moment later. A power loss right there that also
    damages the running version leaves it uncounted, as before D-135. The walk finds this gap and no other one."""
    _, bad, _ = walk({"N": "ok", "A": "ok"}, ["N", "A"], turns={"N": "dies"}, window=True)
    assert bad
    for steps, state, _ in bad:
        env = dict(state[0][1])
        assert COUNT not in env or env[SUCCESS] == "1", told(bad)


# --- the cases one by one -----------------------------------------------------------------------------------------------------------------
def after_update(kind="dies", **kw):
    pc = PC({"A": "ok", "O": "ok", "N": kind}, ["A", "O"], **kw)
    assert pc.start() == "healthy"
    pc.shut_down("N")
    assert pc.menu == ["N", "A"] and pc.env["tgos_counted"] == digest("N")
    return pc


def cut_off(pc, writes, choice=None):
    pc.writes_left = writes
    with pytest.raises(PowerLoss):
        pc.start(choice)
    pc.writes_left = None


@pytest.mark.parametrize("saves_success", [True, False])
@pytest.mark.parametrize("cut", range(12))
def test_a_power_cut_in_the_start_that_came_back_does_not_bring_the_broken_version_back(cut, saves_success):
    """KI-207. The update stops at four starts, GRUB starts the previous version, and the power goes again in that very start."""
    pc = after_update(saves_success=saves_success)
    assert [pc.start() for _ in range(4)] == ["dies"] * 4
    pc.writes_left = cut
    try:
        assert pc.start() == "healthy"
    except PowerLoss:
        pass
    pc.writes_left = None
    said = []
    while "healthy" not in said and len(said) < 12:
        said.append(pc.start())
    # At the worst (the power went out before the boot menu was turned around) the broken version gets its four starts once more.
    assert said in (["healthy"], ["dies"] * 4 + ["healthy"]) and pc.booted == "A" and pc.menu[0] == "A"
    assert [pc.start() for _ in range(3)] == ["healthy"] * 3 and pc.booted == "A"


def test_the_version_left_is_listed_although_the_power_went_before_the_list_was_written():
    pc = after_update()
    assert [pc.start() for _ in range(4)] == ["dies"] * 4
    while not (pc.menu[0] == "A" and ID not in pc.env):                       # cut right after greenboot made A the default
        before = (list(pc.menu), dict(pc.env))
        for n in range(12):
            pc.menu, pc.env = list(before[0]), dict(before[1])
            cut_off(pc, n)
            if pc.menu[0] == "A" and ID not in pc.env:
                break
    assert not pc.listed and pc.env["tgos_left"] == "ended:" + digest("N")
    assert pc.start() == "healthy" and pc.told == ["count_ended"] and [e["digest"] for e in pc.listed] == [digest("N")]
    assert pc.env["tgos_left"] == digest("N")
    assert pc.start() == "healthy" and pc.told == ["none"]                    # told once


@pytest.mark.parametrize("kind", ["dies", "fails"])
def test_a_power_cut_that_damages_the_running_version_is_counted_from_the_next_start_on(kind):
    """KI-208. The session ends with a power loss or the reset button, not with a shutdown, and the next starts of the version stop."""
    pc = PC({"N": "ok", "A": "ok"}, ["N", "A"])
    assert pc.start() == "healthy" and pc.env[COUNT] == "4" and pc.env[ID] == digest("N")
    pc.kinds["N"] = kind                                                       # the power went out; no shut_down()
    said = []
    while "healthy" not in said and len(said) < 12:
        said.append(pc.start())
    assert said[-1] == "healthy" and len(said) <= 6 and pc.booted == "A"


@pytest.mark.parametrize("cuts", [1, 2, 3])
def test_the_way_back_is_listed_and_told_also_when_its_first_starts_are_cut_short(cuts):
    """E-760: greenboot went back by itself, and the person pressed the reset button before that start was done. greenboot says only in that one start that
    it went back: the version was never listed, the next daily update loaded it again, and its starts failed once more."""
    writes = 0
    while True:
        pc = after_update("fails")
        while pc.start() != "back":
            pass
        cut, told = 0, []
        for _ in range(cuts):                                                      # the power goes before the same write in each of these starts
            pc.writes_left = writes
            try:
                pc.start()
            except PowerLoss:
                cut += 1
            told += pc.told
        pc.writes_left = None
        if not cut:
            break
        assert pc.start() == "healthy" and pc.booted == "A" and [e["digest"] for e in pc.listed] == [digest("N")], (writes, pc.listed)
        told += pc.told
        assert {"went_back", "count_ended"} & set(told) and [pc.start(), pc.told] == ["healthy", ["none"]], (writes, told)           # told, and not forever
        writes += 1
    assert writes >= 6


def test_an_older_version_chosen_while_the_way_back_is_pending_stays():
    """The update has stopped twice, and the person takes the previous version in the boot menu. It is the next start from then on, and the
    update is not listed, because a choice in the menu says nothing about it (D-036)."""
    pc = after_update()
    assert [pc.start(), pc.start()] == ["dies", "dies"]
    assert pc.start(1) == "healthy" and pc.booted == "A" and pc.menu == ["A", "N"]
    assert pc.told == ["not_started"] and not pc.listed
    assert [pc.start() for _ in range(6)] == ["healthy"] * 6 and pc.booted == "A"


def test_a_version_that_was_left_is_no_end_for_a_count():
    """The previous version runs again, and the second entry is the one that never worked. Starts that are cut off, also more than four in a
    row, must not end in it."""
    pc = after_update()
    assert [pc.start() for _ in range(5)] == ["dies"] * 4 + ["healthy"]
    assert COUNT not in pc.env and any("left before it passed" in m for _, m in pc.logged)
    for _ in range(9):
        cut_off(pc, 1)
    assert pc.start() == "healthy" and pc.booted == "A"


def test_a_left_version_that_starts_healthy_counts_as_working_again():
    pc = after_update()
    assert [pc.start() for _ in range(5)] == ["dies"] * 4 + ["healthy"]
    pc.kinds["N"] = "ok"
    assert pc.start(1) == "healthy" and pc.booted == "N" and "tgos_left" not in pc.env and not pc.listed
    assert pc.env["tgos_counted"] == "running:" + digest("A") and pc.env[COUNT] == "4"      # the first entry's starts are counted


def test_when_the_previous_version_is_broken_too_the_menu_is_the_way_out():
    """No version works: no order of entries helps. Once one of them works again, its choice in the boot menu makes it stay."""
    pc = after_update()
    pc.kinds["A"] = "dies"
    assert [pc.start() for _ in range(12)] == ["dies"] * 12
    pc.kinds["N"] = "ok"
    assert pc.start(0) == "healthy" and pc.booted == "N"
    assert [pc.start() for _ in range(3)] == ["healthy"] * 3 and pc.booted == "N"


@pytest.mark.parametrize("how", [{"locked": True}, {"written": False}])
def test_an_update_that_is_not_written_leaves_the_running_version_counted_and_first(how):
    pc = PC({"A": "ok", "O": "ok", "N": "ok"}, ["A", "O"])
    pc.start()
    pc.shut_down("N", **how)
    assert pc.menu == ["A", "O"]
    if "locked" in how:                                     # greenboot's trigger for the update and its `fallback` are gone again
        assert pc.env[ID] == digest("A") and "fallback" not in pc.env and pc.env["tgos_counted"] == "running:" + digest("A")
    assert pc.start() == "healthy" and pc.booted == "A" and pc.menu == ["A", "O"] and pc.told == ["none"]
    assert pc.env["tgos_counted"] == "running:" + digest("A")


def test_a_power_cut_between_greenboots_trigger_and_arm_does_not_turn_the_menu_round():
    """greenboot has named the loaded update at the shutdown, `arm` has not run, and the update is not in the boot menu: the running
    version's own count is still there with greenboot's trigger for the update (KI-116's case, with a count)."""
    pc = PC({"A": "ok", "O": "ok", "N": "ok"}, ["A", "O"])
    pc.start()
    pc.writes_left = 1
    with pytest.raises(PowerLoss):
        pc.shut_down("N")
    pc.writes_left = None
    assert pc.env[ID] == digest("N") and pc.env["tgos_counted"] == "running:" + digest("A") and pc.menu == ["A", "O"]
    assert pc.start() == "healthy" and pc.booted == "A" and pc.menu == ["A", "O"]


@pytest.mark.parametrize("kind", ["dies", "fails"])
def test_with_no_version_that_passes_the_check_the_pc_comes_to_rest(kind):
    """A fault of the whole PC, for example a check of the person's own that always fails: greenboot stops restarting after its attempts, and
    from then on every start stays with the version that can at least be used. Before `rest`, an update that never came as far as the check
    was started at every start from then on, for good (review of D-176, 4)."""
    pc = after_update(kind)
    pc.kinds["A"] = "fails"
    said = [pc.start()]
    while said[-1] != "stays" and len(said) < 20:
        said.append(pc.start())
    assert said[-1] == "stays" and len(said) <= 10 and pc.booted == "A"
    for _ in range(6):
        pc.shut_down()
        assert pc.start() == "stays" and pc.booted == "A"
    pc.kinds["A"] = "ok"                                                       # the person mends their check
    assert pc.start() == "healthy" and pc.booted == "A" and SUCCESS in pc.env and pc.env[SUCCESS] == "1"


def test_an_older_version_that_passed_here_once_keeps_its_turn():
    """`rest` is for an update that never passed the check. The version before it did, so GRUB may go on to it at the end of a count."""
    pc = PC({"N": "ok", "O": "ok"}, ["N", "O"])
    assert pc.start() == "healthy"
    pc.kinds["N"] = "fails"
    pc.env.clear()                                                             # no count of TGOS's: the way of 0.1.8
    said = [pc.start() for _ in range(5)]
    assert said == ["again"] * 3 + ["stays", "healthy"] and pc.booted == "O"


def test_the_end_of_another_versions_count_is_not_charged_to_an_update():
    """The running version's count had ended, greenboot wrote its trigger for the update that was written into the boot menu, and the power went out
    before `arm` had started the update's own count. GRUB passes over the update, which never had a start."""
    pc = PC({"A": "ok", "O": "ok", "M": "ok"}, ["M", "A"], {COUNT: "0", SUCCESS: "0", ID: digest("M"), "fallback": "1", "tgos_counted": "running:" + digest("A")})
    assert pc.start() == "healthy" and pc.booted == "A"
    assert not pc.listed and "count_ended" not in pc.told and not pc.env.get("tgos_left")
    assert not any("because the count of its starts ended" in m for _, m in pc.logged)
    pc.shut_down("M")
    assert pc.start() == "healthy" and pc.booted == "M"


def test_an_update_loaded_after_three_starts_that_were_cut_off_starts_next():
    """The count of the running version has ended when the update takes its place in the boot menu. The update gets a count of its own: before,
    GRUB passed over it once (and in the first form of D-176 it was listed as failed without ever having had a start: its review, 1)."""
    pc = PC({"A": "ok", "O": "ok", "M": "ok"}, ["A", "O"])
    assert pc.start() == "healthy"
    for _ in range(4):
        cut_off(pc, 2)
    assert pc.booted == "A" and pc.env[COUNT] == "0"
    pc.checked = False
    pc.shut_down("M")                                                          # restarted before greenboot's check has passed
    assert pc.menu == ["M", "A"] and pc.env[COUNT] == "4" and pc.env["tgos_counted"] == digest("M")
    assert pc.start() == "healthy" and pc.booted == "M" and not pc.listed and "count_ended" not in pc.told
    assert not pc.env.get("tgos_left") and not any("because the count of its starts ended" in m for _, m in pc.logged)


@pytest.mark.parametrize("cut", range(12))
def test_a_power_cut_after_a_kernel_parameter_that_does_not_start(cut):
    """The shortest way of the second review's first finding: A' never starts, GRUB goes back to A, and the power goes in that start."""
    pc = PC({"A": "ok", "O": "ok", "A'": "dies"}, ["A", "O"])
    assert pc.start() == "healthy"
    pc.shut_down("A'")
    assert pc.menu == ["A'", "A"] and [pc.start() for _ in range(4)] == ["dies"] * 4
    pc.writes_left = cut
    try:
        assert pc.start() == "healthy"
    except PowerLoss:
        pass
    pc.writes_left = None
    if pc.env.get(SUCCESS) == "1" and COUNT not in pc.env:
        return                                                                 # the moment without a count (D-176)
    assert ("healthy", "A") in [(pc.start(), pc.booted) for _ in range(6)]


@pytest.mark.parametrize("cut", range(9))
def test_back_and_a_power_cut_instead_of_a_restart(cut):
    """The older version does not start anymore. The person went back to it, and the power went out before the restart."""
    pc = PC({"N": "ok", "A": "ok"}, ["N", "A"])
    assert pc.start() == "healthy" and pc.back() and pc.menu == ["A", "N"]
    assert pc.env[COUNT] == "4" and pc.env["tgos_counted"] == "running:" + digest("A")
    pc.kinds["A"] = "dies"
    assert [pc.start() for _ in range(4)] == ["dies"] * 4
    try:
        cut_off(pc, cut)
    except pytest.fail.Exception:
        pass                                                                   # fewer writes than that: a whole start
    pc.writes_left = None
    if pc.env.get(SUCCESS) == "1" and COUNT not in pc.env:
        return                                                                 # the moment without a count (D-176)
    assert ("healthy", "N") in [(pc.start(), pc.booted) for _ in range(6)]


def test_the_version_that_came_back_is_not_counted_towards_the_one_that_was_left():
    """The boot menu is turned around already, and four starts in a row are cut off before `unfinalized`, so GRUB starts the broken version once
    more. From the first start of the working one that comes as far as `unfinalized`, no number of cuts ends in the broken one again."""
    pc = after_update("dies")
    assert [pc.start() for _ in range(4)] == ["dies"] * 4
    for n in range(12):
        before = pc.state()
        cut_off(pc, n)
        if pc.menu == ["A", "N"]:
            break
        pc.menu, pc.env = list(before[0]), dict(before[1])
    assert pc.menu == ["A", "N"] and pc.env[COUNT] == "4"
    for _ in range(4):
        cut_off(pc, 2)                                                         # GRUB's two writes only
    pc.kinds["N"] = "fails"
    assert pc.start() == "again" and pc.booted == "N" and pc.env["tgos_counted"] == "running:" + digest("A") and ID not in pc.env
    for writes in [3] + [1] * 8:                                               # GRUB's two and the one of `unfinalized`; then GRUB's only
        cut_off(pc, writes)
        assert pc.booted == "A" and COUNT not in pc.env and ID not in pc.env
    assert pc.start() == "healthy" and pc.booted == "A"


def test_an_update_gets_all_its_starts_after_starts_that_were_cut_off():
    """Two starts of the running version were cut off, and in the third the person restarts early, into an update that works. It gets a
    count of its own, and not what the running version left of its count: one start cut off is no reason to list it (second review of D-176, 2; KI-253)."""
    pc = PC({"A": "ok", "O": "ok", "M": "ok"}, ["A", "O"])
    assert pc.start() == "healthy"
    for _ in range(3):
        cut_off(pc, 2)
    pc.checked = False
    pc.shut_down("M")
    assert pc.menu == ["M", "A"] and pc.env[COUNT] == "4" and pc.env["tgos_counted"] == digest("M")
    for _ in range(3):
        cut_off(pc, 4)                                                         # each after `unfinalized`
        assert pc.booted == "M"
    assert pc.start() == "healthy" and pc.booted == "M" and pc.menu == ["M", "A"] and not pc.listed


def test_a_choice_in_the_menu_after_an_update_whose_clearing_was_cut_stays_a_choice():
    """As the test below for the running version, here for an update's first passing start (second review of D-176, 3)."""
    pc = after_update("ok")
    for n in range(12):
        before = pc.state()
        cut_off(pc, n)
        if pc.env.get(SUCCESS) == "1" and COUNT not in pc.env and pc.env.get(ID) == digest("N"):
            break
        pc.menu, pc.env = list(before[0]), dict(before[1])
    assert pc.booted == "N" and pc.env["tgos_counted"] == digest("N") and COUNT not in pc.env and pc.env[ID] == digest("N")
    assert pc.start(1) == "healthy" and pc.booted == "A" and pc.menu == ["N", "A"]


@pytest.mark.parametrize("kind", ["dies", "noload"])
def test_an_update_that_never_starts_does_not_hold_a_pc_that_rests(kind):
    """No version passes the check, and the PC rests in the one that can be used. The next update never starts: its starts are counted although
    the check of the running one has not passed, and the PC rests again where it was (second review of D-176, 4)."""
    pc = after_update("dies")
    pc.kinds |= {"A": "fails", "M": kind}
    said = [pc.start()]
    while said[-1] != "stays":
        said.append(pc.start())
        assert len(said) < 20
    pc.shut_down("M")
    assert pc.menu == ["M", "A"] and pc.env[COUNT] == "4" and pc.env["tgos_counted"] == digest("M")
    said = [pc.start() for _ in range(14)]
    assert said[-3:] == ["stays"] * 3 and pc.booted == "A" and pc.menu == ["A", "M"]


def loaded_unchecked(kind, unchecked=1, left=None):
    """A worked, then UNCHECKED starts of A ended without a check (a full disk, KI-252), and in the last one the update N is loaded. LEFT: the power goes
    at the restart after so many writes; None when that was not reached."""
    pc = PC({"A": "ok", "O": "ok", "N": kind}, ["A", "O"])
    assert pc.start() == "healthy" and pc.env[COUNT] == "4"
    pc.shut_down()
    pc.kinds["A"] = "unchecked"
    for n in range(unchecked):
        assert pc.start() == "unchecked" and pc.booted == "A" and pc.env[COUNT] == str(3 - n)
        if n + 1 < unchecked:
            pc.shut_down()
    pc.writes_left = left
    try:
        pc.shut_down("N")
        reached = True
    except PowerLoss:
        reached = False
    pc.writes_left = None
    pc.kinds["A"] = "ok"                                                       # there is room again
    return pc if left is None or not reached else None


@pytest.mark.parametrize("unchecked", [1, 2, 3, 4])
@pytest.mark.parametrize("kind", ["ok", "dies", "fails", "noload"])
def test_an_update_after_a_start_without_a_check_gets_its_own_count(kind, unchecked):
    """KI-253. Before, it got what was left of the running version's count: one to three starts. When it used them up, it was not listed, and the next
    daily update loaded it again."""
    pc = loaded_unchecked(kind, unchecked)
    assert pc.menu == ["N", "A"] and pc.env[COUNT] == "4" and pc.env["tgos_counted"] == digest("N")
    said = [pc.start()]
    while said[-1] != "healthy":
        said.append(pc.start())
        assert len(said) < 9
    if kind == "ok":
        assert said == ["healthy"] and pc.booted == "N" and pc.menu == ["N", "A"] and not pc.listed
        return
    assert pc.booted == "A" and pc.menu == ["A", "N"]
    if kind != "noload":                                                       # GRUB's own choice at once: told, and not listed (D-036)
        assert len(said) == 5 and [e["digest"] for e in pc.listed] == [digest("N")]
        assert pc.told[-1] == {"dies": "count_ended", "fails": "went_back"}[kind]


@pytest.mark.parametrize("kind", ["ok", "dies", "fails", "noload"])
def test_a_power_cut_at_that_restart_leaves_a_pc_that_finds_back(kind):
    for unchecked in (1, 2, 3, 4):
        cuts = 0
        while (pc := loaded_unchecked(kind, unchecked, cuts)) is not None:
            cuts += 1
            said = [pc.start() for _ in range(10)]
            # Four starts of A without a check, and a power loss before the update got its count: the version before, as after any four such starts.
            assert said[-3:] == ["healthy"] * 3 and pc.booted in ("A", "N", "O")[:2 + (unchecked == 4)], (unchecked, cuts, said)
        assert cuts >= 3


def test_a_locked_update_after_a_start_without_a_check_changes_no_count():
    """It is not written into the boot menu (D-086). The running version's count goes on, or a version that never passes again would never be left."""
    pc = PC({"A": "ok", "O": "ok", "N": "ok"}, ["A", "O"])
    assert pc.start() == "healthy"
    pc.kinds["A"] = "unchecked"
    said = []
    while len(said) < 9 and (not said or said[-1] != "healthy"):
        pc.shut_down("N", locked=True)
        said.append(pc.start())
    assert said == ["unchecked"] * 4 + ["healthy"] and pc.booted == "O"


def test_an_update_after_a_failed_check_without_any_count_is_not_counted():
    """D-112 stands where no start of the running version ever passed: its count, if there is one, is greenboot's own."""
    pc = PC({"A": "unchecked", "O": "ok", "N": "ok"}, ["A", "O"])
    assert pc.start() == "unchecked"
    pc.shut_down("N")
    assert COUNT not in pc.env and "has not passed in this start" in pc.logged[-1][1]


def test_a_resting_pc_stays_when_the_power_goes_during_the_check():
    """The check takes a while. Before, a power loss during it started the update that was left, at every start (second review of D-176, 4)."""
    pc = after_update("dies")
    pc.kinds["A"] = "fails"
    said = [pc.start()]
    while said[-1] != "stays":
        said.append(pc.start())
        assert len(said) < 20
    pc.shut_down()
    for n in (0, 1, 2) * 2:
        cut_off(pc, n)                                                         # in GRUB, between GRUB and `unfinalized`, during the check
        assert pc.booted in (None, "A") and int(pc.env[COUNT]) < -1
    assert pc.start() == "stays" and pc.booted == "A"


def test_greenboots_line_about_grubs_choice_is_read_as_it_is_written():
    """The simulation writes the line as greenboot does ("expected deployment ID, booted ID"), so that `record` takes the version from it."""
    pc = after_update("noload")
    assert pc.start() == "healthy" and pc.booted == "A"
    assert pc.fu.EXPECTED.search(pc.journal[0])[1] == digest("N")[7:]
    assert pc.fu.not_started(pc.fu.deployments(), pc.journal[0])["checksum"] == checksum("N")


def test_a_name_that_an_older_tgos_left_behind_is_no_failed_version():
    """0.1.8 counts nothing and removes no name. Coming back from it must not make 0.1.8's own version one that "was left before it passed",
    or the next starts would not be counted (review of D-176, 2)."""
    pc = PC({"M": "ok", "O": "ok"}, ["M", "O"], env={SUCCESS: "1", "tgos_counted": "running:" + digest("O")})
    assert pc.start() == "healthy" and "tgos_left" not in pc.env and pc.env[COUNT] == "4"
    pc.kinds["M"] = "dies"
    assert [pc.start() for _ in range(5)] == ["dies"] * 4 + ["healthy"] and pc.booted == "O"


def test_the_only_version_left_is_not_counted_any_more():
    """`rpm-ostree cleanup -r` in a session removes the other version. The count would end in the firmware's settings (review of D-176, 3)."""
    for shut_down in (True, False):
        pc = PC({"A": "ok", "O": "ok"}, ["A", "O"])
        assert pc.start() == "healthy" and pc.env[COUNT] == "4"
        pc.menu = ["A"]
        if shut_down:
            pc.shut_down()
        else:
            cut_off(pc, 4)                                                     # a power loss instead, and the next start is cut off too, after
        assert COUNT not in pc.env and ID not in pc.env and "tgos_counted" not in pc.env      # `unfinalized`
        for _ in range(9):
            cut_off(pc, 0)
        assert pc.start() == "healthy"


def test_a_choice_in_the_menu_after_a_cut_in_greenboots_own_clearing_stays_a_choice():
    """greenboot clears the count, then its trigger. With the power gone in between, the trigger alone made the version that the person takes
    in the boot menu at the next start the default one (review of D-176, 7)."""
    pc = PC({"A": "ok", "O": "ok"}, ["A", "O"])
    for n in range(12):
        cut_off(pc, n)
        if pc.env.get(SUCCESS) == "1" and COUNT not in pc.env and pc.env.get(ID) == digest("A"):
            break
        assert pc.start() == "healthy"
    assert COUNT not in pc.env and pc.env[ID] == digest("A")
    assert pc.start(1) == "healthy" and pc.booted == "O" and pc.menu == ["A", "O"]


def test_an_update_that_greenboot_took_back_is_no_end_for_a_later_count():
    """The restart with the update came before the check had passed, so its starts were not counted by TGOS, and tgos_counted still named the
    running version. greenboot's own way back says in its journal that the update failed (review of D-176, 7)."""
    pc = PC({"A": "ok", "O": "ok", "N": "fails"}, ["A", "O"])
    assert pc.start() == "healthy"
    cut_off(pc, 2)
    pc.checked = False
    pc.shut_down("N")
    assert [pc.start() for _ in range(4)] == ["again"] * 3 + ["back"] and pc.start() == "healthy" and pc.booted == "A"
    assert [e["digest"] for e in pc.listed] == [digest("N")] and pc.env["tgos_left"] == digest("N")
    for _ in range(9):
        cut_off(pc, 1)
    assert pc.start() == "healthy" and pc.booted == "A"


def test_the_end_of_a_count_is_remembered_when_the_power_goes_and_a_person_helps():
    """The running version stopped four times. The start of the previous one is cut off right after the count began again, and the person
    takes the previous version in the boot menu: that is the way back, not a choice for one start."""
    pc = PC({"N": "ok", "A": "ok"}, ["N", "A"])
    assert pc.start() == "healthy"
    pc.kinds["N"] = "dies"
    assert [pc.start() for _ in range(4)] == ["dies"] * 4
    before = dict(pc.env), pc.kept
    for n in range(12):
        pc.env, pc.kept = dict(before[0]), before[1]
        cut_off(pc, n)
        if pc.env.get("tgos_left", "").startswith("ended:"):
            break
        assert pc.env[COUNT] in ("0", "-1")
    assert pc.menu == ["N", "A"] and pc.env[COUNT] == "4"
    assert pc.start(1) == "healthy" and pc.menu == ["A", "N"]
    assert pc.told == ["start_count_ended"]


@pytest.mark.parametrize("kind", BROKEN)
def test_a_broken_update_on_a_pc_with_layered_packages(kind):
    """greenboot cannot name the update at the shutdown there, and `arm` does it (KI-186, D-162)."""
    states, bad, worst = walk({"A": "ok", "O": "ok", "N": kind}, ["A", "O"], ["N"], names_updates=False)
    assert not bad, told(bad)
    assert len(states) > 130 and worst <= 6


def test_hibernating_again_and_again_does_not_end_the_session():
    """Each wake-up passes GRUB and takes one off the count; without the unit's run after it, the fifth one started the previous version."""
    pc = PC({"A": "ok", "O": "ok"}, ["A", "O"])
    assert pc.start() == "healthy"
    for _ in range(12):
        assert pc.hibernate() and pc.env[COUNT] == "4" and pc.env[ID] == digest("A")
    pc.shut_down()
    assert pc.start() == "healthy" and pc.booted == "A"


def test_hibernating_with_an_update_loaded_does_not_end_the_session_either():
    pc = PC({"A": "ok", "O": "ok", "N": "ok"}, ["A", "O"])
    assert pc.start() == "healthy"
    for _ in range(12):
        assert pc.hibernate(loaded="N") and pc.env[COUNT] == "4" and pc.env["tgos_counted"] == "running:" + digest("A")
    pc.shut_down("N")
    assert pc.env["tgos_counted"] == digest("N") and pc.start() == "healthy" and pc.booted == "N"


# --- the unit ---------------------------------------------------------------------------------------------------------------------------
def test_the_unit_counts_once_the_check_has_passed():
    lines = [ln.strip() for ln in AFTER_CHECK.read_text().splitlines() if ln.strip() and not ln.startswith("#")]
    assert "ExecStart=-/usr/libexec/tgos/tgos-failed-updates arm-next" in lines
    assert not [ln for ln in lines if ln.startswith("RemainAfterExit=")]        # it would not run again after a hibernation
    assert {"Requisite=greenboot-success.target", "After=greenboot-success.target", "Type=oneshot", "PrivateMounts=yes",
            "After=hibernate.target hybrid-sleep.target suspend-then-hibernate.target",
            "RequiresMountsFor=/sysroot /boot", "ConditionPathExists=/run/ostree-booted"} <= set(lines)
    build = (REPO / "image/build/build.sh").read_text()
    assert ("ln -sfn ../tgos-count-after-check.service /usr/lib/systemd/system/greenboot-success.target.wants/tgos-count-after-check.service"
            in build.splitlines())


def test_the_build_links_the_unit_into_every_sleep_that_passes_grub(tmp_path):
    """The build's own lines, run in a directory."""
    build = (REPO / "image/build/build.sh").read_text()
    at = build.index("for t in hibernate")
    loop = build[at:build.index("\ndone\n", at) + 6].replace("/usr/lib/systemd/system", str(tmp_path))
    subprocess.run(["bash", "-euc", loop], check=True)
    links = sorted(str(p.relative_to(tmp_path)) for p in tmp_path.rglob("*") if p.is_symlink())
    assert links == [f"{t}.target.wants/tgos-count-after-check.service" for t in ("hibernate", "hybrid-sleep", "suspend-then-hibernate")]
    assert all((tmp_path / p).readlink().as_posix() == "../tgos-count-after-check.service" for p in links)


def test_the_simulation_follows_the_sources():
    """The steps of softboot.py whose order decides, in the sources of every greenboot that the build accepts."""
    src = REPO / "evidence/fixes/boot-counting/sources"
    for tag in ("v0.16.4", "v0.16.6", "v0.16.7"):
        main = (src / f"{tag}-main.rs").read_text()
        body = main[main.index("fn health_check()"):]
        # a passing check: green.d (`record`), then boot_success=1, then the trigger
        assert body.index("run_green()") < body.index("set_boot_status(true)") < body.index("unset_next_deployment_id", body.index("set_boot_status(true)"))
        # GRUB's fallback: the way back, then the trigger; nothing there touches the count (KI-207)
        fallback = body[body.index("BootState::GrubFallback => {"):body.index("BootState::PreviousRollback => {")]
        assert fallback.index("handle_rollback(RollbackMode::Forced)") < fallback.index("unset_next_deployment_id")
        assert "boot_counter" not in fallback and "set_boot_status" not in fallback
        cfg = [ln.strip() for ln in (src / f"{tag}-08_greenboot.cfg").read_text().splitlines()]
        at = cfg.index('if  [ "${boot_counter}" = "0" -o "${boot_counter}" = "-1" ]; then')
        assert cfg[at + 1:at + 3] == ["set default=1", "set boot_counter=-1"]
    assert re.search(r"menuentry 'UEFI Firmware Settings'", (REPO / "src/tgos/bootentries.py").read_text())
    assert (FILES / "usr/libexec/tgos/tgos-failed-updates").exists()


# --- a damaged environment of GRUB ------------------------------------------------------------------------------------------------------
GOOD = b"# GRUB Environment Block\nboot_success=1\n".ljust(1024, b"#")


@pytest.mark.parametrize("held, anew", [(b"", True), (b"# GRUB Environment Block\nboot_counter=3\n", True), (bytes(1024), True), (GOOD, False), (None, False)])
def test_a_damaged_environment_is_written_anew_before_greenboots_check(tmp_path, held, anew):
    """grub2-editenv refuses every change to such a file: greenboot 0.16.7's unit then fails at every start, although the check passes
    (`with_boot_rw(|| set_boot_status(true))?`), and no update is ever taken back again."""
    pc = PC({"A": "ok", "O": "ok"}, ["A", "O"])
    env, ran = tmp_path / "grubenv", []
    if held is not None:
        env.write_bytes(held)
    pc.fu.GRUBENV, real = env, pc.fu.run
    pc.fu.run = lambda cmd, timeout=30: ran.append(cmd[2]) or "" if cmd[0] == "grub2-editenv" and cmd[2] == "create" else real(cmd, timeout)
    assert pc.start() == "healthy"
    assert ran == (["create"] if anew else [])
    assert any("was damaged" in m for _, m in pc.logged) == anew


@pytest.mark.skipif(not shutil.which("grub-editenv") and not shutil.which("grub2-editenv"), reason="needs GRUB's own program")
def test_grubs_own_program_takes_the_new_environment(tmp_path):
    tool, env, fu = shutil.which("grub2-editenv") or shutil.which("grub-editenv"), tmp_path / "grubenv", program()
    env.write_bytes(b"")
    assert subprocess.run([tool, env, "set", "boot_success=1"], capture_output=True).returncode != 0
    fu.GRUBENV, fu.boot_writable, fu.log = env, lambda: True, lambda *a: None
    fu.run = lambda cmd, timeout=30: subprocess.run([tool, *cmd[1:]], check=True, capture_output=True, text=True).stdout
    fu.make_env_usable()
    assert env.read_bytes().startswith(fu.ENV_START) and env.stat().st_size == fu.ENV_SIZE
    fu.edit_env("set", "boot_success=1", "boot_counter=4")
    assert fu.grub_vars() == {"boot_success": "1", "boot_counter": "4"}


# --- what is lost with a damaged environment (KI-600, D-495) ------------------------------------------------------------------------------
@pytest.mark.parametrize("saves_success", [True, False])
@pytest.mark.parametrize("kind", BROKEN)
def test_a_damaged_environment_does_not_make_the_version_that_was_left_the_end_of_a_count(kind, saves_success):
    """The name of the version that this PC left was in GRUB's environment alone. With a new, empty one the running version's starts were counted
    toward it, and four starts that were cut off ended in the version that never starts, at every start from then on."""
    pc = after_update(kind, saves_success=saves_success)
    while pc.start() != "healthy":
        pass
    pc.shut_down()
    assert pc.menu == ["A", "N"]
    assert pc.kept == pc.env["tgos_left"] == digest("N")
    pc.damage()
    assert pc.start() == "healthy" and pc.env["tgos_left"] == digest("N") and COUNT not in pc.env
    for _ in range(9):
        cut_off(pc, 0)
    assert pc.start() == "healthy" and pc.booted == "A"


@pytest.mark.parametrize("kind", BROKEN)
def test_the_same_for_a_version_that_worked_and_is_not_on_the_list(kind):
    """`arm-next` counted the starts of a version that worked before; it is told, not listed (D-135)."""
    pc = PC({"N": "ok", "A": "ok"}, ["N", "A"])
    assert pc.start() == "healthy"
    pc.kinds["N"] = kind
    while pc.start() != "healthy":
        pass
    assert pc.booted == "A" and not pc.listed and pc.kept.endswith(digest("N"))
    pc.damage()
    assert pc.start() == "healthy" and COUNT not in pc.env


def test_no_power_cut_that_damages_the_environment_brings_a_version_back_that_never_starts():
    """Up to four starts in a row are cut off here, as many as end a count, and one of the cuts also damages the environment."""
    states, bad, worst = walk({"A": "ok", "O": "ok", "N": "dies"}, ["A", "O"], ["N"], damage=True, cuts=4, failing_writes=False, by_hand=False)
    assert not bad, told(bad)
    assert sum(s[0][5] is True for s in states) > 30 and worst <= 6


@pytest.mark.parametrize("env, kept, want", [
    ({}, "ended:" + digest("N"), "ended:" + digest("N")),
    ({SUCCESS: "0", "boot_indeterminate": "0"}, digest("N"), digest("N")),                      # GRUB has started once with the new one
    ({"tgos_counted": "running:" + digest("A")}, digest("N"), None),                           # not a new one: TGOS 0.1.10 removed the name there
    ({COUNT: "3"}, digest("N"), None),
    ({}, "", None)])
def test_only_a_new_environment_takes_the_name_from_the_copy(env, kept, want):
    pc = PC({"A": "ok", "N": "dies"}, ["A", "N"], env)
    pc.kept = kept
    assert pc.fu.left_from_copy(dict(env)).get("tgos_left") == pc.env.get("tgos_left") == want


@pytest.mark.parametrize("kind", BROKEN)
def test_the_copy_also_holds_when_the_environment_is_made_anew_in_a_session(kind):
    """`grub2-editenv create`, the usual advice for "invalid environment block": `arm-next` wrote the empty name over the copy at the shutdown."""
    pc = after_update(kind)
    while pc.start() != "healthy":
        pass
    pc.env = {}
    pc.shut_down()
    assert pc.kept == pc.env["tgos_left"] == digest("N")
    for _ in range(9):
        cut_off(pc, 0)
    assert pc.start() == "healthy" and pc.booted == "A"


# --- a store without an answer (KI-609, D-565) ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("saves_success", [True, False])
@pytest.mark.parametrize("kind", ("dies", "fails"))
def test_without_an_answer_the_end_of_the_count_stays_so_that_the_update_does_not_come_back(kind, saves_success):
    """The power loss that broke the update also damaged the store. The start-up check passes without an answer, and greenboot removes the count: the broken update got every second start or all of them."""
    pc = PC({"A": "ok", "O": "ok", "N": kind}, ["A", "O"], saves_success=saves_success)
    assert pc.start() == "healthy"
    pc.shut_down("N")
    pc.store_silent = True
    for _ in range(12):
        if pc.start() == "healthy":
            break
    for _ in range(6):
        assert pc.booted == "A" and pc.env[COUNT] == "-1"
        pc.shut_down()
        assert pc.start() == "healthy"
    pc.store_silent = False                                 # `ujust tgos-updates repair`
    pc.shut_down()
    assert pc.start() == "healthy" and pc.booted == "A" and pc.menu == ["A", "N"]
    assert [e["digest"] for e in pc.listed] == [digest("N")]


def test_without_an_answer_a_choice_in_the_boot_menu_leaves_the_first_line_its_count():
    pc = PC({"A": "ok", "O": "ok", "N": "dies"}, ["A", "O"])
    assert pc.start() == "healthy"
    pc.shut_down("N")
    pc.store_silent = True
    assert pc.start() == "dies" and pc.start(choice=1) == "healthy" and pc.booted == "A"
    assert int(pc.env[COUNT]) > 0
    pc.shut_down()
    assert [pc.start() for _ in range(5)] == ["dies"] * 4 + ["healthy"] and pc.booted == "A"


def test_without_an_answer_the_older_version_can_be_picked_again_and_again():
    """GRUB takes one off the count at each start, also for the line that was picked. Three such starts and one that was cut short, and the good first line was left, or listed as failed."""
    pc = PC({"A": "ok", "O": "ok", "N": "ok"}, ["A", "O"])
    assert pc.start() == "healthy"
    pc.shut_down("N")
    pc.store_silent = True
    for _ in range(6):
        assert pc.start(choice=1) == "healthy" and pc.booted == "A"
        pc.shut_down()
        pc.start()                                          # cut short
        pc.env |= {COUNT: "3", SUCCESS: "0"}
    assert pc.start() == "healthy" and pc.booted == "N"
    pc.store_silent = False
    pc.shut_down()
    assert pc.start() == "healthy" and pc.booted == "N" and not pc.listed


@pytest.mark.parametrize("silent", [{"bootc"}, {"rpm-ostree"}, {"bootc", "rpm-ostree"}], ids=lambda names: " and ".join(sorted(names)))
@pytest.mark.parametrize("kind", ("dies", "fails", "noload"))
@pytest.mark.parametrize("greenboots", [False, True], ids=["counted by TGOS", "counted by greenboot"])
def test_whichever_of_the_two_programs_gives_no_answer_the_update_does_not_come_back(silent, kind, greenboots):
    """What each step asks is another program: `settle` and greenboot's way back ask bootc, `record` asks rpm-ostree. The count was written back after some of their failures and not after others."""
    pc = PC({"A": "ok", "O": "ok", "N": kind}, ["A", "O"])
    pc.rollback_fails = "rpm-ostree" in silent              # that version's address can't be read: greenboot has the wrong program do it
    assert pc.start() == "healthy"
    pc.shut_down("N")
    if greenboots:
        del pc.env[COUNT], pc.env["tgos_counted"]
    pc.no_answer = silent
    if kind == "dies" and greenboots:                       # nothing counts there, and it never comes to greenboot: somebody chooses the other version, once
        assert pc.start() == "dies" and pc.start(choice=1) == "healthy" and pc.booted == "A"
        pc.shut_down()
    for _ in range(12):
        if pc.start() == "healthy":
            pc.shut_down()
    assert pc.booted is None or pc.booted == "A"
    for _ in range(6):
        pc.shut_down()
        assert pc.start() == "healthy" and pc.booted == "A", (pc.menu, pc.env)


def test_an_update_that_never_starts_is_listed_at_once_when_the_store_was_silent_only_for_a_moment():
    """The first line got a new count otherwise, four more dead starts, and nobody was told before their end."""
    pc = PC({"A": "ok", "O": "ok", "N": "dies"}, ["A", "O"])
    assert pc.start() == "healthy"
    pc.shut_down("N")
    assert [pc.start() for _ in range(4)] == ["dies"] * 4
    pc.bootc_misses = 3
    assert pc.start() == "healthy" and pc.booted == "A" and not pc.bootc_misses
    assert pc.menu[0] == "A" and [e["digest"] for e in pc.listed] == [digest("N")] and "count_ended" in pc.told
    pc.shut_down()
    assert pc.start() == "healthy" and pc.booted == "A" and "count_ended" not in pc.told


@pytest.mark.parametrize("silent", [{"rpm-ostree"}, {"bootc", "rpm-ostree"}], ids=lambda names: " and ".join(sorted(names)))
def test_an_update_that_is_loaded_after_a_check_that_nobody_noted_is_counted(silent):
    """`record` needs rpm-ostree for its note. greenboot's check passes without it (D-565), and the starts of the next update were not counted then: one that never starts came up at every restart."""
    pc = PC({"A": "ok", "O": "ok", "N": "dies"}, ["A", "O"])
    pc.no_answer = silent
    assert pc.start() == "healthy"
    pc.no_answer = {"rpm-ostree"}
    pc.shut_down("N")
    assert pc.env[COUNT] == "4" and pc.env["tgos_counted"] == digest("N")
    assert [pc.start() for _ in range(4)] == ["dies"] * 4
    for _ in range(3):
        assert pc.start() == "healthy" and pc.booted == "A"
        pc.shut_down()


@pytest.mark.parametrize("later", ["never", "at the fourth start"])
def test_the_next_update_does_not_get_the_rest_of_the_count_of_one_whose_check_did_not_run(later):
    """R392-11: N works, but greenboot's check does not run in it. M, loaded there, got what was left of N's own count, and at its end GRUB started M at every start: the second line by then."""
    pc = PC({"A": "ok", "N": "unchecked", "M": "dies"}, ["A"])
    assert pc.start() == "healthy"
    pc.shut_down("N")
    assert pc.start() == "unchecked"
    pc.shut_down("M")
    assert pc.env[COUNT] == "4" and pc.env["tgos_counted"] == digest("M")
    assert [pc.start() for _ in range(4)] == ["dies"] * 4
    for n in range(10):
        if later != "never" and n == 3:
            pc.kinds["N"] = "ok"
        assert pc.start() in ("healthy", "unchecked") and pc.booted == "N", (n, pc.menu, pc.env)
        pc.shut_down()
    assert (digest("M") in [e["digest"] for e in pc.listed]) == (later != "never")


@pytest.mark.parametrize("counting", ["after an update", "an ordinary start"])
def test_without_an_answer_the_first_line_that_starts_ends_its_count(counting):
    """KI-715 the other way around: the good version must not be left because it is counted on."""
    pc = PC({"A": "ok", "O": "ok", "N": "ok"}, ["A", "O"])
    assert pc.start() == "healthy"
    pc.shut_down("N" if counting == "after an update" else None)
    first = pc.menu[0]
    pc.store_silent = True
    for _ in range(9):
        assert pc.start() == "healthy" and pc.booted == first and COUNT not in pc.env
        pc.shut_down()


def test_without_an_answer_and_without_ostrees_files_only_an_ended_count_is_kept():
    pc = PC({"A": "ok", "N": "dies"}, ["A"])
    assert pc.start() == "healthy"
    pc.shut_down("N")
    pc.store_silent = pc.entries_misses = True
    while pc.start() != "healthy":
        pass
    assert pc.booted == "A" and pc.env[COUNT] == "-1"


def test_an_update_that_nobody_could_name_does_not_come_back_either():
    pc = PC({"A": "ok", "O": "ok", "N": "dies"}, ["A", "O"])
    assert pc.start() == "healthy"
    pc.names_updates, pc.bootc_silent = False, True         # neither greenboot nor bootc named it at the shutdown (KI-186)
    pc.shut_down("N")
    pc.store_silent = True
    while pc.start() != "healthy":
        pass
    for _ in range(3):
        assert pc.booted == "A" and pc.env[COUNT] == "-1"
        pc.shut_down()
        assert pc.start() == "healthy"


@pytest.mark.parametrize("which", ["0", "1"])
def test_the_lines_of_the_menu_by_ostrees_own_files(tmp_path, which):
    """ostree writes the folder of links anew with every change of the menu, and calls it boot.0 and boot.1 in turn. So a version's place there is another one after a change, and only the folder that the link leads to stays the same."""
    fu = program()
    ostree, menu = tmp_path / "ostree", tmp_path / "entries"
    menu.mkdir()

    def write(which, *versions):
        for old in menu.iterdir():
            old.unlink()
        for n, name in enumerate(versions):
            (ostree / "deploy/default/deploy" / name).mkdir(parents=True, exist_ok=True)
            links = ostree / f"boot.{which}.1/default/{name[:3]}"                                    # by the kernel: two versions with one kernel are 0 and 1 there
            links.mkdir(parents=True, exist_ok=True)
            link = links / str(len(list(links.iterdir())))
            link.symlink_to(f"../../../../deploy/default/deploy/{name}")
            (menu / f"ostree-{len(versions) - n}.conf").write_text(f"title TGOS 0.9 (ostree:{n})\nversion {len(versions) - n}\noptions rw root=UUID=x ostree=/ostree/boot.{which}/default/{name[:3]}/{link.name} quiet\nlinux /x\n")
        (ostree / f"boot.{which}").symlink_to(f"boot.{which}.1")

    fu.MENU, fu.SYSROOT = menu, str(tmp_path)
    write(which, "aaa1.0", "aaa2.0", "bbb1.0")
    before = fu.lines()
    assert {os.path.basename(k): v for k, v in before.items()} == {"aaa1.0": 0, "aaa2.0": 1, "bbb1.0": 2}
    write("1" if which == "0" else "0", "aaa2.0", "bbb1.0", "aaa1.0")
    after = fu.lines()
    assert set(after) == set(before) and {os.path.basename(k): v for k, v in after.items()} == {"aaa2.0": 0, "bbb1.0": 1, "aaa1.0": 2}
    (menu / "ostree-1.conf").write_text("title Windows\nefi /x\n")
    assert fu.lines() == {}                                 # not understood: bootc is asked


def with_a_held_count(kind="dies", menu=("A", "O"), **how):
    """The update N doesn't start, the store gives no answer, and A runs as the second line with its count at the end."""
    pc = PC({"A": "ok", "O": "ok", "N": kind}, list(menu), **how)
    assert pc.start() == "healthy"
    pc.shut_down("N")
    pc.store_silent = True
    held = "4" if kind == "noload" else "-1"                # GRUB itself passes over a kernel that it can't load, so that count never ends
    for _ in range(9):
        if pc.start() == "healthy" and pc.env[COUNT] == held:
            break
    assert pc.booted == "A" and pc.menu[0] == "N" and pc.env[COUNT] == held
    return pc


def the_update_goes(pc):
    """`ujust tgos-updates repair` removes the damaged one, and says of this start what `record` could not. Its steps: tests/test_repair_updates.py."""
    pc.tgos("menu-turns")
    pc.write()
    pc.menu.remove("N")
    both_stay(pc)


def both_stay(pc):
    pc.checked = True
    pc.tgos("record")
    pc.tgos("arm-next")


def removed_by_hand(pc):
    pc.write()
    pc.menu.remove("N")


REPAIRS = [the_update_goes, both_stay, lambda pc: pc.keep(), removed_by_hand]


@pytest.mark.parametrize("order", [True, False], ids=["a restart", "a reset"])
@pytest.mark.parametrize("after", REPAIRS, ids=["the update goes", "both stay", "Keep", "removed by hand"])
@pytest.mark.parametrize("menu", [("A", "O"), ("A",)], ids=["an older version", "a new PC"])
@pytest.mark.parametrize("kind", ["dies", "noload", "fails"])
def test_after_a_repair_of_the_store_the_working_version_starts_by_itself(kind, menu, after, order):
    """GRUB's count of -1, which was kept without an answer, starts the menu's second line. After the repair that was the version that never starts, or "UEFI Firmware Settings", at every start."""
    if kind == "noload" and after is removed_by_hand and not order:
        pytest.skip("nothing of TGOS ran since, and the next test says what holds then")
    pc = with_a_held_count(kind, menu)
    pc.store_silent = False
    after(pc)
    if order:
        pc.shut_down()
    elif after is removed_by_hand:
        pc.tgos("arm-next")                                 # the session goes on, and the PC wakes up once
    for _ in range(6):
        assert pc.start() == "healthy" and pc.booted == "A", (pc.menu, pc.env)
        pc.shut_down()
    listed = [] if kind == "noload" else [digest("N")]                        # GRUB passes over it, which may have been a person in the boot menu too: so it is with an answer
    assert pc.menu[0] == "A" and (after not in REPAIRS[1:3] or [e["digest"] for e in pc.listed] == listed)


@pytest.mark.parametrize("after", REPAIRS[:3], ids=["the update goes", "both stay", "Keep"])
def test_a_power_loss_in_that_repair_leaves_no_pc_that_starts_nothing(after):
    for cut in range(40):
        pc = with_a_held_count()
        pc.store_silent, pc.writes_left = False, cut
        try:
            after(pc)
            done = True
        except PowerLoss:
            done = False
        pc.writes_left = None
        said = [pc.start() for _ in range(6)]
        assert said[-1] == "healthy" and pc.booted == "A" and "firmware" not in said, (cut, said, pc.menu, pc.env)
        if done:
            return
    raise AssertionError("never done")


def test_a_version_that_grub_cannot_load_does_not_stop_in_the_menu_for_good():
    """GRUB goes to the second line by itself only while greenboot's `fallback` is set, and greenboot removes that. The person had to choose the working version at every start."""
    pc = with_a_held_count("noload")
    for _ in range(9):
        pc.shut_down()
        assert pc.start() == "healthy" and pc.booted == "A"


def test_no_empty_count_is_written():
    """greenboot reports an invalid value then, and neither counts nor restarts after a failed check."""
    pc = PC({"A": "ok", "O": "ok", "N": "ok"}, ["A", "O"])
    assert pc.start() == "healthy"
    pc.shut_down("N")
    del pc.env[COUNT], pc.env["tgos_counted"]               # as TGOS up to 0.1.4 left it
    pc.store_silent = True
    assert pc.start(choice=1) == "healthy" and pc.booted == "A"
    pc.shut_down()
    assert pc.env.get(COUNT, "none") not in ("", "none")


def test_the_copy_is_on_the_disk_before_grubs_file_is_written(tmp_path, monkeypatch):
    """The power can go in that write and damage the file. Without fsync the copy can then be empty, or have no name yet."""
    fu, order, real, replace = program(), [], os.fsync, os.replace
    fu.STATE, fu.GRUBENV = tmp_path / "tgos/failed-updates.json", tmp_path / "grubenv"
    fu.GRUBENV.write_text("# GRUB Environment Block\n")
    monkeypatch.setattr(os, "fsync", lambda fd: order.append("the name" if stat.S_ISDIR(os.fstat(fd).st_mode) else "the copy") or real(fd))
    monkeypatch.setattr(os, "replace", lambda a, b: order.append("in its place") or replace(a, b))
    fu.boot_writable, fu.to_disk, fu.run = lambda: True, lambda _path: None, lambda cmd, *_a: order.append(cmd[0])
    fu.edit_env("set", f"{fu.LEFT}={digest('N')}")
    assert order == ["the copy", "in its place", "the name", "grub2-editenv"] and fu.kept_left() == digest("N")


def test_the_copy_is_a_whole_file_or_none(tmp_path):
    fu, said = program(), []
    fu.STATE, fu.log = tmp_path / "tgos/failed-updates.json", lambda *a: said.append(a)
    assert fu.kept_left() == ""
    for left in ("ended:" + digest("N"), "told:running:" + checksum("N"), digest("N")):
        fu.keep_left(left)
        assert fu.kept_left() == left and oct(fu.left_file().stat().st_mode & 0o777) == "0o644"
    fu.keep_left("")
    assert fu.kept_left() == "" and [p.name for p in fu.left_file().parent.iterdir()] == ["left-version.json"]
    for text in ("rubbish\n", "", '{"left": "sha256:12"}', '{"left": 5}', '{}', '[]', "null"):
        fu.left_file().write_text(text)
        assert fu.kept_left() == ""
    fu.left_file().write_bytes(b"\xff\xfe")
    assert fu.kept_left() == ""
    fu.keep_left(digest("N"))
    assert fu.kept_left() == digest("N") and not said
    fu.left_file().unlink()
    fu.left_file().mkdir()
    fu.keep_left(digest("N"))                                                       # a start never ends for it
    assert fu.kept_left() == "" and len(said) == 1
