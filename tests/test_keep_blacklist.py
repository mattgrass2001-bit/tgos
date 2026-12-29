"""A driver that somebody blocked with module_blacklist= stays blocked when an update puts TGOS's own module_blacklist=ryzen_smu behind that word (KI-553, D-472).

The kernel keeps only the last module_blacklist= of its line. The initrd's tgos-keep-blacklist gives the names of the earlier ones to modprobe, before udev starts. It runs here
on lines written for the test (UNIT); evidence/fixes/missing-words has a small virtual machine with the base's kernel, udev and modprobe (VIRTUAL).
"""
from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import test_cmdline_semantics as cs
import test_dashboard_simple as D
import test_deployment_pin as T
import test_settings as SET
import test_update_kargs as UK
from test_cmdline_semantics import PROTECTED, STOCK_ARGV
from tgos import bootentries as be
from tgos.policy import checks as C, cmdline
from tgos.status import collectors

REPO = Path(__file__).resolve().parents[1]
PIN = REPO / "image/files/usr/lib/dracut/modules.d/99tgos-pin"
SCRIPT, UNIT = PIN / "tgos-keep-blacklist.sh", PIN / "tgos-keep-blacklist.service"
SHELLS = [s for s in ("sh", "bash", "dash") if shutil.which(s)]
OURS = "module_blacklist=ryzen_smu"


def kept(line: str, tmp_path: Path, shell: str = "sh") -> list[str]:
    """The names that modprobe refuses after the initrd's program has read `line`."""
    cmd, out = tmp_path / "cmdline", tmp_path / "modprobe.d"
    cmd.write_text(line + "\n")
    shutil.rmtree(out, ignore_errors=True)
    if not SCRIPT.exists():                                                          # the versions up to 0.1.10, and a tree without this change
        return []
    r = subprocess.run([shell, str(SCRIPT), str(out), str(cmd)], capture_output=True, text=True)
    assert r.returncode == 0 and not r.stderr, r.stderr
    f = out / "00-tgos-module-blacklist.conf"
    if not f.exists():
        assert not r.stdout
        return []
    names = re.findall(r"^blacklist (\w+)$", f.read_text(), re.M)
    assert f.read_text() == "".join(f"blacklist {n}\ninstall {n} /usr/bin/false\n" for n in names) and r.stdout.endswith(f"refuses these drivers instead: {','.join(names)}\n")
    return names


def refused(line: str, tmp_path: Path) -> set[str]:
    """Every driver that this start keeps away: by the kernel's own list (its last word) and by modprobe's."""
    lists = [w.partition("=")[2] for w in line.split() if w.replace("-", "_").startswith("module_blacklist=")]
    return {n for n in lists[-1].split(",") if n} | set(kept(line, tmp_path)) if lists else set()


@pytest.mark.parametrize("shell", SHELLS)
@pytest.mark.parametrize("line, names", [
    (f"rw {OURS} tgos.mode=protected", []), (f"rw module_blacklist=nouveau quiet {OURS}", ["nouveau"]), (f"rw module-blacklist=nouveau,nova_core {OURS}", ["nouveau", "nova_core"]),
    (f"rw module_blacklist=a,b module_blacklist=b,c {OURS}", ["a", "b", "c"]), (f"rw module_blacklist=ryzen_smu,nouveau {OURS}", ["nouveau"]), (f"rw {OURS} module_blacklist=nouveau", ["ryzen_smu"]),
    (f"rw module_blacklist={OURS} {OURS}", []), (f"rw module_blacklist=../x,*,a;b,$(id),ok {OURS}", ["ok"]), (f"rw {OURS} -- module_blacklist=nouveau", []), ("rw quiet", []), ("", []),
    (f"rw modprobe.blacklist=nouveau rd.driver.blacklist=nouveau {OURS}", []), (f"rw module_blacklist= module_blacklist {OURS}", [])])
def test_the_names_of_the_earlier_words_go_to_modprobe(line, names, shell, tmp_path):
    assert kept(line, tmp_path, shell) == names
    if ";" not in line and "=module" not in line:                                    # the check K-6 names the same drivers
        said = [t for t in cmdline.k6_findings(cmdline.parse(line)).advisory if "module_blacklist" in t]
        assert (f"so it does not refuse {', '.join(sorted(names))} - not counted" in said[0]) if names else not said


