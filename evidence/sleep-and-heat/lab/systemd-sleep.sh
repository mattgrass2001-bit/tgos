#!/usr/bin/bash
# stand-in: prints what systemd-sleep of 262 prints, and the kernel's lines go through the stand-in of /dev/kmsg
k() { echo "$1 $2" > /dev/lab-in; }
echo "Performing sleep operation 'suspend'..."
sleep 0.2
. /lab/case
