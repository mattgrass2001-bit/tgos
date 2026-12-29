"""The dashboard's Updates page (src/tgos/dashboard/updates.py, E-310, D-155): what it makes of `tgos-failed-updates status --json`, the command
it runs to go back, and what it says afterward. The program's own side is in tests/test_failed_updates.py. No GTK, no rpm-ostree, no polkit."""
from __future__ import annotations

import ast
import dataclasses
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from test_failed_updates import module
from tgos.dashboard import __main__ as dash_main
from tgos.dashboard import updates as upd
from tgos.dashboard.actions import CommandResult

REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
POLICY = FILES / "usr/share/polkit-1/actions/org.tgos.updates.policy"
APP = (REPO / "src/tgos/dashboard/app.py").read_text()
BAD, SUM = "sha256:" + "b" * 64, "a" * 64 + ".0"
BACK = {"possible": True, "leave": "0.1.9", "keep": "0.1.8", "restart": True, "drop": False, "done": False, "failed": False,
        "digest": BAD, "checksum": SUM}
DOC = {"format": "tgos-updates-status/1", "source_error": "", "error": "", "running": "TGOS 0.1.9",
       "follows": "the tested versions of the desktop image", "loaded": None, "next": None, "updating": False, "skipped_list": "read",
       "skipped": [], "daily": "Daily update: on.", "back": BACK}


def seen(rc=0, stderr="", **changes) -> upd.UpdatesView:
    return upd.view(CommandResult(upd.STATUS_COMMAND, rc, json.dumps(DOC | changes), stderr))


def back(**changes) -> upd.UpdatesView:
    return seen(back=BACK | changes)


def test_the_page_after_an_update_offers_the_version_before():
    v = seen()
    assert (v.state, v.running, v.daily, v.follows) == ("ok", "TGOS 0.1.9", "Daily update: on.",
                                                              "Updates follow: the tested versions of the desktop image.")
    assert not (v.ready or v.next_start or v.restart or v.updating or v.updating_text or v.skipped or v.skipped_note)
    assert v.release_url == "https://github.com/mattgrass2001-bit/tgos/releases/tag/v0.1.9"
    assert v.back == "possible" and v.back_text == ("This PC can go back to TGOS 0.1.8, the older version that's still on it. Updates then skip "
                                                    "0.1.9, and you'll get the next new version as usual.")
    heading, text, button = upd.question(v)
    assert (heading, button) == ("Go back to TGOS 0.1.8?", "Go back")
    assert text.startswith("From the next restart on, this PC runs TGOS 0.1.8, and updates skip 0.1.9. You'll get the next new version as usual.")
    assert "Your files, games and saves in your home folder stay." in text and "if you changed your password since then, the old one is back" in text
    assert upd.back_command(v) == ["/usr/bin/pkexec", "/usr/libexec/tgos/tgos-failed-updates", "back-now", BAD, SUM]


def test_the_older_version_started_from_the_boot_menu_can_be_kept_without_a_restart():
    v = seen(running="TGOS 0.1.8", next={"version": "TGOS 0.1.9", "same": False, "follows": "x"}, back=BACK | {"restart": False})
    assert v.next_start == "The next start runs TGOS 0.1.9, not the version that runs now."
    assert v.restart == ""                                    # no button that starts the version the person just left (review UP-1)
    assert v.back_text.startswith("This PC runs TGOS 0.1.8 now, and the newer 0.1.9 is on it too. You can keep 0.1.8.")
    heading, text, button = upd.question(v)
    assert (heading, button) == ("Keep TGOS 0.1.8?", "Keep it") and "No restart is needed." in text
    assert upd.interpret_back(v, CommandResult(["/usr/bin/pkexec"], 0)).message == "TGOS 0.1.8 stays. Updates skip 0.1.9. No restart is needed."


