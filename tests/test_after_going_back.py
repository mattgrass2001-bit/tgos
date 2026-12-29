"""What a person finds after TGOS has gone back a version: the accounts that were made meanwhile, and no advice that leads into the same trouble again.

Round 13 of the edge cases (evidence/edge-case-rounds/round-13-several-things-together.md): MX-27 (KI-601, D-496), MX-30 (KI-602), MX-26 (KI-603) and MX-18 (KI-604).

UNIT: the stand-in for rpm-ostree and GRUB's environment is test_failed_updates.py's. `useradd` and the others are written down here and not run; their run with the base's own programs is in
evidence/recovery-round-13/.
"""
import re
import subprocess

import pytest

from test_failed_updates import BACK, BAD, GOOD, NEXT, PC, REPO, dep, desk, fu, grub_says, listed, on, told, v      # noqa: F401
from tgos.dashboard import notice, updates
from tgos.dashboard.actions import CommandResult

OWNER = "owner:x:1000:1000:The Owner:/var/home/owner:/bin/bash"
KID = "kid:x:1001:1001:Kid:/var/home/kid:/bin/bash"
NEW, OLD = v("0.1.10"), v("0.1.9")


def etc(folder, *people, shadow=(), groups=()):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "passwd").write_text("\n".join(["root:x:0:0:Super User:/root:/bin/bash", "nobody:x:65534:65534::/:/usr/sbin/nologin", *people, ""]))
    (folder / "shadow").write_text("\n".join([*(f"{p.split(':')[0]}:$y$old:20000:0:99999:7:::" for p in people if p.split(":")[0] not in [s.split(":")[0] for s in shadow]), *shadow, ""]))
    (folder / "group").write_text("\n".join(["root:x:0:", "wheel:x:10:owner", "owner:x:1000:", *groups, ""]))
    return folder


@pytest.fixture
def home(desk, tmp_path, monkeypatch):
    """A PC that ran NEW, where `kid` was made, and runs OLD now."""
    ran = []

    def program(cmd, timeout=30):
        if cmd[0] in ("useradd", "usermod", "groupadd", "chage"):
            ran.append(cmd)
            if cmd[0] in desk.refuses:
                raise subprocess.CalledProcessError(9, cmd, "", f"{cmd[0]}: failure")
            if cmd[0] == "useradd":                         # as the program does it: here at once, without a password
                with open(desk.ETC / "passwd", "a") as f:
                    f.write(f"{cmd[-1]}:x:{cmd[3]}:{cmd[3]}::/var/home/{cmd[-1]}:/bin/bash\n")
                with open(desk.ETC / "shadow", "a") as f:
                    f.write(f"{cmd[-1]}:!:20811::::::\n")
            return ""
        return desk.pc.run(cmd, timeout)

    def with_input(cmd, input="", **kw):                    # noqa: A002
        assert cmd == ["chpasswd", "-e"] and kw["check"] is True and kw["timeout"]
        ran.append([*cmd, input])
        if "chpasswd" in desk.refuses:
            raise subprocess.CalledProcessError(1, cmd, "", "chpasswd: failure")
        who, password = input.strip().split(":")
        (desk.ETC / "shadow").write_text(re.sub(rf"(?m)^{who}:[^:]*:", lambda _: f"{who}:{password}:", (desk.ETC / "shadow").read_text()))

    def pc(deps, journal=None):
        on(desk, PC(deps, **({"journal": journal} if journal else {})))
        desk.pc = desk.run.__self__
        desk.run = program
        return desk.pc
    monkeypatch.setattr(desk, "DEPLOY", tmp_path / "ostree/deploy")
    monkeypatch.setattr(desk, "ETC", tmp_path / "etc")
    monkeypatch.setattr(desk, "IMAGE_GROUPS", tmp_path / "lib-group")
    desk.IMAGE_GROUPS.write_text("users:x:100:\ninput:x:104:\n")
    monkeypatch.setattr(desk.subprocess, "run", with_input)
    desk.ran, desk.refuses, desk.on_pc = ran, set(), pc
    etc(desk.ETC, OWNER)
    desk.there = etc(desk.DEPLOY / f"default/deploy/{'b' * 64}.0/etc", OWNER, KID, shadow=["kid:$y$secret:20000:0:99999:7:::"], groups=["wheel:x:10:owner,kid", "kid:x:1001:"])
    return desk


