"""The window "Add Bluetooth Device" (packaging/look/files/usr/libexec/tgos/add-bluetooth-device, D-560). Its own steps are real; GTK is a stand-in, and BlueZ's answers are given by the test. The lab case
a-bluetooth-device-is-added opens the real window on a desktop, with lab/bluetooth-stand-in.py in the place of BlueZ."""
import importlib.machinery
import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock

import pytest

from test_look import icons    # noqa: F401  (a fixture)

LOOK = Path(__file__).parents[1] / "packaging/look"
PROGRAM = LOOK / "files/usr/libexec/tgos/add-bluetooth-device"
ADAPTER, DEVICE = "org.bluez.Adapter1", "org.bluez.Device1"
HCI = "/org/bluez/hci0"


def load():
    loader = importlib.machinery.SourceFileLoader("add_bluetooth_device", str(PROGRAM))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


bluetooth = load()


def device(name="Harbor Pad", kind="input-gaming", **more):
    return {DEVICE: {"Name": name, "Icon": kind, "Adapter": HCI, "RSSI": -50, "Paired": False, "Connected": False, "Blocked": False} | more}


# --- what only thinks
def test_the_list_holds_what_can_be_added_and_games_come_first():
    things = {HCI: {ADAPTER: {"Powered": True}}, "/phone": device("Phone", "phone"), "/pad": device(), "/half": device(Connected=True), "/not": device(Blocked=True), "/nameless": device(""),
              "/away": {DEVICE: {k: x for k, x in device(Paired=True)[DEVICE].items() if k != "RSSI"}}, "/other": device(Adapter="/org/bluez/hci1"), "/again": device("Pad from before", Paired=True)}
    known = {}
    assert bluetooth.near(things, known) == ["/pad", "/again", "/phone"]
    things["/late"] = device("A pad that came late")
    assert bluetooth.near(things, known) == ["/pad", "/again", "/late", "/phone"], "what is there already keeps its order"


def test_what_is_connected_keeps_its_line_and_what_was_so_before_stands_last():
    things = {HCI: {ADAPTER: {"Powered": True}}, "/mouse": device("Mouse", "input-mouse", Paired=True, Connected=True), "/pad": device(), "/phone": device("Phone", "phone")}
    known = {}
    assert bluetooth.near(things, known) == ["/pad", "/phone", "/mouse"]
    things["/pad"][DEVICE] |= {"Paired": True, "Connected": True}
    del things["/pad"][DEVICE]["RSSI"]
    assert bluetooth.near(things, known) == ["/pad", "/phone", "/mouse"], "a controller that connects by itself doesn't vanish"


def test_two_adapters_give_one_line_and_the_one_that_hears_it_best():
    at = "/dev_02"
    other = "/org/bluez/hci1"
    things = {HCI: {ADAPTER: {"Powered": True}}, other: {ADAPTER: {"Powered": True}}, HCI + at: device(RSSI=-90), other + at: device(Adapter=other, RSSI=-50), other + "/dev_03": device("Far Pad", Adapter=other)}
    assert bluetooth.near(things, {}) == [other + at, other + "/dev_03"], "and one that only the stick hears is there"
    things[HCI + at][DEVICE]["Paired"] = True
    assert bluetooth.near(things, {})[0] == HCI + at, "where it is paired already goes first"
    things[other][ADAPTER]["Powered"] = False
    assert bluetooth.near(things, {}) == [HCI + at]


def test_headphones_that_answer_twice_have_one_line():
    things = {HCI: {ADAPTER: {"Powered": True}}, "/le": device("LE_WH-1000XM5", "")}
    assert bluetooth.near(things, {}) == ["/le"], "alone it stays"
    assert bluetooth.near(things | {"/ears": device("WH-1000XM5", "audio-headset")}, {}) == ["/ears"]


def test_a_pc_with_an_adapter_and_without_the_service_is_told_apart(tmp_path):
    assert bluetooth.missing(str(tmp_path / "none")) == bluetooth.missing(str(tmp_path)) == "none"
    (tmp_path / "hci0").mkdir()
    assert bluetooth.missing(str(tmp_path)) == "stopped" and "bluetooth.service" in bluetooth.PAGES["stopped"][2] and bluetooth.START_IT.endswith("bluetooth")


