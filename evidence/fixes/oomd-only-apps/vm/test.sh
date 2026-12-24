# Shortages of memory in a person's session of the base's systemd: whom does systemd-oomd end? The desktop's programs are stand-ins with the base's Slice= and Restart=. ROUNDS comes from the kernel's command line.
C=/sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service; G=app-steam-app236390-4711.scope; O=app-org.example.Other-1.scope
DESK="plasma-plasmashell plasma-kwin_wayland plasma-kded6 plasma-ksmserver plasma-powerdevil plasma-polkit-agent plasma-kactivitymanagerd plasma-xdg-desktop-portal-kde pipewire wireplumber dbus-broker"
SMALL="app-org.kde.kalendarac@autostart app-org.kde.kdeconnect.daemon@autostart dconf xdg-desktop-portal-gtk tgos-stay-awake tgos-game-watch"
p() { sed -n 's/^full avg10=\([0-9.]*\).*/\1/p' $1/memory.pressure 2>/dev/null; }
scope() { as bash -c "setsid systemd-run --user --quiet --scope --slice=app.slice --unit=$1 choom -n $2 -- /usr/local/bin/frames $3 >/tmp/$1.txt 2>&1 </dev/null &"; for i in $(seq 200); do grep -q ready /tmp/$1.txt && break; sleep 1; done; }
ids() { for u in $DESK; do echo "$u=$(as systemctl --user show -P MainPID $u)"; done; }
as systemctl --user mask --now tgos-game-memory.service >/dev/null 2>&1
as systemctl --user daemon-reload; sleep 2                      # as Plasma's start program does
echo "watched: $(oomctl --no-pager | grep -A60 "Memory Pressure Monitored" | grep -oE "Path: .*" | sed 's|/user.slice/user-1000.slice/user@1000.service|U|' | xargs)"
round() { # game-fills | other-fills
  since=$(date +%s); before=$(ids); echo "=== $(t) ROUND $1"
  if [ $1 = game-fills ]; then scope $G 100 "game 60 3000 1200 100 100 /var/lib/game.bin"; else
    scope $G 100 "game 60 3000 400 100 100 /var/lib/game.bin"; echo 0 >$C/app.slice/$G/memory.swap.max; scope $O 200 "other 60 3000 1200 100 100 -"; fi      # a game that leaves room is out of the swap, as tgos-game-memory does it
  (echo 1000M >$C/memory.high &); s=$(cut -d. -f1 /proc/uptime); w=$([ $1 = game-fills ] && echo $G || echo $O)
  while sleep 2; do n=$(($(cut -d. -f1 /proc/uptime) - s)); [ -d $C/app.slice/$w ] || { echo "    what fills the memory has ended after $n s"; break; }; [ -d $C/app.slice/$G ] || { echo "    the game has ended after $n s"; break; }; [ $n -gt 300 ] && { echo "    nobody of the two has ended after $n s"; break; }; done
  echo "    full: U=$(p $C) app=$(p $C/app.slice) session=$(p $C/session.slice) background=$(p $C/background.slice)"
  echo max >$C/memory.high; journalctl --since @$since --no-pager -o cat -u systemd-oomd | grep Marked | sed 's|/user.slice/user-1000.slice/user@1000.service|U|g; s/ for killing due to memory pressure//; s/ with reclaim.*//; s/^/    /'
  after=$(ids); [ "$before" = "$after" ] && echo "    the desktop is as before" || echo "    CHANGED: $(diff <(echo "$before") <(echo "$after") | grep '^<' | sed 's/^< //; s/=.*//' | xargs)"
  as systemctl --user stop $G $O 2>/dev/null; sleep 3; as systemctl --user reset-failed; as systemctl --user start $DESK $SMALL; sleep 20; }
for r in $(sed -n 's/.*lab.rounds=\([a-z,-]*\).*/\1/p' /proc/cmdline | tr , ' '); do round $r; done
echo "--- kernel:"; dmesg | grep -i "killed process\|oom-kill" | head -5; echo "user@1000: $(systemctl is-active user@1000.service)"
