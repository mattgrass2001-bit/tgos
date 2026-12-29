. /run/kit/n-lib.sh
WAIT=6 PIC2=1
ask() { (notify-send -t 8000 --hint=string:desktop-entry:org.kde.dolphin -A yes=Allow -A no=Refuse "Allow it?" "Somebody asks" > /run/out/answer-$1; echo "ended $?" >> /run/out/answer-$1) & }
try question ask question; cat /run/out/answer-question
own_default() { (notify-send -t 8000 --hint=string:desktop-entry:org.kde.dolphin -A default=Open "Own action" "With one" > /run/out/answer-own; echo "ended $?" >> /run/out/answer-own) & }
try own own_default; cat /run/out/answer-own
portal() { (notify-send -t 8000 --hint=string:x-kde-appname:networkmanagement --hint=string:x-kde-eventId:CaptivePortal --hint=string:desktop-entry:org.kde.kded6 -A 1="Log In" "Network" "You need to log in" > /run/out/answer-portal; echo "ended $?" >> /run/out/answer-portal) & }
try portal portal; cat /run/out/answer-portal
dead() { notify-send -t 8000 --hint=string:desktop-entry:org.kde.dolphin -A default=Open "Sender is gone" "Its action too" & sleep 1; kill %+ 2>/dev/null; pkill -x notify-send; sleep .5; }
try gone_sender dead