def test_only_adapters_that_are_on_listen():
    things = {"/a": {ADAPTER: {"Powered": False}}, "/b": {ADAPTER: {"Powered": True}}, "/c": device()}
    assert bluetooth.adapters({}) == [] and bluetooth.adapters(things) == ["/b"] and bluetooth.adapters(things, False) == ["/a", "/b"]


def test_an_old_device_gets_the_pin_that_it_has():
    assert bluetooth.pin_for("audio-headset", False) == ("known", "0000") and bluetooth.pin_for("audio-headset", True) == ("ask", "") == bluetooth.pin_for("", False)
    how, pin = bluetooth.pin_for("input-keyboard", False)
    assert how == "type" and len(pin) == 6 and pin.isdecimal()


def test_every_sign_of_the_window_is_drawn_here(icons):    # noqa: F811
    drawn = {p.stem.removesuffix("-symbolic") for p in (icons / "TGOS").rglob("*.svg")}
    asked = {name.removesuffix("-symbolic") for name in [bluetooth.sign(k) for k in (*bluetooth.KINDS, *bluetooth.OTHERS, "")] + [page[0] for page in bluetooth.PAGES.values()]}
    assert asked - drawn == set()


def test_kdes_two_buttons_lead_to_this_window():
    entry = (LOOK / "files/usr/share/applications/org.kde.bluedevilwizard.desktop").read_text()
    assert "\nExec=/usr/libexec/tgos/add-bluetooth-device\n" in entry and "\nNoDisplay=true\n" in entry and bluetooth.APP == "org.kde.bluedevilwizard"
    command = LOOK / "files/usr/bin/bluedevil-wizard"
    assert command.is_symlink() and command.resolve() == PROGRAM and ".resolve().with_name(name)" in PROGRAM.read_text()         # started by that name it still finds the file beside it


# --- the window
@pytest.fixture
def window(monkeypatch):
    """The program, open and with one gamepad near. SHOWN is the page in sight, CALLS what it asked of BlueZ and nobody has answered."""
    w = SimpleNamespace(shown=[], calls=[], timers={}, sets=[])

    class Application:
        def __init__(self, **_):
            self.actions, w.app = {}, self

        def run(self, _):
            return 0

        def add_action(self, action):
            self.actions[action.name] = action

        def lookup_action(self, name):
            return self.actions[name]

    class Action:
        def __init__(self, name):
            self.name = name

        @classmethod
        def new(cls, name, _):
            return cls(name)

        def connect(self, _, what):
            self.press = lambda: what(self, None)

        def set_enabled(self, on):
            self.enabled = on

    class Variant:
        def __init__(self, kind, value):
            self.kind, self.value = kind, value

        def unpack(self):
            plain = lambda x: x.unpack() if isinstance(x, Variant) else type(x)(plain(y) for y in x) if isinstance(x, (tuple, list)) else {k: plain(y) for k, y in x.items()} if isinstance(x, dict) else x
            return plain(self.value)

    def later(wait, what, *_):
        w.timers[n := len(w.timers) + 1] = what
        return n

    class DBusError(Exception):
        def __init__(self, name):
            super().__init__(name)
            self.message = name

    gio, glib = MagicMock(), MagicMock()
    glib.Error, glib.Variant, glib.timeout_add, glib.timeout_add_seconds, glib.source_remove = DBusError, Variant, later, later, lambda n: w.timers.pop(n)
    gio.SimpleAction, gio.DBusError.get_remote_error = Action, lambda error: error.message
    bus = gio.bus_get_sync.return_value
    bus.call.side_effect = lambda _name, path, interface, method, values, _type, _flags, _time, _cancel, ended: w.calls.append(SimpleNamespace(path=path, method=method, values=values and values.unpack(), ended=ended))
    adw, gtk = MagicMock(), MagicMock()
    adw.Application, gtk.Button = Application, type("Button", (MagicMock,), {})
    adw.ActionRow.return_value.get_index.return_value = 0
    repository = ModuleType("gi.repository")
    for name, part in {"Adw": adw, "Gdk": MagicMock(), "Gio": gio, "GLib": glib, "Gtk": gtk}.items():
        setattr(repository, name, part)
    small = MagicMock()
    small.SIZE = (460, 380)
    small.page.side_effect = lambda icon, title, text, main, other, *middle: (MagicMock(said=(title, text, main, other)), None)
    monkeypatch.setitem(sys.modules, "gi", ModuleType("gi"))
    monkeypatch.setitem(sys.modules, "gi.repository", repository)
    monkeypatch.setattr(bluetooth, "beside", lambda _: small)
    monkeypatch.setattr(bluetooth, "let_the_radio_on", lambda: w.sets.append("radio"))
    monkeypatch.setattr(bluetooth, "missing", lambda: "none")
    bluetooth.main()
    app = w.app

    def answer(method, value=None, error=""):
        """BlueZ answers the oldest call of METHOD, and the program takes its next step."""
        call = next(c for c in w.calls if c.method == method)
        w.calls.remove(call)

        def finish(_):
            if error:
                raise DBusError("org.bluez.Error." + error)
            return Variant("", (value,))
        call.ended(SimpleNamespace(call_finish=finish), None)
        return call

    def ask(method, path, *values):
        w.reply = MagicMock()
        app.asked(None, None, None, None, method, Variant("", (path, *values)), w.reply)
        return w.reply

    def signal(name, *values):
        app.came_or_went(None, None, None, None, name, Variant("", values))

    w.answer, w.ask, w.signal, w.methods = answer, ask, signal, lambda: [c.method for c in w.calls]
    w.page = lambda: app.shown
    w.said = lambda: app.pages.add_named.call_args_list[-1].args[0].said
    w.press = lambda name: app.actions[name].press()
    app.do_activate()
    app.is_there()
    w.things = {HCI: {ADAPTER: {"Powered": True}}, "/pad": device(), "/keys": device("Lab Keyboard", "input-keyboard"), "/ears": device("Old Headset", "audio-headset")}
    return w