def test_the_question_says_what_happens_to_files_and_to_settings():
    """As a state, not as something that the button does: the text also stands where the older version runs already."""
    assert upd.question(back())[1].endswith("Your files, games and saves in your home folder stay. System settings that changed since the update are the way they were in 0.1.8: if you changed "
                                            "your password since then, the old one is back, and Wi-Fi networks saved for all users since then are gone.")


def test_what_the_older_version_does_not_have_is_part_of_the_question():
    said = upd.question(back(missing="package vlc"))[1]
    assert "TGOS 0.1.8 doesn't have what you changed with rpm-ostree since: package vlc. If you still need any of it, make the change again in TGOS 0.1.8." in said
    assert "what you changed with rpm-ostree" not in upd.question(back())[1] + upd.question(back(missing=None))[1]


def test_the_page_says_how_to_go_on_with_the_running_one_of_two_entries_of_one_version():
    assert back(instead="The next start runs 0.1.9 with other packages.").back_text.endswith("as usual. The next start runs 0.1.9 with other packages.")
    assert back(instead=None).back_text == back().back_text == back(instead="").back_text


def test_a_loaded_change_that_goes_is_part_of_the_question():
    assert "The change to 0.1.9 that's waiting for the next start will be dropped." in upd.question(back(drop=True))[1]
    assert "dropped" not in upd.question(back())[1]


def test_what_is_done_already_is_said_and_not_offered_again():
    v = back(done=True)
    assert v.back == "done" and v.back_text.startswith("Done already: 0.1.8 starts next") and v.back_text.endswith(
        "If an update loads a newer version before you restart, that one starts instead. 0.1.8 stays on this PC too, as long as there's room for it.")   # KI-180
    assert "Restart" not in back(done=True, restart=False).back_text
    with pytest.raises(ValueError):
        upd.back_command(v)


def test_a_version_that_failed_here_is_skipped_already_and_nothing_is_left_to_do():
    """After greenboot went back, the notice says "Updates skip 0.1.9" and opens this page (review UP-7)."""
    v = back(failed=True, restart=False)
    assert v.back == "done" and v.back_text == ("There's nothing to do: 0.1.9 didn't start properly here, so this PC runs 0.1.8 and updates "
                                                "skip 0.1.9. You'll get the next new version as usual.")
    assert back(failed=True).back == "possible"               # 0.1.9 runs again by hand: going back has something to do


def test_a_loaded_update_is_named_and_a_restart_offered():
    no = {"possible": False, "why": "Restart the PC first."}
    v = seen(loaded={"version": "TGOS 0.1.10", "same": False, "follows": "x"}, back=no)
    assert v.ready == "TGOS 0.1.10 is loaded. It starts after the next normal restart or shutdown." and not v.next_start
    assert v.restart == "After the restart, this PC runs TGOS 0.1.10." and (v.back, v.back_text) == ("none", "Restart the PC first.")
    v = seen(loaded={"version": "the same build as now", "same": True}, back=no)
    assert v.ready == "A change of this version is loaded. It starts after the next normal restart or shutdown."
    assert v.restart == "After the restart, this PC runs this version again, with the change that's loaded."
    v = seen(next={"version": "x", "same": True}, back=no)
    assert v.next_start == "The next start runs this version with other packages, another address or other kernel parameters."
    assert v.restart == "After the restart, this PC runs this version again, but with other packages, another address or other kernel parameters."
    assert seen(next={"version": "TGOS 0.1.8", "same": False}, back=BACK | {"done": True}).restart == "After the restart, this PC runs TGOS 0.1.8."


def test_no_restart_is_offered_away_from_the_version_to_keep_or_during_an_update():
    new = {"version": "TGOS 0.1.10", "same": False}
    assert seen(loaded=new, back=BACK | {"restart": False, "drop": True}).restart == ""       # 0.1.8 runs, a change of 0.1.9 is loaded
    v = seen(loaded=new, updating=True, back={"possible": False, "why": "x"})                # it may still load something (review UP-11)
    assert v.restart == "" and v.updating and v.updating_text == "An update is running right now. This page refreshes by itself."
    v = seen(updating=None)
    assert not v.updating and v.updating_text == ""                                        # the sentence about going back says it


