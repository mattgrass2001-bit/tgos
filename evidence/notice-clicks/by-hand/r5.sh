. /run/kit/r-lib.sh
for gap in .2 .4 .45; do
kn powerdevil lowbattery; sleep .3; page problems Second; cards "before $gap"; click 1730 45 sleep $gap 1730 45; sleep 5; cards "after $gap"; state "$gap"; gone; pkill -f tgos.dashboard; click 1730 45; sleep 3; gone; pkill -f tgos.dashboard; sleep 1; done
kn powerdevil lowbattery; sleep .3; page problems Second; click 1730 45 sleep .9 1730 45; sleep 6; cards "after .9"; state "two presses that are meant"
