python3 /run/kit/w.py "Seed:300:200" >/dev/null 2>&1 & sleep 1
gone() { pkill -x dolphin; pkill -x systemsettings; pkill -x kinfocenter; pkill -x gnome-disks; pkill -x filelight; pkill -x koko; pkill -f kdeconnect-app; pkill -f tgos.dashboard; sleep .6; }
try() { # NAME, then the notice's command
  local name=$1; shift; windows | sort > /tmp/before; "$@"; sleep 1.4; [ -z "$PIC" ] || picture /run/out/$name; click ${AT:-1730 45}; sleep ${WAIT:-3}
  echo "== $name"; windows | sort > /tmp/now; comm -13 /tmp/before /tmp/now | cut -d'|' -f1,2,4,5,7; [ -z "$PIC2" ] || picture /run/out/$name-after; [ -n "$KEEP" ] || gone; }
kn() { notify-send -t 6000 -a "KDE" --hint=string:x-kde-appname:$1 --hint=string:x-kde-eventId:$2 --hint=string:desktop-entry:org.kde.kded6 -i ${3:-dialog-information} "$1 $2" "Words of the notice"; }
own() { notify-send -t 6000 --hint=string:desktop-entry:org.tgos.Warnings --hint=string:x-tgos-opens:$1 "Own $1" "Words"; }
