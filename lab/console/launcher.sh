#!/usr/bin/env bash
# Stands in for Steam in a VM, where nobody can sign in: its start menu entry is called steam.desktop, as the real one's is. LAB ONLY. It writes down what it was asked, and opens a made-up
# game for steam://rungameid/N, in a unit with the name that Steam gives its games. `how` beside it says what goes wrong:
#   never      nothing opens          stubborn   the game does not close when it is asked to          asks       a small window of Steam's own opens instead of the game
#   shy        the game leaves the full screen as soon as it isn't the window in use
#   store      steam://open/bigpicture opens a window of Steam's, and 6 seconds later a game in it
here=$(dirname "$(readlink -f "$0")")
echo "$1" >>"$here/asked"
how=$(cat "$here/how" 2>/dev/null)
game() { exec systemd-run --user --quiet --scope --unit="app-steam-app$1-$$.scope" python3 "$here/game.py" "steam_app_$1" $how; }
if [[ $1 == steam://open/bigpicture && $how == store ]]; then
  (sleep 6; how=; game 620) &
  exec python3 "$here/game.py" steam
fi
[[ $1 =~ ^steam://rungameid/([0-9]+)$ ]] || exit 0
sleep 2
case $how in
  never) ;;
  asks) exec python3 "$here/game.py" steam small ;;
  *) game "${BASH_REMATCH[1]}" ;;
esac
