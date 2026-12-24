# As the user, as awake.sh: answers that come late, as when the memory is short. The program looks every 12 s, so that one look falls into each standstill. Plasma's program works through a call also when nobody waits
# for its answer any more: an entry whose number nobody knows would keep the PC awake for good.
mkdir -p ~/.config; printf '[AC][SuspendAndShutdown]\nAutoSuspendAction=1\nAutoSuspendIdleTimeoutSec=20\n[AC][Display]\nTurnOffDisplayWhenIdle=false\n' >~/.config/powerdevilrc
kwin_wayland --virtual --socket lab --no-lockscreen >/tmp/kwin.log 2>&1 &
sleep 3; export WAYLAND_DISPLAY=lab
now() { cut -d' ' -f1 /proc/uptime; }
list() { echo "$(now)    Plasma's list: $(busctl --user get-property org.kde.Solid.PowerManagement.PolicyAgent /org/kde/Solid/PowerManagement/PolicyAgent org.kde.Solid.PowerManagement.PolicyAgent ActiveInhibitions)"; }
F=/tmp/fake; G=$F/sys/fs/cgroup/user.slice/user@1000.service/app.slice/app-steam-app570-42.scope; mkdir -p $F/proc/self $F/sys/class/net "$G"
echo "0::/user.slice/user@1000.service/app.slice/tgos-stay-awake.service" >$F/proc/self/cgroup; echo "cpu 0 0 0 0 0 0 0 0 0 0" >$F/proc/stat; game() { echo "populated $1" >"$G/cgroup.events"; }; game 0
sed -e "s|^PROC = .*|PROC = Path('$F/proc')|; s|^SYS = .*|SYS = Path('$F/sys')|; s|^EVERY = 60 |EVERY = 12 |; s|^OVER = 600 |OVER = 60 |" /lab/tgos-stay-awake >/tmp/sa.py
/usr/libexec/org_kde_powerdevil >>/tmp/pd.log 2>&1 & P=$!
sleep 8; python3 -I /tmp/sa.py 2>&1 | while read -r line; do echo "$(now)    the program: $line"; done & sleep 6; list
echo "$(now) A: a game opens, and Plasma's program stands still for 14 s"; game 1; kill -STOP $P; sleep 14; kill -CONT $P; echo "$(now) it goes on"; sleep 14; list
echo "$(now) the game ends"; game 0; sleep 14; list; sleep 24
echo "$(now) B: a game is open, and at its end Plasma's program stands still for 14 s"; game 1; sleep 18; list; game 0; kill -STOP $P; sleep 14; kill -CONT $P; echo "$(now) it goes on"; sleep 14; list; sleep 24
echo "$(now) C: a game is open, and at its end the bus stands still for 14 s"; game 1; sleep 18; list; B=$(pgrep -f 'dbus-daemon.*--session' | head -1); game 0; kill -STOP $B; sleep 14; kill -CONT $B; echo "$(now) it goes on"; sleep 14; list; sleep 24
echo "$(now) the end"
