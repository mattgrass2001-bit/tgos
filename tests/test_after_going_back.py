"""What a person finds after TGOS has gone back a version: the accounts that were made meanwhile, and no advice that leads into the same trouble again.

Round 13 of the edge cases (evidence/edge-case-rounds/round-13-several-things-together.md): MX-27 (KI-601, D-496), MX-30 (KI-602), MX-26 (KI-603) and MX-18 (KI-604).

UNIT: the stand-in for rpm-ostree and GRUB's environment is test_failed_updates.py's. `useradd` and the others are written down here and not run; their run with the base's own programs is in
evidence/recovery-round-13/.
"""
import os
import re
import subprocess
import time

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
            if cmd[:2] == ["usermod", "-d"]:
                (desk.ETC / "passwd").write_text(re.sub(rf"(?m)^({cmd[-1]}:.*):[^:]*:", lambda m: f"{m[1]}:{cmd[2]}:", (desk.ETC / "passwd").read_text()))
            if cmd[0] == "chage" and cmd[-1] not in desk.by_name(desk.ETC / "shadow"):
                raise subprocess.CalledProcessError(1, cmd, "", "chage: the shadow password file has no such user")
            return ""
        return desk.pc.run(cmd, timeout)

    def with_input(cmd, input="", **kw):                    # noqa: A002
        assert cmd == ["chpasswd", "-e"] and kw["check"] is True and kw["timeout"]
        ran.append([*cmd, input])
        if "chpasswd" in desk.refuses:
            raise subprocess.CalledProcessError(1, cmd, "", "chpasswd: failure")
        who, password = input.strip().split(":")
        if who not in desk.by_name(desk.ETC / "shadow"):    # the base's program makes the line then
            with open(desk.ETC / "shadow", "a") as f:
                f.write(f"{who}:{password}:20811::::::\n")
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


def folders(fu, new=NEW, old=OLD):
    """What `ujust tgos-updates repair` gives the program: the folders of the versions, with the image's own files."""
    for c, number in (("b", new), ("a", old)):
        lib = fu.DEPLOY / f"default/deploy/{c * 64}.0/usr/lib"
        lib.mkdir(parents=True)
        (lib / "os-release").write_text(f'NAME="TGOS"\nOSTREE_VERSION=\'{number}\'\n')
    fu.on_pc([])
    return ["x", "bring-from", "b" * 64 + ".0", "a" * 64 + ".0", GOOD]


def test_the_accounts_of_a_newer_version_come_along_before_a_repair_removes_it(home, capsys):
    """rpm-ostree gives no answer then, so the start has written no name down. The repair in the older version removed the newer one with `kid`, and the next new account could open kid's files."""
    call = folders(home)
    ran_before(home, entry="b" * 64 + ".0")
    assert home.main(call) == 0 and home.ran == MADE and not home.pc.calls
    assert capsys.readouterr().out == "These accounts were made in it and are here now too: kid.\n" and not home.accounts_file().exists()


def test_what_is_for_the_journal_does_not_stand_between_the_words_for_a_person(tmp_path, capsys, monkeypatch):
    from softboot import program
    fu, journal = program(), []
    monkeypatch.setattr(fu.syslog, "syslog", lambda *a: journal.append(a))
    fu.DEPLOY = tmp_path
    assert fu.main(["x", "bring-from", "b" * 64 + ".0", "a" * 64 + ".0", GOOD]) == 1
    assert capsys.readouterr().out == "Accounts that were made in it couldn't be read. Their files stay in /home.\n" and [p for p, _ in journal] == [3]
    fu.main(["x", "no such word"])
    fu.log(5, "as before")
    assert capsys.readouterr().out == "as before\n" and len(journal) == 1


def test_who_cannot_come_along_is_named_before_that_version_goes(home, capsys):
    call = folders(home)
    ran_before(home, entry="b" * 64 + ".0")
    home.refuses.add("useradd")
    assert home.main(call) == 0
    out = capsys.readouterr().out
    assert out.startswith("These accounts are in TGOS 0.1.10 and don't come along: kid. Their files stay in /home.") and home.names_in(home.accounts_file())["who"] == ["kid"]


