"""Services of root that answer every program and ask nobody (KI-267, D-240): who may call ratbagd and cardwired, when Waydroid's service runs, what its menu entry says, and the build's
list of the names on the bus."""
import importlib.util
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
FILES, BUILD = REPO / "image/files", REPO / "image/build"
spec = importlib.util.spec_from_file_location("dbus_check", BUILD / "dbus-check.py")
dc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dc)
RATBAG, CARDWIRE = "org.freedesktop.ratbag1", "org.opengamingcollective.cardwire"
OWN, ALLOW = '<policy user="root"><allow own="{0}"/></policy>', '<policy context="default"><allow send_destination="{0}"/></policy>'
# libratbag 0.18's own file, in short
RATBAGD = '<policy user="root"><allow own="org.freedesktop.ratbag1"/><allow send_destination="org.freedesktop.ratbag1"/></policy><policy context="default"><allow send_destination="org.freedesktop.ratbag1"/></policy>'


@pytest.fixture
def bus(tmp_path):
    """TGOS's own files for the bus, with the beginning of dbus's system.conf; more files are added by their names."""
    folder = tmp_path / "usr/share/dbus-1/system.d"
    folder.mkdir(parents=True)
    (tmp_path / "usr/share/dbus-1/system.conf").write_text(
        '<busconfig><policy context="default"><allow user="*"/><deny own="*"/><deny send_type="method_call"/><allow send_type="signal"/><allow send_requested_reply="true" send_type="method_return"/>'
        '<allow send_requested_reply="true" send_type="error"/><allow receive_type="method_call"/></policy><policy user="root"><allow send_type="method_call"/></policy><includedir>system.d</includedir></busconfig>')
    for f in (FILES / "usr/share/dbus-1/system.d").iterdir():
        (folder / f.name).write_text(f.read_text())

    def add(**files):
        for name, text in files.items():
            (folder / f"{name}.conf").write_text(f"<busconfig>{text}</busconfig>")
        return tmp_path
    return add


def test_tgos_files_pass(bus):
    assert dc.check(bus()) == []


@pytest.mark.parametrize("files, says", [
    ({RATBAG: RATBAGD}, ["a user in no group but their own may call Get, Set, SetActive, Commit, anything else of org.freedesktop.ratbag1", "a user at the console may call"]),
    ({"zz": '<policy group="games"><allow send_destination="org.freedesktop.ratbag1"/></policy>'}, ["a member of the group games may call Get, Set, SetActive, Commit, anything else of org.freedesktop.ratbag1"]),
    ({"zz": '<policy context="default"><allow send_destination="org.freedesktop.ratbag1" send_interface="org.freedesktop.DBus.Properties" send_member="Set"/></policy>'},
     ["a user in no group but their own may call Set of org.freedesktop.ratbag1", "a user at the console may call Set of"]),
    ({"zz": '<policy context="default"><allow own_prefix="org.freedesktop.ratbag1"/></policy>'}, ["a user in no group but their own may own org.freedesktop.ratbag1", "a user at the console may own"]),
    ({"zz": '<policy group="wheel"><deny send_destination="org.freedesktop.ratbag1" send_member="Commit"/></policy>'}, ["a member of wheel may not call Commit: ratbagd would stop working"]),
    ({"zz": '<policy context="default"><allow send_destination="org.freedesktop.ratbag1" send_interface="org.example.New"/></policy>'}, []),
    ({"zz": '<policy context="mandatory"><deny own="org.freedesktop.ratbag1"/></policy>'}, ["root may not own org.freedesktop.ratbag1: ratbagd's service could not start"]),
], ids=["ratbagd's own file", "a group", "one call only", "the name", "not for the administrator", "an interface that ratbagd does not have", "not for root"])
def test_only_root_and_wheel_call_ratbagd(bus, files, says):
    found = dc.check(bus(**files))
    assert len(found) == len(says) and all(any(f.startswith(s) for f in found) for s in says), found


