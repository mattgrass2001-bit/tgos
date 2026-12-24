import gi, sys, time
from gi.repository import Gio, GLib
XML = """<node><interface name="org.freedesktop.Notifications">
<method name="Notify"><arg type="s" direction="in"/><arg type="u" direction="in"/><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="as" direction="in"/><arg type="a{sv}" direction="in"/><arg type="i" direction="in"/><arg type="u" direction="out"/></method>
<method name="CloseNotification"><arg type="u" direction="in"/></method>
<method name="GetCapabilities"><arg type="as" direction="out"/></method>
<method name="GetServerInformation"><arg type="s" direction="out"/><arg type="s" direction="out"/><arg type="s" direction="out"/><arg type="s" direction="out"/></method>
<property name="Inhibited" type="b" access="read"/>
<signal name="NotificationClosed"><arg type="u"/><arg type="u"/></signal><signal name="ActionInvoked"><arg type="u"/><arg type="s"/></signal></interface></node>"""
log = open("/tmp/notices.txt", "a", buffering=1); n = 0
def call(conn, sender, path, iface, method, args, inv):
    global n
    a = args.unpack()
    if method == "Notify":
        n += 1
        log.write(f"NOTICE {a[3]!r} | {a[4]!r} | urgency {a[6].get('urgency')} timeout {a[7]}\n"); inv.return_value(GLib.Variant("(u)", (n,)))
    elif method == "GetCapabilities": inv.return_value(GLib.Variant("(as)", (["body", "actions", "persistence"],)))
    elif method == "GetServerInformation": inv.return_value(GLib.Variant("(ssss)", ("lab", "lab", "1", "1.2")))
    else: inv.return_value(None)
def close():                                        # the person closes the notice when run.sh says so
    import os
    if os.path.exists("/tmp/close") and n:
        os.unlink("/tmp/close"); C[0].emit_signal(None, "/org/freedesktop/Notifications", "org.freedesktop.Notifications", "NotificationClosed", GLib.Variant("(uu)", (n, 2)))
        log.write(f"closed {n}\n")
    return True
C = []
def bus(conn, name): C.append(conn); conn.register_object("/org/freedesktop/Notifications", Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0], call, lambda *a: GLib.Variant("b", False), None)
Gio.bus_own_name(Gio.BusType.SESSION, "org.freedesktop.Notifications", 0, bus, None, None)
GLib.timeout_add(200, close); GLib.MainLoop().run()
