# what the kernel would write while systemd-sleep waits in its write to /sys/power/state, for "mem", "standby" or "freeze" ($1); shim.c starts it. The status is the kernel's error number.
k() { echo "$1 $2" > /dev/lab-in; }
J=$(pidof systemd-journald)
stop() { kill -STOP $J; }; on() { kill -CONT $J; }        # the freezer stops the journal too
standby() { return 22; }                                   # no PC of today has it, and the kernel says nothing
. /lab/case; $1