READS = [("org.freedesktop.DBus.Properties", "Get"), ("org.freedesktop.DBus.Properties", "GetAll"), ("org.freedesktop.DBus.ObjectManager", "GetManagedObjects"), ("org.freedesktop.DBus.Introspectable", "Introspect"),
         (f"{CARDWIRE}.Manager", "Status"), (f"{CARDWIRE}.Debug", "GetPciDevices"), (f"{CARDWIRE}.Mode", "AvailableModes"), (f"{CARDWIRE}.Gpu", "GetDevice"), (f"{CARDWIRE}.Gpu", "PowerState")]


def test_everybody_reads_the_graphics_cards_and_only_root_and_wheel_change_something(bus):
    """`cardwire list`, which Bazzite's start of Steam runs, reads; the rest of cardwired's calls are 0.12.4's own (its description of itself)."""
    pols = dc.policies(bus())
    calls = next(calls for _, name, calls in dc.CLOSED if name == CARDWIRE)
    for caller in dc.callers(pols):
        rules = dc.ordered(pols, caller)
        may = lambda name, interface, member: dc.decide(rules, lambda r: dc.fits_send(r, (name, interface, member, dc.CARD)))
        assert all(may(CARDWIRE, *read) for read in READS) and not any(may(CARDWIRE, interface, member) for _, interface, member, _ in calls), caller.what
        assert may("net.hadess.SwitcherooControl", "org.freedesktop.DBus.Properties", "Get")


@pytest.mark.parametrize("policy, may", [
    (f'<policy context="default"><allow send_destination="{CARDWIRE}"/></policy>', "Set, SaveToFile, SetAppPolicy, RequestProcessAccess, RefreshGpu, Lsof, anything else"),
    (f'<policy context="default"><allow send_destination="{CARDWIRE}" send_interface="org.freedesktop.DBus.Properties"/></policy>', "Set"),
    (f'<policy context="default"><allow send_destination="{CARDWIRE}" send_interface="{CARDWIRE}.SmartPolicy"/></policy>', "SetAppPolicy, RequestProcessAccess"),
], ids=["cardwired's own file", "its settings", "one interface"])
def test_the_build_stops_when_another_file_opens_cardwired_again(bus, policy, may):
    assert dc.check(bus(zz=policy)) == [f"{who} may call {may} of {CARDWIRE}" for who in ("a user in no group but their own", "a user at the console")]


@pytest.mark.parametrize("name", [RATBAG, CARDWIRE])
def test_tgos_files_close_what_a_file_before_them_opens(bus, name):
    assert dc.check(bus(aa=ALLOW.format(name))) == []


def test_a_closed_name_whose_file_is_gone_is_a_name_like_every_other(bus, tmp_path):
    root = bus(new=ALLOW.format(RATBAG))
    (root / f"usr/share/dbus-1/system.d/{RATBAG}.conf").unlink()
    found = dc.check(root)
    assert len(found) == 1 and found[0].startswith(RATBAG + NEW), found


NEW = " answers programs without root, and nobody has read who decides"


