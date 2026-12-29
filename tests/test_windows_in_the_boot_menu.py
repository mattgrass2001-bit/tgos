"""KI-492, D-431: a line for Windows in GRUB's own menu, which `ujust regenerate-grub` writes, must not use up greenboot's count of starts. Four Windows starts in a
row made the PC leave a good version of TGOS, and the notice said that it had not finished starting.
UNIT: the lines of build.sh, the script that they change, TGOS's program with tests/softboot.py, and the words. The base's real GRUB ran both menus in QEMU
(evidence/windows-from-the-menu, VIRTUAL for GRUB); its results are compared with softboot's here."""
import re
import subprocess
from pathlib import Path

import pytest

import test_ima_seal as S
from softboot import COUNT, PC, SUCCESS, digest
from test_audit4_boot import ipl8, local, raw
from tgos.dashboard import notice
from tgos.eventlog import tcg
from tgos.policy.checks import PASS

REPO = Path(__file__).resolve().parents[1]
RECORD = REPO / "evidence/windows-from-the-menu"
BUILD = REPO / "image/build/build.sh"
OLD, NEW = RECORD / "menu-as-bazzite-writes-it.cfg", RECORD / "menu-with-the-step.cfg"


# --- the count, with TGOS's own program -------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("times", [1, 3, 4, 5, 9])
def test_windows_starts_do_not_end_the_count(times):
    pc = PC({"A": "ok"}, ["A", "B"])
    pc.kinds["B"] = pc.kinds["N"] = "ok"
    assert pc.start() == "healthy"
    pc.shut_down()
    for _ in range(times):
        pc.windows()
    assert pc.start() == "healthy" and pc.booted == "A" and pc.told == ["none"] and not pc.listed
    pc.shut_down(load="N")
    for _ in range(times):
        pc.windows()
    assert pc.start() == "healthy" and pc.booted == "N" and pc.menu == ["N", "A"] and not pc.listed


@pytest.mark.parametrize("load, told", [(None, "start_count_ended"), ("N", "count_ended")])
def test_with_a_menu_from_before_four_of_them_do(load, told):
    """What stays for a menu that nobody has had written again; the notice names the cause then."""
    pc = PC({"A": "ok", "B": "ok", "N": "ok"}, ["A", "B"])
    pc.start()
    pc.shut_down(load=load)
    for _ in range(4):
        pc.windows(puts_back=False)
    assert pc.start() == "healthy" and pc.booted == ("A" if load else "B") and pc.told == [told]


def test_windows_starts_in_between_do_not_save_a_version_that_never_finishes():
    pc = PC({"A": "ok", "N": "dies"}, ["A", "B"])
    pc.start()
    pc.shut_down(load="N")
    ends = []
    for _ in range(4):
        pc.windows()
        pc.windows()
        ends.append(pc.start())
    pc.windows()
    assert ends == ["dies"] * 4 and pc.start() == "healthy" and pc.booted == "A" and [e["digest"] for e in pc.listed] == [digest("N")]


def test_the_model_counts_as_the_real_grub_did():
    lines = re.findall(r"^(as Bazzite writes it|with TGOS's step): boot_counter (\S+|not set) -> Windows is picked, windows starts -> boot_counter (\S+|not set)$",
                       (RECORD / "grub-windows.txt").read_text(), re.M)
    assert len(lines) == 12
    for menu, before, after in lines:
        pc = PC({"A": "ok", "B": "ok"}, ["A", "B"], {SUCCESS: "0"} | ({} if before == "not set" else {COUNT: before}))
        pc.windows(puts_back=menu != "as Bazzite writes it")
        assert pc.env.get(COUNT, "not set") == after, (menu, before)


# --- the build's step ---------------------------------------------------------------------------------------------------------------------
def build_lines():
    m = re.search(r"\n(op=/etc/grub\.d/30_os-prober\n.*?did not get TGOS's step \(KI-492\)[^\n]*\n)", BUILD.read_text(), re.S)
    return m[1]


