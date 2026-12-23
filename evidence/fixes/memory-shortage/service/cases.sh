# Run inside the image, next to its systemd (boot.sh): a person's own service manager, as pam_systemd starts it, and stand-ins for apps and games.
export XDG_RUNTIME_DIR=/run/user/0
S="systemctl --user" R="systemd-run --user -q" bad=0
mkdir -p -m 700 /run/user/0
systemd-run -q --unit=um -p Delegate=yes -p KillMode=mixed -E XDG_RUNTIME_DIR=/run/user/0 -E HOME=/root /usr/lib/systemd/systemd --user --unit=basic.target
for i in $(seq 40); do [ -S /run/user/0/systemd/private ] && break; sleep .25; done
systemctl --version | head -1
all=$(awk '/^MemTotal/ {m = $2 / 1024; h = m / 2; if (m - 16384 > h) h = m - 16384; printf "%d", h}' /proc/meminfo); all=$((all * 1048576))
is() { # WHAT WANTED UNIT PROPERTY
    local got; got=$($S show -P "$4" "$3"); if [ "$got" = "$2" ]; then echo "ok      $1: $4 of $3 is $got"; else echo "FAILED  $1: $4 of $3 is $got, not $2"; bad=1; fi; }
room() { is "$1" "$2" tgos-game-room.service ActiveState; }
game() { $R --scope --unit="app-steam-app570-$1.scope" sleep "$2"; }
KONSOLE=app-org.kde.konsole-111.scope FAUGUS='app-flatpak-io.github.Faugus.faugus\x2dlauncher-99.scope'
$R --scope --unit=$KONSOLE sleep 900 & $R --scope --unit="$FAUGUS" sleep 900 &
for u in app-org.kde.kate@1234.service app-steam@autostart.service app-net.lutris.Lutris@abc.service; do $R --unit=$u sleep 900; done; sleep 1
is "no game" infinity $KONSOLE MemoryHigh; room "no game" inactive
game 1 22 & sleep 2; room "2 s in a game" active
for u in $KONSOLE app-org.kde.kate@1234.service; do is "in a game" $all $u MemoryHigh; done
for u in app-steam@autostart.service app-net.lutris.Lutris@abc.service "$FAUGUS" app-steam-app570-1.scope; do is "in a game" infinity "$u" MemoryHigh; is "in a game" infinity "$u" MemorySwapMax; done
is "Steam" 100 app-steam@autostart.service OOMScoreAdjust; is "Steam" continue app-steam@autostart.service OOMPolicy; is "a game" continue app-steam-app570-1.scope OOMPolicy
$R --scope --unit=app-org.new-5.scope sleep 900 & sleep 1; is "an app that starts during the game" $all app-org.new-5.scope MemoryHigh
sleep 15; room "18 s in a game" active; sleep 3; game 2 12 & sleep 8; room "in the next game, started at once" active; sleep 16
room "16 s after it" inactive; for u in $KONSOLE app-org.kde.kate@1234.service app-org.new-5.scope; do is "after the games" infinity $u MemoryHigh; is "after the games" infinity $u MemorySwapMax; done
for n in 1 2 4 8; do for i in $(seq $n); do game $n$i 0.$((i % 4))2; done; sleep 13; room "$n games shorter than a second, 13 s after" inactive; done
for gap in 9 9.5 9.8 10 10.2; do game 7$RANDOM 1; sleep $gap; game 8$RANDOM 14 & sleep 13; room "13 s in a game that started $gap s after the last" active; sleep 14; room "13 s after it" inactive; done
game 30 900 & sleep 2; $S kill -s KILL tgos-game-room.service; sleep 1; is "the program was killed during a game" infinity $KONSOLE MemoryHigh
game 31 900 & sleep 2; is "the next game" $all $KONSOLE MemoryHigh
$S stop tgos-game-room.service; $S mask tgos-game-room.service 2>/dev/null; is "switched off during a game" infinity $KONSOLE MemoryHigh
game 32 900 & sleep 2; is "another game, switched off" active app-steam-app570-32.scope ActiveState; is "another game, switched off" infinity $KONSOLE MemoryHigh
$S unmask tgos-game-room.service 2>/dev/null; game 33 900 & sleep 2; room "switched on again, and a game" active
a=$(date +%s%N); systemctl stop um; b=$(date +%s%N); ms=$(((b - a) / 1000000)); [ $ms -lt 2000 ] && echo "ok      logging out during a game took $ms ms" || { echo "FAILED  logging out took $ms ms"; bad=1; }
echo "bad: $bad"