@pytest.mark.parametrize("policy, says", [
    (OWN.format("org.example.New"), None),
    (OWN.format("org.example.New") + ALLOW.format("org.example.New"), "org.example.New" + NEW),
    ('<policy context="default"><allow send_destination="org.example.New" send_interface="org.example.New" send_member="Install"/></policy>', "org.example.New" + NEW),
    ('<policy context="default"><allow send_destination="org.example.New" send_interface="org.freedesktop.DBus.Properties"/></policy>', "org.example.New" + NEW),
    ('<policy context="default"><allow send_destination="org.example.New" send_interface="org.freedesktop.DBus.Properties" send_member="Get"/></policy>', None),
    ('<policy context="default"><allow send_destination="org.example.New" send_interface="org.freedesktop.DBus.Introspectable"/></policy>', None),
    (ALLOW.format("org.example.New") + '<policy context="mandatory"><deny send_destination="org.example.New"/></policy>', None),
    ('<policy group="wheel"><allow send_destination="org.example.New"/></policy>', "org.example.New" + NEW),
    ('<policy at_console="true"><allow send_destination="org.example.New"/></policy>', "org.example.New" + NEW),
    ('<policy user="geoclue"><allow send_destination="org.example.New"/></policy>', None),
    ('<policy context="default"><allow send_destination_prefix="org.example"/></policy>', "org.example" + NEW),
    ('<policy context="default"><allow send_interface="org.example.New"/></policy>', "interface:org.example.New" + NEW),
    ('<policy context="default"><allow receive_sender="org.example.New"/></policy>', None),
    ('<policy context="default"><allow send_destination="org.example.New" send_type="signal"/></policy>', None),
    (ALLOW.format("org.bluez"), None),
    ('<policy context="default"><allow send_type="method_call"/></policy>', 'every name (send_type="method_call")' + NEW),
    ('<policy context="default"><allow send_path="/org/example/New"/></policy>', 'every name (send_path="/org/example/New")' + NEW),
    ('<policy context="default"><allow send_destination="*" send_path="/org/example/New"/></policy>', 'every name (send_destination="*" send_path="/org/example/New")' + NEW),
    ('<policy context="default"><allow send_destination="org.example.New" send_requested_reply="true"/></policy>', "org.example.New" + NEW),
    ('<policy context="default"><allow send_requested_reply="true" send_type="method_return"/></policy>', None),
    ('<policy context="default"><allow send_destination="org.example.New" min_fds="1"/></policy>', "org.example.New" + NEW),
    (ALLOW.format("org.example.New") + '<policy context="mandatory"><deny send_destination="org.example.New" eavesdrop="true"/></policy>', "org.example.New" + NEW),
    (ALLOW.format("org.example.New") + '<policy context="mandatory"><deny send_destination="org.example.New" max_fds="0"/></policy>', "org.example.New" + NEW),
    (ALLOW.format("org.example.New") + '<policy context="mandatory"><deny send_destination_prefix="org.example"/></policy>', "org.example.New" + NEW),
    (ALLOW.format("org.example.New") + '<policy context="mandatory"><deny send_destination="org.example.New" send_error="org.example.No"/></policy>', "org.example.New" + NEW),
    ('<policy context="default"><allow send_destination_prefix="org.example"/><deny send_destination="org.example"/></policy>', "org.example" + NEW),
    ('<policy group="users"><allow send_destination="org.example.New"/></policy>', "org.example.New" + NEW),
    ('<policy user="1000"><allow send_destination="org.example.New"/></policy>', "org.example.New" + NEW),
    ('<policy user="990"><allow send_destination="org.example.New"/></policy>', None),
    ('<policy context="default"><allow send_destination_prefix="org.bluez"/></policy>', None),
], ids=["root's alone", "open to all", "one call", "settings too", "reading a setting", "reading what there is", "closed again", "the administrator's programs", "at the console", "one service's own", "a prefix", "an interface",
        "listening", "signals", "one that was read", "every call", "a path of every name", "a path of every name, said so", "called a reply", "replies", "calls with a file", "closed for listeners only", "closed for calls without a file only",
        "closed in words that the bus does not know", "closed for errors only", "a prefix without its first name", "a group", "a person's number", "a service's number", "a prefix that was read"])
def test_the_build_stops_at_a_service_that_nobody_has_read(bus, policy, says):
    found = [line for line in dc.check(bus(new=policy)) if NEW in line or says is None]             # (a rule for every name opens input-remapper's again, too)
    assert not found if says is None else len(found) == 1 and found[0].startswith(says), found


MACHINE = "org.freedesktop.machine1"
# systemd 262's own files for the four, in short: (name, call)
SYSTEMDS = ('<policy user="root"><allow own="{0}"/><allow send_destination="{0}"/></policy><policy context="default"><deny send_destination="{0}"/>'
            '<allow send_destination="{0}" send_interface="{0}.Manager" send_member="{1}"/></policy>')
ORDINARY = ("a user in no group but their own", "a user at the console", "a member of wheel")