def begins(w, **changes):
    w.things.update(changes.get("things", {}))
    w.answer("GetManagedObjects", w.things)
    return w.app


def test_a_gamepad_is_added_with_one_press(window):
    app = begins(window)
    assert window.page() == "list" and "StartDiscovery" in window.methods()
    app.choose("/pad")
    assert "StopDiscovery" in window.methods() and "Pair" in window.methods()
    app.choose("/keys")
    assert window.methods().count("Pair") == 1, "one at a time"
    window.answer("Pair")
    trusted = window.answer("Set")
    assert trusted.path == "/pad" and trusted.values == (DEVICE, "Trusted", True), "it connects by itself from now on"
    window.answer("Connect")
    assert window.page() == "done" and window.said()[0] == "Harbor Pad is connected" and app.chosen is None


def test_it_is_added_even_when_it_does_not_connect_at_once(window):
    app = begins(window)
    app.choose("/pad")
    window.answer("Pair")
    window.answer("Connect", error="Failed")
    title, text, main, other = window.said()
    assert title == "Harbor Pad is paired, but not connected" and "by itself" not in text and main == ("Connect", "connect") and other[0] == "Done"
    window.things["/pad"][DEVICE]["Paired"] = True
    app.things["/pad"][DEVICE] |= {"Paired": True}
    app.things["/pad"][DEVICE].pop("RSSI")
    window.press("connect")
    assert window.page() == "list" and app.chosen == "/pad" and "pad" in app.rows, "its line turns again, although nothing hears it now"
    window.answer("Connect", error="Failed: br-connection-busy")
    title, text, main, other = window.said()
    assert title == "Harbor Pad didn't connect" and main == ("Try Again", "connect") and other[0] == "Cancel", "one that isn't heard would be lost, so nobody is asked to pair it again"
    window.press("connect")
    window.answer("Connect")
    assert window.said()[0] == "Harbor Pad is connected"


@pytest.mark.parametrize("error, says", [("AuthenticationFailed", "The code didn't match"), ("ConnectionAttemptFailed", "It didn't answer"), ("Failed", "It didn't answer")])
def test_a_pairing_that_fails_says_why(window, error, says):
    app = begins(window)
    app.choose("/pad")
    window.answer("Pair", error=error)
    title, text, main, other = window.said()
    assert title == "Couldn't add Harbor Pad" and text.startswith(says) and main[0] == "Try Again" and other[0] == "Cancel" and app.chosen is None


