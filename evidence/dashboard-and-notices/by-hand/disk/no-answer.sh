# the disk takes no write any more and gives no error either, while the PC shuts down: its file lies in a file system of its own that is frozen. How long do TGOS's units hold the shutdown?
C=33333333-3333-4333-8333-333333333333
mkdir $W/disk3; mount -t tmpfs -o size=1200M tmpfs $W/disk3; truncate -s 1180M $W/disk3/outer.img; mkfs.ext4 -q -m 0 $W/disk3/outer.img; mkdir $W/outer; mount -o loop $W/disk3/outer.img $W/outer
cp --sparse=always $D/var.img $W/outer/; umount $D; mount --bind $W/outer $D
mkdir -p $R/etc/systemd/journald.conf.d; printf '[Journal]\nStorage=volatile\n' > $R/etc/systemd/journald.conf.d/rig.conf; start $C
fsfreeze -f $W/outer; (sleep ${THAW:-85}; fsfreeze -u $W/outer) & T=$SECONDS; in_pc systemctl poweroff --no-block; last=
while kill -0 $OUTER 2>/dev/null && [ $((SECONDS - T)) -lt 98 ]; do
  now=$(timeout 2 nsenter -t $PC -m -p -i -u --cgroup --root --wd /usr/bin/env -i PATH=/usr/bin systemctl show -p Id -p SubState --value tgos-crash-shutdown.service tgos-crash-report.service var.mount 2>/dev/null < /dev/null | grep -v "^$" | tr '\n' ' ')
  [ "$now" = "$last" ] || echo "$((SECONDS - T)) s: ${now:-systemd has ended every unit}"; last=$now; sleep .3; done
echo "the PC was off after $((SECONDS - T)) s"; fsfreeze -u $W/outer 2>/dev/null; kill -9 $PC 2>/dev/null; wait $OUTER 2>/dev/null; PC=; umount_disks; cat $R/riglog/stop; umount $D; umount $W/outer; umount $W/disk3