def built(tmp_path, change=lambda name, text: text):
    """build.sh's lines, on the two scripts of the base: (the end, its words, 30_os-prober afterward)."""
    d = tmp_path / "grub.d"
    d.mkdir()
    for f in (RECORD / "sources").glob("[03]*"):
        (d / f.name).write_text(change(f.name, f.read_text()))
    r = subprocess.run(["bash", "-euo", "pipefail", "-c", build_lines().replace("/etc/grub.d", str(d))], capture_output=True, text=True,
                       env={"PATH": "/usr/bin:/bin", "CTX": str(REPO)})
    return r.returncode, r.stderr, (d / "30_os-prober").read_text()


LIB = r"""grub_quote () { sed "s/'/'\\\\''/g"; }
grub_add_tab () { sed -e "s/^/\t/"; }
grub_get_device_id () { echo ABCD-1234; }
gettext_printf () { printf "$@"; }
grub_warn () { :; }
grub_move_to_front () { echo "$@"; }
version_find_latest () { echo "$1"; }
prepare_grub_to_access_device () { echo "search --no-floppy --fs-uuid --set=root ABCD-1234"; }
save_default_entry () { if [ "x${GRUB_SAVEDEFAULT}" = "xtrue" ] ; then echo savedefault; fi; }
"""


def menu_of(tmp_path, script, found, **env):
    """What the script writes when os-prober names FOUND. The library of grub2-mkconfig is a stand-in; the record has the real one's menu."""
    (tmp_path / "bin").mkdir(exist_ok=True)
    (tmp_path / "grub-mkconfig_lib").write_text(LIB)
    for name, says in (("os-prober", found), ("linux-boot-prober", "/dev/vda2:/dev/vda2::/boot/vmlinuz:/boot/initrd:root=/dev/vda2")):
        (tmp_path / "bin" / name).write_text(f"#!/bin/sh\necho '{says}'\n")
        (tmp_path / "bin" / name).chmod(0o755)
    (tmp_path / "s").write_text(script)
    r = subprocess.run(["sh", str(tmp_path / "s")], capture_output=True, text=True, env={"PATH": f"{tmp_path}/bin:/usr/bin:/bin", "pkgdatadir": str(tmp_path)} | env)
    assert r.returncode == 0, r.stderr
    return r.stdout


WINDOWS = "/dev/vda1@/EFI/Microsoft/Boot/bootmgfw.efi:Windows Boot Manager:Windows:efi"


@pytest.mark.parametrize("found, lines", [(WINDOWS, 1), ("/dev/vda2:Debian GNU/Linux 13:Debian:linux", 2)])
def test_every_line_for_another_system_gets_the_step(tmp_path, found, lines):
    """Two for a Linux: the line itself, and the one in its submenu."""
    code, said, script = built(tmp_path)
    assert code == 0, said
    for env in ({}, {"GRUB_SAVEDEFAULT": "true"}):
        menu, before = (menu_of(tmp_path, s, found, **env) for s in (script, (RECORD / "sources/30_os-prober").read_text()))
        assert menu.count("menuentry '") == lines == menu.count("increment boot_counter") and "increment" not in before
        assert menu.count("savedefault") == before.count("savedefault") == (lines if env else 0)
        step = re.compile(r'^\s*if \[ -n "\$\{boot_counter\}".*?^\s*fi\n', re.M | re.S)
        assert step.sub("", menu) == before                                            # nothing else differs


def test_the_script_is_the_one_that_wrote_the_recorded_menu(tmp_path):
    recorded = re.search(r"^\tif \[ -n.*?^\tfi\n", NEW.read_text(), re.M | re.S)[0]
    assert recorded in menu_of(tmp_path, built(tmp_path)[2], WINDOWS) and NEW.read_text().replace(recorded, "") == OLD.read_text()


@pytest.mark.parametrize("name, old, new", [
    ("30_os-prober", '. "$pkgdatadir/grub-mkconfig_lib"', '. "${pkgdatadir}/grub-mkconfig_lib"'),
    ("30_os-prober", '      save_default_entry | sed -e "s/^/\\t/"\n', ""),
    ("08_fallback_counting", "    decrement boot_counter\n", "    set boot_counter=0\n")])