def ran_before(fu, digest=BAD, version=NEW, **more):
    fu.write_json(fu.last_file(), {"format": fu.LAST_FORMAT, "digest": digest, "version": version} | more)


def went_back(fu, **kw):
    fu.on_pc([dep(OLD, GOOD, booted=True), dep(NEW, BAD)], **kw)


MADE = [["groupadd", "-g", "1001", "kid"], ["useradd", "-M", "-u", "1001", "-g", "kid", "-c", "Kid", "-d", "/var/home/kid", "-s", "/bin/bash", "kid"], ["usermod", "-aG", "wheel", "kid"],
        ["chage", "-M", "99999", "-W", "7", "-I", "-1", "-E", "-1", "kid"], ["chpasswd", "-e", "kid:$y$secret\n"], ["chage", "-d", "20000", "kid"]]


def test_an_account_that_was_made_in_the_version_that_was_left_comes_along(home):
    """MX-27: without it the next new account gets number 1001, and reads and writes the files in /home/kid."""
    ran_before(home)
    went_back(home)
    assert home.main(["x", "record"]) == 0
    assert home.ran == MADE and all(isinstance(a, str) for cmd in home.ran for a in cmd)
    assert any("account kid was made in version" in m for _p, m in home.logged) and not any("$y$" in m for _p, m in home.logged)
    assert told(home)["kind"] == "none" and not home.accounts_file().exists()
    home.ran.clear()
    etc(home.ETC, OWNER)
    assert home.main(["x", "record"]) == 0 and home.ran == []                           # the next start: whoever is missing now was deleted here


def test_a_start_from_the_boot_menu_for_once_makes_no_account(home):
    """The newer version stays the next start. Somebody who looks into the older one, and deletes the account there, would find it back at each such start."""
    ran_before(home)
    home.on_pc([dep(NEW, BAD), dep(OLD, GOOD, booted=True)])
    for _ in range(2):
        assert home.main(["x", "record"]) == 0 and home.ran == [] and not home.accounts_file().exists()


def test_to_keep_the_older_version_there_brings_them_at_once(home):
    """The newer version does not start, the person took the older one in the boot menu, and presses "Keep it"."""
    ran_before(home)
    home.on_pc([dep(NEW, BAD), dep(OLD, GOOD, booted=True)])
    home.main(["x", "record"])
    assert home.main(["x", "back-now", BAD, "a" * 64 + ".0"]) == 0 and home.ran == MADE
    home.ran.clear()
    etc(home.ETC, OWNER)                                    # deleted before the next start
    assert home.main(["x", "record"]) == 0 and home.ran == []


def test_the_update_that_comes_after_a_week_in_the_older_version_brings_them_first(home, monkeypatch):
    """Who picks the older version at each start gets its updates after seven days (D-430). The shutdown gives the new one the older one's settings, and the version with the account goes."""
    from test_ask_first import Net, day
    clock = [1766000000.0]
    monkeypatch.setattr(home.time, "time", lambda: clock[0])
    ran_before(home)
    home.on_pc([dep(NEW, BAD), dep(OLD, GOOD, booted=True)])
    home.pc = Net(home.pc.deps)
    home.pc.names, home.ask = (NEXT, v("0.1.11")), home.pc.ask
    for _ in range(7):
        assert home.main(["x", "record"]) == 0 and not day(home, home.pc) and home.ran == []
        clock[0] += 86400
    assert home.main(["x", "record"]) == 0 and day(home, home.pc) and home.pc.next_start() == NEXT
    assert home.ran == MADE
    assert day(home, home.pc) and home.main(["x", "record"]) == 0 and home.ran == MADE  # once