@pytest.mark.parametrize("why", ["it never ran", "it is the older one", "deleted here since"])
def test_a_repair_brings_nobody_back_who_was_deleted_here(home, capsys, why):
    call = folders(home, *((OLD, NEW) if why == "it is the older one" else ()))
    ran_before(home, *((GOOD, OLD) if why == "it never ran" else (BAD, OLD) if why == "it is the older one" else ()))
    if why == "deleted here since":
        home.write_json(home.here_file(), {"of": [GOOD, "b" * 64 + ".0"], "who": ["owner", "kid"]})
    assert home.main(call) == 0 and home.ran == [] and capsys.readouterr().out == ""


def test_a_version_whose_files_cannot_be_read_does_not_hold_up_the_repair(home, capsys):
    call = folders(home)
    ran_before(home)
    (home.there / "passwd").unlink()
    assert home.main(call) == 1 and capsys.readouterr().out == "Accounts that were made in it couldn't be read. Their files stay in /home.\n"
    assert home.main(["x", "bring-from", "../../etc", "a" * 64 + ".0", GOOD]) == 2


def picked(fu):
    fu.on_pc([dep(NEW, BAD), dep(OLD, GOOD, booted=True)])
    assert fu.main(["x", "record"]) == 0


def runs_the_newer(fu):
    fu.on_pc([dep(NEW, BAD, booted=True), dep(OLD, GOOD)])
    settings, fu.ETC = fu.ETC, fu.there                     # each version has its own
    assert fu.main(["x", "record"]) == 0
    fu.ETC = settings


def keep(fu):
    return fu.main(["x", "back-now", BAD, "a" * 64 + ".0"])


def a_week(fu, monkeypatch):
    """Updates wait on seven days, and then one is loaded."""
    from test_ask_first import Net, day
    clock = [1766000000.0]
    monkeypatch.setattr(fu.time, "time", lambda: clock[0])
    fu.pc = Net(fu.pc.deps)
    fu.pc.names, fu.ask = (NEXT, v("0.1.11")), fu.pc.ask
    for _ in range(8):
        assert fu.pc.next_start() == BAD and fu.main(["x", "record"]) == 0
        day(fu, fu.pc)
        clock[0] += 86400
    assert fu.pc.next_start() == NEXT


@pytest.mark.parametrize("then", ["it is kept", "a week goes by", "hold"])
def test_who_was_deleted_in_the_older_version_stays_deleted(home, monkeypatch, then):
    """The account was in both versions. It came back with its old password and as an administrator."""
    ran_before(home)
    etc(home.ETC, OWNER, KID)
    picked(home)
    etc(home.ETC, OWNER)                                    # System Settings, Users
    picked(home)                                            # the next start of it: the first one counts
    if then == "it is kept":
        assert keep(home) == 0
    elif then == "hold":
        assert home.main(["x", "bring-accounts"]) == 0
    else:
        a_week(home, monkeypatch)
    assert home.ran == [] and not home.accounts_file().exists() and home.here_file().stat().st_mode & 0o777 == 0o644
    if then == "it is kept":
        assert home.main(["x", "record"]) == 0 and home.ran == [] and not home.here_file().exists()


@pytest.mark.parametrize("passes", [True, False], ids=["it passed its check", "it did not"])
def test_an_account_that_was_made_in_the_newer_version_after_a_look_at_the_older_one_comes_along(home, passes):
    ran_before(home)
    new = (home.there / "passwd").read_text()
    etc(home.there, OWNER, "mum:x:1002:1002::/var/home/mum:/bin/bash")
    etc(home.ETC, OWNER, "mum:x:1002:1002::/var/home/mum:/bin/bash")
    picked(home)
    if passes:
        runs_the_newer(home)
        assert not home.here_file().exists()                # accounts may have changed there
    (home.there / "passwd").write_text(new)
    (home.there / "shadow").write_text("kid:$y$secret:20000:0:99999:7:::\n")
    (home.there / "group").write_text("wheel:x:10:owner,kid\nkid:x:1001:\n")
    picked(home)
    assert keep(home) == 0 and home.ran == MADE