def test_the_build_stops_when_bazzites_script_is_another_one(tmp_path, name, old, new):
    text = (RECORD / "sources" / name).read_text()
    assert old in text
    code, said, script = built(tmp_path, lambda n, t: t.replace(old, new) if n == name else t)
    assert code == 1 and "(KI-492)" in said and "increment" not in script


def test_the_judgment_of_a_start_stays_the_same():
    """GRUB measures the menu's lines into PCR 8 before the kernel, the one for Windows too. K-10 and MB-2 read that log."""
    log = raw()
    first = next(e.index for e in tcg.parse(log).by_pcr(8) if e.data.startswith(b"grub_cmd: "))
    line = re.search(r"^menuentry '(.*?)' (.*?) \$menuentry_id_option '(.*?)' (\{.*?^\})", NEW.read_text(), re.M | re.S)
    entry = ipl8(f"menuentry {line[1]} {line[2]} --id {line[3]} {line[4]}")
    before, after = local(log)[0], local(S.rewrite(log, insert_before={first: entry}))[0]
    assert after["K-10"].status == PASS and {k: v.status for k, v in after.items()} == {k: v.status for k, v in before.items()}


# --- a menu from before, and what the person is told ---------------------------------------------------------------------------------------
@pytest.mark.parametrize("menu, named", [
    (OLD.read_text(), "Windows"), (NEW.read_text(), ""), ("", ""), (None, ""),
    (OLD.read_text().replace("Windows Boot Manager", "Debian GNU/Linux 13").replace("--class windows", ""), "another system"),
    (NEW.read_text() + OLD.read_text(), "Windows"), (OLD.read_text().replace("\n", "\n\t"), "Windows"),
    ("menuentry 'UEFI Firmware Settings' $menuentry_id_option 'uefi-firmware' {\n\tfwsetup\n}\n", "")])
def test_a_menu_that_still_counts_other_systems_is_known(tmp_path, menu, named):
    fu = PC({"A": "ok"}, ["A"]).fu
    fu.GRUB_CFG = tmp_path / "grub.cfg"
    if menu is not None:
        fu.GRUB_CFG.write_text(menu)
    assert fu.counted_too() == named


@pytest.mark.parametrize("menu", ["Windows", ""])
@pytest.mark.parametrize("load, kind", [(None, "start_count_ended"), ("N", "count_ended")])
def test_the_note_for_the_notice_names_the_system(tmp_path, load, kind, menu):
    pc = PC({"A": "ok", "B": "ok", "N": "ok"}, ["A", "B"])
    pc.fu.GRUB_CFG = tmp_path / "grub.cfg"
    pc.fu.GRUB_CFG.write_text((OLD if menu else NEW).read_text())
    notes, pc.fu.waits_file = [], lambda: tmp_path / "update-waits.json"
    pc.fu.tell = lambda kind, left, now, why="", lost="", late=None: notes.append((kind, late or {})) or PC.tell(pc, kind, left, now)
    pc.start()
    pc.shut_down(load=load)
    for _ in range(4):
        pc.windows(puts_back=False)
    pc.start()
    assert notes[-1] == (kind, ({"menu": menu} if menu else {}) | ({} if load else {"ran": True}))
    pc.shut_down()
    pc.start()
    assert notes[-1] == ("none", {})


@pytest.mark.parametrize("in_use", [False, True], ids=["an update", "in use"])
def test_the_steps_of_the_help_page_bring_the_newer_version_back(in_use):
    """docs/when-something-goes-wrong.md: a new menu, the second line, `put-first`."""
    pc = PC({"A": "ok", "N": "ok", "O": "ok"}, ["A", "O"])
    pc.start()
    pc.shut_down(load="N")
    if in_use:
        assert pc.start() == "healthy" and pc.booted == "N"
        pc.shut_down()
    for _ in range(5):
        pc.windows(puts_back=False)
    assert pc.start() == "healthy" and pc.booted == "A" and pc.menu[:2] == ["A", "N"]
    pc.shut_down()
    assert pc.start(choice=pc.menu.index("N")) == "healthy" and pc.booted == "N"
    pc.fu.put_first()
    pc.shut_down()
    for _ in range(5):
        assert pc.start() == "healthy" and pc.booted == "N" and pc.menu[:2] == ["N", "A"] and pc.listed == []
        pc.shut_down()
        for _ in range(5):
            pc.windows()


