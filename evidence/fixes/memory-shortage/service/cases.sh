# Run inside the image, next to its systemd (boot.sh): a person's own service manager, as pam_systemd starts it, and stand-ins for games.
export XDG_RUNTIME_DIR=/run/user/0
S="systemctl --user" R="systemd-run --user -q" bad=0
mkdir -p -m 700 /run/user/0
systemd-run -q --unit=um -p Delegate=yes -p KillMode=mixed -E XDG_RUNTIME_DIR=/run/user/0 -E HOME=/root /usr/lib/systemd/systemd --user --unit=basic.target
for i in $(seq 40); do [ -S /run/user/0/systemd/private ] && break; sleep .25; done
systemctl --version | head -1
is() { # WHAT WANTED UNIT PROPERTY
    local got; got=$($S show -P "$4" "$3"); if [ "$got" = "$2" ]; then echo "ok      $1: $4 of $3 is $got"; else echo "FAILED  $1: $4 of $3 is $got, not $2"; bad=1; fi; }
room() { is "$1" "$2" tgos-game-memory.service ActiveState; }
game() { $R --scope --unit="app-steam-app570-$1.scope" choom -n 200 -- sleep "$2"; }
$R --unit=app-steam@autostart.service sleep 900; sleep 1
is "Steam" continue app-steam@autostart.service OOMPolicy; room "Steam, no game" inactive
is "every app" continue "" DefaultOOMPolicy; $R --scope --unit=app-org.example.Browser-1.scope sleep 900 & sleep 1; is "a browser" continue app-org.example.Browser-1.scope OOMPolicy
for u in kwin_wayland plasmashell; do is "KDE" 100 plasma-$u.service OOMScoreAdjust; done
game 1 22 & sleep 2; room "2 s in a game" active; n=$(cat /proc/$(pgrep -f '^sleep 22$')/oom_score_adj); [ "$n" = 100 ] && echo "ok      its process has the score $n, after 200" || { echo "FAILED  its process has the score $n"; bad=1; }
 is "a game" continue app-steam-app570-1.scope OOMPolicy
echo "        $($S show -p MemoryCurrent,CPUUsageNSec,TasksCurrent tgos-game-memory.service | xargs); it runs as: $(tr '\0' ' ' </proc/$($S show -P MainPID tgos-game-memory.service)/cmdline)"
sleep 16; room "18 s in a game" active; sleep 3; game 2 12 & sleep 8; room "in the next game, started at once" active; sleep 16
room "16 s after it" inactive; is "16 s after it" success tgos-game-memory.service Result;
for n in 1 2 4 8; do for i in $(seq $n); do game $n$i 0.$((i % 4))2; done; sleep 14; room "$n games shorter than a second, 14 s after" inactive; done
(for i in $(seq 60); do $S daemon-reload; sleep 0.2; done) & sleep 1
for i in 1 2 3 4 5 6; do game 9$i 0.$i; done; sleep 14; room "6 short games while systemd reads its files again and again, 14 s after" inactive
echo "        games that systemd still calls active, without a process: $($S list-units --state=active --plain --no-legend 'app-steam-app*.scope' | wc -l)"
for gap in 9 9.5 9.8 10 10.2 10.5 11; do game 7$RANDOM 1; sleep $gap; game 8$RANDOM 14 & sleep 13; room "13 s in a game that started $gap s after the last" active; sleep 15; room "14 s after it" inactive; done
game 30 900 & sleep 2; $S kill -s KILL tgos-game-memory.service; sleep 4; room "4 s after the program was killed during a game" active; is "the same" 1 tgos-game-memory.service NRestarts
game 31 900 & sleep 2; room "the next game" active
$S stop tgos-game-memory.service; $S mask tgos-game-memory.service 2>/dev/null; game 32 900 & sleep 2; is "another game, switched off" active app-steam-app570-32.scope ActiveState; room "switched off" inactive
$S unmask tgos-game-memory.service 2>/dev/null; game 33 900 & sleep 2; room "switched on again, and a game" active
for n in 30 31 32 33; do $S stop app-steam-app570-$n.scope; done; sleep 14; room "14 s after these games" inactive
own() { mkdir -p /run/user/0/systemd/user/tgos-game-memory.service.d; printf '[Service]\nExecStart=\nExecStart=%s\n' "$1" >/run/user/0/systemd/user/tgos-game-memory.service.d/90-case.conf; $S daemon-reload; }
own '/bin/sh -c "/usr/libexec/tgos/tgos-game-memory on; sleep 3"'      # its end takes three seconds, so that a game can start in between
game 40 1; sleep 11; room "it has seen no game for ten seconds and is ending" active; game 41 60 & sleep 9; room "9 s after a game started in that moment" active; is "the same" 1 tgos-game-memory.service NRestarts
$S stop app-steam-app570-41.scope; sleep 20; room "20 s after that game" inactive
own /bin/false; game 42 70 & sleep 45; room "a program that fails each time, after 45 s" failed; n=$($S show -P NRestarts tgos-game-memory.service); [ "$n" -le 8 ] && echo "ok      it was started $n times again" || { echo "FAILED  it was started $n times again"; bad=1; }
rm /run/user/0/systemd/user/tgos-game-memory.service.d/90-case.conf; $S daemon-reload; sleep 40; game 43 30 & sleep 3; room "the next game after that minute, with the right program" active
a=$(date +%s%N); systemctl stop um; b=$(date +%s%N); ms=$(((b - a) / 1000000)); [ $ms -lt 2000 ] && echo "ok      logging out during a game took $ms ms" || { echo "FAILED  logging out took $ms ms"; bad=1; }
echo "what the unit said:"; journalctl --no-pager -o cat _COMM=tgos-game-memory + _COMM=python3 | sort | uniq -c
echo "bad: $bad"