def test_only_the_chosen_device_gets_an_answer(window):
    """Anybody near can ask a PC for a pairing. This window answers only for the device that somebody has pressed here."""
    app = begins(window)
    for method, values in (("RequestConfirmation", (123456,)), ("RequestAuthorization", ()), ("AuthorizeService", ("0000110b",)), ("RequestPinCode", ()), ("RequestPasskey", ())):
        reply = window.ask(method, "/pad", *values)
        reply.return_dbus_error.assert_called_once()
        reply.return_value.assert_not_called()
    app.choose("/pad")
    window.ask("RequestConfirmation", "/keys", 123456).return_dbus_error.assert_called_once()
    assert window.page() == "list"


def test_a_code_is_compared_before_it_counts(window):
    app = begins(window)
    app.choose("/pad")
    reply = window.ask("RequestConfirmation", "/pad", 1234)
    assert window.page() == "code" and window.said()[0] == "Do the codes match?" and window.said()[2] == ("Pair", "yes")
    reply.return_value.assert_not_called()
    window.press("yes")
    reply.return_value.assert_called_once_with(None)
    assert window.page() == "list" and app.chosen == "/pad", "its line turns until the device has answered too"


def test_who_cancels_at_the_code_pairs_with_nothing(window):
    app = begins(window)
    app.choose("/pad")
    pair = next(c for c in window.calls if c.method == "Pair")
    reply = window.ask("RequestConfirmation", "/pad", 1234)
    window.press("no")
    reply.return_dbus_error.assert_called_once()
    reply.return_value.assert_not_called()
    assert "CancelPairing" in window.methods() and window.page() == "list" and app.chosen is None
    pair.ended(SimpleNamespace(call_finish=lambda _: None), None)
    assert window.page() == "list" and "Connect" not in window.methods(), "an answer that comes late counts for nothing"


def test_a_window_that_is_closed_meanwhile_tells_the_device(window):
    app = begins(window)
    app.choose("/pad")
    reply = window.ask("RequestConfirmation", "/pad", 1234)
    app.closing(None)
    reply.return_dbus_error.assert_called_once()
    assert "CancelPairing" in window.methods()


def test_a_keyboard_gets_a_code_to_type(window):
    app = begins(window)
    app.choose("/keys")
    reply = window.ask("RequestPinCode", "/keys")
    pin = reply.return_value.call_args.args[0].unpack()[0]
    assert len(pin) == 6 and window.said()[:2] == ("Type this code", "Type it on Lab Keyboard, then press Enter there.") and window.said()[2] is None
    window.ask("DisplayPasskey", "/keys", 42, 0).return_value.assert_called_once_with(None)


def test_an_old_headset_is_tried_with_0000_and_then_somebody_is_asked(window):
    app = begins(window)
    app.choose("/ears")
    assert window.ask("RequestPinCode", "/ears").return_value.call_args.args[0].unpack() == ("0000",) and window.page() == "list"
    window.answer("Pair", error="AuthenticationFailed")
    assert "Pair" in window.methods() and window.page() == "list"
    reply = window.ask("RequestPinCode", "/ears")
    assert window.said()[0] == "Enter the PIN"
    for typed, sent in ("", 0), ("  ", 0), ("1234", 1):
        app.entry.get_text.return_value = typed
        window.press("send")
        assert reply.return_value.call_count == sent
    assert reply.return_value.call_args.args[0].unpack() == ("1234",)
    window.answer("Pair", error="AuthenticationFailed")
    assert window.page() == "failed", "it is asked once, not forever"


def test_a_code_of_digits_takes_digits(window):
    app = begins(window)
    app.choose("/pad")
    reply = window.ask("RequestPasskey", "/pad")
    for typed, sent in ("abc", 0), ("-12", 0), ("1234567", 0), ("012345", 1):
        app.entry.get_text.return_value = typed
        window.press("send")
        assert reply.return_value.call_count == sent, typed
    assert reply.return_value.call_args.args[0].unpack() == (12345,)


