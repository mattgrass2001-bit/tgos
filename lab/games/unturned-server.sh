#!/usr/bin/env bash
# An Unturned server of our own with BattlEye, to test BattlEye on a physical TGOS PC without touching anybody else's server (PHYSICAL, DEVELOPMENT.md E-065).
#
#   lab/games/unturned-server.sh setup | start | code | log | stop | remove
#
# Runs in a rootless podman container on the PC itself; TGOS is not changed. Everything comes from Valve: SteamCMD and the dedicated server (Steam app 1110390), downloaded
# without an account, about 1 GB. No port is opened: the client joins by server code through Steam's relay network. "+InternetServer" because a LAN server runs without BattlEye.
# The log holds the player's name, Steam ID and BattlEye GUID: never publish it as it is.
set -euo pipefail
NAME=tgos-unturned-server; VOL=tgos-unturned; IMG=registry.fedoraproject.org/fedora:45; LOG=/srv/server/Logs/Server_TGOS.log
case "${1:-}" in
setup)
  podman volume exists $VOL || podman volume create $VOL >/dev/null
  podman run --rm -v $VOL:/srv $IMG bash -euc '
    dnf -y -q install glibc.i686 libstdc++.i686 tar gzip ca-certificates >/dev/null 2>&1
    mkdir -p /srv/steamcmd /srv/server; cd /srv/steamcmd
    curl -fsSL https://steamcdn-a.akamaihd.net/client/installer/steamcmd_linux.tar.gz | tar xz
    get() { ./steamcmd.sh +force_install_dir /srv/server +login anonymous +app_update 1110390 validate +quit; }
    get || get        # the first start of SteamCMD only updates itself and may end with an error
    grep -E "buildid|LastUpdated" /srv/server/steamapps/appmanifest_1110390.acf; sha256sum /srv/server/BattlEye/*.so' ;;
start)
  podman run -d --name $NAME -v $VOL:/srv $IMG bash -euc '
    cd /srv/server; mkdir -p Servers/TGOS/Server; rm -f Logs/Server_TGOS.log        # otherwise "code" would read the last start
    printf "%s\n" "Name TGOS BattlEye test" "Map PEI" "MaxPlayers 2" "Perspective Both" >Servers/TGOS/Server/Commands.dat
    export LD_LIBRARY_PATH=/srv/server/linux64 TERM=xterm HOME=/srv
    exec ./Unturned_Headless.x86_64 -batchmode -nographics -logfile 2>&1 +InternetServer/TGOS' ;;
code) podman exec $NAME grep -oP 'Server Code: \K[0-9]+' $LOG | tail -1 ;;      # there as soon as the server is ready; a new one for every start
log) podman exec $NAME cat $LOG ;;
stop) podman stop -t 20 $NAME; podman rm $NAME ;;
remove) podman rm -f $NAME 2>/dev/null || true; podman volume rm $VOL ;;
*) sed -n '2,9p' "$0"; exit 2 ;;
esac
