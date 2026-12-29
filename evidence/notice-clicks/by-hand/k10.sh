. /run/kit/k-lib.sh
D=/org/freedesktop/UDisks2/block_devices/sdz1
echo "== two parts with the same name are plugged in"; plug; sleep 2.4; picture /run/out/k10-1
echo "== each is pressed"; press 2; state "the one at the top"; press 3; state "the other one"; mounts; told; gone
echo "== another program makes it safe to unplug, slowly, and the notice is pressed meanwhile"; pull; sleep 2; plug; sleep 2.6; told
solid-hardware6 mount $D; sleep .3; touch /tmp/slow; solid-hardware6 unmount $D & sleep 1.2; press 2; sleep 5; rm /tmp/slow; all
echo "== mounted again by another program; its unmounting fails, nobody pressed anything"; solid-hardware6 mount $D; sleep 1; touch /tmp/busy; solid-hardware6 unmount $D; sleep 1.5; all; picture /run/out/k10-2; rm /tmp/busy
