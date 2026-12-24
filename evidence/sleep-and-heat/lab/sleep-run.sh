echo "started; $(systemctl --version | head -1)"
grep -q '^lab:' /etc/passwd || { echo 'lab:x:1000:1000::/var/home/lab:/bin/bash' >>/etc/passwd; echo 'lab:x:1000:' >>/etc/group; }
mkdir -p /run/user/1000 /var/home/lab; chown 1000:1000 /run/user/1000 /var/home/lab; chmod 700 /run/user/1000
rm -rf /var/lib/tgos/problems /var/home/lab/.*tgos* /var/home/lab/.local /var/home/lab/.config; mkdir -p /var/lib/tgos
systemctl start lab-user.service; sleep 3
export XDG_RUNTIME_DIR=/run/user/1000
u() { setpriv --reuid=1000 --regid=1000 --clear-groups env XDG_RUNTIME_DIR=/run/user/1000 systemctl --user "$@"; }
echo "path unit: $(u is-active tgos-no-sleep-notice.path), session: $(u is-active graphical-session.target)"
try() {
  echo; echo "=== $1"; echo "$2" > /lab/case; t=$(date +%s%N)
  systemctl start systemd-suspend.service 2>/dev/null; echo "systemctl says $?; suspend unit: $(systemctl is-failed systemd-suspend.service)"
  sleep ${3:-4}
  echo "tgos-no-sleep: $(systemctl show -p ActiveState,Result,ExecMainStatus --value tgos-no-sleep.service | paste -sd' ')"
  cat /tmp/notices.txt 2>/dev/null; : > /tmp/notices.txt; chmod 666 /tmp/notices.txt
  journalctl --no-pager -o cat -u tgos-no-sleep.service --since "@$((t/1000000000))" | grep -v "^Starting\|^Finished\|pids.max\|Deactivated"
}
F='echo "Failed to put system to sleep. System resumed again: $M" >&2; exit 1'
try "the graphics card's memory finds no room" 'k 6 "PM: suspend entry (deep)"; sleep 0.1; k 3 "amdgpu 0000:03:00.0: evicting device resources failed"; sleep 0.1; k 3 "amdgpu 0000:03:00.0: PM: not prepared for power transition: code -12"; sleep 0.1; k 3 "PM: Some devices failed to suspend, or early wake event detected"; sleep 0.1; k 6 "PM: suspend exit"; M="Cannot allocate memory"; '"$F"
ls -l /run/tgos-no-sleep /var/lib/tgos/problems
try "the same again at once" 'k 6 "PM: suspend entry (deep)"; sleep 0.1; k 3 "amdgpu 0000:03:00.0: evicting device resources failed"; sleep 0.1; k 3 "amdgpu 0000:03:00.0: PM: not prepared for power transition: code -12"; sleep 0.1; k 6 "PM: suspend exit"; M="Cannot allocate memory"; '"$F"
try "the PC sleeps" 'k 6 "PM: suspend entry (deep)"; sleep 0.1; k 6 "PM: suspend exit"; echo "System returned from sleep operation '"'suspend'"'."; exit 0'
try "it slept, and the unit fails after that" 'k 6 "PM: suspend entry (deep)"; sleep 0.1; k 6 "PM: suspend exit"; echo "System returned from sleep operation '"'suspend'"'."; exit 1'
try "NVIDIA finds no room on the disk" 'k 6 "PM: suspend entry (deep)"; sleep 0.1; k 3 "NVRM: FBSR: could not reserve space for video memory preservation. Aborting suspend."; sleep 0.1; k 3 "NVRM: PM suspend notifier failed: 0x51"; sleep 0.1; k 6 "PM: suspend exit"; M="No space left on device"; '"$F"
(until [ -e /run/late ]; do sleep 0.1; done; sleep 3; echo "3 Freezing user space processes failed after 20.004 seconds (1 tasks refusing to freeze, wq_busy=0):" >/dev/lab-in; sleep 0.1; echo "6 PM: suspend exit" >/dev/lab-in) &
try "a program does not stand still, the kernel's last line comes 3 s late" 'k 6 "PM: suspend entry (deep)"; touch /run/late; M="Device or resource busy"; '"$F" 9
echo; echo "=== the person closes the notice, and the next one follows"; c() { setpriv --reuid=1000 --regid=1000 --clear-groups touch /tmp/close; sleep 2; }; c; cat /tmp/notices.txt; echo "notice unit: $(u is-active tgos-no-sleep-notice.service)"; c; c; : > /tmp/notices.txt; echo "notice unit: $(u is-active tgos-no-sleep-notice.service), path unit: $(u is-active tgos-no-sleep-notice.path)"
try "after all are closed: something wakes it" 'k 6 "PM: suspend entry (deep)"; sleep 0.1; k 4 "Freezing user space processes aborted after 0.012 seconds (3 tasks refusing to freeze, wq_busy=0):"; sleep 0.1; k 6 "PM: suspend exit"; M="Device or resource busy"; '"$F"
echo; echo "=== the reports"; cat /var/lib/tgos/problems/*.txt
