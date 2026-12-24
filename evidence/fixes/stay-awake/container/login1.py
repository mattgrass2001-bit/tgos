"""A stand-in for logind, which writes down each Suspend, and for the one question to UPower: on battery while /tmp/battery is there."""
import os, time
from gi.repository import Gio, GLib
XML = """<node><interface name='org.freedesktop.login1.Manager'>
<method name='CanSuspend'><arg type='s' direction='out'/></method><method name='CanHibernate'><arg type='s' direction='out'/></method>
<method name='CanHybridSleep'><arg type='s' direction='out'/></method><method name='CanSuspendThenHibernate'><arg type='s' direction='out'/></method>
<method name='Suspend'><arg type='b' direction='in'/></method><method name='SuspendWithFlags'><arg type='t' direction='in'/></method>
<method name='ListInhibitors'><arg type='a(ssssuu)' direction='out'/></method>
<method name='GetSession'><arg type='s' direction='in'/><arg type='o' direction='out'/></method>
<method name='GetSessionByPID'><arg type='u' direction='in'/><arg type='o' direction='out'/></method>
<property name='BlockInhibited' type='s' access='read'/><property name='LidClosed' type='b' access='read'/><property name='Docked' type='b' access='read'/><property name='OnExternalPower' type='b' access='read'/>
<signal name='PrepareForSleep'><arg type='b'/></signal></interface></node>"""
SES = """<node><interface name='org.freedesktop.login1.Session'><property name='Active' type='b' access='read'/><property name='Id' type='s' access='read'/><property name='State' type='s' access='read'/><property name='Seat' type='(so)' access='read'/></interface></node>"""
UP = """<node><interface name='org.freedesktop.UPower'><property name='OnBattery' type='b' access='read'/></interface></node>"""
def call(bus, who, path, iface, method, args, inv):
    print(f"{time.monotonic():.1f} {method} {args.unpack()}", flush=True)
    if method.startswith("Can"): inv.return_value(GLib.Variant("(s)", ("yes",)))
    elif method.startswith("Suspend"): inv.return_value(None)
    elif method == "ListInhibitors": inv.return_value(GLib.Variant("(a(ssssuu))", ([],)))
    else: inv.return_value(GLib.Variant("(o)", ("/org/freedesktop/login1/session/c1",)))
def prop(bus, who, path, iface, name):
    return {"OnBattery": GLib.Variant("b", os.path.exists("/tmp/battery")), "BlockInhibited": GLib.Variant("s", ""), "LidClosed": GLib.Variant("b", False), "Docked": GLib.Variant("b", False), "OnExternalPower": GLib.Variant("b", True),
            "Active": GLib.Variant("b", True), "Id": GLib.Variant("s", "c1"), "State": GLib.Variant("s", "active"), "Seat": GLib.Variant("(so)", ("seat0", "/org/freedesktop/login1/seat/seat0"))}[name]
bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
for path, xml in (("/org/freedesktop/login1", XML), ("/org/freedesktop/login1/session/c1", SES), ("/org/freedesktop/UPower", UP)):
    bus.register_object(path, Gio.DBusNodeInfo.new_for_xml(xml).interfaces[0], call, prop, None)
for name in ("org.freedesktop.login1", "org.freedesktop.UPower"):
    Gio.bus_own_name_on_connection(bus, name, 0, None, None)
print("ready", flush=True); GLib.MainLoop().run()
