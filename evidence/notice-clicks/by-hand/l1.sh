. /run/kit/n-lib.sh
WAIT=6
list() { # opens the list and presses its newest card
  sleep 2.5; click 1830 1046; sleep 1.5; picture /run/out/$1-list; windows | sort > /tmp/before; click ${AT:-1700 663}; sleep $WAIT; echo "== list $1"; windows | sort > /tmp/now; comm -13 /tmp/before /tmp/now | cut -d'|' -f1,2,4,5,7; picture /run/out/$1-after; }
notify-send -t 1000 -a "KDE" --hint=string:x-kde-appname:plasma_workspace --hint=string:x-kde-eventId:deviceAdded --hint=string:desktop-entry:org.kde.kded6 -i video-display-add "Display" "New screen"
list display
gone; sleep .5; click 1830 1046; sleep 1.2; picture /run/out/display-again; click 1830 1046; sleep .6
notify-send -t 1000 --hint=string:desktop-entry:org.tgos.Warnings --hint=string:x-tgos-opens:problems "Own" "Words"; WAIT=8 list own
cat /run/out/started