def test_the_note_of_who_was_there_is_for_two_versions_only(home):
    """Another version has settings of its own, and is looked at anew. Without the note, everybody who is missing comes along, as before."""
    ran_before(home)
    etc(home.ETC, OWNER, KID)
    picked(home)
    ran_before(home, entry="b" * 64 + ".0")
    note = home.here_file().read_text()
    home.on_pc([dep(NEW, BAD), dep(OLD, "sha256:" + "d" * 64, booted=True)])
    etc(home.ETC, OWNER)
    assert home.main(["x", "record"]) == 0 and home.here_file().read_text() != note
    assert home.main(["x", "back-now", BAD, "d" * 64 + ".0"]) == 0 and home.ran == MADE
    home.ran.clear()
    ran_before(home)
    etc(home.ETC, OWNER)
    home.here_file().unlink()
    home.on_pc([dep(NEW, BAD), dep(OLD, GOOD, booted=True)])
    assert keep(home) == 0 and home.ran == MADE


def test_hold_in_the_older_version_brings_them_before_it_loads_anything(home, capsys):
    """`hold` loads the version that runs once more, and the restart removes the newer one."""
    ran_before(home)
    picked(home)
    before = list(home.pc.deps)
    assert home.main(["x", "bring-accounts"]) == 0 and home.ran == MADE and home.pc.deps == before and capsys.readouterr().out == ""
    assert not any(c[:2] == ["ostree", "admin"] for c in home.pc.calls)                 # the boot menu stays: the image may not be loadable
    assert home.main(["x", "bring-accounts"]) == 0 and home.ran == MADE                 # once
    home.ran.clear()
    etc(home.ETC, OWNER)
    for deps in ([dep(OLD, GOOD, booted=True), dep(NEW, BAD)], [dep(OLD, GOOD), dep(NEW, BAD, booted=True)]):
        home.on_pc(deps)
        assert home.main(["x", "bring-accounts"]) == 0 and home.ran == []               # nobody picked it, or the newer one runs


def test_hold_says_who_cannot_come_along_and_stops_when_nobody_can_tell(home, capsys):
    ran_before(home)
    etc(home.ETC, OWNER, "guest:x:1001:1001::/var/home/guest:/bin/bash")
    picked(home)
    assert home.main(["x", "bring-accounts"]) == 3          # `ujust tgos-updates` asks then
    said = capsys.readouterr().out
    assert said.startswith("These accounts are in TGOS 0.1.10 and don't come along: kid. Their files stay in /home.") and '"An account is missing" on https://' in said
    held = dep(OLD, GOOD, booted=True, checksum="d" * 64)
    home.on_pc([held, dep(OLD, GOOD)])                      # after the restart the newer version is gone, and the notice says it once more
    assert home.main(["x", "record"]) == 0 and (told(home)["kind"], told(home)["since"], told(home)["accounts"]) == ("accounts", "0.1.10", "kid")
    ran_before(home)
    picked(home)
    (home.there / "passwd").unlink()
    assert home.main(["x", "bring-accounts"]) == 1 and "didn't work" in capsys.readouterr().out
    home.pc.service = False
    assert home.main(["x", "bring-accounts"]) == 1 and "Nothing changed" in capsys.readouterr().out


def test_hold_beside_an_update_that_never_ran_brings_nobody(home, capsys):
    """The update has a black screen, so the person picks the version before again and deletes `kid` there. Nobody can have made an account in the update: `kid` came back with the old password."""
    etc(home.ETC, OWNER, KID)
    ran_before(home, GOOD, OLD)
    picked(home)
    etc(home.ETC, OWNER)
    assert home.main(["x", "bring-accounts"]) == 0 and home.ran == [] and capsys.readouterr().out == ""


