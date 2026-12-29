"""Shows the page "Secure Boot is off" in Anaconda's own window on an X server, scrolls it with keys and the wheel, and presses its button (E-923).

installer-page.py ADDONS WIDTH HEIGHT PICTURE [off|key], inside the unpacked base with Anaconda's own packages over it (README.md says which), DISPLAY set to an X server of
that size, under dbus-run-session. ADDONS is the folder with org_tgos_kernel_key. Real: GTK 3, AnacondaWidgets, Anaconda's window, style and page classes, and our page.
Not real: what the page asks the PC, Python modules that the page does not use, Anaconda's service that knows the keyboard, and there is no window manager."""
import ctypes, enum, importlib.abc, importlib.machinery, logging, os, subprocess, sys, time
from unittest import mock
import gi
from gi.repository import Gio, GLib
NAME = "org.fedoraproject.Anaconda.Modules.Localization"

if sys.argv[1:] == ["keyboard"]:                        # the box with the keyboard's layout asks this service
    xml = f'<node><interface name="{NAME}"><method name="GetCompositorSelectedLayout"><arg direction="out" type="s"/></method></interface></node>'
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    bus.register_object("/" + NAME.replace(".", "/"), Gio.DBusNodeInfo.new_for_xml(xml).interfaces[0], lambda *a: a[-1].return_value(GLib.Variant("(s)", ("us",))), None, None)
    Gio.bus_own_name_on_connection(bus, NAME, 0, None, None)
    GLib.MainLoop().run()

addons, W, H, picture, which = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4], (sys.argv[5:] or ["off"])[0]
os.makedirs("/run/anaconda", exist_ok=True)
with open("/run/anaconda/bus.address", "w") as f:
    f.write(os.environ["DBUS_SESSION_BUS_ADDRESS"])
keyboard = subprocess.Popen([sys.executable, __file__, "keyboard"])
time.sleep(1)


class Unused(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, name, path, target=None):
        if name.split(".")[0] in ("blivet", "meh", "productmd", "requests_ftp", "simpleline", "systemd"):
            return importlib.machinery.ModuleSpec(name, self, is_package=True)

    def create_module(self, spec):
        return mock.MagicMock(name=spec.name, __path__=[], __spec__=spec, __name__=spec.name)

    def exec_module(self, module):
        pass


sys.meta_path.append(Unused())
sys.modules["rpm"] = mock.MagicMock()
import blivet.devicefactory, systemd.journal                                                                             # noqa: E402
blivet.devicefactory.DeviceTypes = enum.IntEnum("DeviceTypes", "LVM MD PARTITION BTRFS DISK LVM_THINP LVM_VDO STRATIS")
systemd.journal.JournalHandler = logging.Handler
for name, version in (("Gdk", "3.0"), ("Gtk", "3.0"), ("AnacondaWidgets", "3.4")):
    gi.require_version(name, version)
from gi.repository import Gdk, Gtk                                                                                       # noqa: E402
import pyanaconda.ui.gui as gui                                                                                          # noqa: E402
gui.can_configure_keyboard = lambda: True
style = Gtk.CssProvider()
style.load_from_path("/usr/share/anaconda/anaconda-gtk.css")
Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
sys.path.insert(0, addons)
from org_tgos_kernel_key.gui.spokes import kernel_key                                                                    # noqa: E402
kernel_key.facts.key_is_queued, kernel_key.facts.secure_boot_off = lambda: which == "key", lambda: which == "off"
kernel_key.SECONDS = 1


def turn(seconds=0.4):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        while Gtk.events_pending():
            Gtk.main_iteration()
        time.sleep(0.01)


def inside(widget):
    yield widget
    for child in widget.get_children() if isinstance(widget, Gtk.Container) else ():
        yield from inside(child)


def ends(widget):
    return widget.translate_coordinates(main, 0, 0)[1] + widget.get_allocated_height()


main = gui.MainWindow(fullscreen=True)
main.resize(W, H)
turn(1)
page = kernel_key.KernelKeySpoke(None, None, None)
page.initialize()
page.refresh()
main.setCurrentAction(page)
turn(2)
main.get_window().focus(0)
button, box = page.window.get_continue_button(), next(w for w in inside(page.window) if w.get_name() == "tgos-kernel-key")
lines = [w for w in inside(box) if isinstance(w, Gtk.Label)]
print(f"{W}x{H}, {'the question about the key' if which == 'key' else 'Secure Boot is off'}: the text needs {box.get_preferred_height_for_width(box.get_allocated_width())[0]} px;"
      f" 'Restart now' ends at {ends(button)}")

X, T = ctypes.CDLL("libX11.so.6"), ctypes.CDLL("libXtst.so.6")
X.XOpenDisplay.restype = ctypes.c_void_p
screen = ctypes.c_void_p(X.XOpenDisplay(None))


def key(symbol):
    code = X.XKeysymToKeycode(screen, ctypes.c_ulong(symbol)) & 0xff
    T.XTestFakeKeyEvent(screen, code, 1, 0), T.XTestFakeKeyEvent(screen, code, 0, 0), X.XSync(screen, 0), turn()


def click(x, y, which=1):
    T.XTestFakeMotionEvent(screen, 0, x, y, 0), T.XTestFakeButtonEvent(screen, which, 1, 0), T.XTestFakeButtonEvent(screen, which, 0, 0), X.XSync(screen, 0), turn()


def photo(name):
    root = Gdk.get_default_root_window()
    Gdk.pixbuf_get_from_window(root, 0, 0, W, H).savev(name, "png", [], [])


if picture != "-":
    photo(picture + "-top.png")
for scroll in (w for w in inside(page.window) if isinstance(w, Gtk.ScrolledWindow)):
    bar = scroll.get_vadjustment()
    at = lambda: f"{bar.get_value():.0f} of {bar.get_upper() - bar.get_page_size():.0f}"                                # noqa: E731
    print(f"  the page has a place of {bar.get_page_size():.0f} px, and its bar is {'shown' if scroll.get_vscrollbar().get_mapped() else 'not shown'}")
    for name, symbol in (("Page Down", 0xff56), ("End", 0xff57), ("Home", 0xff50)):
        key(symbol)
        print(f"  {name}: {at()}")
    for _ in range(8):
        click(W // 2, H // 2, 5)
    print(f"  the wheel, eight steps: {at()}; the last line ends at {max(map(ends, lines))}, the page's place at {ends(scroll)}")
    if picture != "-":
        photo(picture + "-end.png")
left = []
page.window.connect("continue-clicked", lambda *_: left.append(1))
if ends(button) <= H:
    click(W - 40, ends(button) - 12)
print(f"  a click on 'Restart now': {'the page leaves' if left else 'not possible, it is below the edge of the screen'}")
keyboard.terminate()