FOR_ROOT = [(MACHINE, "ListMachines", "RegisterMachine"), ("org.freedesktop.import1", "ListTransfers", "PullTar"), ("org.freedesktop.portable1", "ListImages", "AttachImage"), ("org.freedesktop.sysupdate1", "ListTargets", "Install")]


@pytest.mark.parametrize("name, listed, other", FOR_ROOT, ids=lambda x: x.rsplit(".", 1)[-1])
@pytest.mark.parametrize("file, text, says", [
    ("", SYSTEMDS.replace("{1}", "{listed}"), [*(f"{who} may call {{listed}} of {{0}}" for who in ORDINARY), "{0} answers programs without root"]),
    ("", SYSTEMDS.replace("{1}", "{other}"), ["{0} answers programs without root"]),
    ("zz", '<policy group="wheel"><allow send_destination="{0}"/></policy>', ["a member of wheel may call {listed}, Get, anything else of {0}", "{0} answers programs without root"]),
    ("zz", '<policy group="wheel"><allow own="{0}"/></policy>', ["a member of wheel may own {0}"]),
    ("zz", '<policy context="mandatory"><deny send_destination="{0}"/></policy>', ["root may not call {listed}", "root may not call Get", "root may not call anything else"]),
], ids=["systemd's own file", "systemd's own file, another call", "the administrator's group", "the name for the group", "not for root"])
def test_only_root_calls_systemds_services_for_images(bus, file, text, says, name, listed, other):
    """KI-311, D-263: the group wheel may not either, because the owner's programs belong to it."""
    fill = lambda x: x.format(name, listed=listed, other=other)
    found = dc.check(bus(**{file or name: fill(text)}))
    assert len(found) == len(says) and all(any(f.startswith(fill(s)) for f in found) for s in says), found


def test_the_list_of_the_names_that_were_read():
    lines = [line for line in dc.ANSWERS.read_text().splitlines() if line and not line.startswith("#")]
    assert len(lines) == len(set(lines)) == 67 and all(re.fullmatch(r"(interface:)?[a-z]\w*(\.\w+)+", line) for line in lines)
    assert not dc.read_before() & {name for _, name, _ in dc.CLOSED}


def test_ratbagds_file_is_input_remappers_with_the_other_name():
    """One was tried with both programs that run the bus (E-154); the other differs from it in the name and in who may own it by its own file."""
    rules = lambda name: [(p.attrib, [(r.tag, r.attrib) for r in p]) for p in ET.parse(FILES / f"usr/share/dbus-1/system.d/{name}.conf").getroot().findall("policy")]
    assert rules(RATBAG) == eval(repr(rules("inputremapper.Control")).replace("inputremapper.Control", RATBAG))


def test_waydroids_service_waits_until_root_has_set_it_up():
    """The path is Waydroid 1.6.3's own (tools/__init__.py: args.work + "/waydroid.cfg"); its service calls itself set up only when this file is there."""
    text = (FILES / "usr/lib/systemd/system/waydroid-container.service.d/50-tgos-only-when-set-up.conf").read_text()
    assert [line for line in text.splitlines() if line and not line.startswith("#")] == ["[Unit]", "ConditionPathExists=/var/lib/waydroid/waydroid.cfg"]


# What image/build/waydroid-menu.py reads of the base (Waydroid 1.6.3 and Bazzite 45.20261221), in short
WAYDROID = {
    "usr/share/applications/Waydroid.desktop": "[Desktop Entry]\nName=Waydroid\nExec=waydroid\nActions=stop;initialize;\n\n[Desktop Action stop]\nExec=waydroid session stop\n\n"
                                               "[Desktop Action initialize]\nExec=waydroid init --client\n",
    "usr/lib/systemd/system/waydroid-container.service": "[Service]\nBusName=id.waydro.Container\nExecStart=/usr/bin/waydroid container start\n",
    "usr/lib/waydroid/tools/config/__init__.py": 'defaults = {\n    "work": "/var/lib/waydroid",\n}\n',
    "usr/lib/waydroid/tools/__init__.py": 'def main():\n    args.config = args.work + "/waydroid.cfg"\n',
    "usr/share/ublue-os/just/82-bazzite-waydroid.just": "configure-waydroid ACTION=\"\":\n      sudo waydroid init -c 'https://ota.waydro.id/system'\n",
}


