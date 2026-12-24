# As the user, in a session of the base's own KWin and PowerDevil: does the PC go to sleep by itself? Sleep after 20 s without input in place of 15 minutes; the program looks every 3 s and
# 15 s back, and its numbers for the processors are smaller in the same measure. What the PC does comes from made-up files.
mkdir -p ~/.config; printf '[AC][SuspendAndShutdown]\nAutoSuspendAction=1\nAutoSuspendIdleTimeoutSec=20\n[AC][Display]\nTurnOffDisplayWhenIdle=false\n' >~/.config/powerdevilrc
kwin_wayland --virtual --socket lab --no-lockscreen >/tmp/kwin.log 2>&1 &
sleep 3; export WAYLAND_DISPLAY=lab
pd() { /usr/libexec/org_kde_powerdevil >>/tmp/pd.log 2>&1 & P=$!; }
now() { cut -d' ' -f1 /proc/uptime; }
list() { echo "$(now)    Plasma's list: $(busctl --user get-property org.kde.Solid.PowerManagement.PolicyAgent /org/kde/Solid/PowerManagement/PolicyAgent org.kde.Solid.PowerManagement.PolicyAgent ActiveInhibitions)"; }
F=/tmp/fake; G=$F/sys/fs/cgroup/user.slice/user@1000.service/app.slice/app-steam-app570-42.scope; mkdir -p $F/proc/self $F/sys/class/net "$G"; n=0
echo "0::/user.slice/user@1000.service/app.slice/tgos-stay-awake.service" >$F/proc/self/cgroup; work() { n=$((n + $1)); echo "cpu $n 0 0 0 0 0 0 0 0 0" >$F/proc/stat; }; work 0; echo "populated 0" >"$G/cgroup.events"
sed -e "s|^PROC = .*|PROC = Path('$F/proc')|; s|^SYS = .*|SYS = Path('$F/sys')|; s|^EVERY = 60 |EVERY = 3 |; s|^OVER = 600 |OVER = 15 |; s|^PROCESSORS = 300 |PROCESSORS = 7 |" /lab/tgos-stay-awake >/tmp/sa.py
diff /lab/tgos-stay-awake /tmp/sa.py
echo "$(now) A: PowerDevil starts, nothing is at work, the program runs"; python3 -I /tmp/sa.py 2>&1 | while read -r line; do echo "$(now)    the program: $line"; done & pd; sleep 35
echo "$(now) B: a game is open for 60 s"; echo "populated 1" >"$G/cgroup.events"; sleep 15; list
echo "$(now) PowerDevil is started again"; kill $P; sleep 2; pd; sleep 12; list; sleep 15
echo "$(now) sleep from the menu, while it holds"; busctl --user call org.freedesktop.PowerManagement /org/freedesktop/PowerManagement org.freedesktop.PowerManagement Suspend; sleep 16
echo "$(now) C: the game ends"; echo "populated 0" >"$G/cgroup.events"; sleep 12; list; sleep 25
echo "$(now) the PC runs on its battery, with a game open"; touch /tmp/battery; echo "populated 1" >"$G/cgroup.events"; sleep 8; list; echo "$(now) and on mains power again"; rm /tmp/battery; sleep 8; list; echo "populated 0" >"$G/cgroup.events"; sleep 3
echo "$(now) D: the processors are at work for 45 s, then the program is ended"; for _ in $(seq 45); do work 90; sleep 1; done; list; ps -o rss=,args= -C python3 | sed 's/^/          KiB: /'; pkill -f /tmp/sa.py; sleep 1; list
sleep 30; echo "$(now) the end"
