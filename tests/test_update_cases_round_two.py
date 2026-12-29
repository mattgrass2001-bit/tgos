"""KI-497, D-432: smaller cases from the second round of edge cases about updates. A version that passes one start and then stops again and again, greenboot's check switched off, a PC
that is used every second weekend, the way to stay with a newer version after `ujust tgos-updates back`, and a run that hangs. UNIT: TGOS's program, with stand-ins for the system's."""
import json
import re
from pathlib import Path

import pytest

import softboot
from softboot import COUNT, FALLBACK, ID, digest
from test_failed_updates import BACK, BAD, DROPINS, GOOD, GRUB, NEXT, NORMAL, OFFLINE, PC, TIMER_ON, days, dep, desk, fu, listed, on, told, v      # noqa: F401
from test_failed_updates import page as facts_of
from test_update_not_written import REASON, Lost, room      # noqa: F401
from tgos.dashboard import notice, updates
from tgos.dashboard.actions import CommandResult

CHECK = "greenboot-healthcheck.service"
REPO = Path(__file__).resolve().parents[1]


def page(fu, capsys, deps, **more):
    """What `status --json` says, and what the page Updates makes of it."""
    facts = facts_of(fu, capsys, deps, **more)
    return facts, updates.view(CommandResult(updates.STATUS_COMMAND, 0, json.dumps(facts), ""))


# --- a version that passes its first start and then stops (UP-12) -----------------------------------------------------------------------------
def rounds(pc, how, times, good=1):
    """TIMES rounds: A loads N, whose first GOOD starts pass, and the ones after them do not. What each start of A was told at the end of a round, and whether updates skip N then."""
    out = []
    for _ in range(times):
        pc.kinds["N"] = "ok"
        if digest("N") in {e["digest"] for e in pc.listed}:
            out.append("not loaded")
            pc.shut_down()
            assert pc.start() == "healthy" and pc.booted == "A"
            continue
        pc.shut_down(load="N")
        for _ in range(good):
            assert pc.start() == "healthy" and pc.booted == "N"
            pc.shut_down()
        pc.kinds["N"] = how
        for _ in range(12):
            if pc.start() == "healthy":
                break
        assert pc.booted == "A"
        out.append(pc.told[-1])
    return out


@pytest.mark.parametrize("how, second", [("dies", "count_ended"), ("fails", "went_back")])
def test_a_version_that_stops_again_after_a_second_try_is_skipped(how, second):
    """Before, every daily update brought it back, for as long as nothing newer was published."""
    pc = softboot.PC({"A": "ok", "N": "ok"}, ["A", "O"])
    pc.kinds["O"] = "ok"
    pc.start()
    assert rounds(pc, how, 4) == ["start_count_ended", second, "not loaded", "not loaded"] and [e["digest"] for e in pc.listed] == [digest("N")]


@pytest.mark.parametrize("good, told", [(2, ["start_count_ended", "count_ended", "not loaded", "not loaded", "not loaded"]), (3, ["start_count_ended"] * 5)])
def test_a_version_that_starts_well_twice_after_each_update_is_skipped_too(good, told):
    """After three good starts the end of a count is a first one again: a good version whose starts of Windows are counted looks the same."""
    pc = softboot.PC({"A": "ok", "N": "ok"}, ["A", "O"])
    pc.kinds["O"] = "ok"
    pc.start()
    assert rounds(pc, "dies", 5, good) == told


def test_two_different_versions_that_stop_once_each_stay_off_the_list():
    pc = softboot.PC({"A": "ok", "M": "ok", "N": "ok"}, ["A", "M"])
    pc.start()
    for new in ("N", "M", "N"):
        pc.kinds[new] = "ok"
        pc.shut_down(load=new)
        assert pc.start() == "healthy" and pc.booted == new
        pc.shut_down()
        pc.kinds[new] = "dies"
        while pc.start() != "healthy":
            pass
        assert pc.booted == "A" and pc.told == ["start_count_ended"] and not pc.listed