@pytest.mark.parametrize("error", ["InProgress", "Failed: br-connection-page-timeout", "Failed", "NotReady", "ConnectionAttemptFailed"])
def test_a_device_that_does_not_answer_stays_paired(error, window):
    """Its key is the only thing that is needed to reach it again: a mouse that is out of reach for a moment, or that BlueZ is connecting already, doesn't lose it."""
    app = begins(window, things={"/pad": device(Paired=True)})
    app.choose("/pad")
    window.answer("Connect", error=error)
    assert "RemoveDevice" not in window.methods() and window.page() == "failed" and app.chosen is None


def test_a_device_that_was_connected_by_itself_meanwhile_is_ready(window):
    app = begins(window, things={"/pad": device(Paired=True)})
    app.choose("/pad")
    app.changed(None, None, "/pad", None, None, SimpleNamespace(unpack=lambda: (DEVICE, {"Connected": True}, [])))
    window.answer("Connect", error="AlreadyConnected")
    assert "RemoveDevice" not in window.methods() and "failed" not in window.shown


def test_a_device_that_was_paired_with_another_pc_since_is_paired_anew(window):
    app = begins(window, things={"/pad": device(Paired=True)})
    app.choose("/pad")
    window.answer("Connect", error="Failed: br-connection-key-missing")
    assert window.answer("RemoveDevice").values == ("/pad",) and "Pair" not in window.methods()
    window.signal("InterfacesRemoved", "/pad", [DEVICE])
    assert app.chosen == "/pad" and "pad" in app.rows, "its line stays"
    window.signal("InterfacesAdded", "/pad", device())
    assert "Pair" in window.methods() and not window.timers


@pytest.mark.parametrize("error", ["Failed: le-connection-abort-by-local", "Failed: br-connection-canceled"])
def test_a_controller_that_was_paired_with_windows_since_can_be_paired_again(error, window):
    """BlueZ has no word of its own for a low-energy device whose key is gone. So a person decides, and nothing is forgotten before."""
    app = begins(window, things={"/pad": device(Paired=True)})
    app.choose("/pad")
    window.answer("Connect", error=error)
    title, text, main, other = window.said()
    assert title == "Harbor Pad didn't connect" and main == ("Try Again", "connect") and other == ("Pair Again", "anew") and "RemoveDevice" not in window.methods()
    window.press("anew")
    assert window.answer("RemoveDevice").values == ("/pad",) and app.chosen == "/pad" and window.page() == "list"
    window.signal("InterfacesRemoved", "/pad", [DEVICE])
    window.signal("InterfacesAdded", "/pad", device())
    window.answer("Pair")
    window.answer("Connect")
    assert window.said()[0] == "Harbor Pad is connected" and not window.timers


def test_a_device_that_is_gone_from_bluez_is_not_asked_again(window):
    app = begins(window, things={"/pad": device(Paired=True)})
    app.choose("/pad")
    window.answer("Connect", error="Failed: le-connection-abort-by-local")
    window.signal("InterfacesRemoved", "/pad", [DEVICE])
    window.press("anew")
    assert window.page() == "list" and app.chosen is None and "RemoveDevice" not in window.methods() and not window.timers


def test_the_wait_for_a_device_has_a_way_out(window):
    app = begins(window)
    app.choose("/pad")
    app.cancel.set_visible.assert_called_with(True)
    window.press("no")
    app.cancel.set_visible.assert_called_with(False)
    assert "CancelPairing" in window.methods() and window.page() == "list" and app.chosen is None
    app.choose("/ears")
    window.signal("InterfacesRemoved", "/ears", [DEVICE])
    assert window.page() == "failed" and app.chosen is None, "and it ends by itself when the device is gone"


def test_every_adapter_listens_and_a_refused_search_is_begun_again(window):
    second = "/org/bluez/hci1"
    app = begins(window, things={second: {ADAPTER: {"Powered": True}}})
    assert [c.path for c in window.calls if c.method == "StartDiscovery"] == [HCI, second]
    window.answer("StartDiscovery", error="InProgress")
    window.answer("StartDiscovery")
    (soon,) = window.timers.values()
    assert not soon() and [c.path for c in window.calls if c.method == "StartDiscovery"] == [HCI], "the one that was refused, and only that one"
    window.answer("StartDiscovery")
    app.choose("/pad")
    assert sorted(c.path for c in window.calls if c.method == "StopDiscovery") == [HCI, second]
    window.signal("InterfacesRemoved", second, [ADAPTER])
    assert app.chosen == "/pad" and window.page() == "list", "a stick that is pulled out ends no pairing on another adapter"


