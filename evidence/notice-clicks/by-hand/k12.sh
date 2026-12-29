. /run/kit/k-lib.sh
# A press at different moments after "USB Device Detected" came. The drive can be read 1.1 s after it
L=1
for d in $(echo $DELAYS | tr , " "); do
  python3 -W ignore /run/kit/usbnote.py > /tmp/n & u=$!; until grep -q notice /tmp/n; do sleep .02; done
  ( sleep 1.1; pkill -USR1 -f udisks.py ) & sleep $d; click 1730 45; sleep 4.5
  n=$(tail -n +$L /run/out/udisks.log | grep -c "Mount"); w=$(windows | grep -c "HOLIDAY"); f=$(windows | grep -c "Home"); echo "press $d s after it: mounts=$n folder=$w home=$f"; told
  L=$(($(wc -l < /run/out/udisks.log) + 1)); gone; click move 900 700; pull; sleep 2; pkill dolphin; sleep .5
done
