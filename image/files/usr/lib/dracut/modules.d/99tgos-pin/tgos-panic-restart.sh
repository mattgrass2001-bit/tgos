#!/bin/bash
# TGOS (D-130): from the initramfs until this start's health check has passed, a kernel panic restarts the PC after 30 s
# instead of leaving it stopped on the panic. GRUB counts every start (D-135) and starts the previous version after four
# counted starts that did not pass the check, but a PC that stays stopped is never started again unless somebody restarts it.
# The case that made this necessary (release thread's review of PR 178): the system's init opens but cannot be loaded, for
# example an object behind one of its libraries is missing from the deployment (Linux 7.3.6's overlayfs answers ENOENT,
# KI-152); the new PID 1 ends at once, and the kernel panics ("Attempted to kill init!"). systemd's CrashAction=reboot
# (tgos-crash-reboot.conf) does not cover it: the initramfs's systemd has already handed PID 1 over.
#
# kernel.panic is set only where it is 0, so a timeout that the kernel's build, a `panic=` parameter (the unit's
# condition) or anything earlier set is left alone. The value written is noted in /run, which the real root keeps;
# tgos-panic-restart-end puts the system's own setting back once greenboot's check has passed.
# The value tests compare ASCII digits only (review RP-9).
export LC_ALL=C
set -u
PANIC=/proc/sys/kernel/panic
MARK=/run/tgos-panic-restart
# 30 s: long enough to read the reason on the kernel's panic screen (CONFIG_DRM_PANIC) or take a photo of it, since before
# the health check nothing keeps the panic's text after the restart (the firmware's store goes on with the check, D-250);
# four counted starts then cost two minutes more than with 10 s. Nobody has to scan the screen's QR code: it is an address
# of the kernel's builders with the end of the log in it, and whoever opens it sends that away (KI-565).
WAIT=30

now=
read -r now < "$PANIC" || now=
if [ "$now" != 0 ]; then
    echo "tgos-panic-restart: kernel.panic is '$now', set before TGOS; left as it is"
    exit 0
fi
if ! echo "$WAIT" > "$PANIC"; then
    echo "tgos-panic-restart: kernel.panic could not be set; a kernel panic stops the PC until it is restarted"
    exit 1
fi
echo "$WAIT" > "$MARK" || echo "tgos-panic-restart: $MARK could not be written; the real root keeps kernel.panic at $WAIT"
echo "tgos-panic-restart: a kernel panic restarts the PC after $WAIT s until this start's health check has passed"
exit 0