def test_hold_in_the_newer_version_names_who_was_made_in_the_older_one(home, capsys):
    """After going back somebody made `kid` in the older version, which is the one in use, and then picked the newer one to stay on it. The command said that accounts come along, and `kid` was gone."""
    etc(home.ETC, OWNER)
    etc(home.DEPLOY / f"default/deploy/{'a' * 64}.0/etc", OWNER, KID)
    ran_before(home, GOOD, OLD)
    home.on_pc([dep(OLD, GOOD), dep(NEW, BAD, booted=True)])
    assert home.main(["x", "bring-accounts"]) == 3 and home.ran == [] and not home.accounts_file().exists() and not home.here_file().exists()
    assert capsys.readouterr().out.startswith("These accounts are in TGOS 0.1.9 and don't come along: kid. Their files stay in /home. If you need one of them, make it again before")
    etc(home.ETC, OWNER, KID)
    assert home.main(["x", "bring-accounts"]) == 0 and capsys.readouterr().out == ""


@pytest.mark.parametrize("loads", [True, False], ids=["the newer one is pinned", "the image could not be loaded"])
def test_who_is_deleted_after_hold_stays_deleted(home, loads):
    """`hold` loads the version that runs once more, as a new entry of the boot menu. A newer one that is pinned stays, and the next start took the deleted account from there again."""
    ran_before(home)
    if loads:
        etc(home.ETC, OWNER, KID)
    picked(home)
    if loads:
        etc(home.ETC, OWNER)
    assert home.main(["x", "bring-accounts"]) == 0 and home.ran == ([] if loads else MADE)
    home.ran.clear()
    etc(home.ETC, OWNER)
    if loads:
        home.on_pc([dep(OLD, GOOD, booted=True, checksum="d" * 64), dep(OLD, GOOD), dep(NEW, BAD) | {"pinned": True}])
        assert home.main(["x", "record"]) == 0
    else:
        assert keep(home) == 0
    assert home.ran == [] and not home.accounts_file().exists()


@pytest.fixture
def homes(home, tmp_path):
    """`kid` was deleted in the newer version and made again: another number, and the folder belongs to it. The folder is the one of whoever runs the tests."""
    (folder := tmp_path / "kid").mkdir()
    if os.geteuid() == 0:
        os.chown(folder, 1003, 1003)
    home.mine = folder.stat().st_uid
    return "kid:x:{}:" + f"1003::{folder}:/bin/bash"


def test_an_account_that_was_made_again_under_its_old_name_is_told(home, homes, capsys):
    """The older version has `kid` with the old number, who can't open the folder there. Nothing said a word, and the next new account could get the number that the folder belongs to."""
    new, old = homes.format(home.mine), homes.format(home.mine + 1)
    etc(home.there, OWNER, new, groups=["kid:x:1003:"])
    etc(home.ETC, OWNER, old)
    ran_before(home)
    went_back(home)
    assert home.main(["x", "record"]) == 0 and home.ran == [] and (told(home)["kind"], told(home)["accounts"]) == ("accounts", "kid")
    assert any(p == 3 and "account kid" in m and "an older account of this name is here" in m for p, m in home.logged)
    etc(home.ETC, OWNER, new)                               # going back is still ahead
    (older := home.DEPLOY / f"default/deploy/{'a' * 64}.0/usr/libexec/tgos").mkdir(parents=True)
    (older / "tgos-failed-updates").write_text(home.ALONG)
    etc(older.parents[2] / "etc", OWNER, old)
    home.on_pc([dep(NEW, BAD, booted=True), dep(OLD, GOOD)])
    view, _text = question(home, capsys)
    assert (view.back_accounts, view.back_again) == ("kid", "")
    ran_before(home, GOOD, OLD)                             # and the other way: the older version is in use, and `hold` is typed in the newer one
    etc(home.ETC, OWNER, old)
    etc(older.parents[2] / "etc", OWNER, new)
    home.on_pc([dep(OLD, GOOD), dep(NEW, BAD, booted=True)])
    assert home.main(["x", "bring-accounts"]) == 3 and "don't come along: kid. " in capsys.readouterr().out
    etc(home.there, OWNER, homes.format(home.mine + 1))     # made again by hand in the older one, and the folder given to it: all is well
    etc(home.ETC, OWNER, homes.format(home.mine))
    home.accounts_file().unlink()
    ran_before(home)
    went_back(home)
    assert home.main(["x", "record"]) == 0 and told(home)["kind"] == "none" and not home.accounts_file().exists()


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