@pytest.mark.parametrize("breaks", ["useradd", "usermod", "chpasswd", "chage"])
def test_what_failed_or_was_cut_off_is_finished_at_the_next_start(home, breaks):
    """After a power loss right behind useradd, the account was there, locked for good and in none of its groups."""
    ran_before(home)
    went_back(home)
    home.refuses.add(breaks)
    assert home.main(["x", "record"]) == 0
    assert (told(home)["kind"], told(home)["since"], told(home)["accounts"]) == ("accounts", "0.1.10", "kid")
    assert home.main(["x", "record"]) == 0 and told(home)["kind"] == "none"             # said once
    home.refuses.clear()
    home.ran.clear()
    assert home.main(["x", "record"]) == 0 and home.ran[-4:] == MADE[-4:] and not home.accounts_file().exists()


def test_the_power_goes_in_the_middle(home, monkeypatch):
    ran_before(home)
    went_back(home)
    monkeypatch.setattr(home, "ranges", lambda *a: (_ for _ in ()).throw(KeyboardInterrupt))
    with pytest.raises(KeyboardInterrupt):
        home.main(["x", "record"])
    monkeypatch.undo.__self__.setattr(home, "ranges", lambda *a: None)
    home.ran.clear()
    assert home.main(["x", "record"]) == 0 and home.ran == MADE[2:]


@pytest.mark.parametrize("line", ["kid:x:1001:1001::/var/home/kid:/bin/bash", "kid:x:1005:1005::/var/home/kid:/bin/bash"], ids=["same number", "another number"])
def test_an_account_that_somebody_made_by_hand_meanwhile_keeps_its_password(home, line):
    ran_before(home)
    went_back(home)
    home.refuses.add("groupadd")
    home.main(["x", "record"])
    etc(home.ETC, OWNER, line, shadow=["kid:$y$by-hand:20811:0:99999:7:::"])
    home.refuses.clear()
    home.ran.clear()
    assert home.main(["x", "record"]) == 0 and home.ran == [] and not home.accounts_file().exists()


@pytest.mark.parametrize("deps", [[dep(OLD, GOOD, booted=True)], [dep(NEW, BAD, booted=True), dep(OLD, GOOD)]], ids=["the newer version is gone from the PC", "it runs again"])
def test_nothing_waits_for_a_version_that_is_not_the_one_that_was_left(home, deps):
    ran_before(home)
    went_back(home)
    home.refuses.add("useradd")
    home.main(["x", "record"])
    assert home.accounts_file().exists()
    home.on_pc(deps)
    assert home.main(["x", "record"]) == 0 and not home.accounts_file().exists()


def test_the_rest_of_an_account_comes_too(home):
    """An account that ran out stays closed, one that has to choose a new password still has to, containers keep their numbers, and groups of the image count as groups."""
    etc(home.there, OWNER, "try:x:1002:1002::/var/home/try:/bin/bash", shadow=["try:$y$t:0:1:90:14:5:18262:"], groups=["try:x:1002:", "input:x:104:try", "docker:x:970:try"])
    etc(home.ETC, OWNER, groups=["media:x:1002:"])
    (home.there / "subuid").write_text("owner:524288:65536\ntry:655360:65536\n")
    (home.there / "subgid").write_text("owner:524288:65536\ntry:589824:65536\n")
    for name in ("subuid", "subgid"):
        (home.ETC / name).write_text("owner:524288:65536\ntry:589824:65536\n")
    ran_before(home)
    went_back(home)
    assert home.main(["x", "record"]) == 0
    assert home.ran[0] == ["groupadd", "try"]                                           # 1002 is another group here, and nobody becomes its member
    assert [c for c in home.ran if c[0] == "chage"] == [["chage", "-M", "90", "-W", "14", "-I", "5", "-E", "18262", "try"], ["chage", "-d", "0", "try"]]
    assert ["usermod", "--del-subuids", "589824-655359", "--add-subuids", "655360-720895", "try"] in home.ran and not any("--add-subgids" in c for c in home.ran)
    assert ["usermod", "-aG", "input", "try"] in home.ran and "input:x:104:\n" in (home.ETC / "group").read_text()
    assert any("not in these groups" in m and m.endswith(": docker") for _p, m in home.logged)