@pytest.fixture
def ended(desk, monkeypatch):
    """A PC on which GRUB went back from 0.1.9, which had been in use, on the day that the test sets."""
    pc = on(desk, PC([dep(v("0.1.8"), GOOD, booted=True), dep(v("0.1.9"), BAD)], journal=NORMAL))
    pc.day, pc.starts = 20000, 0

    def again(days_later, same_start=False):
        pc.day += days_later
        pc.starts += not same_start
        desk.BOOT_ID.write_text(f"00000000-0000-4000-8000-{pc.starts:012d}\n")
        pc.grubenv = {"tgos_left": "ended:running:" + BAD}
        assert desk.main(["x", "record"]) == 0
        return told(desk)
    monkeypatch.setattr(desk.time, "time", staticmethod(lambda: pc.day * 86400.0))
    monkeypatch.setattr(desk, "edit_env", lambda *a: pc.grubenv.update(dict(kv.split("=", 1) for kv in a[1:])))
    monkeypatch.setattr(desk, "GRUB_CFG", desk.STATE.with_name("grub.cfg"))
    pc.again = again
    return pc


@pytest.mark.parametrize("later, skipped", [(0, True), (1, True), (14, True), (15, False), (-1, False)])
def test_the_second_time_counts_only_within_two_weeks(desk, ended, later, skipped):
    first = ended.again(0)
    assert (first["kind"], first["left"], first["ran"]) == ("start_count_ended", "0.1.9", True) and listed(desk) == []
    second = ended.again(later)
    assert second["kind"] == ("count_ended" if skipped else "start_count_ended") and second["ran"] is True and listed(desk) == ([BAD] if skipped else [])


def test_the_starts_of_windows_do_not_put_a_good_version_on_the_list(desk, ended):
    desk.STATE.parent.mkdir(parents=True, exist_ok=True)
    desk.GRUB_CFG.write_text("menuentry 'Windows Boot Manager (on /dev/nvme0n1p1)' --class windows $menuentry_id_option 'osprober-efi-1234' {\n\tsave_default_entry\n}\n")
    ended.again(0)
    assert desk.counted_too() == "Windows" and ended.again(1)["kind"] == "start_count_ended" and listed(desk) == []
    desk.GRUB_CFG.unlink()                                      # `ujust regenerate-grub`: the next end is the first one that says something about the version
    assert ended.again(1)["kind"] == "start_count_ended" and listed(desk) == [] and ended.again(1)["kind"] == "count_ended"


def test_a_version_that_came_back_and_started_again_begins_anew():
    """Four starts of Windows through a line of the person's own, which nothing here can tell from starts that failed: twice within two weeks, a good version was skipped."""
    pc = softboot.PC({"A": "ok", "N": "ok"}, ["A", "O"])
    pc.kinds["O"] = "ok"
    pc.start()
    for _ in range(3):
        pc.shut_down(load="N")
        for _ in range(3):                                  # it is in use
            assert pc.start() == "healthy" and pc.booted == "N"
            pc.shut_down()
        for _ in range(4):
            pc.windows(puts_back=False)
        assert pc.start() == "healthy" and pc.booted == "A" and pc.told[-1] == "start_count_ended" and pc.listed == []


def test_a_good_start_counts_once_however_often_its_check_runs(desk, ended, monkeypatch):
    assert ended.again(0)["kind"] == "start_count_ended"
    ended.deps = [dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)]
    ended.starts, ended.grubenv = ended.starts + 1, {}
    desk.BOOT_ID.write_text(f"00000000-0000-4000-8000-{ended.starts:012d}\n")
    for _ in range(5):
        assert desk.main(["x", "record"]) == 0
    assert json.loads(desk.ended_file().read_text())["well"] == 1
    for n in (2, 3):
        ended.starts += 1
        desk.BOOT_ID.write_text(f"00000000-0000-4000-8000-{ended.starts:012d}\n")
        assert desk.main(["x", "record"]) == 0 and desk.ended_file().exists() == (n == 2)


