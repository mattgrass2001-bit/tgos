"""Services of root that answer every program and ask nobody (KI-267, D-240): who may call ratbagd, when Waydroid's service runs, and the build's list of the names on the bus."""
import importlib.util
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
FILES, BUILD = REPO / "image/files", REPO / "image/build"
spec = importlib.util.spec_from_file_location("dbus_check", BUILD / "dbus-check.py")
dc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dc)
RATBAG = "org.freedesktop.ratbag1"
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
    ({RATBAG: RATBAGD}, ["a user in no group but their own may call Get, Set, SetActive, Commit of org.freedesktop.ratbag1", "a user at the console may call"]),
    ({"zz": '<policy group="games"><allow send_destination="org.freedesktop.ratbag1"/></policy>'}, ["a member of the group games may call Get, Set, SetActive, Commit of org.freedesktop.ratbag1"]),
    ({"zz": '<policy context="default"><allow send_destination="org.freedesktop.ratbag1" send_interface="org.freedesktop.DBus.Properties" send_member="Set"/></policy>'},
     ["a user in no group but their own may call Set of org.freedesktop.ratbag1", "a user at the console may call Set of"]),
    ({"zz": '<policy context="default"><allow own_prefix="org.freedesktop.ratbag1"/></policy>'}, ["a user in no group but their own may own org.freedesktop.ratbag1", "a user at the console may own"]),
    ({"zz": '<policy group="wheel"><deny send_destination="org.freedesktop.ratbag1" send_member="Commit"/></policy>'}, ["a member of wheel may not call Commit: ratbagd would stop working"]),
    ({"zz": '<policy context="mandatory"><deny own="org.freedesktop.ratbag1"/></policy>'}, ["root may not own org.freedesktop.ratbag1: ratbagd's service could not start"]),
], ids=["ratbagd's own file", "a group", "one call only", "the name", "not for the administrator", "not for root"])
def test_only_root_and_wheel_call_ratbagd(bus, files, says):
    found = dc.check(bus(**files))
    assert len(found) == len(says) and all(any(f.startswith(s) for f in found) for s in says), found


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
], ids=["root's alone", "open to all", "one call", "settings too", "reading a setting", "reading what there is", "closed again", "the administrator's programs", "at the console", "one service's own", "a prefix", "an interface",
        "listening", "signals", "one that was read"])
def test_the_build_stops_at_a_service_that_nobody_has_read(bus, policy, says):
    found = dc.check(bus(new=policy))
    assert not found if says is None else len(found) == 1 and found[0].startswith(says), found


def test_the_list_of_the_names_that_were_read():
    lines = [line for line in dc.ANSWERS.read_text().splitlines() if line and not line.startswith("#")]
    assert len(lines) == len(set(lines)) == 72 and all(re.fullmatch(r"(interface:)?[a-z]\w*(\.\w+)+", line) for line in lines)
    assert not dc.read_before() & {name for _, name, _ in dc.CLOSED}


def test_ratbagds_file_is_input_remappers_with_the_other_name():
    """One was tried with both programs that run the bus (E-154); the other differs from it in the name and in who may own it by its own file."""
    rules = lambda name: [(p.attrib, [(r.tag, r.attrib) for r in p]) for p in ET.parse(FILES / f"usr/share/dbus-1/system.d/{name}.conf").getroot().findall("policy")]
    assert rules(RATBAG) == eval(repr(rules("inputremapper.Control")).replace("inputremapper.Control", RATBAG))


def test_waydroids_service_waits_until_root_has_set_it_up():
    """The path is Waydroid 1.6.3's own (tools/__init__.py: args.work + "/waydroid.cfg"); its service calls itself set up only when this file is there."""
    text = (FILES / "usr/lib/systemd/system/waydroid-container.service.d/50-tgos-only-when-set-up.conf").read_text()
    assert [line for line in text.splitlines() if line and not line.startswith("#")] == ["[Unit]", "ConditionPathExists=/var/lib/waydroid/waydroid.cfg"]