def test_numbers_for_containers_that_somebody_else_has_stay_with_them(home):
    (home.there / "subuid").write_text("kid:589824:65536\n")
    (home.ETC / "subuid").write_text("owner:600000:65536\nkid:700000:65536\n")
    ran_before(home)
    went_back(home)
    assert home.main(["x", "record"]) == 0 and home.ran == MADE
    assert any("containers have to be made again" in m for _p, m in home.logged)


@pytest.mark.parametrize("entry, comes", [("b" * 64 + ".0", True), ("b" * 64 + ".1", False)])
def test_the_line_of_the_boot_menu_counts_where_the_note_names_it(home, entry, comes):
    ran_before(home, entry=entry)
    went_back(home)
    assert home.main(["x", "record"]) == 0 and bool(home.ran) is comes


def test_after_an_update_nobody_who_was_deleted_comes_back(home):
    """An account that the older version has and the newer one does not was deleted there."""
    ran_before(home, GOOD, OLD)
    etc(home.DEPLOY / f"default/deploy/{'a' * 64}.0/etc", OWNER, KID, groups=["kid:x:1001:"])
    home.on_pc([dep(NEW, BAD, booted=True), dep(OLD, GOOD)])
    assert home.main(["x", "record"]) == 0 and home.ran == []


@pytest.mark.parametrize("left, runs", [(NEW, NEW), ("45.20261207", OLD), (NEW, "45.20261207")], ids=["two builds of one version", "Bazzite was left", "Bazzite runs"])
def test_nothing_is_made_where_nobody_can_say_which_version_is_newer(home, left, runs):
    ran_before(home, version=left)
    home.on_pc([dep(runs, GOOD, booted=True), dep(left, BAD)])
    assert home.main(["x", "record"]) == 0 and home.ran == []


def test_a_number_that_somebody_else_has_already_is_told_and_left(home):
    ran_before(home)
    etc(home.ETC, OWNER, "guest:x:1001:1001::/var/home/guest:/bin/bash")
    went_back(home)
    assert home.main(["x", "record"]) == 0 and home.ran == []
    assert any(p == 3 and "account kid" in m and "guest has its number here, 1001" in m for p, m in home.logged)
    say = notice.update_notice_for(told(home))
    assert say.title == "An account is missing in this TGOS version" and say.page == "updates" and len(say.body) <= notice.BODY
    assert say.body.startswith("kid was made in 0.1.10, and 0.1.9 doesn't have it. The files are still there. Make it again before anybody makes another account")
    etc(home.ETC, OWNER)                                    # the other one is deleted
    assert home.main(["x", "record"]) == 0 and home.ran == MADE


def test_an_account_without_a_password_stays_one_and_a_locked_one_stays_locked(home):
    ran_before(home)
    there = home.DEPLOY / f"default/deploy/{'b' * 64}.0/etc"
    etc(there, OWNER, KID, "old:x:1002:100::/var/home/old:/bin/bash", shadow=["kid::20000:0:99999:7:::", "old:!$y$x:20000::::::"], groups=["kid:x:1001:"])
    went_back(home)
    assert home.main(["x", "record"]) == 0
    assert ["usermod", "-p", "", "kid"] in home.ran and ["chpasswd", "-e", "old:!$y$x\n"] in home.ran
    assert [cmd[-1] for cmd in home.ran if cmd[0] == "groupadd"] == ["kid"]             # 100 is "users", which the image has: /usr/lib/group