def test_the_check_that_runs_again_in_one_start_does_not_make_two_of_one(desk, ended):
    assert ended.again(0)["kind"] == "start_count_ended" and ended.again(0, same_start=True)["kind"] == "start_count_ended" and listed(desk) == []


def test_an_end_that_could_not_be_noted_as_told_does_not_count_twice(desk, ended, monkeypatch):
    """/boot can be read only: the next start reads the same end again."""
    def fails(*_):
        raise OSError(30, "Read-only file system")
    with monkeypatch.context() as m:
        m.setattr(desk, "edit_env", fails)
        assert ended.again(0)["kind"] == "start_count_ended"
    assert ended.again(0)["kind"] == "start_count_ended" and listed(desk) == [] and ended.again(0)["kind"] == "count_ended"


def test_a_power_cut_before_the_end_is_noted_as_told_does_not_make_two_of_one(desk, ended, monkeypatch):
    def cut():
        raise KeyboardInterrupt
    with monkeypatch.context() as m:
        m.setattr(desk, "forget_ended", cut)
        with pytest.raises(KeyboardInterrupt):
            ended.again(0)
    assert ended.again(0)["kind"] == "start_count_ended" and listed(desk) == []


# --- after a way back, the settings are those of the older version (UP-03) -------------------------------------------------------------------
@pytest.mark.parametrize("kind", ["start_count_ended", "count_ended", "went_back"])
def test_the_notice_says_that_the_settings_are_older_only_where_they_can_be(kind):
    note = {"format": notice.UPDATE_FORMAT, "kind": kind, "left": "0.9.1", "now": "0.9.0"}
    says = "Passwords, accounts and other system settings are as they were in 0.9.0."
    with_it, without = notice.update_notice_for(note | {"ran": True}).body, notice.update_notice_for(note).body
    assert says in with_it and says not in without and len(with_it) <= notice.BODY


# --- greenboot's check is switched off (UP-10) ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("masked", [True, False], ids=["masked", "disabled"])
def test_with_greenboots_check_switched_off_nothing_goes_back(masked):
    """A tip against slow starts: `systemctl mask`, or `disable`, which takes greenboot's trigger and TGOS's `arm` with it. GRUB went on counting, and after four good starts it started the older
    version, at every start from then on."""
    pc = softboot.PC({"A": "ok", "O": "ok", "N": "ok"}, ["A", "O"])
    pc.start()
    pc.fu.check_is_off = lambda: "masked" if masked else "disabled"
    pc.names_updates = masked
    pc.check = lambda before: "healthy"                     # the system works, and nobody checks it
    real, ran = pc.tgos, []

    def tgos(word):
        if word in ("arm-next",) or masked and word == "arm":
            ran.append(word)
            real(word)
    pc.tgos = tgos
    for day in range(1, 21):
        pc.shut_down(load="N" if day == 8 else None)
        assert pc.start() == "healthy" and pc.booted == ("N" if day >= 8 else "A"), day
    assert ran and not {COUNT, ID, "tgos_counted"} & set(pc.env) and pc.env.get(FALLBACK) == ("1" if masked else None)


def test_an_update_starts_no_count_while_the_check_is_off():
    """`arm` alone: on a PC it can end after `arm-next`, which looks too."""
    pc = softboot.PC({"A": "ok", "O": "ok", "N": "ok"}, ["A", "O"])
    pc.start()
    pc.fu.check_is_off = lambda: "masked"
    real = pc.tgos
    pc.tgos = lambda word: real(word) if word == "arm" else None
    pc.shut_down(load="N")
    assert not {COUNT, "tgos_counted", ID} & set(pc.env)


