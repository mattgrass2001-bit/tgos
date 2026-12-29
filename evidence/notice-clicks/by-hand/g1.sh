. /run/kit/n-lib.sh
look() { echo "-- $1"; windows | cut -d'|' -f1-7 | grep -v "Seed\|layer=0\|1012,1920"; picture /run/out/$1; }
game() { python3 /run/kit/win.py Game 800 600 fullscreen ${1:-0} >/dev/null 2>&1 & G=$!; sleep 1.5; }
note() { notify-send --app-name=TGOS --urgency=critical --icon=drive-harddisk --hint=string:desktop-entry:org.tgos.Warnings $HINT --hint=string:x-tgos-opens:disks "Two disks hold the same TGOS" "The PC can't tell them apart, so files and updates may go to either one. Shut down and unplug the disk that you don't want to use."; }
[ -n "$HINT0" ] || HINT=--hint=boolean:x-tgos-steps-aside:true
[ "$OUTPUTS" = 2 ] && python3 /run/kit/w.py Work:600:400 >/dev/null 2>&1 &
if [ -n "$NOTEFIRST" ]; then note; sleep 2; look before; sleep 14; game 0; look game; else
game 0; note; sleep 2; look start; sleep 15; look later; fi
kill $G; sleep 1.5; look over
click 1730 45; sleep 5; look clicked