@pytest.mark.parametrize("breaks", ["no folder", "no shadow", "damaged", "useradd"])
def test_nothing_that_goes_wrong_with_an_account_stops_the_rest(home, breaks):
    ran_before(home)
    there = home.DEPLOY / f"default/deploy/{'b' * 64}.0/etc"
    if breaks == "no folder":
        there.rename(there.with_name("elsewhere"))
    elif breaks == "no shadow":
        (there / "shadow").unlink()
    elif breaks == "damaged":
        (there / "passwd").write_bytes(b"\xff\x00kid:x\n:::::::\n" + KID.replace("1001", "1e3").encode() + b"\n")
    else:
        home.refuses.add("useradd")
    went_back(home, journal=BACK)
    assert home.main(["x", "record"]) == 0 and listed(home) == [BAD] and told(home)["kind"] == "went_back"
    assert any(p == 3 and "account" in m for p, m in home.logged) or breaks == "damaged"


def question(fu, capsys):
    capsys.readouterr()
    assert fu.main(["x", "status", "--json"]) == 0
    view = updates.view(CommandResult([], 0, capsys.readouterr().out, ""))
    return view, updates.question(view)[1] if view.back == "possible" else ""


@pytest.mark.parametrize("takes_along, there, missing", [(True, OWNER, ""), (False, OWNER, "kid"), (True, "guest:x:1001:1001::/var/home/guest:/bin/bash", "kid")],
                         ids=["it takes them along", "an old version", "its number is somebody else's there"])
def test_the_question_names_the_accounts_that_the_older_version_will_not_have(home, capsys, tmp_path, takes_along, there, missing):
    """A version before this program has no `take_along`."""
    etc(home.ETC, *([OWNER, KID] if there == OWNER else [KID]))
    old = home.DEPLOY / f"default/deploy/{'a' * 64}.0"
    etc(old / "etc", there)
    program = old / home.SELF[1:]
    program.parent.mkdir(parents=True)
    program.write_text(open(home.__spec__.loader.path).read() if takes_along else "#!/usr/bin/python3 -I\n")
    home.on_pc([dep(NEW, BAD, booted=True), dep(OLD, GOOD)])
    _view, text = question(home, capsys)
    assert ("doesn't have these accounts, because they were made since: kid. Their files stay." in text) is bool(missing)
    assert home.main(["x", "back"]) == 1
    said = capsys.readouterr().out
    assert ("because they were made since: kid. Their files stay" in said) is bool(missing)
    if missing:
        assert f'\n## "{re.search(r'"([^"]+)" on http', said)[1]}"\n' in (REPO / "docs/when-something-goes-wrong.md").read_text()


# --- a version that did not start is no way back (MX-30) ----------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("left", ["told:running:" + GOOD, "ended:running:" + GOOD, "told:running:" + "a" * 64])
def test_going_back_to_a_version_that_did_not_start_is_not_offered(desk, capsys, left):
    """The person went back to 0.1.9 and it stopped starting, so GRUB started 0.1.10. The page offered to go back to 0.1.9 again: four dead starts, and here again."""
    on(desk, PC([dep(NEW, BAD, booted=True), dep(OLD, GOOD)]))
    desk.keep_left(left)
    view, _ = question(desk, capsys)
    assert view.back == "none" and view.back_text == ("The older version, 0.1.9, didn't start properly here several times in a row, so this PC runs 0.1.10 again. To try 0.1.9 once more, "
                                                      "choose it in the boot menu. Once it has started, this page lets you keep it.")
    assert desk.main(["x", "back"]) == 1 and "did not start properly here several times in a row" in capsys.readouterr().out
    assert desk.main(["x", "back-now", BAD, "a" * 64 + ".0"]) == 1 and listed(desk) == []


def test_when_the_boot_menu_could_not_be_changed_the_page_says_what_the_next_start_does(desk, capsys):
    """A full /boot: the version that gave up is still the first line, and the page read as if all was settled."""
    on(desk, PC([dep(OLD, GOOD), dep(NEW, BAD, booted=True)]))
    desk.keep_left("told:running:" + GOOD)
    view, _ = question(desk, capsys)
    assert view.back == "none" and view.back_text == ("The older version, 0.1.9, didn't start properly here several times in a row, but the PC still tries it first at every restart. To start 0.1.10 "
                                                      f"right away, run `sudo {desk.SELF} put-first` in Terminal.")
    assert desk.main(["x", "back"]) == 1 and "it still starts next" in capsys.readouterr().out


