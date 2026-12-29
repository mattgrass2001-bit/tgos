. /run/kit/n-lib.sh
WAIT=${W1:-6}
in_() { pkill -USR1 -f udisks.py; sleep 2; }
now() { windows | cut -d'|' -f1,2,4,5,7 | grep -v "plasmashell||\|Seed"; }
picture_() { picture /run/out/$1; }
in_; picture_ card; echo "== press on the card"; click 1620 978; [ -z "$TWICE" ] || { sleep .3; click 1621 978; }; sleep .4; picture_ busy; sleep $WAIT; now; picture_ after
if [ -n "$KDEFIRST" ]; then :; fi
echo "== out"; gone; pkill -USR2 -f udisks.py; sleep 1.5; now
echo "== in again, somebody else mounts it, press during that"; in_; busctl call org.freedesktop.UDisks2 /org/freedesktop/UDisks2/block_devices/sdz1 org.freedesktop.UDisks2.Filesystem Mount "a{sv}" 0 & sleep .5; click 1620 978; sleep $WAIT; now
