#!/usr/bin/env bash
# Stands in for Steam in a VM, where nobody can sign in: the system gives it Steam's addresses. LAB ONLY. It writes down what it was asked, and opens a made-up game for steam://rungameid/N.
here=$(dirname "$(readlink -f "$0")")
echo "$1" >>"$here/asked"
[[ $1 =~ ^steam://rungameid/([0-9]+)$ ]] || exit 0
sleep 2
exec python3 "$here/game.py" "steam_app_${BASH_REMATCH[1]}"