def counted_out(tmp_path, monkeypatch, menu=OLD):
    """N was in use, Windows was started five times in a row, and A runs. The server names a version N2 that is newer than both."""
    pc = PC({"A": "ok", "N": "ok", "N2": "ok"}, ["N", "A"])
    pc.start()
    pc.shut_down()
    fu, pc.clock = pc.fu, [1766000000.0]
    fu.waits_file = lambda: tmp_path / "update-waits.json"
    fu.GRUB_CFG = tmp_path / "grub.cfg"
    fu.GRUB_CFG.write_text(menu.read_text())
    monkeypatch.setattr(fu.time, "time", lambda: pc.clock[0])
    fu.named_by, fu.older, fu.patiently = lambda d: {"container-image-reference-digest": digest("N2"), "version": ""}, lambda new, now: False, lambda n: fu.deployments()
    for _ in range(5):
        pc.windows(puts_back=False)
    assert pc.start() == "healthy" and pc.booted == "A" and pc.menu[:2] == ["A", "N"] and pc.told == ["start_count_ended"] and pc.listed == []
    return pc, fu


def test_updates_wait_for_the_version_that_was_in_use(tmp_path, monkeypatch):
    """uupd.timer makes up for a missed 4 a.m. within a quarter of an hour of this very start, and an update from here would take that version's place with the older settings."""
    pc, fu = counted_out(tmp_path, monkeypatch)
    now = lambda: next(d for d in fu.deployments() if d.get("booted") is True)
    for _ in range(fu.WAIT):
        assert fu.asked("bootc") == fu.asked("rpm-ostree") == "waits" and fu.picked_here()
        said = fu.why_it_waits(fu.deployments(), now())
        assert said.startswith("Updates wait, because this PC started this version by itself after several starts of Windows") and "The help page on the Updates page of TGOS Security says how to get them back." in said
        assert fu.in_use_now() == 0 and fu.waits_note()["counted"] is True                 # a quarter of an hour after the start: this one is not in use for that
        pc.shut_down()
        assert pc.start() == "healthy" and pc.booted == "A"
        pc.clock[0] += 86400
    assert fu.asked("bootc") == "goes on"                                                  # after the week, as for a version that was picked
    assert "run `sudo ostree admin set-default 1` in Terminal, then restart" in fu.at_stake(fu.deployments(), now())


def test_and_go_on_once_it_runs_again(tmp_path, monkeypatch):
    pc, fu = counted_out(tmp_path, monkeypatch)
    assert fu.asked("bootc") == "waits"
    pc.shut_down()
    assert pc.start(choice=1) == "healthy" and pc.booted == "N"
    assert fu.asked("bootc") == "goes on"                                                  # also before `put-first`: the settings in use are the ones here
    pc.fu.put_first()
    assert fu.in_use_now() == 0 and not fu.waits_file().exists() and fu.asked("bootc") == "goes on"
    pc.shut_down(load="N2")
    assert pc.start() == "healthy" and pc.booted == "N2" and pc.menu[:2] == ["N2", "N"]


@pytest.mark.parametrize("jump", [200, 400])
def test_a_clock_that_was_set_since_does_not_forget_what_updates_wait_for(tmp_path, monkeypatch, jump):
    """The note is written at the start, before the network sets the clock of a PC with an empty battery, or the PC was off for half a year. The days begin anew then, and the reason stays."""
    pc, fu = counted_out(tmp_path, monkeypatch)
    pc.clock[0] += jump * 86400
    for day in range(1, 4):
        assert fu.asked("bootc") == "waits" and fu.waits_note()["counted"] is True and fu.waits_note()["days"] == day
        pc.clock[0] += 86400


