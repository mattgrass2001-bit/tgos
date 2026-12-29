. /run/kit/k-lib.sh
echo "== the system's own notice about a disk that never comes"; touch /tmp/no-disk; python3 -W ignore /run/kit/usbnote.py & sleep 1.3; click 1730 45; sleep 3; state "3 s later"; sleep 4; state "7 s later"; gone; rm -f /tmp/no-disk
echo "== two quick presses"; plug; sleep 2; click 1730 45; sleep .15; click 1730 45; sleep 5; state "after two presses"; told; mounts
echo "== a press while something else mounts it"; gone; pull; sleep 2; plug; sleep 1.5; busctl call org.freedesktop.UDisks2 /org/freedesktop/UDisks2/block_devices/sdz1 org.freedesktop.UDisks2.Filesystem Mount "a{sv}" 0 & sleep .4; click 1730 45; sleep 5; state "after it"; told; mounts