@pytest.mark.parametrize("after", ["the way back", "a week"])
def test_who_is_missing_is_told_also_when_the_next_version_comes_first(home, monkeypatch, after):
    """The notice of the first start was about the way back. Then an update took the place of the version with the account, and nobody ever heard of it."""
    ran_before(home)
    etc(home.ETC, OWNER, "guest:x:1001:1001::/var/home/guest:/bin/bash")
    if after == "a week":
        picked(home)
        a_week(home, monkeypatch)
    else:
        went_back(home, journal=BACK)
        assert home.main(["x", "record"]) == 0 and told(home)["kind"] == "went_back"
    says = []
    for _ in range(4):
        home.on_pc([dep(v("0.1.11"), NEXT, booted=True), dep(OLD, GOOD)])
        assert home.main(["x", "record"]) == 0
        says.append((told(home)["kind"], told(home).get("since"), told(home).get("accounts")))
    assert says == [("updated", None, None), ("accounts", "0.1.10", "kid"), ("none", None, None), ("none", None, None)] and not home.accounts_file().exists()


def test_who_is_there_again_by_then_is_not_told(home):
    ran_before(home)
    went_back(home, journal=BACK)
    home.refuses.add("useradd")
    assert home.main(["x", "record"]) == 0 and home.accounts_file().exists()
    etc(home.ETC, OWNER, "kid:x:1005:1005::/var/home/kid:/bin/bash")                    # made by hand
    home.on_pc([dep(v("0.1.11"), NEXT, booted=True), dep(OLD, GOOD)])
    for kind in ("updated", "none"):
        assert home.main(["x", "record"]) == 0 and told(home)["kind"] == kind and not home.accounts_file().exists()


@pytest.mark.parametrize("line", ["kid:$y$secret:20000:0:99999:7:::", "kid:$y$secret:20000:0:99999:7::18262:", "kid:!$y$secret:20000:0:99999:7:::", "kid::20000:0:99999:7:::"],
                         ids=["an ordinary one", "it ran out", "it is locked", "without a password"])
def test_the_power_goes_inside_useradd(home, line):
    """The account is in /etc/passwd and not in /etc/shadow, where chage needs it. The end date still comes before the password."""
    etc(home.there, OWNER, KID, shadow=[line], groups=["kid:x:1001:"])
    ran_before(home)
    went_back(home)
    home.refuses.add("useradd")
    home.main(["x", "record"])
    home.refuses.clear()
    home.ran.clear()
    with open(home.ETC / "passwd", "a") as f:
        f.write(KID + "\n")
    assert home.main(["x", "record"]) == 0 and not home.accounts_file().exists()
    password, until = line.split(":")[1], line.split(":")[7] or "-1"
    assert home.ran == [["chpasswd", "-e", "kid:!\n"], ["chage", "-M", "99999", "-W", "7", "-I", "-1", "-E", until, "kid"],
                        ["chpasswd", "-e", f"kid:{password}\n"] if password else ["usermod", "-p", "", "kid"], ["chage", "-d", "20000", "kid"]]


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


@pytest.mark.parametrize("shell, shells, gets", [("/usr/bin/a-package", "/bin/bash\n/usr/bin/a-package\n", "/bin/bash"), ("/usr/bin/a-package", None, "/bin/bash"), ("/etc/hostname", None, "/bin/bash"),
                                                 ("/usr/bin/a-git-only-shell", "/bin/bash\n", "/usr/bin/a-git-only-shell"), ("/bin/sh", "/bin/bash\n", "/bin/sh"), ("", "/bin/bash\n", "")],
                         ids=["a package", "no list there", "it can't be run", "one that keeps somebody out", "it is here", "none"])
