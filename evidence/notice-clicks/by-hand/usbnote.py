"""KDE's own notice about a USB device, as kded sends it, closed when somebody calls dismissUsbDeviceAdded."""
import gi, sys, time
from gi.repository import Gio, GLib
b = Gio.bus_get_sync(Gio.BusType.SESSION); V = GLib.Variant
def call(m, a, t): return b.call_sync("org.freedesktop.Notifications", "/org/freedesktop/Notifications", "org.freedesktop.Notifications", m, a, t, 0, -1, None)
n = call("Notify", V("(susssasa{sv}i)", ("Plasma Workspace", 0, "drive-removable-media-usb", "USB Device Detected", "Lab Stick has been connected.", [], {"x-kde-appname": V("s", "plasma_workspace"), "x-kde-eventId": V("s", "deviceAdded"), "desktop-entry": V("s", "org.kde.kded6"), "x-kde-display-appname": V("s", "Plasma Workspace")}, -1)), GLib.VariantType("(u)")).unpack()[0]
print(f"{time.monotonic():.2f} KDE's notice", n, flush=True)
c = Gio.DBusConnection.new_for_address_sync(__import__("os").environ["DBUS_SESSION_BUS_ADDRESS"], Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)
loop = GLib.MainLoop()
def seen(conn, m, incoming):
    if m.get_member() == "dismissUsbDeviceAdded": print(f"{time.monotonic():.2f} dismissed", flush=True); GLib.idle_add(lambda: (call("CloseNotification", V("(u)", (n,)), None), loop.quit()) and False)
    return m
c.add_filter(seen)
c.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus.Monitoring", "BecomeMonitor", V("(asu)", (["member='dismissUsbDeviceAdded'"], 0)), None, 0, -1, None)
GLib.timeout_add_seconds(20, loop.quit); loop.run()
