#!/usr/bin/env bash
# Starts the installed native Unturned client (Steam 304930, free) and lets it join a server by its code, to see whether BattlEye accepts this PC (PHYSICAL, DEVELOPMENT.md E-065).
#
#   lab/games/unturned-client.sh SERVER-CODE [SECONDS]        (default: 900 seconds)
#
# For the server of lab/games/unturned-server.sh. Steam must be running and signed in; the game's files are not changed, and nothing steers the game: the player stands in the world
# until the time is over. The picture goes into a gamescope without a window, the sound to a silent device. Joining the map unlocks a Steam achievement ("PEI") for the account.
# The result stands in the game's own log, ~/.local/share/Steam/steamapps/common/Unturned/Logs/Client.log (with the player's name and ids: never publish it as it is).
set -euo pipefail
CODE=${1:?server code}; SECS=${2:-900}
S=$HOME/.local/share/Steam; G=$S/steamapps/common/Unturned; RT=$S/steamapps/common/SteamLinuxRuntime/scout-on-soldier-entry-point-v2
SINK=$(pactl load-module module-null-sink sink_name=tgos-silent sink_properties=device.description=TGOS-test)
trap 'pactl unload-module "$SINK" || true' EXIT
cd "$G"
export SteamAppId=304930 SteamGameId=304930 SteamOverlayGameId=304930 SteamClientLaunch=1 SteamEnv=1 PULSE_SINK=tgos-silent
export STEAM_COMPAT_INSTALL_PATH=$G STEAM_COMPAT_CLIENT_INSTALL_PATH=$S STEAM_COMPAT_APP_ID=304930
timeout -k 20 "$SECS" gamescope --backend headless -W 1280 -H 720 -w 1280 -h 720 -r 60 -- "$RT" -- ./Unturned.x86_64 +connect "$CODE" || echo "gamescope ended with $? (124: the time was over)"
