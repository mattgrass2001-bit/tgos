# build.sh's loop with a base drop-in that sorts before TGOS's and adds a command: TGOS's ExecStart= drops it, the check stays silent
d=$(mktemp -d -p /tmp/scratch472); mkdir $d/u.service.d
printf '[Service]\nExecStart=/usr/bin/bootupctl migrate-static-grub-config\n' > $d/u.service.d/10-migrate.conf
u=$d/u.service
for f in "$u.d"/*.conf; do if [[ "${f##*/}" > 30-tgos-update.conf ]] && grep -qx 'ExecStart=' "$f"; then exit 1; fi; done; echo "build check passes"