@pytest.mark.parametrize("word", ["keep", "back"])
def test_who_decides_for_the_older_version_ends_the_wait(tmp_path, monkeypatch, word):
    """`ujust tgos-updates` and its `back`, in the version that Windows brought: it starts next already, and was noted as the one in use at this very start."""
    pc, fu = counted_out(tmp_path, monkeypatch)
    fu.last_file = lambda: tmp_path / "last-start.json"
    fu.note_last(next(d for d in fu.deployments() if d.get("booted") is True))
    assert fu.asked("bootc") == "waits"
    getattr(pc, word)()
    assert pc.menu[:2] == ["A", "N"] and not fu.waits_file().exists() and fu.asked("bootc") == "goes on"
    assert [e.get("by") for e in pc.listed] == (["user"] if word == "back" else [])


def test_a_version_that_waits_and_does_not_start_next_is_not_called_that(tmp_path, monkeypatch):
    pc, fu = counted_out(tmp_path, monkeypatch)
    fu.named_by = lambda d: {"container-image-reference-digest": digest("N"), "version": "45.1-tgos.0.1.12", "container-image-reference": d["container-image-reference"]}
    for _ in range(fu.WAIT):
        assert fu.asked("bootc") == "waits"
        pc.clock[0] += 86400
    pc.logged.clear()
    assert fu.asked("bootc") == "left"
    assert any("which is on this PC and was in use before. It is not loaded once more." in m for _, m in pc.logged) and not any("starts next" in m for _, m in pc.logged)


@pytest.mark.parametrize("gone", ["the menu counts no other system", "it is no longer on this PC"])
def test_nothing_waits_without_a_reason(tmp_path, monkeypatch, gone):
    pc, fu = counted_out(tmp_path, monkeypatch, NEW if gone.startswith("the menu") else OLD)
    if gone.startswith("it is"):
        pc.menu.remove("N")
    assert fu.asked("bootc") == "goes on" and fu.why_it_waits(fu.deployments(), next(d for d in fu.deployments() if d.get("booted") is True)) == ""


@pytest.mark.parametrize("ran", [False, True], ids=["an update", "in use"])
@pytest.mark.parametrize("kind", ["count_ended", "count_ended_unlisted", "start_count_ended"])
def test_the_notice_says_that_windows_was_counted(kind, ran):
    """Where the version had been in use, the sentence about its settings took the room."""
    said = {menu: notice.update_notice_for({"format": notice.UPDATE_FORMAT, "kind": kind, "left": "0.9.0", "now": "0.1.10", "menu": menu} | ({"ran": True} if ran else {})).body
            for menu in ("Windows", "another system", "")}
    assert "If you started Windows from the boot menu each time, nothing is wrong: this PC counted those starts too." in said["Windows"]
    assert "If you started another system from the boot menu each time, nothing is wrong" in said["another system"] and "nothing is wrong" not in said[""]
    assert all(len(body) <= notice.BODY for body in said.values()) and f"The help page on the Updates page of TGOS Security says {'how to get your settings back' if ran else 'what to do'}." in said["Windows"]
    assert kind != "count_ended" or ran or "Updates skip 0.9.0; you'll get the next version as usual." in said["Windows"]


@pytest.mark.parametrize("more", [{"lost": "package vlc"}, {"left": "0.9.0 dev-gae80e48", "now": "0.9.0 dev-g19e23a6e"}], ids=["a package", "developer builds"])
@pytest.mark.parametrize("kind", ["count_ended", "start_count_ended"])
def test_the_sentence_about_windows_comes_before_the_others(kind, more):
    said = notice.update_notice_for({"format": notice.UPDATE_FORMAT, "kind": kind, "left": "0.9.0", "now": "0.1.10", "menu": "Windows", "ran": True} | more).body
    assert "If you started Windows from the boot menu each time, nothing is wrong" in said and "The help page on the Updates page" in said and len(said) <= notice.BODY
