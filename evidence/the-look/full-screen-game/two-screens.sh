# A game over the whole screen, and what KWin draws meanwhile. The mark of a network that connects turns in the bar (MARK=1 puts it there), and a program starts that never shows a window: its ring turns for 20 s.
# ENVS="KWIN_LOG_PERFORMANCE_DATA=1"; PRE=game.pre
W=/run/out; F="python3 /run/kit/switch-fake.py"
drawn() { python3 - "$1" "$2" <<'P'
import sys,time; sys.path.insert(0,"/run/bench"); import uiperf; from pathlib import Path
t=time.monotonic_ns(); time.sleep(float(sys.argv[2])); u=time.monotonic_ns(); time.sleep(1.5)
print(sys.argv[1],"pictures in",sys.argv[2],"s:",sum(t<=x<=u for x in uiperf.flips(Path.home())),flush=True)
P
}
effects() { echo "$1 effects: $(qdbus-qt6 org.kde.KWin /Effects org.kde.kwin.Effects.activeEffects | xargs)"; }
sleep 5; drawn "rest" 4
python3 /run/kit/full.py Game 1 >/dev/null 2>&1 & G=$!; sleep 3; drawn "game on the other screen" 4; windows; kill $G; sleep 1
python3 /run/kit/full.py Game 0 >/dev/null 2>&1 & G=$!; sleep 3; drawn "game on the screen of the bar" 6; picture $W/g0
python3 /run/kit/win.py Small 500 300 >/dev/null 2>&1 & Q=$!; sleep 2; drawn "a small window over the game" 4; picture $W/g1; kill $Q; sleep 1; drawn "the game again" 6
kill -9 $G; sleep 1; drawn "the game is gone" 4