def test_an_update_that_did_not_work_goes_before_what_is_loaded():
    trouble = "The last update didn't work. TGOS tries again by itself. To see why, run `ujust update` in Terminal."
    assert seen(trouble=trouble).news() == [trouble] and seen(trouble=7).trouble == ""
    full = "The last update couldn't be installed, because the disk was full."
    assert seen(trouble=trouble, not_written=full).news() == [full, trouble]
    assert "u.trouble" in APP


def test_a_held_pc_reads_as_a_sentence():
    """In the program's own words, and with the way out (E-760): the one command that was named here starts a hold."""
    ref, source = "ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/", json.loads((REPO / "data/update-source.json").read_text())
    said = lambda at: seen(follows=module().follows({"container-image-reference": at}, source)).follows  # noqa: E731
    assert said(ref + "tgos:0.1.8") == "This PC is on hold: it stays on version 0.1.8 of the desktop image. To get updates again, run `ujust tgos-updates` in Terminal."
    assert said(ref + f"tgos-dev@{BAD}") == \
        "This PC is on hold: it stays on one developer build of the desktop image, bbbbbbbbbbbb. To get updates again, run `ujust tgos-updates dev` in Terminal."
    assert said(ref + "tgos-nvidia-dev:g0123abc") == \
        "This PC is on hold: it stays on one developer build of the NVIDIA image, g0123abc. To get updates again, run `ujust tgos-updates dev` in Terminal."
    assert said("ostree-unverified-registry:ghcr.io/mattgrass2001-bit/tgos:0.1.8").startswith(
        "This PC is on hold: it stays on version 0.1.8 of the desktop image WITHOUT a check of TGOS's signature (")
    assert seen(follows=None).follows == ""


def test_the_skipped_versions_are_sentences_and_a_list_that_cannot_be_read_is_no_empty_list():
    v = seen(skipped=["0.1.9 (bbbbbbbbbbbb), failed its start-up checks here on 2026-12-14", "an unknown version (aaaaaaaaaaaa), left with `ujust tgos-updates back` on "
                      "2026-12-15"])
    assert v.skipped == ["0.1.9 (bbbbbbbbbbbb), failed its start-up checks here on 2026-12-14", "An unknown version (aaaaaaaaaaaa), left on 2026-12-15"]
    assert v.skipped_note == "" and v.skipped_do == ""
    v = seen(skipped=["0.1.9 (bbbbbbbbbbbb), left"], take="sudo bootc upgrade")                  # E-760: the page named no way to take it after all
    assert v.skipped_do == "Want the newest version anyway? Run `sudo bootc upgrade` in Terminal, then restart the PC." and "u.skipped_do" in APP
    assert seen(skipped=["x"], take="sudo rm -r /").skipped_do == "" == seen(take="sudo bootc upgrade").skipped_do
    assert "damaged" in seen(skipped_list="damaged").skipped_note
    for state in ("unreadable", None, 3):
        assert "sudo /usr/libexec/tgos/tgos-failed-updates status" in seen(skipped_list=state).skipped_note


@pytest.mark.parametrize("spoil", [
    {"digest": "sha256:" + "b" * 63}, {"digest": BAD + "\n"}, {"digest": "--help"}, {"digest": None}, {"checksum": "a" * 65}, {"checksum": SUM + " "},
    {"checksum": 7}, {"keep": ""}, {"leave": None}, {"keep": ["0.1.8"]},
    {"checksum": "a" * 64 + ".x"}, {"checksum": SUM + "\n"}, {"drop_checksum": "a" * 63}, {"drop_checksum": "--help"}, {"drop_checksum": None}])