def test_a_pick_from_before_the_check_was_switched_off_is_forgotten():
    """The third line was picked, and the check was switched off there. When it is on again, weeks later, what was put aside for that pick must not come back: greenboot took it for a way back of GRUB's."""
    pc = softboot.PC({"M": "ok", "A": "ok", "O": "ok", "T": "ok"}, ["A", "O", "T"])
    pc.pinned = {"T"}
    pc.start()
    pc.shut_down()
    assert pc.start(choice=2) == "healthy" and pc.booted == "T" and "tgos_picked" in pc.env
    pc.fu.check_is_off, checked = lambda: "disabled", pc.check
    pc.check = lambda before: "healthy"
    pc.shut_down(load="M")
    assert "tgos_picked" not in pc.env
    assert pc.start() == "healthy" and pc.booted == "M"
    pc.shut_down()
    pc.fu.check_is_off, pc.check = lambda: "", checked
    menu = list(pc.menu)
    assert pc.start() == "healthy" and pc.booted == "M" and pc.menu == menu and pc.told[-1] == "none"


@pytest.mark.parametrize("said, how", [({"LoadState": "masked", "UnitFileState": "masked"}, "masked"), ({"LoadState": "masked", "UnitFileState": "masked-runtime"}, "masked"),
                                       ({"LoadState": "loaded", "UnitFileState": "disabled"}, "disabled"), ({"LoadState": "loaded", "UnitFileState": "enabled"}, ""), ({}, "")])
def test_the_page_says_that_the_check_is_off_and_how_to_turn_it_on(fu, capsys, said, how):
    deps = [dep(v("0.1.9"), GOOD, booted=True), dep(v("0.1.8"), BAD)]
    facts, view = page(fu, capsys, deps, shows=TIMER_ON | {CHECK: said})
    assert fu.check_is_off() == how
    if how:
        assert f"{CHECK} is {how}" in facts["check"] and f"`sudo systemctl unmask {CHECK}`" in facts["check"] and facts["check"] in view.news()
    else:
        assert facts["check"] == ""


# --- a PC that is used every second weekend (UP-30) ------------------------------------------------------------------------------------------
def test_a_pc_that_is_used_every_second_weekend_is_told_too(desk, days, monkeypatch):
    monkeypatch.setenv("SERVICE_RESULT", "exit-code")
    kinds = []
    for _ in range(5):
        days.day += 14
        assert desk.main(["x", "record"]) == 0              # the start, before the day's update
        kinds.append(told(desk)["kind"])
        days.uupd = OFFLINE
        assert desk.main(["x", "before", "uupd"]) == 0 and desk.main(["x", "after", "uupd"]) == 0
    assert kinds == ["none", "none", "none", "no_updates", "no_updates"]


def test_one_long_pause_is_still_no_reason(desk, days):
    assert [n["kind"] for n in days.live(1, OFFLINE)] == ["none"]
    days.day += 59
    assert {n["kind"] for n in days.live(4, OFFLINE)} == {"none"}


# --- staying with the newer version after `back` (UP-26) ---------------------------------------------------------------------------------------
def test_the_newer_version_started_again_names_the_way_to_stay(fu, capsys):
    older, newer = dep(v("0.1.8"), GOOD), dep(v("0.1.9"), BAD, booted=True)
    fu.STATE.parent.mkdir(parents=True)
    fu.save([{"digest": BAD, "version": v("0.1.9"), "by": "user"}])
    facts, view = page(fu, capsys, [older, newer])
    says = "To stay with TGOS 0.1.9 instead, run `sudo /usr/libexec/tgos/tgos-failed-updates put-first` in Terminal."
    assert facts["next"]["stay"] == says and view.next_start == f"The next start runs TGOS 0.1.8, not the version that runs now. {says}"
    assert fu.main(["x", "status"]) == 0 and says in capsys.readouterr().out
    assert fu.back() == 0 and "To stay with 0.1.9 instead: `sudo /usr/libexec/tgos/tgos-failed-updates put-first`." in capsys.readouterr().out


