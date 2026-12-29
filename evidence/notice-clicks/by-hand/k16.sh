. /run/kit/k-lib.sh
# the panel after a press on the button that makes the drive safe to pull out: how long its line says so
line() { python3 /run/kit/reader.py 2>/dev/null | grep "HOLIDAY\|No removable" | cut -d'|' -f1-3 | sort -u | paste -sd'~' | sed "s/^/   $1: /"; }
plug; sleep 2; press 4; pkill dolphin; click move 900 700; sleep 8; click ${BAR:-1626 1046}; sleep 2; line "open"; picture /run/out/k16-0
A=$(python3 /run/kit/reader.py | cut -d'|' -f2 | grep -i "remove\|eject" | grep -v "All" | head -1); echo "   button: $A"
python3 /run/kit/reader.py "$A"; t=$(date +%s%N); for i in 1 2 3 4 5 6 7 8 9; do line "$(( ($(date +%s%N) - t) / 1000000 )) ms"; [ $i = 2 ] && picture /run/out/k16-1; sleep .5; done; mounts; picture /run/out/k16-2