def test_a_way_back_without_two_whole_names_is_not_offered(spoil):
    """The two names become arguments of a command that runs as root: the program checks them again, and the page sends nothing else."""
    v = back(**spoil)
    assert v.back == "none" and v.back_text == "TGOS couldn't read which version this PC would go back to." and not (v.digest or v.checksum)
    with pytest.raises(ValueError):
        upd.back_command(v)


@pytest.mark.parametrize("name", ["digest", "checksum", "drop_checksum"])
def test_the_command_checks_each_name_once_more(name):
    with pytest.raises(ValueError):
        upd.back_command(dataclasses.replace(back(drop_checksum="c" * 64), **{name: "--help"}))


@pytest.mark.parametrize("value", [None, [], "yes", {}, {"possible": "true"} | {k: x for k, x in BACK.items() if k != "possible"}, BACK | {"possible": 1}])
def test_only_a_clear_yes_offers_the_way_back(value):
    v = seen(back=value)
    assert v.state == "ok" and v.back == "none" and v.back_text == "Going back isn't possible from this page right now. In Terminal, `ujust tgos-updates back` says more."


@pytest.mark.parametrize("res", [
    CommandResult([], None, "", "", "No such file or directory"), CommandResult([], 0, "", ""), CommandResult([], 1, "Traceback", "boom"),
    CommandResult([], 0, "[]", ""), CommandResult([], 0, json.dumps(DOC | {"format": "tgos-updates-status/2"}), ""),
    CommandResult([], 2, "", "usage: tgos-failed-updates record | ..."), CommandResult([], 0, json.dumps(DOC)[:-1] + ', "running": "TGOS 9.9.9"}', "")])
def test_an_answer_that_is_not_the_programs_is_not_shown(res):
    v = upd.view(res)
    assert v.state == "unavailable" and v.back == "none" and v.running == "" and v.message
    assert ("No such file" in v.message) == bool(res.spawn_error)


def test_an_error_of_the_program_is_shown_in_its_words():
    assert seen(rc=1, error="rpm-ostree does not answer.").message == "rpm-ostree does not answer."
    assert seen(rc=1, error=["x"]).message == "TGOS couldn't read what updates do."


def test_text_from_an_images_metadata_stays_one_short_line():
    v = seen(running="TGOS 0.1.9\n<b>x</b>\x1b[31m" + "y" * 5000)
    assert "\n" not in v.running and "\x1b" not in v.running and len(v.running) == upd.MAX_TEXT and v.release_url == ""


def test_what_is_said_after_going_back():
    v = back()
    argv = upd.back_command(v)
    ok = upd.interpret_back(v, CommandResult(argv, 0, "Done. ...", ""))
    assert ok.ok and ok.message == "From the next restart on, this PC runs TGOS 0.1.8. Updates skip 0.1.9."
    closed = upd.interpret_back(v, CommandResult(argv, 126))
    assert not closed.ok and "canceled" in closed.message
    assert not upd.interpret_back(v, CommandResult(argv, 127, "", "Not authorized")).ok
    assert not upd.interpret_back(v, CommandResult(argv, None, spawn_error="No such file or directory")).ok
    no = upd.interpret_back(v, CommandResult(argv, 1, "The versions in the boot menu changed since the question (an update?). Nothing changed. "
                                                      "Run it again.\n", ""))
    assert not no.ok and no.message.startswith("The versions in the boot menu changed since the question")      # the program's own words
    assert upd.interpret_back(v, CommandResult(argv, 1, "", "ostree: boom")).message == "Going back failed (exit 1): ostree: boom"


def test_what_is_said_after_a_restart_was_asked_for():
    assert upd.RESTART_COMMAND == ["/usr/bin/systemctl", "reboot"]
    assert upd.interpret_restart(CommandResult(upd.RESTART_COMMAND, 0)).ok
    for res in (CommandResult(upd.RESTART_COMMAND, 1, "", "Operation inhibited by \"fwupd\""), CommandResult(upd.RESTART_COMMAND, None, spawn_error="x")):
        out = upd.interpret_restart(res)
        assert not out.ok and out.message.startswith("The PC didn't restart. Another program may be blocking it right now,")
        assert "Don't switch the PC off. Wait until that's done" in out.message        # it can be a new firmware that is being written
        assert "nothing was changed" not in out.message                   # after going back, the older version starts next all the same