def test_an_older_version_from_the_boot_menu_names_no_such_way(fu, capsys):
    """There the page has its button."""
    facts, view = page(fu, capsys, [dep(v("0.1.9"), BAD), dep(v("0.1.8"), GOOD, booted=True)])
    assert "stay" not in facts["next"] and view.back == "possible" and "put-first" not in " ".join(view.news())


# --- a run that hangs (UP-44) ------------------------------------------------------------------------------------------------------------------
def test_a_daily_run_that_hangs_ends_after_a_day():
    text = DROPINS[0].read_text()
    assert re.findall(r"^TimeoutStartSec=(.*)$", text, re.M) == ["1day"] and "TimeoutStartSec" not in DROPINS[1].read_text()       # a person waits at `ujust update`


def test_a_run_that_was_ended_for_its_time_counts_as_failed(desk, days, monkeypatch):
    """systemd ends it with TERM, as a person's `systemctl stop` does. A PC on which every run hangs was never told."""
    monkeypatch.setenv("EXIT_STATUS", "TERM")
    assert [n["kind"] for n in days.live(1, "", "success")] == ["none"] and desk.tries() == {}          # stopped by hand: nothing is known
    kinds = [n["kind"] for n in days.live(20, "", "timeout")]
    assert desk.tries()["why"] == "failed" and kinds[-1] in ("no_updates", "none") and "no_updates" in kinds


# --- the note that an earlier run met a metered connection (KI-429) -------------------------------------------------------------------------
METERED = '{"level":"WARN","msg":"Skipping updates, network is metered"}\n'


def test_homebrews_programs_do_not_wait_for_ever_where_uupd_leaves_the_system_out(desk, days):
    """uupd's own setting switches the system part off. Then no run says how the system's update went, and the note of one metered run stayed."""
    days.live(1, METERED, "success")
    was = desk.tries()
    assert was["why"] == "metered"
    days.live(1, '{"level":"INFO","msg":"Hardware checks passed"}\n{"level":"INFO","msg":"Updates Completed Successfully"}\n', "exit-code")
    assert desk.tries()["why"] != ""
    days.live(1, METERED, "success")
    days.live(1, '{"level":"INFO","msg":"Hardware checks passed"}\n{"level":"INFO","msg":"Updates Completed Successfully"}\n', "success")
    assert desk.tries()["why"] == ""


# --- a PC that is switched off hard every evening (UP-21) ------------------------------------------------------------------------------------
def evenings(desk, pc, plan, new=NEXT, first=0):
    """One start for each letter of PLAN. The daily update loads NEW in it, and then the PC is switched off at the power strip (h) or shuts down (s); in "-" no update runs. What each start was told."""
    out = []
    for n, end in enumerate(plan, first):
        desk.BOOT_ID.write_text(f"00000000-0000-4000-8000-{n:012d}\n")
        assert desk.main(["x", "record"]) == 0
        out.append((told(desk)["kind"], told(desk).get("why", "")))
        if end != "-":
            assert desk.main(["x", "before", "uupd"]) == 0
            pc.deps = [dep(v("0.1.10"), new, staged=True), *pc.deps]
            assert desk.main(["x", "after", "uupd"]) == 0
        if end == "s":
            pc.deps = [d | {"staged": False, "booted": d.get("staged") is True} for d in pc.deps][:2]
        pc.deps = [d for d in pc.deps if d.get("staged") is not True]
    return out


