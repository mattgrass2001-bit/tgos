# UI-04: a full-screen game on the first screen, a window with the focus on the second. Run with OUTPUTS=2.
python3 /run/kit/win.py chat 600 400 2>/dev/null & sleep 1.5
cat > /tmp/move.js <<'J'
for (const w of workspace.stackingOrder) if (w.caption == "chat") w.frameGeometry = {x: 2100, y: 200, width: 600, height: 400};
J
sleep 1; script /tmp/move.js; sleep 1
python3 /run/kit/win.py game 800 600 fullscreen 0 2>/dev/null & sleep 8
echo "== the game has the focus, held back: $(held_back)"
click 2400 400 sleep .5; sleep 1; echo "== after a click into the chat on the second screen, held back: $(held_back)"
cat > /tmp/n.py <<'P'
import sys, time
from tgos.dashboard import notice
n = notice.LoginNotice("TGOS was updated", "This PC now runs a new version.") if len(sys.argv) < 2 else notice.LoginNotice("Urgent", "u", urgent=True)
t = time.time()
print("show() gave", notice.show(n, seconds=8, on_sent=lambda: print("noted as told after %.1f s" % (time.time() - t), flush=True)), flush=True)
P
python3 /tmp/n.py & N=$!; sleep 4; echo "== an ordinary notice, windows from the lowest to the highest:"; windows; picture /run/out/ordinary; wait $N
python3 /tmp/n.py urgent & sleep 4; echo "== an urgent notice:"; windows