def test_a_shell_that_this_version_lacks_becomes_bash(home, shell, shells, gets):
    """The password was right, and the login ended in the login screen again."""
    etc(home.there, OWNER, KID.replace("/bin/bash", shell), groups=["kid:x:1001:"])
    if shells:
        (home.there / "shells").write_text(shells)
    ran_before(home)
    went_back(home)
    assert home.main(["x", "record"]) == 0
    (made,) = [c for c in home.ran if c[0] == "useradd"]
    assert made[made.index("-s") + 1] == gets
    assert any(p == 4 and "the login shell of the account kid" in m and shell in m for p, m in home.logged) is (shell not in ("/bin/sh", ""))


def test_a_main_group_of_the_image_is_not_made_again(home):
    """Bazzite's own commands copy the line of such a group into /etc/group. groupadd knows the image's groups and refused at every start."""
    etc(home.there, OWNER, KID.replace("1001:1001", "1001:100"), shadow=["kid:$y$secret:20000:0:99999:7:::"], groups=["wheel:x:10:owner,kid", "users:x:100:"])
    ran_before(home)
    went_back(home)
    assert home.main(["x", "record"]) == 0
    assert home.ran == [[a if a != "kid" or n != 5 else "users" for n, a in enumerate(cmd)] for cmd in MADE[1:]] and not home.accounts_file().exists()


def test_somebody_who_was_renamed_is_not_missing(home, capsys):
    """`usermod -l mum owner` in the newer version: the same number and the same folder."""
    mum = "mum:x:1000:1000:The Owner:/var/home/owner:/bin/bash"
    etc(home.there, mum)
    ran_before(home)
    went_back(home)
    assert home.main(["x", "record"]) == 0 and home.ran == [] and told(home)["kind"] == "none" and not home.accounts_file().exists()
    etc(home.ETC, mum)
    etc(home.DEPLOY / f"default/deploy/{'a' * 64}.0/etc", OWNER)
    home.on_pc([dep(NEW, BAD, booted=True), dep(OLD, GOOD)])
    view, _text = question(home, capsys)
    assert view.back_accounts == view.back_again == ""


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


@pytest.mark.parametrize("newer_came", ["later", "earlier"])
def test_of_two_builds_of_one_version_the_one_that_came_later_is_newer(home, newer_came):
    """Two developer builds, or the desktop image and the NVIDIA one. The images' dates are those of the Bazzite base, so both can be the same."""
    folders = [home.DEPLOY / f"default/deploy/{x * 64}.0/usr" for x in "ab"]
    for folder in folders if newer_came == "later" else folders[::-1]:
        folder.mkdir(parents=True)
        time.sleep(0.02)
    ran_before(home, version=OLD)
    home.on_pc([dep(OLD, GOOD, booted=True), dep(OLD, BAD)], journal=BACK)
    assert home.main(["x", "record"]) == 0 and home.ran == (MADE if newer_came == "later" else [])


def test_a_number_that_somebody_else_has_already_is_told_and_left(home):
    ran_before(home)
    etc(home.ETC, OWNER, "guest:x:1001:1001::/var/home/guest:/bin/bash")
    went_back(home)
    assert home.main(["x", "record"]) == 0 and home.ran == []
    assert any(p == 3 and "account kid" in m and "guest has its number here, 1001" in m for p, m in home.logged)
    say = notice.update_notice_for(told(home))
    assert say.title == "An account is missing in this TGOS version" and say.page == "updates" and len(say.body) <= notice.BODY
    assert say.body.startswith("kid was made in 0.1.10, and 0.1.9 doesn't have it. The files are still there. Until you make it again, guest can open them, because both have the same number. The help page on")
    etc(home.ETC, OWNER)                                    # the other one is deleted
    assert home.main(["x", "record"]) == 0 and home.ran == MADE


@pytest.fixture
def renamed(home, tmp_path):
    """`usermod -l player -d .../player -m owner` in the newer version: the same number, and the folder has another name too. The line of either name, with its folder."""
    (new := tmp_path / "homes/player").mkdir(parents=True)
    number = str(new.stat().st_uid if os.geteuid() else 1000)
    if os.geteuid() == 0:
        os.chown(new, 1000, 1000)
    return lambda who, folder, full="The Owner": f"{who}:x:{number}:{number}:{full}:{tmp_path}/homes/{folder}:/bin/bash"