@pytest.mark.parametrize("plan, told_at", [("hhhhhhhh", [3, 6]), ("h-h--h-", [6]), ("hh", []), ("hhs--", []), ("hhsh-", [])])
def test_a_pc_that_is_always_switched_off_hard_is_told_why_its_update_never_comes(desk, plan, told_at):
    """ostree writes a loaded update while the PC shuts down. Without that it was loaded anew every day, each time "successfully"."""
    pc = on(desk, PC([dep(v("0.1.9"), GOOD, booted=True), dep(v("0.1.8"), BAD)]))
    said = evenings(desk, pc, plan)
    assert [n for n, (kind, _) in enumerate(said) if kind == "not_written"] == told_at
    assert {why for kind, why in said if kind == "not_written"} <= {desk.HARD_OFF}


@pytest.mark.parametrize("words, why", [("Copying /usr/lib/modules/x/vmlinuz to bootfs: No space left on device", "/boot"), ("Finalizing deployment: fsync: Input/output error", "")])
def test_a_pc_that_shuts_down_properly_is_not_told_that_it_was_switched_off(desk, room, words, why):       # noqa: F811
    """/boot is full, and the PC is started twice a day. ostree says so once, at the first start after the shutdown. The second one took the same loss for a switch that was pulled, and the third time in a row the
    person was blamed for it."""
    room["/boot"] = 20 if why else 5000
    kinds = []
    pc = on(desk, PC([dep(v("0.1.9"), GOOD, booted=True), dep(v("0.1.8"), BAD)]))
    for n in range(5):
        kinds += [w for _, w in evenings(desk, pc, "h", first=100 * n)]
        lost = on(desk, Lost(pc.deps, REASON.format(words)))
        kinds += [w for _, w in evenings(desk, lost, "-", first=100 * n + 1)]
        pc = on(desk, PC(lost.deps))
        kinds += [w for _, w in evenings(desk, pc, "-", first=100 * n + 2)]
    assert set(kinds) == {"", desk.FULL["/boot"] if why else "Finalizing deployment: fsync: Input/output error"}


def test_a_version_that_arrived_ends_the_row(desk):
    """Two updates were lost to the switch, and then a person loaded another version and restarted: that one was told as the third loss."""
    pc = on(desk, PC([dep(v("0.1.8"), GOOD, booted=True)]))
    evenings(desk, pc, "hh-")
    pc.deps = [dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)]
    assert evenings(desk, pc, "-hh-", first=50) == [("updated", ""), ("none", ""), ("none", ""), ("none", "")] and evenings(desk, pc, "h-", first=60)[1] == ("not_written", desk.HARD_OFF)


def test_what_the_person_reads_then(desk):
    pc = on(desk, PC([dep(v("0.1.9"), GOOD, booted=True), dep(v("0.1.8"), BAD)]))
    assert evenings(desk, pc, "hhh-")[3] == ("not_written", desk.HARD_OFF)
    n = notice.update_notice_for(told(desk))
    assert (n.title, n.body) == ("TGOS couldn't install the last update", "This PC still runs 0.1.9. The update couldn't be saved at the last shutdown: the PC was switched off without shutting down. "
                                 "TGOS finishes an update while it shuts down. From now on, switch the PC off with Shut Down in the start menu. The daily update tries again, if it's on. A change that you made yourself has to be made again.")


@pytest.mark.parametrize("text", ["", "{", "[]", '{"digest": "x", "boot": "", "lost": 2}', '{"digest": "%s", "boot": 1, "lost": 2}' % NEXT, '{"digest": "%s", "boot": "x", "lost": "2"}' % NEXT])
def test_a_damaged_note_about_it_counts_nothing(desk, text):
    pc = on(desk, PC([dep(v("0.1.9"), GOOD, booted=True), dep(v("0.1.8"), BAD)]))
    desk.loaded_file().parent.mkdir(parents=True, exist_ok=True)
    desk.loaded_file().write_text(text)
    assert [kind for kind, _ in evenings(desk, pc, "hhhh")] == ["updated", "none", "none", "not_written"]       # "updated": the first start that this program sees