# --- the window and the files around it -----------------------------------------------------------------------------------
def test_every_page_of_the_window_can_be_opened_and_photographed_by_name():
    tree = ast.parse(APP)
    pages = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "PAGES")
    names = [name for name, _title, _icon in pages]
    assert names == ["overview", "checks", "games", "updates", "problems", "attestation"]
    assert dash_main.parse_args([]).pages.split(",") == [n for n in names if n not in ("updates", "problems")]      # what the release run counts
    assert [dash_main.parse_args(["--page", n]).page for n in names] == names and dash_main.parse_args([]).page is None
    with pytest.raises(SystemExit):
        dash_main.parse_args(["--page", "none-such"])
    for icon in [i for _n, _t, i in pages if i.startswith("tgos-")]:
        assert ET.parse(REPO / f"src/tgos/dashboard/icons/{icon}.svg").getroot().tag.endswith("svg")


def test_the_program_finds_the_systems_commands_and_not_the_users():
    """tgos-failed-updates looks rpm-ostree and systemctl up in PATH. The page runs it as the person, whose PATH can have others first."""
    assert re.search(r'argv\[:1\] == \[upd\.PROGRAM\]:[^\n]*\n\s+launcher\.setenv\("PATH", "/usr/bin:/usr/sbin", True\)', APP)


def test_the_password_dialog_is_for_going_back_only():
    """pkexec (polkit 127, src/programs/pkexec.c) takes this action only for this program with back-now as its first argument; any other word
    of the program keeps polkit's own question. An administrator's password every time, as without the file."""
    actions = ET.parse(POLICY).getroot().findall("action")
    assert [a.get("id") for a in actions] == ["org.tgos.updates.back"]
    assert {e.tag: e.text for e in actions[0].find("defaults")} == dict.fromkeys(("allow_any", "allow_inactive", "allow_active"), "auth_admin")
    assert {a.get("key"): a.text for a in actions[0].findall("annotate")} == {
        "org.freedesktop.policykit.exec.path": upd.PROGRAM, "org.freedesktop.policykit.exec.argv1": upd.back_command(back())[2]}
    assert (FILES / upd.PROGRAM.lstrip("/")).is_file()
    assert actions[0].findtext("message") == ("Authentication is required to go back to this computer's older TGOS version, or keep it, and "
                                              "skip the newer one")


def test_the_boot_menus_line_is_the_one_the_guide_names():
    assert 'the line that ends in "(ostree:1)"' in upd.NOT_STARTING          # not its whole name: a developer build is called otherwise (D-425)
    assert "`TGOS (Bazzite-based) (ostree:1)`" in (REPO / "docs/when-something-goes-wrong.md").read_text()
    assert '"(ostree:2)", if the menu has it' in upd.NOT_STARTING and "`(ostree:2)`" in (REPO / "docs/when-something-goes-wrong.md").read_text()


def test_the_help_page_the_window_opens_is_in_the_repository():
    path = upd.HELP_URL.removeprefix(upd.PROJECT + "/blob/main/")
    assert path != upd.HELP_URL and (REPO / path).is_file()


def test_the_page_reads_the_real_program():
    """The image's own file, run as the page runs it, on a machine without rpm-ostree: its own format, its own words, exit 1."""
    out = subprocess.run([sys.executable, "-I", str(FILES / upd.PROGRAM.lstrip("/")), "status", "--json"], capture_output=True, text=True, timeout=60,
                         env={"PATH": "/nonexistent"})
    v = upd.view(CommandResult(upd.STATUS_COMMAND, out.returncode, out.stdout, out.stderr))
    assert out.returncode == 1 and v.state == "unavailable" and v.message.startswith("The state of updates can't be read right now: "), out
