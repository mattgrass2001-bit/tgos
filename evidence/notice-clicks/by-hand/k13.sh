. /run/kit/k-lib.sh
plug; sleep 2; python3 /run/kit/first.py $HOW .001; sleep 3; echo "$HOW, first press: mounts=$(mounts | grep -c Mount) hovered=$(grep -ac 'KK touched true' /run/out/shell.log) pressed=$(grep -ac 'KK pressed' /run/out/shell.log)"
