# Run inside the image, next to its systemd (boot.sh): a person's own service manager, as pam_systemd starts it, and stand-ins for games.
export XDG_RUNTIME_DIR=/run/user/0
S="systemctl --user" R="systemd-run --user -q" bad=0
mkdir -p -m 700 /run/user/0
systemd-run -q --unit=um -p Delegate=yes -p KillMode=mixed -E XDG_RUNTIME_DIR=/run/user/0 -E HOME=/root /usr/lib/systemd/systemd --user --unit=basic.target
for i in $(seq 40); do [ -S /run/user/0/systemd/private ] && break; sleep .25; done
systemctl --version | head -1
is() { # WHAT WANTED UNIT PROPERTY
    local got; got=$($S show -P "$4" "$3"); if [ "$got" = "$2" ]; then echo "ok      $1: $4 of $3 is $got"; else echo "FAILED  $1: $4 of $3 is $got, not $2"; bad=1; fi; }
room() { is "$1" "$2" tgos-game-room.service ActiveState; }
game() { $R --scope --unit="app-steam-app570-$1.scope" sleep "$2"; }
$R --unit=app-steam@autostart.service sleep 900; sleep 1
is "Steam" 100 app-steam@autostart.service OOMScoreAdjust; is "Steam" continue app-steam@autostart.service OOMPolicy; room "Steam, no game" inactive
game 1 22 & sleep 2; room "2 s in a game" active; is "a game" continue app-steam-app570-1.scope OOMPolicy
echo "        $($S show -p MemoryCurrent,CPUUsageNSec,TasksCurrent tgos-game-room.service | xargs); it runs as: $(tr '\0' ' ' </proc/$($S show -P MainPID tgos-game-room.service)/cmdline)"
sleep 16; room "18 s in a game" active; sleep 3; game 2 12 & sleep 8; room "in the next game, started at once" active; sleep 16
room "16 s after it" inactive; is "16 s after it" success tgos-game-room.service Result; [ ! -e /run/user/0/tgos-game-room ] && echo "ok      its folder in /run is gone" || { echo "FAILED  its folder in /run is still there"; bad=1; }
for n in 1 2 4 8; do for i in $(seq $n); do game $n$i 0.$((i % 4))2; done; sleep 14; room "$n games shorter than a second, 14 s after" inactive; done
(for i in $(seq 60); do $S daemon-reload; sleep 0.2; done) & sleep 1
for i in 1 2 3 4 5 6; do game 9$i 0.$i; done; sleep 14; room "6 short games while systemd reads its files again and again, 14 s after" inactive
echo "        games that systemd still calls active, without a process: $($S list-units --state=active --plain --no-legend 'app-steam-app*.scope' | wc -l)"
for gap in 9 9.5 9.8 10 10.2 10.5 11; do game 7$RANDOM 1; sleep $gap; game 8$RANDOM 14 & sleep 13; room "13 s in a game that started $gap s after the last" active; sleep 15; room "14 s after it" inactive; done
game 30 900 & sleep 2; $S kill -s KILL tgos-game-room.service; sleep 4; room "4 s after the program was killed during a game" active; is "the same" 1 tgos-game-room.service NRestarts
game 31 900 & sleep 2; room "the next game" active
$S stop tgos-game-room.service; $S mask tgos-game-room.service 2>/dev/null; game 32 900 & sleep 2; is "another game, switched off" active app-steam-app570-32.scope ActiveState; room "switched off" inactive
$S unmask tgos-game-room.service 2>/dev/null; game 33 900 & sleep 2; room "switched on again, and a game" active
a=$(date +%s%N); systemctl stop um; b=$(date +%s%N); ms=$(((b - a) / 1000000)); [ $ms -lt 2000 ] && echo "ok      logging out during a game took $ms ms" || { echo "FAILED  logging out took $ms ms"; bad=1; }
echo "what the unit said:"; journalctl --no-pager -o cat _COMM=tgos-game-room + _COMM=python3 | sort | uniq -c
echo "bad: $bad"
