. /run/kit/n-lib.sh
WAIT=6
try disks own disks
try program notify-send -t 6000 --hint=string:desktop-entry:org.kde.dolphin "Program" "Files"
KEEP=1 WAIT=3
try program2 notify-send -t 6000 --hint=string:desktop-entry:org.kde.dolphin "Program" "Files"
python3 /run/kit/w.py "Other:900:600" 2>/dev/null & sleep 2
try program3 notify-send -t 6000 --hint=string:desktop-entry:org.kde.dolphin "Program" "Files"
try hidden notify-send -t 6000 --hint=string:desktop-entry:org.kde.kded6 "Hidden" "nothing to open"
