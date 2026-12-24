#!/usr/bin/python3
from winlib import *
import threading
from tgos.dashboard import notice
print("muted:", subprocess.run("grep -B1 ShowPopups=false /etc/xdg/plasmanotifyrc", shell=True, capture_output=True, text=True).stdout.split())
def seen(): return [f"{w.split('|')[0]} layer {w.split('|')[2]}" for w in notices()]
def by_program(what, urgency):
    p = subprocess.Popen(["/usr/libexec/tgos/tgos-show-notice", f"--urgency={urgency}", "--expire-time=60000", "--icon=drive-harddisk", what, "Copy your files to another disk now. " + what]); r = p.wait(); print("  exit", r, "Inhibited", inhibited()); time.sleep(1.5); return r
before = 0
for what, go in (("login notice", lambda: subprocess.Popen(["python3", "-c", "from tgos.dashboard import notice as n; n.show(n.NO_RESULT, seconds=60)"])),
                 ("a crash of the PC", lambda: subprocess.Popen(["python3", "-c", "from tgos.dashboard import notice as n; import time; n.show(n.crash_notice_for([dict(id='system-crash-20261224T000000Z', when=time.time()-60, version='0.1.10', reason='panic', notice=True, panic=True, last_restart=False)], '0.1.10', time.time())[0], seconds=60)"])),
                 ("The disk X is failing", lambda: by_program("The disk X (sda) is failing", "critical")), ("the disk X couldn't save some data", lambda: by_program("The disk X (sda) couldn't save some data", "normal"))):
    go(); time.sleep(3); n = len(notices()); print(f"{what}: {n - before} more on the screen"); before = n; print("   ", [x.split("|", 2)[0] + x.split("|")[2] + " " + "|".join(x.split("|")[6:]) for x in notices()])
shot("Virtual-0", "/out/m")
k = subprocess.Popen(["kcmshell6", "kcm_notifications"]); time.sleep(8)
print([w for w in stack() if "otific" in w and "plasmashell" not in w])