@pytest.mark.parametrize("by", ["rpm-ostree", "bootc"])
def test_an_update_leaves_the_drivers_blocked_that_somebody_blocked(tmp_path, monkeypatch, by):
    """From 0.1.10, whose list has no module_blacklist=, on a PC with local rpm-ostree changes and on one that bootc updates."""
    uk = UK.uk.__wrapped__(tmp_path, monkeypatch)
    monkeypatch.setattr(UK, "LAYERED", [by == "rpm-ostree"])
    before = [w for w in UK.PROTECTED if w not in UK.NEW_LATER]
    pc = UK.pc_with(uk, tmp_path, kargs=UK.ROOT + before + ["module_blacklist=nouveau"], kargsd=UK.kd(before))
    assert refused(" ".join(pc.of(pc.deps[0])), tmp_path) == {"nouveau"}
    assert UK.daily(uk, pc, "0.9.0", UK.kd(UK.PROTECTED), by=by) == 0
    line = " ".join(pc.of(pc.staged()))
    assert line.index("module_blacklist=nouveau") < line.index(OURS) and OURS in line.split()       # TGOS's own word is whole: every check finds it
    assert refused(line, tmp_path) == {"nouveau", "ryzen_smu"}


def test_general_mode_keeps_the_players_word_alone(tmp_path):
    general, gone = be.general_options(f"rw module_blacklist=nouveau {OURS} tgos.mode=protected", be.load_canonical())
    assert OURS in gone and refused(general, tmp_path) == {"nouveau"}


def test_the_unit_runs_before_anything_loads_a_driver():
    text = UNIT.read_text()
    before = " ".join(re.findall(r"^Before=(.*)$", text, re.M)).split()
    assert {"systemd-udevd.service", "systemd-udev-trigger.service", "systemd-modules-load.service", "dracut-cmdline.service", "sysinit.target", "initrd-switch-root.target"} <= set(before)
    for need in ("DefaultDependencies=no", "ConditionPathExists=/etc/initrd-release", "ConditionKernelCommandLine=tgos.mode=protected", "Type=oneshot", "ExecStart=/usr/libexec/tgos-keep-blacklist"):
        assert f"\n{need}\n" in text, need
    assert "Requires" not in text and "FailureAction" not in text                    # a start never stops because of it
    # the unit gives the script no paths, and the tests above do: these are the ones that count on a PC
    assert "\nOUT=${1:-/run/modprobe.d}\n" in SCRIPT.read_text() and '< "${2:-/proc/cmdline}"' in SCRIPT.read_text()


# --- what K-6 says ------------------------------------------------------------------------------------------------------------------------------------------

def judged(line: list[str], where: str = "local", **context):
    return T.appraise(STOCK_ARGV + line, where, words=SET.words(), entry={"records_state": True}, **context)              # a start that recorded its state, as from 0.9 on


def k6(line: list[str], where: str = "local", **context):
    c, v = judged(line, where, **context)
    return c["K-6"], v


@pytest.mark.parametrize("extra, names", [("module_blacklist=nouveau", "nouveau"), ("module-blacklist=ryzen_smu,nouveau,nova_core", "nouveau,nova_core"), ("module_blacklist=a module_blacklist=a,b", "a,b"),
                                          ("module_blacklist=$(id),../x,nouveau", "nouveau")])
@pytest.mark.parametrize("ours_last", [True, False])
@pytest.mark.parametrize("where", ["local", "remote"])
def test_the_command_makes_the_kernel_refuse_every_name_in_both_modes(extra, names, ours_last, where):
    """Before, the advice was `sudo rpm-ostree kargs --delete=<parameter>`, with TGOS's own word as the one parameter that the text named."""
    rest = [w for w in PROTECTED if w != OURS]
    line = extra.split() + rest + [OURS] if ours_last else rest + [OURS] + extra.split()
    c, v = k6(line, where)
    if not ours_last and "ryzen_smu" in extra:                                       # then the kernel's last word has both, and there is nothing to say
        assert c.status == C.PASS and "module_blacklist" not in c.detail and "module-blacklist" not in c.detail
        return
    assert c.status == C.WARN and v["state"] == "met" and c.evidence.get("kept_blocked") is (False if where == "local" else None)       # a verifier does not know
    assert c.remediation == f"The kernel reads only the last list of blocked drivers. Add one that names them all: sudo rpm-ostree kargs --append=module_blacklist=ryzen_smu,{names}, then reboot."
    assert (extra.split()[0] if ours_last else OURS) in c.detail.split("Reported, not counted: ")[1].split(": the kernel keeps only the last")[0]
    added = shlex.split(c.remediation)[-3].removesuffix(",").removeprefix("--append=")
    after = line + [added]                                                           # rpm-ostree puts --append= at the end, also when the word is on the line already
    general = be.general_options(" ".join(after), be.load_canonical())[0].split()
    assert OURS in after and k6(after, where)[0].status == C.PASS
    for start in (after, general):
        assert [w for w in start if w.startswith("module_blacklist=")][-1] == f"module_blacklist=ryzen_smu,{names}"


