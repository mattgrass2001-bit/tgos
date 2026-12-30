. /run/kit/k-lib.sh
# An SD card has no "USB Device Detected": its notice comes under the pointer, and a press right then was meant for the window below it (UI-16)
L=1
for d in $(echo $DELAYS | tr , " "); do
  pkill -USR1 -f udisks.py; sleep $d; click 1730 45; sleep 4
  n=$(tail -n +$L /run/out/udisks.log | grep -c "Mount"); w=$(windows | grep -c "HOLIDAY"); echo "press $d s after it: mounts=$n folder=$w"; told
  L=$(($(wc -l < /run/out/udisks.log) + 1)); gone; click move 900 700; pull; sleep 2; pkill dolphin; sleep .5
done
