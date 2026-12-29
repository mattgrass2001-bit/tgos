. /run/kit/r-lib.sh
page problems First; press 6; state "opened"
page problems Second; press 3; state "again on the same page, in front"
front framecase Seed; state "covered"; page problems Third; press 4; state "same page, covered: pressed"; cards
mini org.tgos.Dashboard; state "minimized"; page updates Fourth; press 4; state "other page, minimized: pressed"; cards; picture /run/out/r1-updates
cat /run/out/started; pgrep -fa tgos.dashboard
kill $SHELL_PID; sleep 2; echo "after the desktop ended:"; pgrep -fa tgos.dashboard; state "end"
