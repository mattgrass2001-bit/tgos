. /run/kit/r-lib.sh
page usb "Critical one" "-u critical"; press 4; state "critical"; cards; gone; sleep 1
page usb "Couldnt save" "--expire-time=0"; press 4; state "lasting"; cards; gone; sleep 1
page problems "A page" "--expire-time=0"; press 5; state "a page"; cards; pkill -f tgos.dashboard; sleep 1
page usb "An ordinary one" "-t 4000"; press 4; state "ordinary"; cards; gone; sleep 1
click 1830 1046; sleep 2; cards "in the list"; picture /run/out/r3-list
click 1700 663; sleep 4; state "pressed in the list"; click 1830 1046; sleep 1.5; cards "in the list again"; picture /run/out/r3-list2