def test_an_update_that_was_loaded_stays_when_its_note_cannot_be_written(desk, monkeypatch):
    pc = on(desk, PC([dep(v("0.1.9"), GOOD, booted=True)]))
    monkeypatch.setattr(desk, "loaded_file", lambda: desk.BEFORE / "nowhere" / "x" / "y")
    monkeypatch.setattr(desk, "write_json", lambda path, doc: (_ for _ in ()).throw(OSError(28, "No space left on device")))
    assert desk.main(["x", "before", "uupd"]) == 0
    pc.deps = [dep(v("0.1.10"), NEXT, staged=True), *pc.deps]
    assert desk.main(["x", "after", "uupd"]) == 0
    assert pc.deps[0]["staged"] is True and any("cannot be written" in m for _, m in desk.logged)


# --- an SELinux module of the person's own (UP-48) -------------------------------------------------------------------------------------------
SELINUX = "Finalizing deployment: Finalizing SELinux policy: failed to run semodule: Child process exited with code 1"


@pytest.fixture
def modules(desk, tmp_path, monkeypatch):
    """What `semodule` keeps on this PC, and what the version brings: Bazzite has modules with the number 400 itself."""
    mine, brought = (tmp_path / top / "selinux/targeted/active/modules" for top in ("etc", "usr-etc"))
    for folder in (mine, brought):
        for name in ("100/abrt", "200/container", "400/extra_varrun", "400/permissive_bootupd_t"):
            (folder / name).mkdir(parents=True)
    monkeypatch.setattr(desk, "MODULES", (mine, brought))
    return mine


@pytest.mark.parametrize("again, last", [(False, "run `ujust update` and restart the PC."), (True, "restart the PC.")])
@pytest.mark.parametrize("own, names, do", [
    (["400/my-game"], "this PC has the module my-game (400) of its own", "If it doesn't fit, remove it with `sudo semodule -X 400 -r my-game`"),
    (["400/my-game", "300/other"], "this PC has the modules other (300), my-game (400) of its own", "Remove the one that doesn't fit with `sudo semodule -X NUMBER -r NAME`")])
def test_a_module_of_selinux_that_does_not_fit_is_named_with_the_way_out(desk, room, modules, own, names, do, again, last):     # noqa: F811
    """ostree builds SELinux's policy anew for each version. "To try again now, run `ujust update`" could not work."""
    for name in own:
        (modules / name).mkdir(parents=True)
    deps = [dep(v("0.1.9"), GOOD, booted=True)]
    on(desk, Lost(deps, REASON.format(SELINUX)))
    assert desk.main(["x", "record"]) == 0
    why = told(desk)["why"]
    assert told(desk)["kind"] == "not_written" and why == f"SELinux's rules couldn't be built for it: {names}"
    n = notice.update_notice_for(told(desk))
    assert "SELinux's rules couldn't be built for it: this PC has the module" in n.body and "The help page on" in n.body and len(n.body) <= notice.BODY
    assert desk.could_not_be_written(why, [dep(v("0.1.10"), NEXT, staged=True)] * again + deps) == f"The last update couldn't be installed, because {why}. {do} in Terminal, then {last}"


def test_without_a_module_of_the_persons_own_none_is_named(desk, room, modules):       # noqa: F811
    """The modules that the version brings are not the person's, whatever their number is."""
    on(desk, Lost([dep(v("0.1.9"), GOOD, booted=True)], REASON.format(SELINUX)))
    assert desk.main(["x", "record"]) == 0 and told(desk)["why"] == "SELinux's rules couldn't be built for it"
    said = desk.could_not_be_written(told(desk)["why"], [dep(v("0.1.9"), GOOD, booted=True)])
    assert "semodule" not in said and "To try again now, run `ujust update` in Terminal, then restart the PC." in said


