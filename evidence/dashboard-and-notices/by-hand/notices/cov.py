#!/usr/bin/python3
from winlib import *
from tgos.dashboard import covered as C
ask = C.asker(bus, Gio, GLib)
def look(what):
    a = time.perf_counter(); r = C.covered(ask); ms = (time.perf_counter() - a) * 1000
    x = subprocess.run(["python3", "-I", "/repo/src/tgos/dashboard/covered.py"], capture_output=True, text=True)
    n = subprocess.run(["notify-send", "-p", "-t", "3000", "ordinary", "x"], capture_output=True, text=True).stdout.strip(); time.sleep(1)
    s = stack(); note = [i for i, w in enumerate(s) if w.split("|")[5] == "true"]; full = [i for i, w in enumerate(s) if w.split("|")[4] == "true" and w.split("|")[10] == "true"]
    hidden = not note or any(f > note[-1] and s[f].split("|")[3] == s[note[-1]].split("|")[3] for f in full)
    print(f"{what}: covered {r} ({ms:.0f} ms), as a program {x.returncode}{x.stderr}, Inhibited {inhibited()}; the notice is {'not to be seen' if hidden else 'to be seen'}", "" if r == hidden or inhibited() else "<<<<< WRONG", s[-3:] if r != hidden else "")
    call("org.freedesktop.Notifications", "/org/freedesktop/Notifications", "org.freedesktop.Notifications", "CloseNotification", "(u)", int(n)) if n else None; time.sleep(.4)
print(ask("org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell", "evaluateScript", C.WHERE))
look("nothing open")
c = start("chat"); time.sleep(2); to_screen("chat", 1)
g = start("game", "full", "0"); time.sleep(2); to_screen("game", 0)
focus("game"); look("game in front")
focus("chat"); look("chat on the other screen in front")
to_screen("chat", 0); focus("game"); focus("chat"); look("chat on the same screen in front")
to_screen("chat", 1); focus("chat"); look("chat back on the other")
i = [u for t, (u, _) in windows().items() if t == "game"][0]
js('for (const w of workspace.windowList()) if (w.caption == "game") w.minimized = true'); time.sleep(.5); focus("chat"); look("game minimized")
focus("game"); focus("chat"); look("game again")
call("org.kde.KWin", "/VirtualDesktopManager", "org.kde.KWin.VirtualDesktopManager", "createDesktop", "(us)", 1, "two"); time.sleep(.3)
js('for (const w of workspace.windowList()) if (w.caption == "chat") w.desktops = []; workspace.currentDesktop = workspace.desktops[1]'); time.sleep(1); focus("chat"); look("another virtual desktop, chat on both")
js('workspace.currentDesktop = workspace.desktops[0]'); time.sleep(1); focus("chat"); look("back")
call("org.kde.KWin", "/KWin", "org.kde.KWin", "showDesktop", "(b)", True); time.sleep(1); look("the desktop is shown"); subprocess.run(["notify-send", "-t", "3000", "ordinary", "x"]); time.sleep(1); shot("Virtual-0", "/out/desk"); print(call("org.kde.KWin", "/KWin", "org.freedesktop.DBus.Properties", "Get", "(ss)", "org.kde.KWin", "showingDesktop"), stack()[-3:])
call("org.kde.KWin", "/KWin", "org.kde.KWin", "showDesktop", "(b)", False); time.sleep(1); focus("chat"); look("and no more")
g.kill(); time.sleep(1); look("game ended")
g = start("game", "full", "1"); time.sleep(2); to_screen("game", 1); to_screen("chat", 0); focus("chat"); look("game on the screen without the taskbar")
g.kill(); c.kill()
