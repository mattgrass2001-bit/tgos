#!/usr/bin/python3
from winlib import *
c = start("chat"); time.sleep(2); to_screen("chat", 1); g = start("game", "full", "0"); time.sleep(2); to_screen("game", 0); focus("game"); focus("chat")
print("chat in front, game on the other screen: Inhibited", inhibited())
t0 = time.time(); left = None
code = 'import time; from tgos.dashboard import notice as n; n.show(n.NO_RESULT, seconds=100, on_sent=lambda: open("/tmp/told", "w").close())'
p = subprocess.Popen(["python3", "-c", code]); q = subprocess.Popen(["/usr/libexec/tgos/tgos-show-notice", "--urgency=normal", "--expire-time=60000", "--icon=drive-harddisk", "The disk X (sda) shows warning signs", "Keep a copy."])
done = {}
while time.time() - t0 < 75:
    if left is None and time.time() - t0 > 40: g.kill(); left = time.time(); print(f"{left - t0:.1f} s: the game ends")
    if os.path.exists("/tmp/told") and "told" not in done: done["told"] = 1; print(f"{time.time() - t0:.1f} s: show() counts its notice as told")
    if q.poll() is not None and "prog" not in done: done["prog"] = 1; print(f"{time.time() - t0:.1f} s: tgos-show-notice ended with {q.returncode}")
    s = stack(); n = [i for i, w in enumerate(s) if w.split("|")[5] == "true"]; f = [i for i, w in enumerate(s) if w.split("|")[4] == "true"]
    now = (len(n), "behind the game" if n and f and f[-1] > n[-1] else "to be seen" if n else "")
    if now != done.get("now") and now[0]: print(f"{time.time() - t0:.1f} s: {now[0]} notice(s) {now[1]}")
    done["now"] = now; time.sleep(.5)