@pytest.mark.parametrize("where", ["local", "remote"])
def test_a_word_that_counts_is_what_the_advice_is_about(where):
    c, _ = k6(["module_blacklist=nouveau", "proc_mem.force_override=always"] + PROTECTED, where)
    assert c.status == C.FAIL and "--delete=proc_mem.force_override=always" in c.remediation and "blocked drivers" not in c.remediation and "unread_blacklist" not in c.evidence


def test_the_remedy_beside_another_word_that_does_not_count():
    c, _ = k6(["module_blacklist=nouveau", "sysctl.kernel.kexec-load-disabled=1"] + PROTECTED)
    assert len(c.evidence["not_counted"]) == 2 and c.evidence["unread_blacklist"] == ["nouveau"]
    assert c.remediation.startswith("The kernel reads only the last list of blocked drivers.") and c.remediation.endswith(C.REMOVE_OTHERS)


# --- a start on which tgos-keep-blacklist kept the names ------------------------------------------------------------------------------------------------------

def test_the_sign_on_the_pc_is_the_file_of_this_start(tmp_path, monkeypatch):
    modules = tmp_path / "modules"
    modules.write_text("e1000e 4096 0 - Live 0x0\nnova 4096 0 - Live 0x0\n")
    assert kept(f"module_blacklist=nouveau,nova,usb_storage {OURS}", tmp_path) == ["nouveau", "nova", "usb_storage"]
    file, built_in = tmp_path / "modprobe.d/00-tgos-module-blacklist.conf", ["usb_storage"]
    assert collectors.kept_drivers(built_in, file, modules) == ["nouveau"], "a driver that is loaded, or part of the kernel, is not blocked"
    assert collectors.kept_drivers(built_in, file, tmp_path / "none") == [], "nothing shows which drivers are loaded"
    assert collectors.kept_drivers(None, file, modules) == [], "nothing shows which drivers are part of the kernel"
    file.write_text("blacklist nouveau\ninstall nova_core /usr/bin/false\n")          # one line without the other is not what the program writes
    assert collectors.kept_drivers([], file, modules) == [] == collectors.kept_drivers([], tmp_path / "none", modules)
    assert collectors.kept_drivers.__defaults__ == ("/run/modprobe.d/00-tgos-module-blacklist.conf", "/proc/modules")
    monkeypatch.setattr(collectors, "built_in_drivers", lambda: ["psmouse"])
    monkeypatch.setattr(collectors, "kept_drivers", lambda built_in: ["nouveau"] if built_in == ["psmouse"] else None)
    context = collectors.collect_local_measured_boot(str(cs.VM / "eventlog.bin"), ima_path=str(tmp_path / "no-ima")).context
    assert context.kept_drivers == ["nouveau"] and context.built_in == ["psmouse"]


def test_the_drivers_that_are_part_of_the_kernel(tmp_path, monkeypatch):
    """The first lines are from the base's kernel 7.3.9-ogc1.1. /proc/modules writes "_" where a file's name has "-"."""
    (there := tmp_path / "modules.builtin").write_text("kernel/arch/x86/kernel/msr.ko\nkernel/drivers/usb/storage/usb-storage.ko\nkernel/drivers/input/mouse/psmouse.ko.xz\n")
    assert collectors.built_in_drivers(there) == ["msr", "psmouse", "usb_storage"]
    assert collectors.built_in_drivers(tmp_path / "none") is None
    (tmp_path / "empty").write_text("")
    assert collectors.built_in_drivers(tmp_path / "empty") is None, "a cut-off list says nothing about any driver"
    asked = []
    monkeypatch.setattr(collectors, "_read", lambda path: asked.append(str(path)))
    assert collectors.built_in_drivers() is None and asked == [f"/usr/lib/modules/{os.uname().release}/modules.builtin"]


@pytest.mark.parametrize("line, kept, says, command", [
    ("module_blacklist=usb_storage", [], False, False), ("module_blacklist=usb_storage,nouveau", ["nouveau"], True, False), ("module_blacklist=usb_storage,nouveau", [], False, True)],
    ids=["alone", "beside one that is kept blocked", "beside one that is not"])