def test_a_refused_search_is_not_begun_again_behind_a_pairing(window):
    app = begins(window)
    app.choose("/pad")
    window.answer("StartDiscovery", error="InProgress")
    (soon,) = window.timers.values()
    assert not soon() and "StartDiscovery" not in window.methods()


def test_the_adapter_in_use_is_pulled_out_and_the_other_one_listens(window):
    second = "/org/bluez/hci1"
    app = begins(window, things={second: {ADAPTER: {"Powered": False}}})
    assert app.searching == {HCI}
    app.changed(None, None, second, None, None, SimpleNamespace(unpack=lambda: (ADAPTER, {"Powered": True}, [])))
    window.signal("InterfacesRemoved", HCI, [ADAPTER])
    assert app.searching == {second} and [c.path for c in window.calls if c.method == "StartDiscovery"] == [HCI, second] and window.page() == "list"
    window.signal("InterfacesAdded", HCI, {ADAPTER: {"Powered": True}})
    assert [c.path for c in window.calls if c.method == "StartDiscovery"] == [HCI, second, HCI], "and one that comes back listens again"


def test_a_device_that_is_forgotten_and_never_comes_back_is_told_of(window):
    app = begins(window, things={"/pad": device(Paired=True)})
    app.choose("/pad")
    window.answer("Connect", error="Failed: le-connection-key-missing")
    (gone_by,) = window.timers.values()
    gone_by()
    assert window.page() == "failed" and window.said()[1].startswith("It didn't answer")


def test_bluetooth_that_is_off_is_turned_on_here(window):
    app = begins(window, things={HCI: {ADAPTER: {"Powered": False}}})
    assert window.page() == "off" and "StartDiscovery" not in window.methods()
    window.press("on")
    assert window.sets == ["radio"] and app.actions["on"].enabled is False
    (soon,) = window.timers.values()
    soon()
    window.answer("Set", error="Failed")
    assert window.page() == "blocked" and app.actions["on"].enabled
    window.press("on")
    window.timers[2]()
    app.changed(None, None, HCI, None, None, SimpleNamespace(unpack=lambda: (ADAPTER, {"Powered": True}, [])))
    assert window.page() == "list" and "StartDiscovery" in window.methods()


def test_an_adapter_that_is_plugged_in_late_or_pulled_out(window):
    app = begins(window, things={HCI: {}})
    assert window.page() == "none"
    window.signal("InterfacesAdded", HCI, {ADAPTER: {"Powered": True}})
    assert window.page() == "list"
    app.choose("/pad")
    app.gone()
    assert window.page() == "none" and app.chosen is None


@pytest.mark.parametrize("apps", [True, False], ids=["with packaging/apps", "without it"])
def test_kdes_wizard_stays_in_a_build_that_lacks_the_small_window(apps, tmp_path):
    """The window is made with a file of packaging/apps, a folder that a version can be without. Then "Pair Device…" has to open what it always did."""
    script = (LOOK / "install.sh").read_text()
    copying = script[script.index("without=\n"):script.index("# the compiled parts (build/")]
    kde = tmp_path / "usr/bin/bluedevil-wizard"
    kde.parent.mkdir(parents=True)
    kde.write_text("KDE's program")
    if apps:
        (tmp_path / "usr/libexec/tgos").mkdir(parents=True)
        (tmp_path / "usr/libexec/tgos/small-window").write_text("")
    subprocess.run(["bash", "-euc", copying], env={"PATH": os.environ["PATH"], "DESTDIR": str(tmp_path), "HERE": str(LOOK)}, check=True)
    assert kde.is_symlink() == apps and (tmp_path / "usr/share/applications/org.kde.bluedevilwizard.desktop").exists() == apps
    if apps:
        assert kde.resolve() == tmp_path / "usr/libexec/tgos/add-bluetooth-device" and kde.stat().st_mode & 0o111
    else:
        assert kde.read_text() == "KDE's program"
    assert (tmp_path / "usr/share/applications/org.kde.kded6.desktop").is_file()