@pytest.mark.parametrize("name, full, group", [("player", "The Owner", "player"), ("player", "", "owner"), ("owner", "", "users")], ids=["a new name", "a new name without a full one", "the folder alone"])
def test_a_home_folder_that_was_moved_is_found_after_going_back(home, renamed, name, full, group):
    """The folder of the only account was gone in the older version, and the desktop's login ends without one."""
    number = renamed("", "").split(":")[2]
    for folder, *who in ((home.there, name, "player"), (home.ETC, "owner", "owner")):
        etc(folder, renamed(*who, full))
        (folder / "group").write_text(f"wheel:x:10:{who[0]}\n{group if folder == home.there else 'owner'}:x:{number}:\n")
    ran_before(home)
    went_back(home)
    folder = renamed("", "player").split(":")[5]
    assert home.main(["x", "record"]) == 0 and home.ran == [["usermod", "-d", folder, "owner"]] and told(home)["kind"] == "none"
    home.ran.clear()
    home.refuses.add("usermod")
    etc(home.ETC, renamed("owner", "owner", full))
    (home.ETC / "group").write_text(f"owner:x:{number}:\n")
    ran_before(home)
    assert home.main(["x", "record"]) == 0 and any(p == 3 and "home folder of the account owner could not be set" in m for p, m in home.logged)


def test_the_folder_of_somebody_else_with_the_same_number_is_not_given_away(home, renamed):
    """`useradd -M` made an account without a folder here, and it got the number that another account had gotten in the newer version."""
    etc(home.there, renamed("player", "player", "Player"))
    (home.there / "group").write_text((home.there / "group").read_text().replace("owner:x:1000", "player:x:1000"))
    etc(home.ETC, renamed("owner", "owner", "Owner"))
    ran_before(home)
    went_back(home)
    assert home.main(["x", "record"]) == 0 and home.ran == [] and told(home)["kind"] == "accounts"
    assert any(p == 3 and "owner has its number here" in m for p, m in home.logged)


@pytest.mark.parametrize("there", ["its old folder is still there", "the new one is somebody else's"])
def test_a_folder_of_ones_own_stays_the_home_folder(home, renamed, there):
    etc(home.there, renamed("player", "player"))
    etc(home.ETC, renamed("owner", "owner"))
    new = os.path.join(renamed("", "player").split(":")[5])
    if there == "its old folder is still there":
        os.mkdir(os.path.join(os.path.dirname(new), "owner"))
    elif os.geteuid():
        pytest.skip("only root can give a folder away")
    else:
        os.chown(new, 1009, 1009)
    ran_before(home)
    went_back(home)
    assert home.main(["x", "record"]) == 0 and home.ran == []


@pytest.mark.parametrize("along", [True, False], ids=["to a version that looks after it", "to an old one"])
def test_the_question_does_not_call_a_moved_account_deleted(home, renamed, capsys, along):
    """It said that `player` was made since, and that `owner` works again."""
    etc(home.ETC, renamed("player", "player"))
    old = home.DEPLOY / f"default/deploy/{'a' * 64}.0"
    etc(old / "etc", renamed("owner", "owner"))
    (old / home.SELF[1:]).parent.mkdir(parents=True)
    (old / home.SELF[1:]).write_text(open(home.__spec__.loader.path).read() if along else "")
    home.on_pc([dep(NEW, BAD, booted=True), dep(OLD, GOOD)])
    view, _text = question(home, capsys)
    assert (view.back_accounts, view.back_again) == ("" if along else "player", "")


