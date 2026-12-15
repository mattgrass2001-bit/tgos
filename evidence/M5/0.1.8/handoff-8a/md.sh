#!/usr/bin/env bash
# md.sh NAME CMDS... : run lab/vm-display.py on tgos-mok with CMDS, then take a picture NAME.png and copy it here for viewing
N=$1; shift
sudo -n podman exec -w /work/tgos tgos-lab python3 lab/vm-display.py tgos-mok "$@" shot /srv/tgos-lab/work/mok/$N.png 2>&1 | tail -2
sudo -n cat /var/srv/tgos-lab/work/mok/$N.png > <scratch>/mok/$N.png
