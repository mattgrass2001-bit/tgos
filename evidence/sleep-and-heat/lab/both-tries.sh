echo "started; $(systemctl --version | head -1); $(readlink -f /proc/1/exe)"
grep -q '^lab:' /etc/passwd || { echo 'lab:x:1000:1000::/var/home/lab:/bin/bash' >>/etc/passwd; echo 'lab:x:1000:' >>/etc/group; }
mkdir -p /run/user/1000 /var/home/lab; chown 1000:1000 /run/user/1000 /var/home/lab; chmod 700 /run/user/1000
rm -rf /var/lib/tgos/problems /var/home/lab/.*tgos* /var/home/lab/.local /var/home/lab/.config; mkdir -p /var/lib/tgos
systemctl start lab-user.service; sleep 3
u() { setpriv --reuid=1000 --regid=1000 --clear-groups env XDG_RUNTIME_DIR=/run/user/1000 systemctl --user "$@"; }
try() {                                                    # $1 the case, $2 what the kernel says
  echo; echo "=== $1"; echo "$2" > /lab/case; t=$(date +%s%N); [ -n "$KEEP" ] || rm -f /var/lib/tgos/problems/*
  systemctl start suspend.target 2>/dev/null; echo "suspend.target: $?; systemd-suspend.service: $(systemctl is-failed systemd-suspend.service)"
  for i in $(seq 50); do sleep 0.3; [ "$(systemctl show -p ActiveState --value tgos-no-sleep.service)" = inactive ] && [ $i -gt 5 ] && break; done
  journalctl --no-pager -o short-precise --since "@$((t/1000000000))" _TRANSPORT=kernel SYSLOG_IDENTIFIER=kernel + _SYSTEMD_UNIT=systemd-suspend.service | grep -v "__schedule" | cut -d' ' -f3,5- | cut -c1-150 | awk 'NR<=24; END{if(NR>24)print "... " NR-24 " more"}'
  echo "tgos-no-sleep: $(systemctl show -p ActiveState,Result,ExecMainStatus --value tgos-no-sleep.service | paste -sd' ')"
  journalctl --no-pager -o cat -u tgos-no-sleep.service --since "@$((t/1000000000))" | grep "^tgos-crash-report"
  cat /tmp/notices.txt 2>/dev/null; : > /tmp/notices.txt; chmod 666 /tmp/notices.txt
  sed -n '/^What.s known/,/^$/p' /var/lib/tgos/problems/*.txt 2>/dev/null | grep '^  '
  setpriv --reuid=1000 --regid=1000 --clear-groups touch /tmp/close; sleep 1
}
A='k 6 "PM: suspend entry (deep)";'; B='k 6 "PM: suspend entry (s2idle)";'; X='k 6 "PM: suspend exit";'; N='k 3 "PM: Some devices failed to suspend, or early wake event detected";'
CARD='k 3 "amdgpu 0000:03:00.0: evicting device resources failed"; k 3 "amdgpu 0000:03:00.0: PM: not prepared for power transition: code -12"; '$N
STUCK='k 3 "Freezing user space processes failed after 20.004 seconds (1 tasks refusing to freeze, wq_busy=0):";'
SIGNAL='k 4 "Freezing user space processes aborted after 0.412 seconds (3 tasks refusing to freeze, wq_busy=0):";'
try "no room for the card's memory, in both tries" "mem() { $A stop; $CARD on; $X return 12; }; freeze() { $B stop; $CARD on; $X return 12; }"
KEEP=1 try "the same again: no second report" "mem() { $A stop; $CARD on; $X return 12; }; freeze() { $B stop; $CARD on; $X return 12; }"
try "\"mem\" is refused, \"freeze\" works: the PC slept" "mem() { $A stop; $CARD on; $X return 12; }; freeze() { $B stop; on; $X return 0; }"
try "no room, and then a signal to wake up" "mem() { $A stop; $CARD on; $X return 12; }; freeze() { $B stop; $SIGNAL on; $X return 16; }"
try "a program stands in the way, and then nothing that has a name" "mem() { $A stop; $STUCK on; $X return 16; }; freeze() { $B stop; $N on; $X return 5; }"
try "a signal in both tries" "mem() { $A stop; $SIGNAL on; $X return 16; }; freeze() { $B stop; $SIGNAL on; $X return 16; }"
try "a device whose driver is on this machine" "mem() { $A stop; k 3 'virtio_blk virtio2: PM: failed to suspend async: error -5'; $N on; $X return 5; }; freeze() { $B stop; $N on; $X return 5; }"
try "a device without a driver: the kernel names the bus" "mem() { $A stop; k 3 'pci 0000:0a:00.0: PM: failed to suspend: error -5'; $N on; $X return 5; }; freeze() { $B stop; $N on; $X return 5; }"
# journald goes on only when systemd-sleep is long gone: its last line then stands among the kernel's. A second run follows at once
late() { sleep 1.5; kill -CONT $(pidof systemd-journald); }
late & try "no room, the journal goes on late" "mem() { stop; $A $CARD $X return 12; }; freeze() { $B $CARD $X return 12; }"
KEEP=1; late & try "... and at once after it a device: the first run's cause is not told again" "mem() { stop; $A k 3 'virtio_blk virtio2: PM: failed to suspend async: error -5'; $N $X return 5; }; freeze() { $B $N $X return 5; }"; KEEP=
T='for i in $(seq 170); do echo "6 task:SecretGame.exe  state:D stack:0     pid:$i  tgid:4321  ppid:1"; echo "6 Call Trace:"; echo "6  <TASK>"; for j in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26 27 28; do echo "6  __schedule+0x4c5/0x13f0"; done; echo "6  </TASK>"; done > /dev/lab-in;'
try "a game with 170 threads that don't stand still" "mem() { $A $STUCK $T $X return 16; }; freeze() { $B $STUCK $T $X return 16; }"
echo; echo "=== the same after 300,000 other lines of the kernel in this hour"
python3 - <<'Y'
f = open("/dev/lab-in", "wb", buffering=65536)
for i in range(300000): f.write(b"6 usb 1-%d: new full-speed USB device number %d using xhci_hcd\n" % (i % 9, i))
Y
sleep 3; journalctl --sync; echo "lines of the kernel: $(journalctl -b -q --no-pager -o cat _TRANSPORT=kernel | wc -l)"
try "no room for the card's memory" "mem() { $A stop; $CARD on; $X return 12; }; freeze() { $B stop; $CARD on; $X return 12; }"
P=$(python3 -B -c 'import importlib.machinery as m, importlib.util as u; l = m.SourceFileLoader("cr", "/usr/libexec/tgos/tgos-crash-report"); s = u.spec_from_loader("cr", l); p = u.module_from_spec(s); l.exec_module(p); print(p.PICK)')
time journalctl --quiet --no-pager --output=json --output-fields=MESSAGE --boot=0 --since=@$(($(date +%s)-3600)) --lines=5000 "--grep=$P" _TRANSPORT=kernel SYSLOG_IDENTIFIER=kernel + _SYSTEMD_UNIT=systemd-suspend.service | wc -l
echo "the unit: $(systemctl show -p ExecMainStartTimestampMonotonic,ExecMainExitTimestampMonotonic --value tgos-no-sleep.service | paste -sd' ' | awk '{print ($2-$1)/1e6 " s"}')"
