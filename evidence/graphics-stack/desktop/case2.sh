# Short case: ordinary + urgent notice + OSD over a still full-screen window, no start menu before. Sourced by session.sh.
. <(sed -n '/^active()/,/^measure()/p' /run/kit/case.sh | sed '$d')
measure() { local t0=$(now) k0=$(use $KP) s0=$(use $SP) w0=$(wakes $SP); sleep $2; local w1=$(wakes $SP)
  echo "$1|$t0|$(now)" >> /tmp/phases
  echo "$1: $2 s, kwin cpu $(( $(use $KP)-k0 ))0 ms, plasmashell cpu $(( $(use $SP)-s0 ))0 ms, plasmashell wakeups about $(( w1-w0 )); active effects at the end: $(active)"; }
click move 900 400
sleep 12
measure "1 desktop at rest" 30
python3 /run/kit/wlframes.py /tmp/static.csv --seconds 1000 --fullscreen --pace 5000 & A=$!; sleep 6; echo "-- still full-screen window"; windows; echo "held back: $(held_back)"
measure "2 still full-screen window in front, nothing else" 30
timeout 8 notify-send --app-name=TGOS "Ordinary" "text"; sleep 1.5; echo "-- ordinary notice:"; windows | grep -v "layer=[035]" || echo "no window above the game"
qdbus-qt6 org.kde.plasmashell /org/kde/osdService | grep -i volume
qdbus-qt6 org.kde.plasmashell /org/kde/osdService org.kde.osdService.volumeChanged 40 100; sleep .5; echo "-- volume message:"; windows | grep -v "layer=[035]"; active; picture /run/out/osd
sleep 4; echo "-- 4 s later:";  windows | grep -v "layer=[035]" || echo "no window above the game"; active
timeout 8 notify-send --app-name=TGOS --urgency=critical --expire-time=4000 "The graphics card" "A line of text about it" & for i in 1 2 3 4 5; do sleep .15; active; done; sleep 1
echo "-- urgent notice over it"; windows | grep -v "layer=[035]"; picture /run/out/urgent
measure "3 urgent notice stands over the still window" 15
echo "-- 15 s later:"; windows | grep -v "layer=[035]"  || echo "no window above the game"
kill $A; sleep 1.5
python3 /run/kit/wlframes.py /tmp/moving.csv --seconds 1000 --pace 0.033 & B=$!; sleep 2
measure "4 a small window that draws 30 pictures/s, seen" 10
python3 /run/kit/wlframes.py /tmp/static2.csv --seconds 1000 --fullscreen --pace 5000 & C=$!; sleep 4; windows
measure "5 the same small window, completely covered by a still full-screen window" 10
sleep 5; kill $B; sleep 2; measure "6 only the still full-screen window again" 5; kill $C
python3 - <<'P'
import glob, csv, os
t=[int(r["pageflip timestamp"]) for f in glob.glob(os.path.expanduser("~/kwin perf statistics *.csv")) for r in csv.DictReader(open(f)) if (r.get("pageflip timestamp") or "").isdigit()]
print("pictures in KWin's list:", len(t))
for l in open("/tmp/phases"):
    n,a,b=l.rstrip().split("|"); x=[q for q in t if int(a)<=q<=int(b)]
    print(f"pictures: {n}: {len(x)} in {(int(b)-int(a))/1e9:.1f} s", "at", [round((q-int(a))/1e9,2) for q in x[:12]])
P
