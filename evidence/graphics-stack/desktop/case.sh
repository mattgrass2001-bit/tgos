# sourced by session.sh. Prints one line per observation. KWin's list of pictures is written in blocks, so the pictures of each phase are counted at the end, by its times.
active() { busctl --user get-property org.kde.KWin /Effects org.kde.kwin.Effects activeEffects; }
KP=$(pidof kwin_wayland); SP=$SHELL_PID
use() { awk '{print $14+$15}' /proc/$1/stat; }                                   # ticks of 10 ms
wakes() { cat /proc/$1/task/*/status 2>/dev/null | awk '/^voluntary/{s+=$2} END{print s}'; }
now() { python3 -c 'import time;print(time.monotonic_ns())'; }
measure() { # NAME SECONDS
  local t0=$(now) k0=$(use $KP) s0=$(use $SP) w0=$(wakes $SP); sleep $2; local w1=$(wakes $SP)
  echo "$1|$t0|$(now)" >> /tmp/phases
  echo "$1: $2 s, kwin cpu $(( $(use $KP)-k0 ))0 ms, plasmashell cpu $(( $(use $SP)-s0 ))0 ms, plasmashell wakeups about $(( w1-w0 )); active effects at the end: $(active)"; }
echo "date $(date -u +%T); plasma look: $(kreadconfig6 --file kdeglobals --group KDE --key LookAndFeelPackage), style $(kreadconfig6 --file plasmarc --group Theme --key name)"
echo "loaded: $(busctl --user get-property org.kde.KWin /Effects org.kde.kwin.Effects loadedEffects)"
click move 900 400 sleep 0.1
sleep 15
picture /run/out/desktop; windows
measure "1 desktop at rest" 65
for i in 1 2 3 4 5; do click key 125 sleep .5 key 125 sleep .3; done; click move 900 400; sleep 2; echo "-- after the start menu was opened and closed five times:"; active; windows
python3 /run/kit/wlframes.py /tmp/static.csv --seconds 1000 --fullscreen --pace 5000 & A=$!; sleep 6
echo "-- a still full-screen window is open"; windows; active; echo "held back: $(held_back)"
measure "2 still full-screen window in front, nothing else" 65
notify-send --app-name=TGOS "Ordinary" "text"; sleep 1.5; echo "-- ordinary notice while the window is full screen:"; windows | grep NOTICE || echo none
measure "2b after the ordinary notice" 3
qdbus-qt6 org.kde.plasmashell /org/kde/osdService org.kde.osdService.volumeChanged 40; sleep .6; echo "-- volume message:"; windows; active; picture /run/out/osd
for i in 1 2 3 4 5 6 7 8; do sleep .5; [ "$(windows | wc -l)" -le 3 ] && { echo "gone about $((i*11/10+1)) s after it came"; break; }; done; active
( sleep 0.2; for i in 1 2 3 4; do active; sleep .2; done ) & notify-send --app-name=TGOS --urgency=critical --expire-time=4000 "The graphics card" "A line of text about it"; sleep 1.5
echo "-- urgent notice over it"; windows; picture /run/out/urgent
measure "3 urgent notice stands over the still window" 20
echo "-- 20 s later:"; windows | grep NOTICE
kill $A; sleep 1.5
python3 /run/kit/wlframes.py /tmp/moving.csv --seconds 1000 --pace 0.033 & B=$!; sleep 2
measure "4 a small window that draws 30 pictures/s, seen" 10
python3 /run/kit/wlframes.py /tmp/static2.csv --seconds 1000 --fullscreen --pace 5000 & C=$!; sleep 4; windows
measure "5 the same small window, completely covered by a still full-screen window" 10
sleep 6; kill $B $C; sleep 1.5; active
python3 - <<'P'
import glob, csv, os
t=[int(r["pageflip timestamp"]) for f in glob.glob(os.path.expanduser("~/kwin perf statistics *.csv")) for r in csv.DictReader(open(f)) if (r.get("pageflip timestamp") or "").isdigit()]
print("pictures in KWin's list:", len(t))
for l in open("/tmp/phases"):
    n,a,b=l.rstrip().split("|"); x=[q for q in t if int(a)<=q<=int(b)]
    print(f"pictures: {n}: {len(x)} in {(int(b)-int(a))/1e9:.1f} s", "at", [round((q-int(a))/1e9,2) for q in x[:12]])
P