def menu(root, **changed):
    for name, text in WAYDROID.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(changed.get(Path(name).name.split(".")[0] if not name.endswith("__init__.py") else name.split("/")[-2], text))
    return subprocess.run([sys.executable, "-I", BUILD / "waydroid-menu.py", "--root", root], capture_output=True, text=True)


def test_waydroids_menu_entry_goes_through_tgos(tmp_path):
    done = menu(tmp_path)
    assert done.returncode == 0, done.stderr
    entry = (tmp_path / "usr/share/applications/Waydroid.desktop").read_text()
    assert re.findall("^Exec=(.*)$", entry, re.M) == ["/usr/libexec/tgos/tgos-waydroid", "waydroid session stop", "/usr/libexec/tgos/tgos-waydroid init --client"]
    assert 'python3 "$CTX/image/build/waydroid-menu.py"\n' in (BUILD / "build.sh").read_text()


@pytest.mark.parametrize("changed, says", [
    ({"Waydroid": "[Desktop Entry]\nExec=waydroid show-full-ui\n"}, 'does not have the one line "Exec=waydroid"'),
    ({"Waydroid": "[Desktop Entry]\nExec=waydroid\n"}, 'does not have the one line "Exec=waydroid init --client"'),
    ({"waydroid-container": "[Service]\nBusName=id.waydro.Container\nExecStart=/usr/bin/waydroidd\n"}, "the service of the name that TGOS's drop-in is for"),
    ({"waydroid-container": "[Service]\nBusName=id.waydro.Box\nExecStart=/usr/bin/waydroid container start\n"}, "its name on the bus"),
    ({"config": 'defaults = {\n    "work": "/var/lib/android",\n}\n'}, "the folder of its settings"),
    ({"tools": 'def main():\n    args.config = args.work + "/waydroid.toml"\n'}, "the file of its settings"),
    ({"82-bazzite-waydroid": "configure-waydroid:\n  waydroid init --client\n"}, "the set-up by root"),
], ids=["another entry", "no first set-up", "another service", "another name", "another folder", "another file", "another recipe"])
def test_a_base_with_another_waydroid_stops_the_build(tmp_path, changed, says):
    done = menu(tmp_path, **changed)
    assert done.returncode == 1 and says in done.stderr, done.stderr
    assert "tgos-waydroid" not in (tmp_path / "usr/share/applications/Waydroid.desktop").read_text()


@pytest.mark.parametrize("args, there, runs", [([], False, "kdialog --title Waydroid"), (["init", "--client"], False, "kdialog --title Waydroid"), ([], True, "waydroid "), (["init", "--client"], True, "waydroid init --client")],
                         ids=["not set up", "its first set-up", "set up", "set up again"])
def test_the_menu_entry_says_how_to_set_waydroid_up(tmp_path, args, there, runs):
    text = (FILES / "usr/libexec/tgos/tgos-waydroid").read_text()
    settings = tmp_path / "waydroid.cfg"
    assert text.count("/var/lib/waydroid/waydroid.cfg") == 1 and os.access(FILES / "usr/libexec/tgos/tgos-waydroid", os.X_OK)
    if there:
        settings.touch()
    for program in ("kdialog", "waydroid"):
        (tmp_path / program).write_text('#!/bin/sh\necho "${0##*/} $*"\n')
        (tmp_path / program).chmod(0o755)
    done = subprocess.run(["bash", "-c", text.replace("/var/lib/waydroid/waydroid.cfg", str(settings)), "tgos-waydroid", *args], capture_output=True, text=True, env={"PATH": f"{tmp_path}:{os.environ['PATH']}"})
    assert done.returncode == 0 and done.stdout.startswith(runs) and ("ujust configure-waydroid init" in done.stdout) != there, done