def test_who_can_open_the_files_of_a_missing_account_is_named(home, capsys):
    """An account was deleted in the newer version, and the next one that was made there got its number. In the older version both statements were wrong: a new account can't open the files, and the old one can."""
    anna = "anna:x:1001:1001::/var/home/anna:/bin/bash"
    etc(home.ETC, OWNER, anna)
    old = etc(home.DEPLOY / f"default/deploy/{'a' * 64}.0/etc", OWNER, KID)
    home.on_pc([dep(NEW, BAD, booted=True), dep(OLD, GOOD)])
    view, text = question(home, capsys)
    assert (view.back_accounts, view.back_held) == ("anna", "kid") and "In TGOS 0.1.9, kid can open some of them until then, because the numbers are the same. The help page says how." in text
    assert home.main(["x", "back"]) == 1 and "In 0.1.9, kid can open some of them until then" in capsys.readouterr().out
    assert old.exists()


@pytest.mark.parametrize("line", ["kid:!:20811::::::", None], ids=["the password is missing", "the whole line is missing"])
def test_a_half_made_account_whose_note_is_gone_is_finished(home, line):
    """The power went inside `hold`. The PC then started the newer version by itself, which takes the note away, and the older one was kept later: that account stayed locked, and nobody was told."""
    etc(home.ETC, OWNER, KID)
    (home.ETC / "shadow").write_text("owner:$y$old:20000:0:99999:7:::\n" + (f"{line}\n" if line else ""))
    ran_before(home)
    went_back(home)
    assert home.main(["x", "record"]) == 0 and ["chpasswd", "-e", "kid:$y$secret\n"] in home.ran and not [c for c in home.ran if c[0] == "useradd"]


def test_a_locked_account_stays_locked_when_it_is_whole(home):
    """`passwd -l` leaves the password behind the "!"."""
    etc(home.ETC, OWNER, KID, shadow=["kid:!$y$old:20000:0:99999:7:::"])
    ran_before(home)
    went_back(home)
    assert home.main(["x", "record"]) == 0 and home.ran == []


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


@pytest.mark.parametrize("runs", [NEW, OLD], ids=["going back", "keeping the older one, which runs"])
def test_the_question_names_the_accounts_that_were_deleted_since(home, capsys, runs):
    """Somebody moved out, and the older version still has the account, with its password and its groups."""
    etc(home.ETC, OWNER)
    etc(home.DEPLOY / f"default/deploy/{'a' * 64}.0/etc", OWNER, KID)
    home.on_pc([dep(NEW, BAD, booted=runs == NEW), dep(OLD, GOOD, booted=runs == OLD)])
    says = "These accounts aren't in {}0.1.10 anymore, but 0.1.9 still has them, with their old passwords: kid. If you don't want one, delete it there too."
    _view, text = question(home, capsys)
    assert (says.format("TGOS ") in text) is (runs == NEW)
    assert home.main(["x", "back"]) == 1 and (says.format("") in capsys.readouterr().out) is (runs == NEW)


def test_the_help_page_knows_who_comes_back_and_whose_folders_to_look_at():
    page = " ".join((REPO / "docs/when-something-goes-wrong.md").read_text().split())
    top, missing = page.split("**Going back a version keeps your home folder:**")[1].split("**An older version for one start:**")[0], page.split('## "An account is missing"')[1].split(" ## ")[0]
    assert "An account that you deleted since then is back, with its old password" in top
    assert "a number instead of a name" in missing and "another person's name: look at each folder whose own name and owner don't match" in missing
    assert "says that the account exists already" in missing and "go on with step 2" in missing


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


def test_the_start_itself_notes_the_ones_that_ended(modes, desk, tmp_path, monkeypatch):
    """By the unit that runs before greenboot: at the end of the start GRUB's count is gone."""
    (tmp_path / "booted").touch()
    for name, value in (("OSTREE_BOOTED", tmp_path / "booted"), ("make_env_usable", lambda: None), ("third_line", lambda: False), ("end_of_the_count", lambda *_a: 0),
                        ("grub_vars", lambda: {"boot_counter": "1", "tgos_counted": "running:" + BAD, "tgos_left": GOOD})):
        monkeypatch.setattr(desk, name, value)
    assert modes("general", 0) is False
    assert desk.main(["x", "unfinalized"]) == 0 and desk.main(["x", "record"]) == 0 and told(desk)["only_general"] is True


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
