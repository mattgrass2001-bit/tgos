. <(sed -n '/^active()/,/^measure()/p' /run/kit/case.sh | sed '$d')
measure() { local t0=$(now) k0=$(use $KP) s0=$(use $SP); sleep $2
  echo "$1|$t0|$(now)" >> /tmp/phases
  echo "$1: $2 s, kwin cpu $(( $(use $KP)-k0 ))0 ms, plasmashell cpu $(( $(use $SP)-s0 ))0 ms; active: $(active)"; }
click move 900 400; sleep 12
python3 /run/kit/wlframes.py /tmp/s.csv --seconds 1000 --fullscreen --pace 5000 & A=$!; sleep 6; windows
measure "1 still full-screen window in front" 20
kill $A; sleep 2
mkdir -p ~/.local/share/plasma/plasmoids; cp -r /run/kit/applet ~/.local/share/plasma/plasmoids/test.busy
plasmawindowed test.busy >/run/out/busy.log 2>&1 & B=$!; sleep 6; windows
measure "2 a window with the look's Busy mark, seen" 10
python3 /run/kit/wlframes.py /tmp/s2.csv --seconds 1000 --fullscreen --pace 5000 & C=$!; sleep 5; windows
u0=$(use $B); measure "3 the same window covered by a still full-screen window" 10; echo "its own cpu: $(( $(use $B)-u0 ))0 ms"
timeout 8 notify-send --app-name=TGOS --urgency=critical --expire-time=4000 "Urgent" "text"; sleep 30; echo "-- urgent notice with 4000 ms, 30 s later"; windows | grep NOTICE || echo gone
kill $B; sleep 2; measure "4 only the full-screen window" 5; kill $C
sleep 1
python3 - <<'P'
import glob, csv, os
t=[int(r["pageflip timestamp"]) for f in glob.glob(os.path.expanduser("~/kwin perf statistics *.csv")) for r in csv.DictReader(open(f)) if (r.get("pageflip timestamp") or "").isdigit()]
for l in open("/tmp/phases"):
    n,a,b=l.rstrip().split("|"); print(f"pictures: {n}: {sum(int(a)<=q<=int(b) for q in t)} in {(int(b)-int(a))/1e9:.1f} s")
P
