#!/usr/bin/bash
# Runs as root in a lab VM: uhid-guest.sh put none|base|tgos, then a restart, then uhid-guest.sh try none|base|tgos (uhid-vm.sh does all of it).
# /root/rules holds the base's rule file (base.rules) and TGOS's (tgos.rules). "put" copies one to /etc/udev/rules.d under the name that both have in /usr/lib, where it counts instead of
# that file; an empty one stands for "no rule". The restart is needed because /dev/uhid keeps its rights until then, also when the rule is gone.
# "try": the kernel makes the device when root opens /dev/uhid for the first time, as the Bluetooth service does for its keyboards and controllers. Then a user without any group types.
F=/etc/udev/rules.d/71-logi-ffb-uhid.rules; who=$2; bad=0
fact() { if [[ "$2" == "$3" ]]; then echo "  ok    $1: $2"; else echo "  WRONG $1: $2 (expected $3)"; bad=1; fi; }
if [[ $1 == put ]]; then
  id probe >/dev/null 2>&1 || useradd -M -s /usr/sbin/nologin probe
  : >"$F"; [[ $who == none ]] || cat "/root/rules/$who.rules" >"$F"; restorecon "$F"; exit
fi
case $who in none) t="no rule, as in Bazzite 45.20261125 and TGOS 0.1.7" ;; base) t="the rule file of Bazzite 45.20261207" ;; tgos) t="the rule file of TGOS 0.1.8" ;; esac
echo "## $t"
echo "  $(sed -n 's/^IMAGE_VERSION=//p' /etc/os-release | tr -d '"'), kernel $(uname -r), started $(uptime -s) UTC; module uhid $(lsmod | grep -q '^uhid ' && echo loaded || echo not loaded), /dev/uhid $(stat -c '%A %U:%G' /dev/uhid)"
grep -v '^#' "$F" | grep . | sed 's/^/  | /'
keys() {  # reads every input device called "Lab Keyboard" for some seconds and prints the keys that come
  timeout 12 python3 -I - <<'PY'
import glob, os, select, struct, time
end, seen, fds = time.time() + 9, [], {}
while time.time() < end:
    for n in glob.glob("/sys/class/input/event*/device/name"):
        ev = "/dev/input/" + n.split("/")[4]
        if ev not in fds and open(n).read().strip() == "Lab Keyboard":
            try:
                fds[ev] = os.open(ev, os.O_RDONLY | os.O_NONBLOCK)
            except OSError:
                pass
    ready, _, _ = select.select(list(fds.values()), [], [], 0.2)
    for fd in ready:
        try:
            data = os.read(fd, 24 * 64)
        except OSError:
            continue
        for i in range(0, len(data), 24):
            _, _, kind, code, value = struct.unpack("<qqHHi", data[i:i + 24])
            if kind == 1:
                seen.append(f"key {code} {'down' if value else 'up'}")
print(", ".join(seen) or "none")
PY
}
python3 -I -c 'import os; os.close(os.open("/dev/uhid", os.O_RDWR))'; udevadm settle; rights=$(stat -c '%A %U:%G' /dev/uhid)
fact "root opened it, module uhid" "$(lsmod | grep -q '^uhid ' && echo loaded || echo not loaded)" loaded
keys >/root/keys & sleep 1
said=$(setpriv --reuid probe --regid probe --clear-groups python3 -I - </root/rules/uhid-keyboard.py 2>&1); rc=$?; wait
echo "  | $said"
if [[ $who == base ]]; then
  fact "rights" "$rights" "crw-rw-rw- root:root"; fact "a user without any group (0: typed, 3: could not open it)" "$rc" 0; fact "what the PC's keyboard driver reported" "$(cat /root/keys)" "key 30 down, key 30 up"
else
  fact "rights" "$rights" "crw------- root:root"; fact "a user without any group (0: typed, 3: could not open it)" "$rc" 3; fact "what the PC's keyboard driver reported" "$(cat /root/keys)" "none"
fi
exit $bad