def test_nobody_says_that_a_part_of_the_kernel_is_blocked(line, kept, says, command):
    """modprobe is never asked for a driver that is part of the kernel, and the kernel's own list does not stop it either."""
    c, v = judged([line] + PROTECTED, kept_drivers=kept, built_in=["psmouse", "usb_storage"])
    k = c["K-6"]
    assert k.status == C.WARN and "which no list of blocked drivers stops: usb_storage." in k.detail and C.PART_OF_THE_KERNEL in k.remediation and k.evidence["built_in"] == ["usb_storage"]
    assert (C.KEPT_BESIDE in k.remediation) == says and C.KEPT_BLOCKED not in k.remediation and ("--append=module_blacklist=" in k.remediation) == command and k.evidence.get("kept_blocked") is (says or (False if command else None))
    note = next(n for n in D.hides_nothing(D.model({"meta": {}, "checks": [x.to_dict() for x in c.values()], "verdict": v})).notes if n.code == "K-6")
    assert re.search(r"A list of blocked drivers can't stop a driver that's part of the kernel( \(the core of the system\))?: usb_storage\.$", note.text) and "technical words" not in note.said and "itself: usb" not in note.text
    assert ("TGOS blocks these itself: nouveau." in note.text) == says and bool(note.do) == command
    assert note.title == ("Two start options block drivers" if says else "Two start options block drivers, and only the last one counts" if command else "A start option can't block a driver")
    assert ("doesn't block: nouveau." in note.text) == ("doesn't block" in note.text) == command == note.title.endswith("and only the last one counts")
    assert note.text.count("the core of the system") == 1
    remote, _ = judged([line] + PROTECTED, "remote", built_in=["usb_storage"])
    assert "built_in" not in remote["K-6"].evidence and "part of the kernel" not in remote["K-6"].remediation


@pytest.mark.parametrize("file, words", [("lab/deploy-tgos.sh", r"--exclude='__pycache__' (src/tgos data/[^|]+) \|"), ("lab/edge-cases.py", r"tar -C /usr/lib/tgos --exclude=__pycache__ -c ([^|]+) \|")])
def test_a_copy_of_tgos_with_the_files_that_the_lab_installs_answers(tmp_path, file, words):
    """lab/deploy-tgos.sh, lab/edge-cases.py and packaging/dashboard/README.md name the files that `tgos` needs beside its package (a review found one that was not among them)."""
    named = re.search(words, (REPO / file).read_text())[1].split()
    readme = (REPO / "packaging/dashboard/README.md").read_text()
    for name in named:
        assert name in ("src", "src/tgos") or f"`{name}/`" in readme or f"`{name}`" in readme
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (shutil.copytree if (REPO / name).is_dir() else shutil.copy)(REPO / name, tmp_path / name)
    code = "from tgos.policy import checks, cmdline; print(checks.protected_words()[0], checks._one_blacklist(cmdline.parse('x module_blacklist=a module_blacklist=ryzen_smu'), False))"
    said = subprocess.run([sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {str(tmp_path / 'src')!r}); {code}"], capture_output=True, text=True, timeout=60)
    assert said.returncode == 0 and said.stdout.startswith("lockdown=integrity ") and "--append=module_blacklist=ryzen_smu,a" in said.stdout, said.stderr


def test_where_tgos_keeps_the_drivers_blocked_nothing_needs_to_be_done():
    line = ["module_blacklist=nouveau,nova_core"] + PROTECTED
    c, v = k6(line, kept_drivers=["nouveau", "nova_core"])
    assert c.status == C.WARN and v["state"] == "met" and c.remediation == C.KEPT_BLOCKED and c.evidence["kept_blocked"] is True
    c, _ = k6(line + ["sysctl.kernel.kexec-load-disabled=1"], kept_drivers=["nouveau", "nova_core"])
    assert c.remediation == C.KEPT_BLOCKED + C.REMOVE_OTHERS


@pytest.mark.parametrize("line, where, known", [
    (["module_blacklist=nouveau,nova_core"] + PROTECTED, "local", ["nouveau"]), (["module_blacklist=nouveau"] + PROTECTED, "local", None), (["module_blacklist=nouveau"] + PROTECTED, "remote", ["nouveau"]),
    (PROTECTED + ["module_blacklist=nouveau"], "local", ["ryzen_smu"])], ids=["not all of them", "no sign", "a verifier never hears it from the PC", "TGOS's own driver: modprobe does not stop root"])
def test_without_that_sign_it_gives_the_command(line, where, known):
    c, _ = k6(line, where, kept_drivers=known)
    assert "--append=module_blacklist=ryzen_smu,nouveau" in c.remediation and C.KEPT_BLOCKED not in c.remediation and c.evidence.get("kept_blocked") is (False if where == "local" else None)


@pytest.mark.parametrize("known", [None, ["nouveau"]])
def test_the_dashboard_only_asks_for_something_where_something_is_to_be_done(known):
    c, v = judged(["module_blacklist=nouveau"] + PROTECTED, kept_drivers=known)
    note = next(n for n in D.hides_nothing(D.model({"meta": {}, "checks": [x.to_dict() for x in c.values()], "verdict": v})).notes if n.code == "K-6")
    assert "nouveau" in note.text and "technical words" not in note.said
    if known:
        assert "TGOS blocks these itself: nouveau. You don't need to do anything about them." in note.text and not note.do
    else:
        assert "doesn't block: nouveau." in note.text and "`sudo rpm-ostree kargs --append=module_blacklist=ryzen_smu,nouveau`" in note.do