def test_a_choice_in_the_boot_menu_does_not_say_that_a_version_never_starts(desk, capsys):
    """`settle` writes the plain name also when somebody only took the other line of the menu."""
    on(desk, PC([dep(NEW, BAD, booted=True), dep(OLD, GOOD)]))
    desk.keep_left(GOOD)
    assert question(desk, capsys)[0].back == "possible"


@pytest.mark.parametrize("left", ["told:running:" + BAD, BAD])
def test_the_newer_one_that_did_not_start_is_the_one_to_leave_also_beside_a_third(desk, capsys, left):
    """0.1.8 is pinned. The page passed over the broken 0.1.10 and offered to go from the good 0.1.9 back to 0.1.8, and updates loaded 0.1.10 again."""
    on(desk, PC([dep(NEW, BAD), dep(OLD, GOOD, booted=True), dep(v("0.1.8"), NEXT)]))
    for first in ([dep(NEW, BAD), dep(OLD, GOOD, booted=True)], [dep(OLD, GOOD, booted=True), dep(NEW, BAD)]):
        on(desk, PC([*first, dep(v("0.1.8"), NEXT)]))
        desk.keep_left(left)
        view, _ = question(desk, capsys)
        assert view.back == "possible" and (view.keep, view.leave, view.back_restart) == ("0.1.9", "0.1.10", False)


def test_a_third_version_is_offered_instead(desk, capsys):
    on(desk, PC([dep(NEW, BAD, booted=True), dep(OLD, GOOD), dep(v("0.1.8"), NEXT)]))
    desk.keep_left("told:running:" + GOOD)
    view, _ = question(desk, capsys)
    assert view.back == "possible" and (view.keep, view.leave) == ("0.1.8", "0.1.10")


def test_once_it_has_started_the_page_there_keeps_it(desk, capsys):
    on(desk, PC([dep(NEW, BAD), dep(OLD, GOOD, booted=True)]))
    desk.keep_left("told:running:" + GOOD)
    view, _ = question(desk, capsys)
    assert view.back == "possible" and view.keep == "0.1.9" and not view.back_restart


def test_the_notice_does_not_call_the_newer_version_the_previous_one(desk):
    pc = on(desk, PC([dep(NEW, BAD, booted=True), dep(OLD, GOOD)], journal=grub_says(GOOD)))
    pc.grubenv = {"boot_counter": "-1", "tgos_counted": "running:" + GOOD}
    assert desk.main(["x", "record"]) == 0 and told(desk)["kind"] == "older_did_not_start" and listed(desk) == []
    say = notice.update_notice_for(told(desk))
    assert say.title == "TGOS started the newer version again" and say.page == "updates"
    assert say.body.startswith("Version 0.1.9 didn't finish starting, or didn't pass its checks at the start, several times in a row, so this PC now runs 0.1.10.")
    assert "previous" not in say.body and "Updates can load" not in say.body and len(say.body) <= notice.BODY


# --- the same trouble in both versions (MX-18) --------------------------------------------------------------------------------------------------------------------------------
def left_by_hand(desk, *deps):
    on(desk, PC(list(deps)))
    desk.save([{"digest": BAD, "image": "", "version": NEW, "failed_at": "2026-12-24T00:00:00Z", "came_back_to": OLD, "by": "user"}])


def test_after_going_back_the_page_names_the_next_step(desk, capsys):
    left_by_hand(desk, dep(OLD, GOOD, booted=True), dep(NEW, BAD))
    view, _ = question(desk, capsys)
    assert view.back == "done" and view.back_text.endswith("If 0.1.9 has the same trouble, the help page says how to load a still older version.")
    assert desk.main(["x", "back"]) == 0
    said = capsys.readouterr().out
    assert "Does 0.1.9 have the same trouble?" in said and updates.HELP_URL in said
    heading = re.search(r'"([^"]+)" on ', said)[1]
    assert f'\n## "{heading}"\n' in (REPO / "docs/when-something-goes-wrong.md").read_text()


