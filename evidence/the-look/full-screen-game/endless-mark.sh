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
mkdir -p ~/.local/share/applications; printf '[Desktop Entry]\nType=Application\nName=Late\nExec=sleep 60\nIcon=applications-games\nStartupNotify=true\n' > ~/.local/share/applications/lab-late.desktop
kbuildsycoca6 2>&1 | tail -1; sleep 6
drawn rest 5; effects rest
kstart --application lab-late >/dev/null 2>&1; sleep 1.5; picture $W/ring; drawn ring 4
python3 /run/kit/full.py Game >/dev/null 2>&1 & G=$!; sleep 4; picture $W/game; effects game; drawn "behind the game" 10; drawn "behind the game, later" 30
kstart --application lab-late >/dev/null 2>&1; sleep 1; picture $W/game2; drawn "a second start behind the game" 10
kill $G; sleep 1.5; picture $W/after; drawn after 5; windows