@pytest.mark.parametrize("words", ["Finalizing SELinux policy: write: No space left on device", "Finalizing SELinux policy: Child process exited with code 1"])
def test_a_full_disk_while_the_policy_is_built_is_still_a_full_disk(desk, room, modules, words):       # noqa: F811
    """The second words are ostree's on a PC whose disk was full (evidence/update-recovery-edges/out/soft/full-disk-at-the-restart.txt)."""
    room["/sysroot"] = 20
    (modules / "400/my-game").mkdir()
    on(desk, Lost([dep(v("0.1.9"), GOOD, booted=True)], REASON.format(words)))
    assert desk.main(["x", "record"]) == 0 and told(desk)["why"] == desk.FULL["/sysroot"]


def test_a_module_that_does_not_fit_is_named_on_a_pc_with_a_small_boot_partition(desk, room, modules):       # noqa: F811
    """A /boot of 1 GB never has room for one version more, and the rules are not built there."""
    room["/boot"] = 420 << 20
    (modules / "400/my-game").mkdir()
    on(desk, Lost([dep(v("0.1.9"), GOOD, booted=True)], REASON.format("Finalizing SELinux policy: Child process exited with code 1")))
    assert desk.main(["x", "record"]) == 0 and "this PC has the module my-game (400) of its own" in told(desk)["why"]


def test_the_reason_is_told_when_the_disk_takes_no_writes(desk, monkeypatch):
    """A disk with errors: the update could not be written, and /var is read-only at the next start."""
    class ReadOnly(type(desk.STATE)):
        def unlink(self, missing_ok=False):
            raise OSError(30, "Read-only file system")
    monkeypatch.setattr(desk, "loaded_file", lambda: ReadOnly(desk.STATE.with_name("loaded.json")))
    on(desk, Lost([dep(v("0.1.9"), GOOD, booted=True)], REASON.format("fsync: Input/output error")))
    assert desk.main(["x", "record"]) == 0 and "Input/output error" in told(desk)["why"]


# --- what the notice and the page promise ----------------------------------------------------------------------------------------------------
HELD = {"container-image-reference": "ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos:0.9.0"}


@pytest.mark.parametrize("held", [True, False])
@pytest.mark.parametrize("kind", ["went_back", "count_ended"])
def test_back_on_hold_the_notice_promises_no_next_version(desk, monkeypatch, held, kind):
    """The hold was ended with `ujust tgos-updates`, and the new version did not start: the version before is on hold as it was, and no update comes by itself."""
    monkeypatch.setattr(desk, "SOURCE", REPO / "data/update-source.json")
    pc = PC([dep(v("0.9.0"), GOOD, booted=True) | (HELD if held else {}), dep(v("0.9.1"), BAD)], journal=BACK if kind == "went_back" else GRUB)
    if kind == "count_ended":
        pc.grubenv = {"boot_counter": "-1", "tgos_counted": BAD, "boot_success": "0"}
    on(desk, pc)
    assert desk.main(["x", "record"]) == 0 and told(desk)["kind"] == kind and listed(desk) == [BAD]
    body = notice.update_notice_for(told(desk)).body
    assert ("you'll get the next version as usual" in body) is not held and len(body) <= notice.BODY
    assert ('This PC is on hold at 0.9.0 again. Once a version newer than 0.9.1 is out, "ujust tgos-updates" in Terminal gets updates again.' in body) is held


def test_the_way_back_to_bazzite_is_a_command_that_works_here(fu, capsys):
    """After the switch from Bazzite: that version has no `ujust tgos-updates`."""
    facts, view = page(fu, capsys, [dep(v("0.9.0"), GOOD, booted=True), dep("44.20261220", BAD) | {"container-image-reference": "ostree-image-signed:docker://ghcr.io/ublue-os/bazzite:stable"}])
    says = "run `sudo ostree admin set-default 1` in Terminal, then restart."
    assert view.back == "none" and view.back_text == f"The other version on this PC, 44.20261220 (not a TGOS version), isn't one of TGOS's. To go back to it, {says}"
    assert fu.back() == 1 and says in capsys.readouterr().out