def test_before_the_restart_it_says_what_happens_if_the_older_one_does_not_start(desk, capsys):
    left_by_hand(desk, dep(OLD, GOOD), dep(NEW, BAD, booted=True))
    view, _ = question(desk, capsys)
    assert view.back == "done" and "If 0.1.9 doesn't start, this PC comes back to 0.1.10 by itself after four tries." in view.back_text and "same trouble" not in view.back_text


# --- a version that starts in General mode only (MX-26) ---------------------------------------------------------------------------------------------------------------------
@pytest.fixture
def modes(desk, tmp_path, monkeypatch):
    monkeypatch.setattr(desk, "CMDLINE", tmp_path / "cmdline")
    monkeypatch.setattr(desk, "GREENBOOT_CONF", tmp_path / "greenboot.conf")
    on(desk, PC([dep(NEW, BAD, booted=True), dep(OLD, GOOD)]))

    def start(mode, ended, counted="running:" + BAD):
        """A healthy start in MODE after ENDED starts of COUNTED that ended early; whether the note says that only General mode starts."""
        desk.ends_file().unlink(missing_ok=True)            # /run is new
        desk.CMDLINE.write_text(f"BOOT_IMAGE=x quiet tgos.mode={mode} rhgb\n" if mode else "quiet\n")
        desk.note_ends({} if ended is None else {"boot_counter": str(3 - ended), "tgos_counted": counted})
        assert desk.main(["x", "record"]) == 0
        return told(desk).get("only_general", False)
    return start


def test_a_version_that_starts_only_in_general_mode_is_noticed(modes):
    assert modes("protected", 0) is False
    assert modes("general", 0) is False                                                 # picked at once, after a session that ended well
    assert modes("general", 2) is True and modes("general", 0) is True                  # also when the menu is caught in time the next day
    assert modes("protected", 1) is False and modes("general", 0) is False              # it started after all


@pytest.mark.parametrize("mode, ended, counted", [("general", 2, "running:" + NEXT), ("general", None, ""), ("general", 4, "running:" + BAD), ("", 2, "running:" + BAD)],
                         ids=["another version ended", "nothing was counted", "the count ended", "no word for the mode"])
def test_what_does_not_say_so_is_not_taken_for_it(modes, mode, ended, counted):
    assert modes(mode, ended, counted) is False


def test_a_new_version_starts_anew(modes, desk):
    assert modes("general", 1) is True
    on(desk, PC([dep(v("0.1.11"), NEXT, booted=True), dep(NEW, BAD)]))
    assert modes("general", 0) is False


STATUS = {"verdict": {"state": "not_met", "failing": ["PM-1"]}, "checks": [{"id": "PM-1", "status": "fail", "title": "x", "detail": "tgos.mode=general", "evidence": {"mode": "general"}}]}


@pytest.mark.parametrize("note, title, says, page_", [({"only_general": True}, notice.ONLY_GENERAL.title, "go back to the version before", "updates"),
                                                      ({}, notice.GENERAL.title, "restart the PC", "overview"), (None, notice.GENERAL.title, "restart the PC", "overview")])
def test_the_notice_at_the_login_does_not_advise_the_restart_that_stops_again(monkeypatch, note, title, says, page_):
    shown = []
    monkeypatch.setattr(notice, "wait_for_status", lambda **kw: STATUS)
    monkeypatch.setattr(notice, "wait_for_update_note", lambda **kw: note)
    monkeypatch.setattr(notice, "tell", lambda say, *a, **kw: shown.append(say))
    assert notice.main(env={}) == 0
    (say,) = shown
    assert say.title == title and says in say.body and say.page == page_ and len(say.body) <= notice.BODY
    assert "restart the PC" in say.body and ("If Protected Gaming Mode doesn't start" in say.body) is (page_ == "updates")
